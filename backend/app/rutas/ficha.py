from fastapi import APIRouter

from ..esquemas import Aprobacion, DatoAnadido, EnlaceNorma, Entrada
from ..servicios import fichas, normativa
from .comun import BD, Escritura, Lectura
from .documentos import vista

r = APIRouter(prefix="/proyectos/{proyecto_id}/ficha", tags=["Ficha maestra"])


def _filas(filas):
    """Claves cómodas para la web: «Valor A» -> valor_a."""
    tr = str.maketrans("áéíóú ", "aeiou_")
    return [{k.lower().translate(tr): v for k, v in f.items()} for f in filas]


def salida(p, s):
    f, incs = fichas.situacion(p)
    return {"revision": f["revision"], "cerrada": p.ficha_cerrada, "estado": f["estado"], "aprobado_por": p.aprobado_por,
            "fecha_aprobacion": p.fecha_aprobacion, "datos": list(f["datos"].values()), "fuentes": _filas(f["fuentes"]),
            "discrepancias": _filas(f["discrepancias"]), "normativa": normativa.con_avisos(s, p, _filas(f["normativa"])), "cambios": _filas(reversed(f["cambios"])),
            "incidencias": incs}


@r.get("")
def ver(p: Lectura, s: BD):
    return salida(p, s)


@r.post("/cambios")
def cambiar(e: Entrada, p: Escritura, s: BD):
    """Añade o corrige datos. Si contradicen uno existente sin motivo ni responsable, se abre una discrepancia."""
    fichas.aplicar_cambios(p, e.model_dump(exclude_none=True))
    s.flush()
    return salida(p, s)


@r.post("/datos", status_code=201)
def anadir(e: DatoAnadido, p: Escritura, s: BD):
    """Un dato que no está en el catálogo."""
    codigo = fichas.anadir_dato(p, e)
    s.flush()
    return {"codigo": codigo}


@r.post("/revision")
def guardar_revision(p: Escritura, s: BD):
    return vista(fichas.cerrar_revision(s, p))


@r.post("/aprobar")
def aprobar(e: Aprobacion, p: Escritura, s: BD):
    return vista(fichas.aprobar(s, p, e.nombre, e.fecha))


@r.put("/normativa/{codigo}/boe", status_code=204)
def enlazar(codigo: str, e: EnlaceNorma, p: Escritura, s: BD):
    """Qué norma vigilada en el BOE corresponde a esta fila de la matriz. No cambia la ficha."""
    normativa.enlazar(s, p, codigo, e.boe)
