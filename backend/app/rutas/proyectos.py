import shutil
import tempfile
from pathlib import Path

from fastapi import APIRouter, Form, HTTPException, UploadFile
from sqlalchemy import select

from ..config import ajustes
from ..esquemas import ProyectoEditado, ProyectoNuevo
from ..modelos import Proyecto
from ..motor import mic_core as m
from ..servicios import archivos, ejemplo, fichas, hoja
from .comun import BD, Escritura, Lectura
from .documentos import recibir

r = APIRouter(prefix="/proyectos", tags=["Proyectos"])


def resumen(p: Proyecto) -> dict:
    f, incs = fichas.situacion(p)
    criticas = m.criticas(incs)
    esperados = [d for d in f["datos"].values() if d["criticidad"] in ("critico", "obligatorio")]
    return {"id": p.id, "codigo": p.codigo, "nombre": p.nombre, "etapa": p.etapa, "creado": p.creado, "actualizado": p.actualizado,
            "titular": f["datos"].get("IDE-002", {}).get("valor"), "ficha_revision": f["revision"], "ficha_estado": p.ficha_estado,
            "criticas": len([i for i in criticas if i["codigo"] != "ficha_sin_aprobar"]), "avisos": len(incs) - len(criticas),
            "completos": sum(m.hay_valor(d) for d in esperados), "total": len(esperados)}


def _libre(s, codigo):
    if s.scalar(select(Proyecto.id).where(Proyecto.codigo == codigo)):
        raise HTTPException(409, f"Ya existe un proyecto con el código {codigo}.")


@r.get("")
def listar(s: BD):
    return [resumen(p) for p in s.scalars(select(Proyecto).order_by(Proyecto.actualizado.desc()))]


@r.post("", status_code=201)
def crear(e: ProyectoNuevo, s: BD):
    _libre(s, e.codigo)
    p = fichas.nuevo_proyecto(s, e.codigo, e.nombre)
    s.refresh(p)
    return resumen(p)


@r.post("/importar", status_code=201)
def importar(archivo: UploadFile, s: BD, nombre: str | None = Form(None)):
    """Crea el proyecto desde la hoja de datos rellena o desde una ficha maestra hecha con la skill de Claude."""
    ajustes.carpeta_archivos.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="tmp-", dir=ajustes.carpeta_archivos))
    try:
        excel = recibir(archivo, tmp)
        if excel.suffix.lower() != ".xlsx":
            raise m.ErrorMIC("Debe ser un archivo .xlsx.")
        archivos.comprobar_tamano_real(excel, 10)
        nombre = (nombre or "").strip() or None
        if hoja.es_hoja(excel):
            _libre(s, (hoja.leer_inicio(excel)["codigo"] or "").upper())
            p = hoja.crear(s, excel, nombre)
        else:
            _libre(s, m.leer_ficha(excel)["codigo"])
            p = fichas.importar_excel(s, excel, nombre)
        s.refresh(p)
        return resumen(p)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@r.post("/ejemplo", status_code=201)
def crear_ejemplo(s: BD):
    """Proyecto ficticio completo, para probar la plataforma."""
    _libre(s, ejemplo.CODIGO)
    p = ejemplo.crear(s)
    s.refresh(p)
    return resumen(p)


@r.get("/{proyecto_id}")
def ver(p: Lectura):
    return resumen(p)


@r.patch("/{proyecto_id}")
def editar(e: ProyectoEditado, p: Escritura, s: BD):
    for k, v in e.model_dump(exclude_none=True).items():
        setattr(p, k, v)
    s.flush()
    s.refresh(p)
    return resumen(p)


@r.delete("/{proyecto_id}", status_code=204)
def borrar(p: Escritura, s: BD, codigo: str):
    """Exige repetir el código: borra la ficha, los planos y todos los archivos."""
    if codigo != p.codigo:
        raise HTTPException(409, "El código escrito no coincide con el del proyecto.")
    carpeta = ajustes.carpeta_archivos / str(p.id)
    s.delete(p)
    s.flush()
    shutil.rmtree(carpeta, ignore_errors=True)
