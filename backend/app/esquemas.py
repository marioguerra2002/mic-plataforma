"""Datos que entran en la API. Lo que sale lo describen las propias rutas."""
import datetime as dt
import math
import uuid
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

Texto = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


def _finito(v: float) -> float:
    if not math.isfinite(v) or abs(v) > 100_000:
        raise ValueError("coordenada fuera de rango")
    return round(v, 4)


Coordenada = Annotated[float, AfterValidator(_finito)]
Medida = Annotated[float, Field(gt=0, le=1000)]


class Modelo(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ProyectoNuevo(Modelo):
    codigo: Texto
    nombre: Texto


class ProyectoEditado(Modelo):
    nombre: Texto | None = None
    etapa: Annotated[int, Field(ge=1, le=7)] | None = None


class Entrada(Modelo):
    """El mismo JSON que prepara Claude con la skill mic-ficha-maestra. Lo comprueba a fondo el motor."""

    codigo: str | None = None
    motivo: str | None = None
    datos: list[dict] = []
    fuentes: list[dict] = []
    normativa: list[dict] = []


class Aprobacion(Modelo):
    nombre: Texto
    fecha: dt.date


class Textos(Modelo):
    textos: dict[str, Annotated[str, StringConstraints(max_length=20_000)]]


class PeticionAuditoria(Modelo):
    memoria: uuid.UUID | None = None
    otros: list[uuid.UUID] = []


class NodoE(Modelo):
    id: uuid.UUID
    etiqueta: Texto
    tipo: Literal["union", "boquilla", "valvula", "suministro"]
    x: Coordenada
    y: Coordenada
    z: Coordenada
    giro: Coordenada = 0
    inclinacion: Annotated[float, Field(ge=-90, le=90)] = 0


class TramoE(Modelo):
    id: uuid.UUID
    etiqueta: Texto
    desde: uuid.UUID
    hasta: uuid.UUID
    dn: int
    material: str | None = None


class EquipoE(Modelo):
    id: uuid.UUID
    etiqueta: Texto
    tipo: Literal["transformador", "bomba", "deposito"]
    referencia: Annotated[str, StringConstraints(pattern=r"^T\d{1,2}$")] | None = None
    x: Coordenada
    y: Coordenada
    z: Coordenada = 0
    giro: Coordenada = 0
    largo: Medida | None = None
    ancho: Medida | None = None
    alto: Medida | None = None


class RedE(Modelo):
    version: int
    nodos: Annotated[list[NodoE], Field(max_length=2000)]
    tramos: Annotated[list[TramoE], Field(max_length=2000)]
    equipos: Annotated[list[EquipoE], Field(max_length=100)]


class PlanoBaseE(Modelo):
    documento_id: uuid.UUID
    unidad: Literal["mm", "cm", "m"] | None = None


class PlanoBaseAjuste(Modelo):
    dx: Coordenada
    dy: Coordenada
    escala: Annotated[float, Field(gt=0, le=10_000)]
    visible: bool


class PeticionPlano(Modelo):
    formatos: Annotated[set[Literal["dxf", "dwg", "pdf"]], Field(min_length=1)]
    escala: Annotated[int, Field(ge=5, le=5000)] | None = None


class PeticionModelo(Modelo):
    formatos: Annotated[set[Literal["step", "glb", "dxf", "dwg"]], Field(min_length=1)]
