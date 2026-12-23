"""Núcleo común de las skills MIC: reglas, lectura de la ficha maestra y validación.

No depende de Claude: lo puede reutilizar tal cual una aplicación web.
La copia maestra está en comun/; construir.py la copia a cada skill.
"""
import datetime as dt
import hashlib
import json
import math
import re
from pathlib import Path

import openpyxl

RE_ID = re.compile(r"^[A-Z]{3}-\d{3}(?:-T(?:[2-9]|[1-9]\d))?$")
RE_CODIGO = re.compile(r"\bMIC-\d{2}-\d{3}\b")
RE_REVISION = re.compile(r"^R\d{2}$")

COLUMNAS = ["ID", "Grupo", "Parámetro", "Valor", "Unidad", "Criticidad", "Estado",
            "Fuente", "Origen", "Fecha", "Validado por", "Fecha validación", "Observaciones"]
CLAVES = ["id", "grupo", "parametro", "valor", "unidad", "criticidad", "estado",
          "fuente", "origen", "fecha", "validado_por", "fecha_validacion", "observaciones"]
TABLAS = {
    "Fuentes": ["ID", "Documento", "Tipo", "Revisión", "Fecha", "Archivo"],
    "Discrepancias": ["ID", "Dato", "Valor A", "Fuente A", "Valor B", "Fuente B", "Estado", "Resolución", "Decidido por"],
    "Normativa": ["ID", "Referencia", "Edición", "Apartado", "Aplicabilidad", "Requisito", "Evidencia",
                  "Verificación", "Responsable", "Fecha consulta"],
    "Cambios": ["Revisión", "Fecha", "Dato", "Antes", "Después", "Motivo", "Decidido por"],
}


class ErrorMIC(Exception):
    """Error de entrada que debe corregir quien usa la skill."""


def cargar_reglas(ruta=None):
    r = json.loads(Path(ruta or Path(__file__).with_name("reglas_mic.json")).read_text(encoding="utf-8"))
    r["campos"] = {c["id"]: c for c in r["catalogo"]}
    return r


def separar_id(id_):
    """'PCI-001-T2' -> ('PCI-001', 'T2'). El primer transformador no lleva sufijo."""
    return id_[:7], (id_[8:] or None)


def vacio(v):
    return v is None or (isinstance(v, str) and not v.strip())


