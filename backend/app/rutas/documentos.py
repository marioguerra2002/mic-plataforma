import datetime as dt
import mimetypes
import re
import shutil
import uuid
import zipfile
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from ..config import ajustes
from ..modelos import Documento
from ..motor import mic_core as m
from ..servicios import archivos, fichas
from .comun import BD, Escritura, Lectura, documento

r = APIRouter(prefix="/proyectos/{proyecto_id}", tags=["Documentos"])
# Solo estos formatos se abren dentro del navegador; el resto siempre se descarga.
VISIBLES = {".pdf", ".png", ".jpg", ".jpeg", ".webp"}


def recibir(archivo: UploadFile, carpeta: Path) -> Path:
    destino = carpeta / archivos.nombre_seguro(archivo.filename or "")
    tope, total = ajustes.tamano_maximo_mb * 1024 * 1024, 0
    with destino.open("wb") as f:
        while bloque := archivo.file.read(1024 * 1024):
            total += len(bloque)
            if total > tope:
                raise HTTPException(413, f"El archivo supera los {ajustes.tamano_maximo_mb} MB.")
            f.write(bloque)
    if not total:
        raise m.ErrorMIC("El archivo está vacío.")
    return destino


def vista(d: Documento, huella: str | None = None, red_version: int | None = None) -> dict:
    """`desactualizado`: se generó con datos que han cambiado después."""
    viejo = bool(d.generado and huella and d.tipo != "Auditoria" and (d.huella_ficha != huella or (d.red_version is not None and d.red_version != red_version)))
    return {"id": d.id, "tipo": d.tipo, "nombre": d.nombre, "revision": d.revision, "carpeta": d.carpeta, "generado": d.generado, "tamano": d.tamano,
            "situacion": d.situacion, "creado": d.creado, "desactualizado": viejo, "visible": Path(d.nombre).suffix.lower() in VISIBLES}


@r.get("/documentos")
def listar(p: Lectura):
    h = m.huella(fichas.leer(p))
    return [vista(d, h, p.red_version) for d in p.documentos]


@r.post("/documentos", status_code=201)
def subir(archivo: UploadFile, p: Escritura, s: BD, tipo: str = Form("Otro")):
    if tipo not in archivos.SUBIDOS:
        raise m.ErrorMIC(f"Tipo de documento no admitido: «{tipo}».")
    tmp = archivos.carpeta_temporal(p)
    try:
        d = archivos.guardar(s, p, recibir(archivo, tmp), tipo)
        s.refresh(d)
        return vista(d)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@r.get("/documentos/{documento_id}")
def descargar(documento_id: uuid.UUID, p: Lectura, s: BD, ver: bool = False):
    d = documento(s, p, documento_id)
    ruta = archivos.ruta(d)
    if not ruta.is_file():
        raise HTTPException(410, "El archivo ya no está en el disco.")
    ext = ruta.suffix.lower()
    tipo = mimetypes.guess_type(d.nombre)[0] if ext in VISIBLES else None
    return FileResponse(ruta, filename=d.nombre, media_type=tipo or "application/octet-stream",
                        content_disposition_type="inline" if ver and ext in VISIBLES else "attachment",
                        headers={"X-Content-Type-Options": "nosniff"})


@r.delete("/documentos/{documento_id}", status_code=204)
def borrar(documento_id: uuid.UUID, p: Escritura, s: BD):
    d = documento(s, p, documento_id)
    if d.generado:
        raise HTTPException(409, "Las revisiones generadas forman parte del expediente y no se borran.")
    ruta = archivos.ruta(d)
    s.delete(d)
    s.flush()
    shutil.rmtree(ruta.parent, ignore_errors=True)


@r.get("/expediente.zip")
def expediente(p: Lectura, tareas: BackgroundTasks):
    """Todos los archivos, en la estructura de carpetas del manual."""
    raiz = f"{p.codigo}_{re.sub(r'[^0-9A-Za-zÀ-ÿ]+', '_', p.nombre).strip('_')}"
    tmp = archivos.carpeta_temporal(p)
    ruta = tmp / "expediente.zip"
    usados = set()
    with zipfile.ZipFile(ruta, "w", zipfile.ZIP_DEFLATED) as z:
        for c in archivos.CARPETAS:
            z.mkdir(f"{raiz}/{c}")
        for d in p.documentos:
            origen = archivos.ruta(d)
            if not origen.is_file():
                continue
            destino = f"{raiz}/{d.carpeta}/{d.nombre}"
            if destino in usados:  # mismo nombre con distinto tipo de documento
                destino = f"{raiz}/{d.carpeta}/{d.tipo} - {d.nombre}"
            usados.add(destino)
            z.write(origen, destino)
    tareas.add_task(shutil.rmtree, tmp, ignore_errors=True)
    return FileResponse(ruta, filename=f"{raiz}_{dt.date.today():%Y%m%d}.zip", media_type="application/zip")

