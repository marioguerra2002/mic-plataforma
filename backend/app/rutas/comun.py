import uuid
from typing import Annotated

from fastapi import Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..bd import obtener_sesion
from ..modelos import Documento, Proyecto

BD = Annotated[Session, Depends(obtener_sesion)]


def _buscar(s: Session, proyecto_id: uuid.UUID, bloquear: bool) -> Proyecto:
    q = select(Proyecto).where(Proyecto.id == proyecto_id)
    p = s.scalar(q.with_for_update() if bloquear else q)
    if p is None:
        raise HTTPException(404, "El proyecto no existe.")
    return p


def proyecto(proyecto_id: uuid.UUID, s: BD) -> Proyecto:
    return _buscar(s, proyecto_id, False)


def proyecto_bloqueado(proyecto_id: uuid.UUID, s: BD) -> Proyecto:
    """Para escribir: dos cambios simultáneos al mismo proyecto se hacen uno detrás de otro."""
    return _buscar(s, proyecto_id, True)


Lectura = Annotated[Proyecto, Depends(proyecto)]
Escritura = Annotated[Proyecto, Depends(proyecto_bloqueado)]


def documento(s: Session, p: Proyecto, documento_id: uuid.UUID) -> Documento:
    d = s.get(Documento, documento_id)
    if d is None or d.proyecto_id != p.id:
        raise HTTPException(404, "El documento no existe.")
    return d
