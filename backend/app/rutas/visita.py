from fastapi import APIRouter

from ..esquemas import DatoVisita, EquipoVisita
from ..servicios import fichas, red, visita
from .comun import BD, Escritura

r = APIRouter(prefix="/proyectos/{proyecto_id}/visita", tags=["Visita"])


@r.post("/datos")
def apuntar(e: DatoVisita, p: Escritura, s: BD):
    """Guarda una medida. Si contradice un valor de otra fuente, no lo sustituye: abre una contradicción."""
    x = visita.guardar(p, e)
    s.flush()
    return x


@r.post("/equipos")
def situar(e: EquipoVisita, p: Escritura, s: BD):
    q = red.anadir_equipo(s, p, fichas.leer(p), e)
    return {"codigo": q.etiqueta, "contradiccion": False}
