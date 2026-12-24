import shutil

from fastapi import APIRouter, HTTPException

from ..esquemas import Decision, PeticionAuditoria, PeticionModelo, PeticionPlano, PlanoBaseAjuste, PlanoBaseE, RedE, Textos
from ..modelos import PlanoBase
from ..motor import mic_core as m
from ..servicios import archivos, entregables, fichas, planobase, red, revision
from .comun import BD, Escritura, Lectura, documento
from .documentos import vista

r = APIRouter(prefix="/proyectos/{proyecto_id}")


# ---------- memoria ----------

def _memoria(p):
    return {"textos": p.textos, "version": entregables.huella_textos(p.textos), "avisos": entregables.avisos_textos(p, p.textos), "revision": revision.ver(p), **revision.estado(p)}


@r.get("/memoria", tags=["Memoria"])
def ver_textos(p: Lectura, s: BD):
    # Primero cómo va la revisión y después los datos: si ya no está en marcha, su resultado tiene que salir aquí.
    estado = revision.estado(p)
    s.refresh(p)
    s.expire(p, ["revision_memoria"])
    return {**_memoria(p), **estado}


@r.put("/memoria", tags=["Memoria"])
def guardar_textos(e: Textos, p: Escritura):
    if set(e.textos) - set(entregables.SECCIONES):
        raise m.ErrorMIC("Hay apartados que no existen en la plantilla.")
    if e.version != entregables.huella_textos(p.textos):
        raise HTTPException(409, "La memoria ha cambiado en otra ventana y no se ha guardado. Copia lo que hayas escrito, recarga la página y vuelve a ponerlo.")
    p.textos = e.textos
    return _memoria(p)


@r.post("/memoria/revision", status_code=202, tags=["Memoria"])
def revisar_con_ia(p: Lectura):
    """Empieza la revisión con la IA configurada y vuelve enseguida: `revisando` dice cómo va. No cambia los textos."""
    revision.empezar(p)
    return _memoria(p)


@r.post("/memoria/revision/{n}", tags=["Memoria"])
def decidir_hallazgo(n: int, e: Decision, p: Escritura, s: BD):
    revision.decidir(s, p, n, e.decision, e.comprobado)
    return _memoria(p)


@r.post("/memoria/generar", status_code=201, tags=["Memoria"])
def generar_memoria(p: Escritura, s: BD):
    return vista(_fresco(s, entregables.generar_memoria(s, p)))


# ---------- auditoría ----------

def _auditoria(a):
    return {k: getattr(a, k) for k in ("id", "documento_id", "revision", "ficha_revision", "veredicto", "puertas", "incidencias", "comprobado",
                                       "no_comprobado", "creado")}


@r.get("/auditorias", tags=["Auditoría"])
def listar_auditorias(p: Lectura):
    return [_auditoria(a) for a in p.auditorias]


@r.post("/auditorias", status_code=201, tags=["Auditoría"])
def auditar(e: PeticionAuditoria, p: Escritura, s: BD):
    memoria = documento(s, p, e.memoria) if e.memoria else None
    if memoria and memoria.tipo != "Memoria":
        raise m.ErrorMIC("El documento elegido como memoria no es una memoria.")
    return _auditoria(entregables.auditar(s, p, memoria, [documento(s, p, i) for i in e.otros]))


# ---------- red, plano y modelo ----------

def _red(p):
    b = p.plano_base
    return {**red.escena(p, fichas.leer(p)), "base": b and {"documento_id": b.documento_id, "dx": b.dx, "dy": b.dy, "escala": b.escala,
                                                             "visible": b.visible, "ancho": b.geometria["ancho"], "alto": b.geometria["alto"]}}


@r.get("/red", tags=["Planos y 3D"])
def ver_red(p: Lectura):
    return _red(p)


@r.put("/red", tags=["Planos y 3D"])
def guardar_red(e: RedE, p: Escritura, s: BD):
    if e.version != p.red_version:
        raise HTTPException(409, "La red ha cambiado en otra ventana. Recargar la página para no perder esos cambios.")
    red.reemplazar(s, p, e.nodos, e.tramos, e.equipos)
    return _red(p)


@r.post("/plano", status_code=201, tags=["Planos y 3D"])
def generar_plano(e: PeticionPlano, p: Escritura, s: BD):
    return [vista(_fresco(s, d)) for d in entregables.generar_plano(s, p, e.formatos, e.escala)]


@r.post("/modelo", status_code=201, tags=["Planos y 3D"])
def generar_modelo(e: PeticionModelo, p: Escritura, s: BD):
    return [vista(_fresco(s, d)) for d in entregables.generar_modelo(s, p, e.formatos)]


@r.get("/plano-base", tags=["Planos y 3D"])
def geometria_base(p: Lectura):
    if p.plano_base is None:
        raise HTTPException(404, "No hay plano de fondo.")
    return p.plano_base.geometria


@r.post("/plano-base", tags=["Planos y 3D"])
def poner_base(e: PlanoBaseE, p: Escritura, s: BD):
    d = documento(s, p, e.documento_id)
    if not d.nombre.lower().endswith((".dxf", ".dwg")):
        raise m.ErrorMIC("El plano de fondo debe ser DXF o DWG.")
    tmp = archivos.carpeta_temporal(p)
    try:
        geo = planobase.leer(archivos.ruta(d), e.unidad, tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if p.plano_base:
        s.delete(p.plano_base)
        s.flush()
    p.plano_base = PlanoBase(proyecto_id=p.id, documento_id=d.id, geometria=geo, dx=0, dy=0, escala=1, visible=True)
    p.red_version += 1
    s.flush()
    return _red(p)


@r.patch("/plano-base", tags=["Planos y 3D"])
def ajustar_base(e: PlanoBaseAjuste, p: Escritura, s: BD):
    if p.plano_base is None:
        raise HTTPException(404, "No hay plano de fondo.")
    for k, v in e.model_dump().items():
        setattr(p.plano_base, k, v)
    p.red_version += 1
    return _red(p)


@r.delete("/plano-base", tags=["Planos y 3D"])
def quitar_base(p: Escritura, s: BD):
    if p.plano_base is not None:
        s.delete(p.plano_base)
        s.flush()
        s.expire(p, ["plano_base"])
        p.red_version += 1
    return _red(p)


def _fresco(s, d):
    s.refresh(d)
    return d
