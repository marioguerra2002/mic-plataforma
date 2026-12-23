import shutil

from fastapi import APIRouter, HTTPException

from ..esquemas import AplicarLectura, PeticionLectura
from ..servicios import archivos, lectura
from .comun import BD, Escritura, Lectura, documento

r = APIRouter(prefix="/proyectos/{proyecto_id}/lectura", tags=["Lectura de planos con IA"])


@r.post("")
def leer(e: PeticionLectura, p: Lectura, s: BD) -> dict:
    """Envía el plano a la API de Claude y devuelve una propuesta. No guarda nada."""
    d = documento(s, p, e.documento_id)
    tmp = archivos.carpeta_temporal(p)
    try:
        return lectura.leer(d, e.unidad, tmp).model_dump()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@r.post("/aplicar")
def aplicar(e: AplicarLectura, p: Escritura, s: BD) -> dict:
    """Pasa a la ficha y al plano la propuesta ya revisada."""
    if e.version != p.red_version:
        raise HTTPException(409, "El plano ha cambiado desde que abriste esta página. Recárgala: la propuesta no se pierde.")
    lectura.aplicar(s, p, documento(s, p, e.documento_id), e)
    return {"version": p.red_version}
