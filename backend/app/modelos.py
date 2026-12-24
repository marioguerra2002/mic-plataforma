"""Tablas de la base de datos."""
import datetime as dt
import uuid

from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Numeric, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .bd import Base


def _hijos(clase, orden):
    return relationship(clase, cascade="all, delete-orphan", passive_deletes=True, order_by=orden)


class Proyecto(Base):
    __tablename__ = "proyecto"
    __table_args__ = (CheckConstraint("etapa between 1 and 7", name="etapa"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    codigo: Mapped[str] = mapped_column(unique=True)
    nombre: Mapped[str]
    etapa: Mapped[int] = mapped_column(default=1)
    creado: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    actualizado: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # Ficha maestra. «Cerrada» significa que ya existe el Excel de esa revisión: el siguiente cambio abre otra.
    ficha_revision: Mapped[int] = mapped_column(default=1)
    ficha_cerrada: Mapped[bool] = mapped_column(default=False)
    ficha_estado: Mapped[str] = mapped_column(default="EN ELABORACIÓN")
    aprobado_por: Mapped[str | None]
    fecha_aprobacion: Mapped[dt.date | None] = mapped_column(Date)
    version_reglas: Mapped[str]

    textos: Mapped[dict] = mapped_column(JSONB, default=dict)
    red_version: Mapped[int] = mapped_column(default=0)

    datos: Mapped[list["Dato"]] = _hijos("Dato", "Dato.codigo")
    fuentes: Mapped[list["Fuente"]] = _hijos("Fuente", "Fuente.codigo")
    discrepancias: Mapped[list["Discrepancia"]] = _hijos("Discrepancia", "Discrepancia.codigo")
    normativa: Mapped[list["Norma"]] = _hijos("Norma", "Norma.codigo")
    cambios: Mapped[list["Cambio"]] = _hijos("Cambio", "Cambio.id")
    documentos: Mapped[list["Documento"]] = _hijos("Documento", "Documento.creado.desc()")
    auditorias: Mapped[list["Auditoria"]] = _hijos("Auditoria", "Auditoria.creado.desc()")
    nodos: Mapped[list["Nodo"]] = _hijos("Nodo", "Nodo.etiqueta")
    tramos: Mapped[list["Tramo"]] = _hijos("Tramo", "Tramo.etiqueta")
    equipos: Mapped[list["Equipo"]] = _hijos("Equipo", "Equipo.etiqueta")
    partidas: Mapped[list["Partida"]] = _hijos("Partida", "Partida.id")
    revision_memoria: Mapped["RevisionMemoria | None"] = relationship(cascade="all, delete-orphan", passive_deletes=True)
    plano_base: Mapped["PlanoBase | None"] = relationship(cascade="all, delete-orphan", passive_deletes=True)


class DeProyecto:
    """Columna común de todo lo que cuelga de un proyecto."""

    proyecto_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("proyecto.id", ondelete="CASCADE"), index=True)


class Dato(DeProyecto, Base):
    __tablename__ = "dato"
    __table_args__ = (UniqueConstraint("proyecto_id", "codigo"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str]
    grupo: Mapped[str | None]
    parametro: Mapped[str | None]
    valor: Mapped[object | None] = mapped_column(JSONB(none_as_null=True))
    unidad: Mapped[str | None]
    criticidad: Mapped[str | None]
    estado: Mapped[str]
    fuente: Mapped[str | None]
    origen: Mapped[str | None]
    fecha: Mapped[dt.date | None] = mapped_column(Date)
    validado_por: Mapped[str | None]
    fecha_validacion: Mapped[dt.date | None] = mapped_column(Date)
    observaciones: Mapped[str | None]


class Fuente(DeProyecto, Base):
    __tablename__ = "fuente"
    __table_args__ = (UniqueConstraint("proyecto_id", "codigo"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str]
    documento: Mapped[str | None]
    tipo: Mapped[str | None]
    revision: Mapped[str | None]
    fecha: Mapped[dt.date | None] = mapped_column(Date)
    archivo: Mapped[str | None]


class Discrepancia(DeProyecto, Base):
    __tablename__ = "discrepancia"
    __table_args__ = (UniqueConstraint("proyecto_id", "codigo"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str]
    dato: Mapped[str]
    valor_a: Mapped[object | None] = mapped_column(JSONB(none_as_null=True))
    fuente_a: Mapped[str | None]
    valor_b: Mapped[object | None] = mapped_column(JSONB(none_as_null=True))
    fuente_b: Mapped[str | None]
    estado: Mapped[str]
    resolucion: Mapped[str | None]
    decidido_por: Mapped[str | None]


class Norma(DeProyecto, Base):
    __tablename__ = "norma"
    __table_args__ = (UniqueConstraint("proyecto_id", "codigo"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str]
    referencia: Mapped[str | None]
    edicion: Mapped[str | None]
    apartado: Mapped[str | None]
    aplicabilidad: Mapped[str | None]
    requisito: Mapped[str | None]
    evidencia: Mapped[str | None]
    verificacion: Mapped[str | None]
    responsable: Mapped[str | None]
    fecha_consulta: Mapped[dt.date | None] = mapped_column(Date)
    # Norma del BOE que se vigila para esta fila. Nulo: se busca por el número que aparezca en la referencia. Vacío: ninguna.
    boe: Mapped[str | None]


class NormaBoe(Base):
    """Norma que se vigila en el BOE, común a todos los proyectos. Guarda lo último que respondió."""

    __tablename__ = "norma_boe"

    id: Mapped[str] = mapped_column(primary_key=True)  # BOE-A-2017-6606
    titulo: Mapped[str]
    numero: Mapped[str | None]  # 513/2017
    situacion: Mapped[str | None]
    actualizada: Mapped[dt.date | None] = mapped_column(Date)  # última modificación de la norma
    posteriores: Mapped[list] = mapped_column(JSONB, default=list)
    consultada: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    intentada: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None]
    cambios: Mapped[list["CambioBoe"]] = _hijos("CambioBoe", "CambioBoe.id.desc()")


class CambioBoe(Base):
    """Un cambio detectado entre dos consultas."""

    __tablename__ = "cambio_boe"

    id: Mapped[int] = mapped_column(primary_key=True)
    norma_id: Mapped[str] = mapped_column(ForeignKey("norma_boe.id", ondelete="CASCADE"), index=True)
    detectado: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    textos: Mapped[list] = mapped_column(JSONB)


class ConsultaBoe(Base):
    """Registro de cada comprobación, haya cambios o no."""

    __tablename__ = "consulta_boe"

    id: Mapped[int] = mapped_column(primary_key=True)
    momento: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    automatica: Mapped[bool]
    comprobadas: Mapped[int]
    cambiadas: Mapped[int]
    fallidas: Mapped[int]


class Cambio(DeProyecto, Base):
    """Historial de la ficha. Solo se añade, nunca se modifica."""

    __tablename__ = "cambio"

    id: Mapped[int] = mapped_column(primary_key=True)
    revision: Mapped[str]
    fecha: Mapped[dt.date | None] = mapped_column(Date)
    dato: Mapped[str | None]
    antes: Mapped[str | None]
    despues: Mapped[str | None]
    motivo: Mapped[str | None]
    decidido_por: Mapped[str | None]


class Documento(DeProyecto, Base):
    """Un archivo del expediente. El contenido está en disco; aquí, sus datos."""

    __tablename__ = "documento"
    __table_args__ = (UniqueConstraint("proyecto_id", "tipo", "nombre"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    tipo: Mapped[str]
    nombre: Mapped[str]
    revision: Mapped[int | None]
    carpeta: Mapped[str]
    generado: Mapped[bool]
    tamano: Mapped[int]
    sha256: Mapped[str]
    huella_ficha: Mapped[str | None]
    red_version: Mapped[int | None]
    huella_textos: Mapped[str | None]  # solo en las memorias generadas
    situacion: Mapped[str | None]
    dato: Mapped[str | None]  # dato o equipo del que esta foto es la prueba
    creado: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Auditoria(DeProyecto, Base):
    __tablename__ = "auditoria"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    documento_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("documento.id", ondelete="SET NULL"))
    revision: Mapped[int]
    ficha_revision: Mapped[int]
    veredicto: Mapped[str]
    puertas: Mapped[dict] = mapped_column(JSONB)
    incidencias: Mapped[list] = mapped_column(JSONB)
    comprobado: Mapped[list] = mapped_column(JSONB)
    no_comprobado: Mapped[list] = mapped_column(JSONB)
    creado: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Nodo(DeProyecto, Base):
    """Punto de la red de tuberías. Coordenadas en metros; el origen es la esquina del recinto, a nivel de suelo."""

    __tablename__ = "nodo"
    __table_args__ = (UniqueConstraint("proyecto_id", "etiqueta"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    etiqueta: Mapped[str]
    tipo: Mapped[str]
    x: Mapped[float]
    y: Mapped[float]
    z: Mapped[float]
    giro: Mapped[float] = mapped_column(default=0)
    inclinacion: Mapped[float] = mapped_column(default=0)
    descripcion: Mapped[str | None]
    accesorio: Mapped[str | None]  # vacío: se deduce del trazado; «Ninguno»: no lleva


class Tramo(DeProyecto, Base):
    __tablename__ = "tramo"
    __table_args__ = (UniqueConstraint("proyecto_id", "etiqueta"), CheckConstraint("desde <> hasta", name="extremos"))

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    etiqueta: Mapped[str]
    desde: Mapped[uuid.UUID] = mapped_column(ForeignKey("nodo.id", ondelete="CASCADE"))
    hasta: Mapped[uuid.UUID] = mapped_column(ForeignKey("nodo.id", ondelete="CASCADE"))
    dn: Mapped[int]
    material: Mapped[str | None]


class Equipo(DeProyecto, Base):
    """Transformador, bomba, depósito u obstáculo colocado en el plano.

    Un transformador no guarda sus medidas: salen de la ficha (PCI-008 a PCI-010) por su `referencia` (T1, T2…).
    """

    __tablename__ = "equipo"
    __table_args__ = (UniqueConstraint("proyecto_id", "etiqueta"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    etiqueta: Mapped[str]
    tipo: Mapped[str]
    referencia: Mapped[str | None]
    x: Mapped[float]
    y: Mapped[float]
    z: Mapped[float] = mapped_column(default=0)
    giro: Mapped[float] = mapped_column(default=0)
    largo: Mapped[float | None]
    ancho: Mapped[float | None]
    alto: Mapped[float | None]
    descripcion: Mapped[str | None]


class Partida(DeProyecto, Base):
    """Lo que el técnico añade a las mediciones.

    Con `clave`, el precio de una partida que sale del plano: su cantidad no se guarda, se calcula cada vez.
    Sin ella, una partida escrita a mano.
    """

    __tablename__ = "partida"
    __table_args__ = (UniqueConstraint("proyecto_id", "clave"), CheckConstraint("precio is null or origen_precio is not null", name="origen_precio"))

    id: Mapped[int] = mapped_column(primary_key=True)
    clave: Mapped[str | None]
    capitulo: Mapped[str]
    descripcion: Mapped[str]
    unidad: Mapped[str]
    cantidad: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    criterio: Mapped[str | None]
    precio: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    origen_precio: Mapped[str | None]
    observaciones: Mapped[str | None]
    excluida: Mapped[bool] = mapped_column(default=False)


class RevisionMemoria(Base):
    """Última revisión con IA de los textos de la memoria, con lo que se ha decidido sobre cada hallazgo."""

    __tablename__ = "revision_memoria"

    proyecto_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("proyecto.id", ondelete="CASCADE"), primary_key=True)
    creada: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    textos: Mapped[dict] = mapped_column(JSONB)  # los que se revisaron, con las correcciones aceptadas
    hallazgos: Mapped[list] = mapped_column(JSONB)
    confianza: Mapped[int | None]  # de haber encontrado todos los problemas; el modelo local no la da
    modelo: Mapped[str | None]
    partes: Mapped[int | None]  # solo con el modelo local: en cuántas partes leyó la memoria


class PlanoBase(Base):
    """Plano recibido que se ve de fondo en el editor."""

    __tablename__ = "plano_base"

    proyecto_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("proyecto.id", ondelete="CASCADE"), primary_key=True)
    documento_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documento.id", ondelete="CASCADE"))
    dx: Mapped[float] = mapped_column(default=0)
    dy: Mapped[float] = mapped_column(default=0)
    escala: Mapped[float] = mapped_column(default=1)
    visible: Mapped[bool] = mapped_column(default=True)
    geometria: Mapped[dict] = mapped_column(JSONB)
