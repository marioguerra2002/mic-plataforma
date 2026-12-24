"""Puente entre la base de datos y el motor de la ficha maestra.

El motor trabaja con un diccionario (el mismo que obtiene al leer el Excel). Aquí se construye desde las tablas,
se le aplican los cambios con el motor y se vuelve a guardar.
"""
import datetime as dt
import shutil
from pathlib import Path

from sqlalchemy.orm import Session

from ..modelos import Cambio, Dato, Discrepancia, Documento, Fuente, Norma, Proyecto
from ..motor import REGLAS, ficha as motor
from ..motor import mic_core as m
from . import archivos

CAMPOS_DATO = [c for c in m.CLAVES if c != "id"]
# Nombre de columna en el motor -> atributo en la base de datos
TABLAS = {
    "fuentes": (Fuente, {"ID": "codigo", "Documento": "documento", "Tipo": "tipo", "Revisión": "revision", "Fecha": "fecha", "Archivo": "archivo"}),
    "discrepancias": (Discrepancia, {"ID": "codigo", "Dato": "dato", "Valor A": "valor_a", "Fuente A": "fuente_a", "Valor B": "valor_b",
                                     "Fuente B": "fuente_b", "Estado": "estado", "Resolución": "resolucion", "Decidido por": "decidido_por"}),
    "normativa": (Norma, {"ID": "codigo", "Referencia": "referencia", "Edición": "edicion", "Apartado": "apartado", "Aplicabilidad": "aplicabilidad",
                          "Requisito": "requisito", "Evidencia": "evidencia", "Verificación": "verificacion", "Responsable": "responsable",
                          "Fecha consulta": "fecha_consulta"}),
    "cambios": (Cambio, {"Revisión": "revision", "Fecha": "fecha", "Dato": "dato", "Antes": "antes", "Después": "despues", "Motivo": "motivo",
                         "Decidido por": "decidido_por"}),
}
PREFIJOS = {"IDENTIFICACION": "IDE", "GEOMETRIA": "GEO", "TRANSFORMADORES": "PCI", "EXISTENTE": "PCI", "BOMBEO": "PCI", "DISENO": "DIS",
            "DOCUMENTOS": "DOC"}
FECHAS = {"fecha", "fecha_validacion", "fecha_consulta"}
VALORES = {"valor", "valor_a", "valor_b"}


def rev(n: int) -> str:
    return f"R{n:02d}"


def _a_bd(campo, v):
    if m.vacio(v):
        return None
    if campo in FECHAS:
        iso = m.fecha_iso(v)
        return dt.date.fromisoformat(iso) if iso else None
    if isinstance(v, (dt.datetime, dt.date)):
        return m.fecha_iso(v)
    return v if campo in VALORES else str(v)


def _de_bd(v):
    return v.isoformat() if isinstance(v, dt.date) else v


def leer(p: Proyecto) -> dict:
    f = {"codigo": p.codigo, "revision": rev(p.ficha_revision), "estado": p.ficha_estado, "aprobado_por": p.aprobado_por or "",
         "fecha_aprobacion": _de_bd(p.fecha_aprobacion), "version_reglas": p.version_reglas, "duplicados": [],
         "datos": {d.codigo: {"id": d.codigo, **{c: _de_bd(getattr(d, c)) for c in CAMPOS_DATO}} for d in p.datos}}
    for nombre, (_, cols) in TABLAS.items():
        f[nombre] = [{c: _de_bd(getattr(x, a)) for c, a in cols.items()} for x in getattr(p, nombre)]
    return f


def escribir(p: Proyecto, f: dict) -> None:
    actuales = {d.codigo: d for d in p.datos}
    for i, d in f["datos"].items():
        o = actuales.get(i)
        if o is None:
            p.datos.append(o := Dato(codigo=i))
        for c in CAMPOS_DATO:
            setattr(o, c, _a_bd(c, d.get(c)))
    for nombre, (clase, cols) in TABLAS.items():
        filas = getattr(p, nombre)
        # Los cambios solo se añaden al final; el resto se identifica por su código.
        existentes = dict(enumerate(filas)) if clase is Cambio else {x.codigo: x for x in filas}
        for k, x in enumerate(list(f[nombre])):
            clave = k if clase is Cambio else x["ID"]
            if clase is Cambio and clave in existentes:
                continue
            o = existentes.get(clave)
            if o is None:
                filas.append(o := clase())
            for c, a in cols.items():
                setattr(o, a, _a_bd(a, x.get(c)))
    p.actualizado = dt.datetime.now(dt.timezone.utc)


