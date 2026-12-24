"""Punto de entrada de la API."""
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from .config import ajustes
from .motor import REGLAS
from .motor import mic_core as m
from .rutas import documentos, entregables, ficha, hoja, lectura, mediciones, normativa, proyectos, visita
from .rutas.comun import BD
from .seguridad import SoloDesdeLaPlataforma
from .servicios import archivos, plano, red
from .servicios import ia
from .servicios import mediciones as serv_mediciones
from .servicios import normativa as serv_normativa
from .servicios import visita as serv_visita
from .servicios.entregables import AUDITABLES, SECCIONES

ETAPAS = ["Encargo", "Toma de datos", "Bases de diseño", "Diseño y cálculo", "Documentación", "Revisión y emisión", "Obra y cierre"]


@asynccontextmanager
async def ciclo(_: FastAPI):
    tarea = asyncio.create_task(serv_normativa.vigilar()) if ajustes.normativa_dias else None
    yield
    if tarea:
        tarea.cancel()


app = FastAPI(title="Plataforma MIC", version="0.6.2", lifespan=ciclo, docs_url="/docs", redoc_url=None)
app.add_middleware(GZipMiddleware, minimum_size=2000)
app.add_middleware(SoloDesdeLaPlataforma)


@app.exception_handler(m.ErrorMIC)
def error_mic(_: Request, e: m.ErrorMIC):
    return JSONResponse({"detail": str(e)}, 422)


@app.exception_handler(RequestValidationError)
def error_validacion(_: Request, e: RequestValidationError):
    campos = "; ".join(f"{'.'.join(str(x) for x in i['loc'][1:])}: {i['msg']}" for i in e.errors()[:5])
    return JSONResponse({"detail": f"Datos no válidos. {campos}"}, 422)


@app.get("/salud", tags=["Sistema"])
def salud(s: BD):
    s.execute(text("select 1"))
    return {"estado": "ok"}


@app.get("/catalogo", tags=["Sistema"])
def catalogo():
    """Reglas, listas y tablas que usa la web. Vienen del motor para no escribirlas dos veces."""
    return {"version": REGLAS["version"], "provisional": REGLAS["provisional"], "empresa": REGLAS["empresa"], "etapas": ETAPAS,
            "estados": REGLAS["estados"], "estados_con_responsable": REGLAS["estados_con_responsable"], "campos": REGLAS["catalogo"],
            "conversiones": {k: list(v) for k, v in REGLAS["conversiones"].items()}, "secciones_memoria": SECCIONES,
            "diametros": red.DIAMETROS, "tipos_nodo": red.TIPOS_NODO, "tipos_equipo": red.TIPOS_EQUIPO, "escalas": plano.ESCALAS,
            "tipos_documento": list(archivos.SUBIDOS), "tipos_auditables": list(AUDITABLES), "extensiones": sorted(archivos.EXTENSIONES), "visita": serv_visita.SECCIONES,
            "capitulos": serv_mediciones.CAPITULOS, "ia": {"planos": ia.para_planos(), "memoria": ia.para_memoria(), "confianza_minima": ajustes.confianza_minima}}


for modulo in (proyectos, hoja, ficha, visita, documentos, entregables, mediciones, lectura, normativa):
    app.include_router(modulo.r)
