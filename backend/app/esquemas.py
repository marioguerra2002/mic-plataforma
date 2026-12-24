"""Datos que entran en la API. Lo que sale lo describen las propias rutas."""
import datetime as dt
import math
import uuid
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

Texto = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


def _finito(v: float) -> float:
    if not math.isfinite(v) or abs(v) > 100_000:
        raise ValueError("coordenada fuera de rango")
    return round(v, 4)


Coordenada = Annotated[float, AfterValidator(_finito)]
Nota = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]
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


Grupo = Literal["IDENTIFICACION", "GEOMETRIA", "TRANSFORMADORES", "EXISTENTE", "BOMBEO", "DISENO", "DOCUMENTOS"]
Valor = Annotated[float, Field(allow_inf_nan=False)] | Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]


class DatoNuevo(Modelo):
    """Un dato que no está en el catálogo. El identificador lo pone el servidor."""

    grupo: Grupo
    parametro: Texto
    unidad: Annotated[str, StringConstraints(strip_whitespace=True, max_length=20)] = ""


class DatoAnadido(DatoNuevo):
    valor: Valor
    estado: str
    origen: Texto
    fecha: dt.date
    validado_por: Texto | None = None
    observaciones: Nota | None = None


class Visita(Modelo):
    fecha: dt.date
    tecnico: Texto
    instrumento: Texto | None = None


class DatoVisita(Modelo):
    """Una medida tomada en la instalación. Sin `valor`, deja anotado por qué no se ha podido medir."""

    visita: Visita
    codigo: str | None = None
    nuevo: DatoNuevo | None = None
    valor: Valor | None = None
    unidad: str = ""
    estado: Literal["MEDIDO", "DOCUMENTADO"] = "MEDIDO"
    observaciones: Nota | None = None


class Aprobacion(Modelo):
    nombre: Texto
    fecha: dt.date


class NormaVigilada(Modelo):
    """Identificador del BOE o un enlace que lo contenga."""

    boe: Texto


class EnlaceNorma(Modelo):
    """`None`: que se busque sola por el número. Cadena vacía: que no se vigile."""

    boe: Annotated[str, StringConstraints(max_length=30)] | None


class Textos(Modelo):
    version: str
    textos: dict[str, Annotated[str, StringConstraints(max_length=20_000)]]


class PeticionAuditoria(Modelo):
    memoria: uuid.UUID | None = None
    otros: list[uuid.UUID] = []


TipoEquipo = Literal["transformador", "bomba", "deposito", "obstaculo"]
Referencia = Annotated[str, StringConstraints(pattern=r"^T\d{1,2}$")]


class NodoE(Modelo):
    id: uuid.UUID
    etiqueta: Texto
    tipo: Literal["union", "boquilla", "valvula", "suministro"]
    x: Coordenada
    y: Coordenada
    z: Coordenada
    giro: Coordenada = 0
    inclinacion: Annotated[float, Field(ge=-90, le=90)] = 0
    descripcion: Texto | None = None
    accesorio: Texto | None = None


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
    tipo: TipoEquipo
    referencia: Referencia | None = None
    x: Coordenada
    y: Coordenada
    z: Coordenada = 0
    giro: Coordenada = 0
    largo: Medida | None = None
    ancho: Medida | None = None
    alto: Medida | None = None
    descripcion: Texto | None = None


class RedE(Modelo):
    version: int
    nodos: Annotated[list[NodoE], Field(max_length=2000)]
    tramos: Annotated[list[TramoE], Field(max_length=2000)]
    equipos: Annotated[list[EquipoE], Field(max_length=100)]


class EquipoVisita(Modelo):
    """Equipo u obstáculo situado por sus distancias a la esquina del recinto que hace de origen del plano."""

    id: uuid.UUID
    tipo: TipoEquipo
    referencia: Referencia | None = None
    descripcion: Texto | None = None
    a_izquierda: Coordenada
    a_abajo: Coordenada
    altura: Coordenada = 0
    largo: Medida | None = None
    ancho: Medida | None = None
    alto: Medida | None = None


Importe = Annotated[Decimal, Field(ge=0, le=9_999_999, max_digits=12, decimal_places=2)]


class PartidaE(Modelo):
    """Con `clave`, precio de una partida calculada desde el plano; sin ella, partida escrita a mano."""

    clave: Texto | None = None
    capitulo: Texto | None = None
    descripcion: Texto | None = None
    unidad: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)] | None = None
    cantidad: Importe | None = None
    criterio: Nota | None = None
    precio: Importe | None = None
    origen_precio: Texto | None = None
    observaciones: Nota | None = None
    excluida: bool = False


# ---------- propuesta que sale de leer un plano ----------
# Es también el contrato con la IA: todos los campos son obligatorios y lo que el plano no dice va a null.

Confianza = Annotated[int, Field(ge=0, le=100)]


class RecintoP(Modelo):
    largo: float | None
    ancho: float | None
    alto: float | None
    confianza: Confianza


class EquipoP(Modelo):
    tipo: TipoEquipo
    nombre: str
    x: float
    y: float
    z: float | None
    giro: float
    largo: float | None
    ancho: float | None
    alto: float | None
    confianza: Confianza


class NodoP(Modelo):
    clave: str
    tipo: Literal["union", "boquilla", "valvula", "suministro"]
    x: float
    y: float
    z: float | None
    confianza: Confianza


class TramoP(Modelo):
    desde: str
    hasta: str
    dn: int | None
    material: str | None
    confianza: Confianza


class Propuesta(Modelo):
    recinto: RecintoP
    equipos: list[EquipoP]
    nodos: list[NodoP]
    tramos: list[TramoP]
    dudas: list[str]
    confianza: Confianza  # de que no falta nada


# La misma propuesta cuando vuelve de la pantalla, con lo que una persona ha comprobado contra el plano.

class RecintoR(RecintoP):
    comprobado: bool = False


class EquipoR(EquipoP):
    comprobado: bool = False


class NodoR(NodoP):
    comprobado: bool = False


class TramoR(TramoP):
    comprobado: bool = False


class PropuestaRevisada(Propuesta):
    recinto: RecintoR
    equipos: list[EquipoR]
    nodos: list[NodoR]
    tramos: list[TramoR]
    comprobado: bool = False


class HallazgoIA(Modelo):
    apartado: str
    tipo: Literal["contradiccion", "incompleto", "confuso", "ortografia", "ajeno"]
    frase: str
    problema: str
    propuesta: str | None
    confianza: Confianza


class HallazgosIA(Modelo):
    hallazgos: list[HallazgoIA]
    confianza: Confianza


class Decision(Modelo):
    decision: Literal["aceptado", "descartado", "pendiente"]
    comprobado: bool = False


class PeticionLectura(Modelo):
    documento_id: uuid.UUID
    unidad: Literal["mm", "cm", "m"] | None = None


class AplicarLectura(Modelo):
    """La propuesta ya revisada. Se añade a lo que haya en el plano; no sustituye nada."""

    documento_id: uuid.UUID
    version: int
    revisado_por: Texto
    propuesta: PropuestaRevisada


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