def nuevo_proyecto(s: Session, codigo: str, nombre: str) -> Proyecto:
    if not m.RE_CODIGO.fullmatch(codigo):
        raise m.ErrorMIC(f"El código debe tener la forma MIC-26-001 y es «{codigo}».")
    p = Proyecto(codigo=codigo, nombre=nombre, version_reglas=REGLAS["version"], textos={}, ficha_revision=1, red_version=0,
                 ficha_cerrada=False, ficha_estado="EN ELABORACIÓN")
    f = motor.ficha_vacia(REGLAS, codigo)
    motor.aplicar(f, {"codigo": codigo}, REGLAS, "R01", dt.date.today().isoformat())
    escribir(p, f)
    s.add(p)
    s.flush()
    return p


def importar_excel(s: Session, excel: Path, nombre: str | None) -> Proyecto:
    """Crea un proyecto a partir de una ficha maestra hecha con la skill. El Excel queda guardado como esa revisión."""
    f = m.leer_ficha(excel)
    if not m.RE_CODIGO.fullmatch(f["codigo"]) or not m.RE_REVISION.match(f["revision"]) or f["revision"] == "R00":
        raise m.ErrorMIC("La ficha no tiene un código MIC o una revisión válidos.")
    if f["duplicados"]:
        raise m.ErrorMIC(f"La ficha tiene identificadores repetidos: {', '.join(f['duplicados'])}. Corregirla antes de importarla.")
    for d in f["datos"].values():
        if d["estado"] not in REGLAS["estados"]:
            raise m.ErrorMIC(f"{d['id']}: el estado «{d['estado']}» no está admitido.")
    fecha = m.fecha_iso(f["fecha_aprobacion"])
    aprobada = f["estado"] in ("APROBADO", "EMITIDO") and bool(f["aprobado_por"]) and bool(fecha)
    p = Proyecto(codigo=f["codigo"], nombre=nombre or str(f["datos"].get("IDE-002", {}).get("valor") or f["codigo"]),
                 version_reglas=f["version_reglas"] or REGLAS["version"], textos={}, ficha_revision=int(f["revision"][1:]), red_version=0,
                 ficha_cerrada=True, ficha_estado=f["estado"] if aprobada else "EN ELABORACIÓN",
                 aprobado_por=f["aprobado_por"] if aprobada else None, fecha_aprobacion=dt.date.fromisoformat(fecha) if aprobada else None)
    escribir(p, f)
    s.add(p)
    s.flush()
    archivos.guardar(s, p, excel, "FichaMaestra", nombre=f"{p.codigo}_FichaMaestra_{f['revision']}.xlsx", generado=True,
                     revision=p.ficha_revision, huella=m.huella(leer(p)), situacion=p.ficha_estado)
    return p


def _evidencia(d: dict) -> str:
    partes = [d.get("fuente"), d.get("origen"), m.fecha_es(d["fecha"]) if d.get("fecha") else None]
    return ", ".join(str(x) for x in partes if x) or "sin evidencia"


def _anotar_evidencia(f: dict, antes: dict, nuevos: list[dict], revision: str, motivo: str | None) -> None:
    """El motor anota el valor y el estado. Aquí se añade de dónde salía el dato, para que cambiar la fuente o la fecha también deje rastro."""
    for i, a in antes.items():
        b = f["datos"][i]
        if m.vacio(a["valor"]) or _evidencia(a) == _evidencia(b):
            continue
        c = next((c for c in nuevos if c["Dato"] == i), None)
        if c is None:
            valor = motor.texto_cambio(a)
            c = {"Revisión": revision, "Fecha": dt.date.today().isoformat(), "Dato": i, "Antes": valor, "Después": valor,
                 "Motivo": motivo or "Cambio de evidencia", "Decidido por": None}
            f["cambios"].append(c)
        c["Antes"], c["Después"] = f"{c['Antes']} ({_evidencia(a)})", f"{c['Después']} ({_evidencia(b)})"