def es_numero(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def fecha_iso(v):
    """Normaliza a AAAA-MM-DD. Devuelve None si está vacía o no es una fecha."""
    if isinstance(v, (dt.datetime, dt.date)):
        return v.strftime("%Y-%m-%d")
    for f in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return dt.datetime.strptime(str(v).strip(), f).strftime("%Y-%m-%d")
        except ValueError:
            pass
    return None


def fecha_es(v):
    i = fecha_iso(v)
    return f"{i[8:]}/{i[5:7]}/{i[:4]}" if i else ""


def formatear(v):
    """Formato español: 1850 -> '1.850'; 12.5 -> '12,5'."""
    if vacio(v):
        return ""
    if es_numero(v):
        s = f"{round(v, 3):,.3f}".rstrip("0").rstrip(".")
        return s.replace(",", "·").replace(".", ",").replace("·", ".")
    if isinstance(v, (dt.datetime, dt.date)):
        return fecha_es(v)
    return str(v).strip()


def con_unidad(d):
    return f"{formatear(d['valor'])} {d.get('unidad') or ''}".strip()


def numero_es(s):
    """'1.850' -> 1850.0; '12,5' -> 12.5. Interpreta siempre la convención española."""
    return float(s.replace(".", "").replace(",", "."))


# ---------- lectura ----------

def _filas(ws, columnas):
    cab = [str(c.value or "").strip() for c in ws[1]]
    faltan = [c for c in columnas if c not in cab]
    if faltan:
        raise ErrorMIC(f"En la hoja «{ws.title}» faltan las columnas: {', '.join(faltan)}.")
    pos = [cab.index(c) for c in columnas]
    for f in ws.iter_rows(min_row=2, values_only=True):
        vals = [f[p] if p < len(f) else None for p in pos]
        if any(not vacio(v) for v in vals):
            yield [v.strip() if isinstance(v, str) else v for v in vals]


def leer_ficha(ruta):
    wb = openpyxl.load_workbook(ruta, data_only=True)
    faltan = [h for h in ["Resumen", "Ficha", *TABLAS] if h not in wb.sheetnames]
    if faltan:
        raise ErrorMIC(f"No parece una ficha maestra MIC: faltan las hojas {', '.join(faltan)}.")
    meta = {str(a).strip(): b for a, b in wb["Resumen"].iter_rows(min_row=1, max_col=2, values_only=True) if a}
    ficha = {"ruta": str(ruta), "codigo": str(meta.get("Código") or "").strip(),
             "revision": str(meta.get("Revisión") or "").strip(),
             "estado": str(meta.get("Estado del documento") or "").strip().upper(),
             "aprobado_por": str(meta.get("Aprobado por") or "").strip(),
             "fecha_aprobacion": meta.get("Fecha de aprobación"),
             "version_reglas": str(meta.get("Versión de reglas") or "").strip(),
             "datos": {}, "duplicados": []}
    for f in _filas(wb["Ficha"], COLUMNAS):
        d = dict(zip(CLAVES, f))
        d["id"] = str(d["id"] or "").strip()
        d["estado"] = str(d["estado"] or "").strip().upper()
        if vacio(d["valor"]):
            d["valor"] = None
        if d["id"] in ficha["datos"]:
            ficha["duplicados"].append(d["id"])
        else:
            ficha["datos"][d["id"]] = d
    for hoja, cols in TABLAS.items():
        ficha[hoja.lower()] = [dict(zip(cols, f)) for f in _filas(wb[hoja], cols)]
    return ficha


def huella(ficha):
    """Resumen corto del contenido. Cambia si cambia un dato, no al volver a guardar el Excel."""
    cont = [[i, formatear(d["valor"]), d["unidad"] or "", d["estado"]] for i, d in sorted(ficha["datos"].items())]
    cont += [[formatear(v) for v in n.values()] for n in ficha["normativa"]]
    return hashlib.sha256(json.dumps(cont, ensure_ascii=False).encode()).hexdigest()[:12]


def utilizable(d, reglas):
    return d is not None and not vacio(d["valor"]) and d["estado"] in reglas["estados_utilizables"]


def hay_valor(d):
    return d is not None and not vacio(d["valor"]) and d["estado"] not in ("PENDIENTE", "BLOQUEADO")


def texto_dato(ficha, i, reglas):
    """Cómo se escribe un dato en los documentos. Lo usan la memoria y la auditoría."""
    d = ficha["datos"].get(i)
    if not hay_valor(d):
        return f"[PENDIENTE: {i}]"
    es_fecha = reglas["campos"].get(separar_id(i)[0], {}).get("tipo") == "fecha"
    v = fecha_es(d["valor"]) if es_fecha else con_unidad(d)
    if d["estado"] == "HIPÓTESIS AUTORIZADA":
        return f"{v} (hipótesis autorizada)"
    return v if utilizable(d, reglas) else f"{v} [POR VALIDAR: {i}]"


def criticidad(d, reglas):
    c = reglas["campos"].get(separar_id(d["id"])[0])
    return c["criticidad"] if c else (d.get("criticidad") or "opcional")


def elementos(datos):
    """Sufijos de transformador presentes: [None, 'T2', ...]."""
    s = {separar_id(i)[1] for i in datos}
    return [None] + sorted((x for x in s if x), key=lambda x: int(x[1:]))


def ids_esperados(ficha, reglas):
    for c in reglas["catalogo"]:
        for t in elementos(ficha["datos"]) if c.get("repetible") else [None]:
            yield c["id"] + (f"-{t}" if t else "")


# ---------- validación ----------

def incidencia(reglas, codigo, puerta, evidencia, discrepancia, consecuencia, accion, dato=""):
    return {"codigo": codigo, "puerta": puerta, "dato": dato, "evidencia": evidencia,
            "discrepancia": discrepancia, "consecuencia": consecuencia, "accion": accion,
            "criticidad": reglas["severidades"][codigo]}


def validar(ficha, reglas):
    """Comprueba la ficha (puertas G1 a G3). Devuelve la lista de incidencias."""
    out, datos = [], ficha["datos"]

    def add(*a, **k):
        out.append(incidencia(reglas, *a, **k))

    for i in ficha["duplicados"]:
        add("id_duplicado", "G1", f"Ficha, {i}", "El identificador aparece más de una vez.",
            "No se sabe qué valor es el bueno.", "Dejar una sola fila por ID.", i)

    for i in ids_esperados(ficha, reglas):
        c, d = reglas["campos"][separar_id(i)[0]], datos.get(i)
        if d is None or vacio(d["valor"]) or d["estado"] in ("PENDIENTE", "BLOQUEADO"):
            if c["criticidad"] == "opcional":
                continue
            crit = c["criticidad"] == "critico"
            est = d["estado"] if d else "sin fila"
            que = "Hay un valor escrito, pero su estado indica que falta" if d and not vacio(d["valor"]) else "Falta el dato"
            add("dato_critico_pendiente" if crit else "dato_obligatorio_pendiente", "G3" if i.startswith("CAL") else "G1",
                f"Ficha, {i} ({est})", f"{que}: {c['parametro']}.",
                "El proyecto queda en borrador." if crit else "La memoria saldrá con una marca de pendiente.",
                c["como_obtener"], i)

    for i, d in datos.items():
        crit = criticidad(d, reglas) == "critico"
        c = reglas["campos"].get(separar_id(i)[0])
        if not RE_ID.match(i) or (separar_id(i)[1] and not (c or {}).get("repetible")):
            add("dato_critico_defectuoso", "G1", f"Ficha, «{i}»", "Identificador con formato incorrecto.",
                "El dato no se puede enlazar con los documentos.", "Usar el formato AAA-000, o AAA-000-T2 para el segundo transformador.", i)
            continue
        if c is None:
            add("id_fuera_de_catalogo", "G1", f"Ficha, {i}", f"«{d['parametro']}» no está en el catálogo de reglas.",
                "No se comprueba si es obligatorio ni su unidad.", "Añadirlo al catálogo si se va a repetir en más proyectos.", i)
        if d["estado"] not in reglas["estados"]:
            add("dato_critico_defectuoso" if crit else "dato_defectuoso", "G1", f"Ficha, {i}",
                f"Estado no admitido: «{d['estado'] or 'vacío'}».", "No se sabe si el dato es fiable.",
                "Elegir un estado de la lista.", i)
            continue
        if vacio(d["valor"]) or d["estado"] in ("PENDIENTE", "BLOQUEADO"):
            continue
        fallos = []
        if c:
            if c["tipo"] == "numero" and not es_numero(d["valor"]):
                fallos.append(f"debería ser un número y contiene «{d['valor']}»")
            elif c["tipo"] == "numero" and d["valor"] <= 0 and not (i in ("GEO-008", "GEO-009")):
                fallos.append("el valor debe ser mayor que cero")
            if c["tipo"] == "fecha" and not fecha_iso(d["valor"]):
                fallos.append("no es una fecha válida")
            if (d["unidad"] or "") != c["unidad"]:
                fallos.append(f"unidad «{d['unidad'] or 'vacía'}» en lugar de «{c['unidad'] or 'ninguna'}»")
        if vacio(d["origen"]) and vacio(d["fuente"]):
            fallos.append("no consta de dónde sale")
        if d["estado"] in reglas["estados_con_responsable"] and vacio(d["validado_por"]):
            fallos.append(f"está como {d['estado']} sin indicar qué técnico lo decidió")
        if fallos:
            add("dato_critico_defectuoso" if crit else "dato_defectuoso", "G1", f"Ficha, {i}",
                f"{d['parametro']}: {'; '.join(fallos)}.", "El dato no es fiable o no es trazable.", "Corregir la fila en la ficha.", i)
        if d["estado"] == "POR VALIDAR":
            add("dato_critico_por_validar" if crit else "dato_por_validar", "G1", f"Ficha, {i}",
                f"{d['parametro']} ({con_unidad(d)}) está sin confirmar.",
                "El proyecto queda en borrador." if crit else "La memoria saldrá con una marca.", "El técnico debe confirmarlo o corregirlo.", i)
        if not fecha_iso(d["fecha"]):
            add("fecha_ausente", "G1", f"Ficha, {i}", f"{d['parametro']}: sin fecha válida.", "Trazabilidad incompleta.", "Añadir la fecha del dato.", i)
        if not vacio(d["fuente"]) and d["fuente"] not in {x["ID"] for x in ficha["fuentes"]}:
            add("fuente_desconocida", "G1", f"Ficha, {i}", f"La fuente {d['fuente']} no está en la hoja Fuentes.",
                "No se puede localizar la evidencia.", "Registrar el documento en Fuentes.", i)
        if i.startswith("CAL") and i != "CAL-004" and d["estado"] != "VALIDADO":
            add("calculo_sin_validar", "G3", f"Ficha, {i} ({d['estado']})", f"{d['parametro']} no está validado por el técnico.",
                "Un resultado sin validar no puede sostener el proyecto.", "Revisar el cálculo y marcarlo VALIDADO con nombre y fecha.", i)

    for x in ficha["discrepancias"]:
        if str(x["Estado"]).upper() != "CERRADA":
            i = str(x["Dato"])
            c = reglas["campos"].get(separar_id(i)[0], {})
            add("discrepancia_abierta_critica" if c.get("criticidad") == "critico" else "discrepancia_abierta", "G1",
                f"{x['ID']}: {x['Fuente A']} y {x['Fuente B']}",
                f"{i} {c.get('parametro', '')}: «{formatear(x['Valor A'])}» frente a «{formatear(x['Valor B'])}».",
                "Dos fuentes se contradicen.", "El técnico debe decidir cuál vale y dejar constancia.", i)

    def num(i):
        d = datos.get(i)
        return d["valor"] if utilizable(d, reglas) and es_numero(d["valor"]) else None

    n, reales = num("PCI-013"), len(elementos(datos))
    if n is not None and n != reales:
        add("numero_transformadores", "G1", "Ficha, PCI-013", f"Se indican {formatear(n)} transformadores y hay datos de {reales}.",
            "Falta información de algún equipo o sobra uno.", "Completar los datos de cada transformador o corregir el número.", "PCI-013")
    s, l, a = num("GEO-002"), num("GEO-003"), num("GEO-004")
    if s and l and a and abs(l * a - s) > s * reglas["tolerancias"]["superficie_pct"] / 100:
        add("superficie_incoherente", "G1", "Ficha, GEO-002, GEO-003 y GEO-004",
            f"Largo × ancho da {formatear(l * a)} m² y la superficie anotada es {formatear(s)} m².",
            "Alguna medida puede estar mal, salvo que el recinto no sea rectangular.", "Comprobar las medidas.", "GEO-002")

    if not ficha["normativa"]:
        add("normativa_vacia", "G2", "Hoja Normativa", "La matriz normativa está vacía.", "No hay requisitos que justificar.",
            "El técnico debe indicar las normas aplicables, con edición y apartado.")
    for x in ficha["normativa"]:
        ap, ve = str(x["Aplicabilidad"] or "").lower(), str(x["Verificación"] or "").lower()
        if ap == "no aplica":
            continue
        if ap != "aplica" or ve != "conforme" or any(vacio(x[k]) for k in ("Referencia", "Edición", "Evidencia", "Responsable")):
            add("normativa_sin_verificar", "G2", f"Normativa, {x['ID']}",
                f"{x['Referencia']}: aplicabilidad «{ap or 'vacía'}», verificación «{ve or 'vacía'}».",
                "El requisito no está cerrado.", "Completar edición, evidencia, verificación y responsable.", str(x["ID"]))

    if any(num(i) for i in ("CAL-001", "CAL-002", "CAL-003")) and not utilizable(datos.get("CAL-004"), reglas):
        add("calculo_sin_motor", "G3", "Ficha, CAL-004", "Hay resultados sin indicar herramienta y versión.",
            "El cálculo no se puede reproducir.", "Anotar el motor de cálculo y su versión.", "CAL-004")
    for bomba, req, nom in (("PCI-021", "CAL-001", "caudal"), ("PCI-022", "CAL-002", "presión")):
        b, r = num(bomba), num(req)
        if b is not None and r is not None and b < r:
            add("bomba_insuficiente", "G3", f"Ficha, {bomba} y {req}",
                f"El {nom} nominal de la bomba ({con_unidad(datos[bomba])}) es menor que el necesario ({con_unidad(datos[req])})."
                .replace("El presión", "La presión"),
                "La bomba podría no alimentar la instalación.", "Contrastar con la curva del fabricante y revisar la bomba o el diseño.", bomba)
    v, nec, q, t = num("PCI-030"), num("CAL-003"), num("CAL-001"), num("DIS-004")
    if v is not None and nec is not None and v < nec:
        add("deposito_insuficiente", "G3", "Ficha, PCI-030 y CAL-003",
            f"El depósito tiene {con_unidad(datos['PCI-030'])} útiles y se necesitan {con_unidad(datos['CAL-003'])}.",
            "Faltaría agua durante la descarga.", "Revisar el depósito, la reposición o el diseño.", "PCI-030")
    if nec and q and t and abs(q * t / 1000 - nec) > nec * reglas["tolerancias"]["agua_pct"] / 100:
        add("agua_incoherente", "G3", "Ficha, CAL-001, CAL-003 y DIS-004",
            f"Caudal × tiempo da {formatear(q * t / 1000)} m³ y el resultado anotado es {con_unidad(datos['CAL-003'])}.",
            "Los resultados pueden venir de cálculos distintos.", "Comprobar que todo sale de la misma versión del cálculo.", "CAL-003")
    return out


def bloqueos_ficha(ficha, reglas):
    """Incidencia de aprobación, aparte de validar(): la ficha se valida antes de aprobarse."""
    if ficha["estado"] in ("APROBADO", "EMITIDO") and ficha["aprobado_por"] and fecha_iso(ficha["fecha_aprobacion"]):
        return []
    return [incidencia(reglas, "ficha_sin_aprobar", "G2", f"Ficha {ficha['revision']}, hoja Resumen",
                       f"La ficha está «{ficha['estado']}» y sin aprobación completa.", "La memoria solo puede ser un borrador.",
                       "El técnico debe poner APROBADO, su nombre y la fecha en la hoja Resumen.")]


def criticas(incs):
    return [i for i in incs if i["criticidad"] == "critico"]
