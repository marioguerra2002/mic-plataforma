from fastapi import APIRouter

from ..esquemas import PartidaE
from ..servicios import entregables, fichas, mediciones, red
from .comun import BD, Escritura, Lectura
from .documentos import vista

r = APIRouter(prefix="/proyectos/{proyecto_id}/mediciones", tags=["Mediciones"])


def _salida(p):
    f = fichas.leer(p)
    med = mediciones.lista(p, red.escena(p, f), f)
    euros = ("cantidad", "precio", "importe")
    return {**med, "total": float(med["total"]), "nota": mediciones.SIN_IMPUESTOS,
            "partidas": [{**x, **{k: None if x[k] is None else float(x[k]) for k in euros}} for x in med["partidas"]]}


@r.get("")
def ver(p: Lectura):
    return _salida(p)


def _guardar(p, s, e, id_=None):
    f = fichas.leer(p)
    mediciones.guardar(p, red.escena(p, f), f, e, id_)
    s.flush()
    return _salida(p)


@r.post("/partidas")
def poner(e: PartidaE, p: Escritura, s: BD):
    """Con `clave`, pone el precio de una partida del plano; sin ella, añade una a mano."""
    return _guardar(p, s, e)


@r.put("/partidas/{partida_id}")
def cambiar(partida_id: int, e: PartidaE, p: Escritura, s: BD):
    return _guardar(p, s, e, partida_id)


@r.delete("/partidas/{partida_id}")
def borrar(partida_id: int, p: Escritura, s: BD):
    p.partidas.remove(mediciones.de_id(p, partida_id))
    s.flush()
    return _salida(p)


@r.post("/generar", status_code=201)
def generar(p: Escritura, s: BD):
    d = entregables.generar_mediciones(s, p)
    s.refresh(d)
    return vista(d)
