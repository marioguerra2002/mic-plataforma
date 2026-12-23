"""Normas que se vigilan en el BOE."""
from fastapi import APIRouter, HTTPException

from ..esquemas import NormaVigilada
from ..modelos import NormaBoe
from ..servicios import normativa
from .comun import BD

r = APIRouter(prefix="/normativa", tags=["Normativa"])


@r.get("")
def ver(s: BD):
    return normativa.panorama(s)


@r.post("", status_code=201)
def anadir(e: NormaVigilada, s: BD):
    return {"id": normativa.anadir(s, e.boe).id}


@r.post("/comprobar")
def comprobar():
    """Consulta ahora todas las normas vigiladas."""
    return normativa.comprobar()


@r.delete("/{boe}", status_code=204)
def quitar(boe: str, s: BD):
    n = s.get(NormaBoe, boe)
    if n is None:
        raise HTTPException(404, "Esa norma no se vigila.")
    s.delete(n)
