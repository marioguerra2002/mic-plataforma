"""Plantilla de Excel para rellenar los datos fuera de la web, y su importación."""
import shutil
import tempfile
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Form, UploadFile
from fastapi.responses import FileResponse

from ..config import ajustes
from ..motor import mic_core as m
from ..servicios import archivos, hoja
from .comun import BD, Escritura, Lectura
from .documentos import recibir

r = APIRouter(tags=["Hoja de datos"])


def _plantilla(tareas: BackgroundTasks, codigo="", nombre=""):
    ajustes.carpeta_archivos.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="tmp-", dir=ajustes.carpeta_archivos))
    tareas.add_task(shutil.rmtree, tmp, ignore_errors=True)
    ruta = tmp / "hoja.xlsx"
    hoja.plantilla(ruta, codigo, nombre)
    return FileResponse(ruta, filename=f"{codigo or 'MIC'}_Hoja_de_datos.xlsx",
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@r.get("/hoja-de-datos")
def plantilla(tareas: BackgroundTasks):
    return _plantilla(tareas)


@r.get("/proyectos/{proyecto_id}/hoja-de-datos")
def plantilla_proyecto(p: Lectura, tareas: BackgroundTasks):
    return _plantilla(tareas, p.codigo, p.nombre)


@r.post("/proyectos/{proyecto_id}/hoja-de-datos")
def importar(archivo: UploadFile, p: Escritura, s: BD, huella: str | None = Form(None)):
    """Sin `huella`, devuelve la vista previa y no guarda nada. Con la huella de esa vista previa, importa."""
    tmp = archivos.carpeta_temporal(p)
    try:
        excel = recibir(archivo, tmp)
        archivos.comprobar_tamano_real(excel, 10)
        if excel.suffix.lower() != ".xlsx" or not hoja.es_hoja(excel):
            raise m.ErrorMIC("El archivo no es la hoja de datos. Descarga la plantilla, rellénala y súbela.")
        return hoja.importar(s, p, excel, huella)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