def aplicar_cambios(p: Proyecto, entrada: dict) -> None:
    """Aplica datos, fuentes o normativa con las reglas del motor. Un cambio posterior a una revisión cerrada abre la siguiente."""
    f = leer(p)
    abrir = p.ficha_cerrada
    n = p.ficha_revision + abrir
    antes, previos = {i: dict(d) for i, d in f["datos"].items()}, len(f["cambios"])
    motor.aplicar(f, entrada, REGLAS, rev(n), dt.date.today().isoformat(), creacion=False)
    _anotar_evidencia(f, antes, f["cambios"][previos:], rev(n), entrada.get("motivo"))
    escribir(p, f)
    p.ficha_revision, p.ficha_cerrada, p.ficha_estado = n, False, "EN ELABORACIÓN"
    p.aprobado_por = p.fecha_aprobacion = None


def fuente(f: dict, nombre: str, tipo: str, fecha: dt.date, archivo: str) -> tuple[str, list[dict]]:
    """Código de una fuente y lo que hay que añadir a la entrada para registrarla, si aún no lo está."""
    for x in f["fuentes"]:
        if x["Documento"] == nombre:
            return x["ID"], []
    n = max([int(x["ID"][4:]) for x in f["fuentes"] if str(x["ID"]).startswith("FTE-") and str(x["ID"])[4:].isdigit()], default=0) + 1
    return f"FTE-{n:03d}", [{"id": f"FTE-{n:03d}", "documento": nombre, "tipo": tipo, "fecha": fecha.isoformat(), "archivo": archivo}]


def codigo_nuevo(p: Proyecto, grupo: str, parametro: str) -> tuple[str, bool]:
    """Identificador para un dato que no está en el catálogo, y si ya existía con ese nombre. Van del 501 en adelante, para no chocar con el catálogo."""
    prefijo = PREFIJOS[grupo]
    for d in p.datos:
        if d.grupo == grupo and (d.parametro or "").casefold() == parametro.casefold():
            return d.codigo, True
    n = max([int(d.codigo[4:7]) for d in p.datos if d.codigo.startswith(prefijo) and d.codigo[4:7] > "500"], default=500) + 1
    if n > 999:
        raise m.ErrorMIC("No quedan identificadores libres en este grupo.")
    return f"{prefijo}-{n}", False


def anadir_dato(p: Proyecto, e) -> str:
    codigo, existe = codigo_nuevo(p, e.grupo, e.parametro)
    if existe:
        raise m.ErrorMIC(f"Ya hay un dato con ese nombre: {codigo}. Ábrelo en la lista para cambiarlo.")
    aplicar_cambios(p, {"motivo": "Dato añadido", "datos": [{"id": codigo, **e.model_dump(mode="json", exclude_none=True),
                                                             **({"fecha_validacion": dt.date.today().isoformat()} if e.validado_por else {})}]})
    return codigo


def cerrar_revision(s: Session, p: Proyecto) -> Documento:
    """Guarda el Excel de la revisión en curso."""
    if p.ficha_cerrada:
        raise m.ErrorMIC(f"La revisión {rev(p.ficha_revision)} ya está guardada y no hay cambios desde entonces.")
    f = leer(p)
    tmp = archivos.carpeta_temporal(p)
    try:
        ruta = tmp / f"{p.codigo}_FichaMaestra_{f['revision']}.xlsx"
        motor.escribir(f, REGLAS, ruta, m.validar(f, REGLAS))
        d = archivos.guardar(s, p, ruta, "FichaMaestra", generado=True, revision=p.ficha_revision, huella=m.huella(f), situacion=p.ficha_estado)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    p.ficha_cerrada = True
    return d


def aprobar(s: Session, p: Proyecto, nombre: str, fecha: dt.date) -> Documento:
    f = leer(p)
    criticas = m.criticas(m.validar(f, REGLAS))
    if criticas:
        raise m.ErrorMIC(f"No se puede aprobar: quedan {len(criticas)} fallos críticos en la ficha.")
    if p.ficha_estado == "APROBADO":
        raise m.ErrorMIC("La ficha ya está aprobada.")
    if p.ficha_cerrada:  # el Excel sin aprobar ya existe y no se sobrescribe
        p.ficha_revision, p.ficha_cerrada = p.ficha_revision + 1, False
    p.ficha_estado, p.aprobado_por, p.fecha_aprobacion = "APROBADO", nombre, fecha
    return cerrar_revision(s, p)


def situacion(p: Proyecto) -> tuple[dict, list[dict]]:
    """Ficha y todas sus incidencias, incluida la falta de aprobación."""
    f = leer(p)
    return f, m.validar(f, REGLAS) + m.bloqueos_ficha(f, REGLAS)


def es_borrador(incidencias: list[dict]) -> bool:
    return bool(m.criticas(incidencias))
