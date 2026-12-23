"""Hoja de datos en Excel: la plantilla que se rellena fuera de la web y su importación a un proyecto.

La importación no sustituye nada por su cuenta: un valor distinto al de la ficha abre una contradicción. La única excepción es
corregir lo que ya entró con la misma hoja (mismo técnico y fecha), y la vista previa lo avisa.
"""
import datetime as dt
import hashlib
import json
import re
import uuid
import zipfile
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.utils.exceptions import InvalidFileException
from openpyxl.worksheet.datavalidation import DataValidation
from pydantic import ValidationError
from sqlalchemy.orm import Session

from ..esquemas import EquipoVisita
from ..modelos import Proyecto
from ..motor import REGLAS
from ..motor import ficha as motor
from ..motor import mic_core as m
from . import archivos, fichas, geometria, red, visita

HOJAS = ["Inicio", "Datos", "Transformadores", "Equipos", "Separaciones", "Otros datos"]
C_DATOS = ["Código", "Dato", "Valor", "Unidad", "Cómo se obtuvo", "De dónde sale", "Observaciones"]
C_EQUIPOS = ["Nombre", "Qué es", "Transformador", "A la pared izquierda", "A la pared de tu lado", "Altura de la base", "Largo o diámetro", "Ancho", "Alto"]
C_SEPARACIONES = ["Entre", "Y", "Valor", "Unidad", "Observaciones"]
C_OTROS = ["Dato", "Grupo", "Valor", "Unidad", "Cómo se obtuvo", "De dónde sale", "Observaciones"]
INICIO = {"codigo": "Código del proyecto", "nombre": "Nombre del proyecto", "fecha": "Fecha de los datos", "tecnico": "Técnico", "instrumento": "Instrumento de medida"}
MEDIDO, LEIDO = "Medido", "Leído en placa o documento"
ESTADOS = {MEDIDO.casefold(): "MEDIDO", LEIDO.casefold(): "DOCUMENTADO"}
GRUPOS = {"Recinto y medidas": "GEOMETRIA", "Transformadores": "TRANSFORMADORES", "Instalación existente": "EXISTENTE", "Bomba y depósito": "BOMBEO",
          "Documentación": "DOCUMENTOS"}
TRANSFORMADORES = 4  # los que trae la plantilla
FILAS_LIBRES = 20
MAX_FILAS = 1000
CAMPOS_EQUIPO = {"a_izquierda": "A la pared izquierda", "a_abajo": "A la pared de tu lado", "altura": "Altura de la base", "largo": "Largo o diámetro",
                 "ancho": "Ancho", "alto": "Alto"}


# ---------- plantilla ----------

AZUL, SUAVE, ENTRADA = "1F4E79", "E8EEF4", "FFF9E5"
_linea = Side(style="thin", color="C9D1D9")
BORDE = Border(left=_linea, right=_linea, top=_linea, bottom=_linea)


def _celda(ws, fila, col, v=None, *, entrada=False, negrita=False, color=None, fondo=None):
    c = ws.cell(fila, col, v)
    c.font = Font(name="Calibri", bold=negrita, color=color)
    c.alignment = Alignment(vertical="center", wrap_text=True, horizontal="left" if entrada else None)
    if entrada or fondo:
        c.fill = PatternFill("solid", fgColor=fondo or ENTRADA)
    return c


def _tabla(wb, titulo, nota, columnas, anchos):
    ws = wb.create_sheet(titulo)
    _celda(ws, 1, 1, nota, color="5B6673").alignment = Alignment(wrap_text=True, vertical="center")
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(columnas))
    ws.row_dimensions[1].height = 48
    for k, (c, a) in enumerate(zip(columnas, anchos), 1):
        _celda(ws, 2, k, c, negrita=True, color="FFFFFF", fondo=AZUL).border = BORDE
        ws.column_dimensions[get_column_letter(k)].width = a
    ws.row_dimensions[2].height = 32
    ws.freeze_panes = "A3"
    ws.page_setup.orientation, ws.page_setup.paperSize, ws.page_setup.fitToHeight = "landscape", 9, 0
    ws.sheet_properties.pageSetUpPr = openpyxl.worksheet.properties.PageSetupProperties(fitToPage=True)
    ws.print_title_rows = "2:2"
    return ws


def _lista(ws, rango, opciones, estricta=True):
    v = DataValidation(type="list", formula1=opciones if opciones.startswith("=") else f'"{opciones}"', allow_blank=True, showErrorMessage=estricta)
    v.error, v.errorTitle = "Elige una opción de la lista.", "Valor no admitido"
    ws.add_data_validation(v)
    v.add(rango)


def _fila_dato(ws, n, codigo, c):
    _celda(ws, n, 1, codigo, color="5B6673")
    _celda(ws, n, 2, c["parametro"] + (" *" if c["criticidad"] == "critico" else ""))
    valor = _celda(ws, n, 3, entrada=True)
    if c["tipo"] == "fecha":
        valor.number_format = "dd/mm/yyyy"
    unidades = [c["unidad"], *REGLAS["conversiones"].get(c["unidad"], {})] if c["unidad"] else []
    _celda(ws, n, 4, c["unidad"] or None, entrada=len(unidades) > 1)
    if len(unidades) > 1:
        _lista(ws, f"D{n}", ",".join(unidades))
    _celda(ws, n, 5, MEDIDO if c["unidad"] in ("m", "m²") else LEIDO, entrada=True)
    for k in (6, 7):
        _celda(ws, n, k, entrada=True)
    for k in range(1, 8):
        ws.cell(n, k).border = BORDE


def _secciones(ws, secciones):
    n = 3
    for titulo, codigos in secciones:
        for k in range(1, 8):
            _celda(ws, n, k, titulo if k == 1 else None, negrita=True, color=AZUL, fondo=SUAVE).alignment = Alignment(vertical="center")
        n += 1
        for i in codigos:
            _fila_dato(ws, n, i, REGLAS["campos"][m.separar_id(i)[0]])
            n += 1
    _lista(ws, f"E3:E{n}", f"{MEDIDO},{LEIDO}")


def plantilla(ruta: Path, codigo: str = "", nombre: str = "") -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Inicio"
    ws.page_setup.paperSize, ws.page_setup.fitToHeight = 9, 0
    ws.sheet_properties.pageSetUpPr = openpyxl.worksheet.properties.PageSetupProperties(fitToPage=True)
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 30, 62
    _celda(ws, 1, 1, "Hoja de datos del proyecto", negrita=True, color=AZUL).font = Font(name="Calibri", bold=True, size=16, color=AZUL)
    ws["A1"].alignment = Alignment(vertical="center")
    ws.row_dimensions[1].height = 30
    for n, (k, etiqueta) in enumerate(INICIO.items(), 3):
        _celda(ws, n, 1, etiqueta, negrita=True).border = BORDE
        c = _celda(ws, n, 2, {"codigo": codigo, "nombre": nombre}.get(k) or None, entrada=True)
        c.border = BORDE
        if k == "fecha":
            c.number_format = "dd/mm/yyyy"
    notas = ["Rellena solo las celdas amarillas. Lo que dejes vacío no se importa.",
             "El código tiene la forma MIC-26-001. La fecha y el técnico son obligatorios. El instrumento, solo si hay algo medido.",
             "Escribe los decimales con coma y no pongas puntos de miles: 1850 o 3,45.",
             "Si no se ha podido medir algo, deja el valor vacío y explica el motivo en Observaciones: quedará como pendiente.",
             "Los datos con asterisco son críticos: sin ellos no se puede aprobar la ficha.",
             "No cambies los códigos, los títulos de las columnas ni los nombres de las hojas.",
             "El diseño y los resultados de cálculo se rellenan en la web. Las tuberías y boquillas se dibujan en Planos."]
    for n, t in enumerate(notas, 9):
        _celda(ws, n, 1, t)
        ws.merge_cells(start_row=n, start_column=1, end_row=n, end_column=2)
        ws.row_dimensions[n].height = 32

    anchos = [15, 40, 34, 11, 26, 30, 40]
    ws = _tabla(wb, "Datos", "«De dónde sale» es la página, la placa o el documento donde se lee el dato. Puede quedar vacío.", C_DATOS, anchos)
    _secciones(ws, [("Encargo", [c["id"] for c in REGLAS["catalogo"] if c["grupo"] == "IDENTIFICACION" and c["id"] != "IDE-001"]),
                    *((x["titulo"], x["campos"]) for x in visita.SECCIONES if x["id"] != "transformadores"),
                    ("Documentación", ["DOC-001", "DOC-002", "DOC-003"])])
    ws = _tabla(wb, "Transformadores", "Rellena un bloque por transformador y deja vacíos los que sobren.", C_DATOS, anchos)
    campos = [c["id"] for c in REGLAS["catalogo"] if c.get("repetible")]
    _secciones(ws, [(f"Transformador T{t}", [i + (f"-T{t}" if t > 1 else "") for i in campos]) for t in range(1, TRANSFORMADORES + 1)])

    fin = FILAS_LIBRES + 2
    ws = _tabla(wb, "Equipos", "Todo en metros. Mide siempre desde la misma esquina del recinto hasta el borde más cercano del equipo: el largo va hacia la derecha y el ancho "
                "hacia el fondo. En un transformador basta con decir cuál es: sus medidas salen de la hoja Transformadores.", C_EQUIPOS, [28, 18, 16, 14, 14, 14, 14, 12, 12])
    _libres(ws, len(C_EQUIPOS))
    _lista(ws, f"B3:B{fin}", ",".join(red.TIPOS_EQUIPO.values()))
    _lista(ws, f"C3:C{fin}", ",".join(f"T{t}" for t in range(1, TRANSFORMADORES + 1)))
    ws = _tabla(wb, "Separaciones", f"El hueco libre entre dos equipos, en planta. Usa los nombres de la hoja Equipos, o «{geometria.PARED}».", C_SEPARACIONES, [32, 32, 14, 12, 50])
    _libres(ws, len(C_SEPARACIONES), {4: "m"})
    _lista(ws, f"A3:A{fin}", f"=Equipos!$A$3:$A${fin}", estricta=False)
    _lista(ws, f"B3:B{fin}", f"=Equipos!$A$3:$A${fin}", estricta=False)
    _lista(ws, f"D3:D{fin}", ",".join(["m", *REGLAS["conversiones"]["m"]]))
    ws = _tabla(wb, "Otros datos", "Para lo que no está en la lista, por ejemplo el ancho de la puerta.", C_OTROS, [36, 24, 26, 11, 26, 30, 40])
    _libres(ws, len(C_OTROS))
    _lista(ws, f"B3:B{fin}", ",".join(GRUPOS))
    _lista(ws, f"E3:E{fin}", f"{MEDIDO},{LEIDO}")
    wb.save(ruta)


def _libres(ws, columnas, fijos=None):
    for n in range(3, FILAS_LIBRES + 3):
        for k in range(1, columnas + 1):
            _celda(ws, n, k, (fijos or {}).get(k), entrada=True).border = BORDE


# ---------- lectura ----------

class _Lector:
    """Recorre el Excel y junta todos los errores con su celda, para corregirlos de una vez."""

    def __init__(self, ruta: Path):
        try:
            self.wb = openpyxl.load_workbook(ruta, data_only=True)
            self.formulas = openpyxl.load_workbook(ruta)
        except (InvalidFileException, zipfile.BadZipFile, KeyError, ValueError, OSError) as e:
            raise m.ErrorMIC("El archivo no es un Excel .xlsx válido.") from e
        self.errores: list[str] = []

    def error(self, hoja, celda, texto):
        self.errores.append(f"{hoja}, celda {celda}: {texto}")

    def valor(self, hoja, celda):
        v = self.wb[hoja][celda].value
        if v is None and str(self.formulas[hoja][celda].value or "").startswith("="):
            self.error(hoja, celda, "tiene una fórmula sin calcular. Abre el archivo en Excel, guárdalo y vuelve a subirlo.")
        elif isinstance(v, str) and re.fullmatch(r"#[A-ZÁ-Ú0-9/¿¡!?]+", v.strip()):
            self.error(hoja, celda, f"la fórmula da el error {v.strip()}.")
            return None
        return None if m.vacio(v) else v.strip() if isinstance(v, str) else v

    def filas(self, hoja, columnas):
        """Cada fila con algo escrito, como {columna: (valor, celda)}."""
        if hoja not in self.wb.sheetnames:
            raise m.ErrorMIC(f"Falta la hoja «{hoja}». Usa la plantilla sin cambiar los nombres de las hojas.")
        ws = self.wb[hoja]
        for n in range(1, min(ws.max_row, 10) + 1):
            cab = [str(c.value or "").strip() for c in ws[n]]
            if columnas[0] in cab and columnas[1] in cab:
                break
        else:
            raise m.ErrorMIC(f"En la hoja «{hoja}» no encuentro los títulos de las columnas.")
        faltan = [c for c in columnas if c not in cab]
        if faltan:
            raise m.ErrorMIC(f"En la hoja «{hoja}» faltan las columnas: {', '.join(faltan)}.")
        if ws.max_row > MAX_FILAS:
            raise m.ErrorMIC(f"La hoja «{hoja}» tiene demasiadas filas. El máximo es {MAX_FILAS}.")
        letras = {c: get_column_letter(cab.index(c) + 1) for c in columnas}
        for k in range(n + 1, ws.max_row + 1):
            f = {c: (self.valor(hoja, f"{x}{k}"), f"{x}{k}") for c, x in letras.items()}
            if any(v is not None for v, _ in f.values()):
                yield f

    def numero(self, hoja, v, celda):
        if m.es_numero(v):
            return v
        if isinstance(v, (dt.date, dt.time)):
            self.error(hoja, celda, "Excel lo ha convertido en una fecha o una hora. Escribe el número con coma decimal.")
        elif isinstance(v, str) and re.fullmatch(r"-?\d+(,\d+)?", v):
            return float(v.replace(",", "."))
        else:
            self.error(hoja, celda, f"«{v}» no es un número claro. Escríbelo con coma decimal, sin puntos de miles y sin la unidad.")
        return None

    def estado(self, hoja, celda_valor, unidad):
        v, celda = celda_valor
        if v is None:
            return "MEDIDO" if unidad in ("m", "m²") else "DOCUMENTADO"
        if str(v).casefold() not in ESTADOS:
            self.error(hoja, celda, f"«{v}» no vale. Elige «{MEDIDO}» o «{LEIDO}».")
        return ESTADOS.get(str(v).casefold())


def es_hoja(ruta: Path) -> bool:
    try:
        wb = openpyxl.load_workbook(ruta, read_only=True)
    except (InvalidFileException, zipfile.BadZipFile, KeyError, ValueError, OSError) as e:
        raise m.ErrorMIC("El archivo no es un Excel .xlsx válido.") from e
    try:
        return {"Inicio", "Datos", "Equipos"} <= set(wb.sheetnames)
    finally:
        wb.close()


def _texto(v):
    return None if v is None else m.formatear(v) if isinstance(v, (dt.date, dt.datetime)) else str(int(v)) if isinstance(v, float) and v.is_integer() else str(v)


def _inicio(x: _Lector) -> dict:
    etiquetas = {v.casefold(): k for k, v in INICIO.items()}
    out = dict.fromkeys(INICIO)
    for n in range(1, min(x.wb["Inicio"].max_row, 50) + 1):
        k = etiquetas.get(str(x.wb["Inicio"][f"A{n}"].value or "").strip().casefold())
        if k:
            out[k] = x.valor("Inicio", f"B{n}")
            if k == "fecha" and out[k] is not None:
                iso = m.fecha_iso(out[k])
                if not iso:
                    x.error("Inicio", f"B{n}", f"«{out[k]}» no es una fecha. Escríbela como 22/12/2026.")
                out[k] = iso and dt.date.fromisoformat(iso)
            else:
                out[k] = _texto(out[k])
    for k in ("fecha", "tecnico"):
        if out[k] is None and not x.errores:
            x.errores.append(f"Inicio: falta rellenar «{INICIO[k]}».")
    return out


def _dato(x: _Lector, hoja, f, tipo, unidad_base):
    """Valor, unidad y estado de una fila, ya comprobados. El valor se devuelve también en la unidad del catálogo, para compararlo."""
    v, celda = f["Valor"]
    unidad = _texto(f["Unidad"][0]) or ""
    if v is None:
        return None, unidad or unidad_base, None, None
    if tipo == "numero":
        v = x.numero(hoja, v, celda)
    elif tipo == "fecha":
        iso = m.fecha_iso(v)
        if not iso:
            x.error(hoja, celda, f"«{v}» no es una fecha. Escríbela como 22/12/2026.")
        v = iso
    elif tipo == "texto":
        v = _texto(v)
    comparable = v
    if tipo == "numero":
        unidad = unidad or unidad_base
        if unidad != unidad_base:
            k = REGLAS["conversiones"].get(unidad_base, {}).get(unidad)
            if k is None:
                x.error(hoja, f["Unidad"][1], f"no sé convertir «{unidad}» a «{unidad_base}».")
            elif v is not None:
                comparable = round(v * k, 3)
    return v, unidad, x.estado(hoja, f["Cómo se obtuvo"], unidad_base) if "Cómo se obtuvo" in f else "MEDIDO", comparable


def leer_inicio(ruta: Path) -> dict:
    x = _Lector(ruta)
    i = _inicio(x)
    if x.errores:
        raise _fallo(x.errores)
    return i


def _fallo(errores):
    resto = len(errores) - 20
    return m.ErrorMIC("El Excel tiene errores y no se ha importado nada:\n- " + "\n- ".join(errores[:20]) + (f"\n- Y {resto} más." if resto > 0 else ""))


# ---------- importación ----------

def _orden(nombre):
    """El mismo criterio que la web: la pared va al final y TR-2 delante de TR-10."""
    return nombre == geometria.PARED, [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", nombre.casefold())]


def _equipos(s: Session, p: Proyecto, x: _Lector) -> tuple[list[dict], dict[str, str]]:
    tipos = {v.casefold(): k for k, v in red.TIPOS_EQUIPO.items()}
    out, etiquetas = [], {}
    for f in x.filas("Equipos", C_EQUIPOS):
        nombre, celda = _texto(f["Nombre"][0]), f["Nombre"][1]
        tipo = tipos.get(str(f["Qué es"][0] or "").casefold())
        if not nombre:
            x.error("Equipos", celda, "falta el nombre.")
        elif nombre.casefold() in etiquetas:
            x.error("Equipos", celda, f"el nombre «{nombre}» está repetido.")
        elif not tipo:
            x.error("Equipos", f["Qué es"][1], f"elige qué es: {', '.join(red.TIPOS_EQUIPO.values())}.")
        else:
            etiquetas[nombre.casefold()] = ""
            antes = len(x.errores)
            trafo = tipo == "transformador"
            n = {}
            for k, c in CAMPOS_EQUIPO.items():
                v, ce = f[c]
                if (trafo and k in ("largo", "ancho", "alto")) or (tipo == "deposito" and k == "ancho"):
                    continue
                if v is None and k == "altura":
                    v = 0
                if v is None:
                    x.error("Equipos", ce, f"{nombre}: falta «{c}».")
                else:
                    n[k] = x.numero("Equipos", v, ce)
            if len(x.errores) > antes:
                continue
            ref = (_texto(f["Transformador"][0]) or "T1").upper() if trafo else None
            try:
                e = EquipoVisita(id=uuid.uuid5(p.id, f"hoja:{nombre.casefold()}"), tipo=tipo, referencia=ref, descripcion=None if trafo else nombre, **n)
            except ValidationError as err:
                for q in err.errors():
                    c = CAMPOS_EQUIPO.get(str(q["loc"][0]))
                    x.error("Equipos", f[c][1] if c else f["Transformador"][1] if trafo else celda, f"{nombre}: " + ("la medida debe ser mayor que 0 y de 1000 m como mucho." if c else "valor no admitido."))
                continue
            previo = _ya_situado(p, e)
            if previo is not None:
                q, igual = previo
                out.append({"codigo": q.etiqueta, "nombre": nombre, "accion": "igual" if igual else "conserva"})
            else:
                try:
                    q = red.anadir_equipo(s, p, fichas.leer(p), e)
                except m.ErrorMIC as err:
                    x.error("Equipos", celda, f"{nombre}: {err}")
                    continue
                out.append({"codigo": q.etiqueta, "nombre": nombre, "accion": "nuevo"})
            etiquetas[nombre.casefold()] = q.etiqueta
    return out, etiquetas


def _ya_situado(p: Proyecto, e: EquipoVisita):
    """El equipo del plano que corresponde a esta fila, si lo hay, y si coincide con ella."""
    medidas = {"largo": e.largo, "ancho": e.largo if e.tipo == "deposito" else e.ancho, "alto": e.alto}
    if e.tipo == "transformador":
        medidas = red.medidas_transformador(fichas.leer(p), e.referencia)
    if not all(medidas.values()):
        puesto = next((q for q in p.equipos if q.referencia and q.referencia == e.referencia), None)
        return (puesto, False) if puesto else None
    x, y = e.a_izquierda + medidas["largo"] / 2, e.a_abajo + medidas["ancho"] / 2

    def cerca(q):
        return max(abs(q.x - x), abs(q.y - y)) <= geometria.TOLERANCIA_SEPARACION
    for q in p.equipos:
        if q.id == e.id or (e.tipo == "transformador" and q.referencia == e.referencia) or (q.tipo == e.tipo != "transformador" and cerca(q)):
            iguales = e.tipo == "transformador" or all(abs((getattr(q, k) or 0) - v) < 0.001 for k, v in medidas.items())
            return q, cerca(q) and abs(q.z - e.altura) < 0.001 and iguales
    return None


def _aplicar(s: Session, p: Proyecto, ruta: Path) -> dict:
    x = _Lector(ruta)
    ini = _inicio(x)
    if ini["codigo"] and ini["codigo"].upper() != p.codigo:
        raise m.ErrorMIC(f"El Excel es del proyecto {ini['codigo']} y este es {p.codigo}. Corrige el código en la hoja Inicio o abre el otro proyecto.")
    if x.errores:
        raise _fallo(x.errores)
    abre = p.ficha_cerrada
    f = fichas.leer(p)
    fuente, fuentes = fichas.fuente(f, f"Hoja de datos del {m.fecha_es(ini['fecha'])}, {ini['tecnico']}", "Hoja de datos", ini["fecha"], "Carpeta 02_Inspeccion")
    filas, entrada, vistos = [], [], {}

    def apuntar(hoja, r, codigo, nombre, tipo, unidad_base, extra=None):
        if codigo in vistos:
            return x.error(hoja, r["Valor"][1], f"«{nombre}» ya está en {vistos[codigo]}.")
        v, unidad, estado, comparable = _dato(x, hoja, r, tipo, unidad_base)
        notas = _texto(r["Observaciones"][0])
        if notas and len(notas) > 1000:
            x.error(hoja, r["Observaciones"][1], "el texto es demasiado largo.")
        if r["Valor"][0] is None and not notas:
            return None  # fila de la plantilla sin rellenar
        vistos[codigo] = f"{hoja}, celda {r['Valor'][1]}"
        viejo = f["datos"].get(codigo)
        tiene = viejo is not None and m.hay_valor(viejo)
        fila = {"codigo": codigo, "nombre": nombre, "antes": m.con_unidad(viejo) if tiene else None}
        base = {**(extra or {}), "id": codigo, "unidad": unidad, "fecha": ini["fecha"].isoformat(), "observaciones": notas}
        if r["Valor"][0] is None:
            if tiene:
                filas.append({**fila, "valor": None, "accion": "conserva"})
            elif viejo and viejo["observaciones"] == notas:
                filas.append({**fila, "valor": None, "accion": "igual"})
            else:
                filas.append({**fila, "valor": None, "accion": "pendiente"})
                entrada.append({**base, "estado": "PENDIENTE"})
            return None
        if v is None or estado is None:
            return None  # el error ya está anotado
        if estado == "MEDIDO" and not ini["instrumento"]:
            if not any("Instrumento" in e for e in x.errores):
                x.errores.append(f"Inicio: hay datos medidos y falta rellenar «{INICIO['instrumento']}».")
            return None
        fila["valor"] = m.con_unidad({"valor": comparable, "unidad": unidad_base})
        sale = _texto(r["De dónde sale"][0]) if "De dónde sale" in r else None
        d = {**base, "valor": v, "estado": estado, "fuente": fuente, "origen": sale or (f"Medido con {ini['instrumento']}" if estado == "MEDIDO" else None)}
        if extra and unidad != unidad_base:  # el motor solo convierte los datos del catálogo
            d |= {"valor": comparable, "unidad": unidad_base, "observaciones": f"Valor original: {m.formatear(v)} {unidad}. {notas or ''}".strip()}
        accion = "nuevo"
        if tiene and motor.igual(viejo["valor"], comparable):
            accion = "igual"
        elif tiene and viejo["fuente"] == fuente:
            accion = "corrige"
            d |= {"motivo": "Corrección en la hoja de datos", "decidido_por": ini["tecnico"]}
        elif tiene:
            # Volver a subir la misma hoja no repite una contradicción ya anotada o ya resuelta.
            ya = any(q["Dato"] == codigo and any(str(q[f"Fuente {k}"] or "").split(" · ")[0] == fuente and motor.igual(q[f"Valor {k}"], comparable) for k in "AB")
                     for q in f["discrepancias"])
            accion = "conserva" if ya else "contradice"
        filas.append({**fila, "accion": accion})
        if accion in ("nuevo", "corrige", "contradice"):
            entrada.append(d)
        return None

    for hoja in ("Datos", "Transformadores"):
        for r in x.filas(hoja, C_DATOS):
            codigo, celda = r["Código"]
            c = REGLAS["campos"].get(m.separar_id(str(codigo or ""))[0])
            if c is None:
                if r["Valor"][0] is not None:
                    x.error(hoja, celda, "el código no está en la lista. Los datos nuevos van en la hoja «Otros datos».")
                continue  # título de sección
            t = m.separar_id(str(codigo))[1]
            if (t and not (c.get("repetible") and re.fullmatch(r"T([2-9]|\d{2})", t))) or c["grupo"] == "CALCULO" or c["id"] == "IDE-001":
                x.error(hoja, celda, f"«{codigo}» no se puede importar con esta hoja.")
                continue
            apuntar(hoja, r, str(codigo), c["parametro"] + (f" ({t})" if t else ""), c["tipo"], c["unidad"])

    nuevos: dict[str, int] = {}

    def codigo_para(grupo, parametro):
        codigo, existe = fichas.codigo_nuevo(p, grupo, parametro)
        if existe:
            return codigo
        prefijo = fichas.PREFIJOS[grupo]  # varios datos nuevos en la misma hoja: cada uno, el siguiente número
        nuevos[prefijo] = max(nuevos.get(prefijo, 0) + 1, int(codigo[4:]))
        if nuevos[prefijo] > 999:
            raise m.ErrorMIC("No quedan identificadores libres en este grupo.")
        return f"{prefijo}-{nuevos[prefijo]}"

    nombres = set()
    for r in x.filas("Otros datos", C_OTROS):
        nombre, grupo = _texto(r["Dato"][0]), GRUPOS.get(str(r["Grupo"][0] or "Recinto y medidas"))
        if not nombre or len(nombre) > 300:
            x.error("Otros datos", r["Dato"][1], "falta el nombre del dato, o es demasiado largo.")
        elif not grupo:
            x.error("Otros datos", r["Grupo"][1], f"elige un grupo: {', '.join(GRUPOS)}.")
        elif (grupo, nombre.casefold()) in nombres:
            x.error("Otros datos", r["Dato"][1], f"«{nombre}» está repetido.")
        elif r["Valor"][0] is not None or r["Observaciones"][0] is not None:
            nombres.add((grupo, nombre.casefold()))
            v = r["Valor"][0]
            unidad = _texto(r["Unidad"][0]) or ""
            tipo = "numero" if unidad else "texto" if not m.es_numero(v) else "libre"
            codigo = codigo_para(grupo, nombre)
            viejo = f["datos"].get(codigo)
            if viejo and m.hay_valor(viejo) and (viejo["unidad"] or "") != unidad:
                x.error("Otros datos", r["Unidad"][1], f"«{nombre}» ya está en la ficha en «{viejo['unidad'] or 'texto, sin unidad'}». Usa la misma unidad.")
                continue
            apuntar("Otros datos", r, codigo, nombre, tipo, unidad, {"parametro": nombre, "grupo": grupo})
    if x.errores:
        raise _fallo(x.errores)
    if entrada:
        fichas.aplicar_cambios(p, {"motivo": "Importado de la hoja de datos", "fuentes": fuentes, "datos": entrada})
        s.flush()

    # Los equipos van después de los datos, porque las medidas de los transformadores salen de la ficha.
    equipos, etiquetas = _equipos(s, p, x)
    f, entrada = fichas.leer(p), []
    fuente, fuentes = fichas.fuente(f, f"Hoja de datos del {m.fecha_es(ini['fecha'])}, {ini['tecnico']}", "Hoja de datos", ini["fecha"], "Carpeta 02_Inspeccion")
    nuevos.clear()
    en_plano = {q.etiqueta.casefold(): q.etiqueta for q in p.equipos}
    for r in x.filas("Separaciones", C_SEPARACIONES):
        if all(r[c][0] is None for c in ("Entre", "Y", "Valor", "Observaciones")):
            continue
        par = []
        for c in ("Entre", "Y"):
            n = _texto(r[c][0]) or ""
            e = geometria.PARED if n.casefold() == geometria.PARED.casefold() else etiquetas.get(n.casefold()) or en_plano.get(n.casefold())
            if not e and n.casefold() not in etiquetas:
                x.error("Separaciones", r[c][1], f"«{n}» no está en la hoja Equipos." if n else "falta el nombre del equipo.")
            par.append(e)
        if not all(par):
            continue
        if par[0] == par[1]:
            x.error("Separaciones", r["Y"][1], "elige dos elementos distintos.")
            continue
        a, b = sorted(par, key=_orden)
        # El orden de los dos nombres no importa: si ya se midió al revés, es el mismo dato.
        nombre = next((d["parametro"] for d in f["datos"].values() if d["parametro"] == f"Separación entre {b} y {a}"), f"Separación entre {a} y {b}")
        if any(y["nombre"] == nombre for y in filas):
            x.error("Separaciones", r["Entre"][1], "esta pareja está repetida.")
            continue
        apuntar("Separaciones", r, codigo_para("GEOMETRIA", nombre), nombre, "numero", "m", {"parametro": nombre, "grupo": "GEOMETRIA"})
    if x.errores:
        raise _fallo(x.errores)
    if entrada:
        fichas.aplicar_cambios(p, {"motivo": "Importado de la hoja de datos", "fuentes": fuentes, "datos": entrada})
        s.flush()
    cambia = any(q["accion"] in ("nuevo", "corrige", "contradice", "pendiente") for q in filas + equipos)
    r = {"datos": filas, "equipos": equipos, "cambia": cambia, "abre_revision": abre and not p.ficha_cerrada}
    return {**r, "huella": hashlib.sha256(json.dumps(r, ensure_ascii=False).encode()).hexdigest()[:16]}


def importar(s: Session, p: Proyecto, excel: Path, huella: str | None) -> dict:
    """Sin `huella`, solo dice qué pasaría. Con la de la vista previa, lo guarda, siempre que el resultado siga siendo el mismo."""
    with s.begin_nested() as prueba:
        previa = _aplicar(s, p, excel)
        if huella is None or not previa["cambia"]:
            prueba.rollback()
            return {**previa, "guardado": False}
    if huella != previa["huella"]:
        raise m.ErrorMIC("El proyecto ha cambiado mientras revisabas la importación. Vuelve a revisarla.")
    archivos.guardar(s, p, excel, "Visita y fotos")
    return {**previa, "guardado": True}


def crear(s: Session, excel: Path, nombre: str | None) -> Proyecto:
    """Proyecto nuevo con todo lo que trae la hoja."""
    ini = leer_inicio(excel)
    if not ini["codigo"]:
        raise m.ErrorMIC(f"Inicio: falta rellenar «{INICIO['codigo']}». Tiene la forma MIC-26-001.")
    p = fichas.nuevo_proyecto(s, ini["codigo"].upper(), nombre or ini["nombre"] or ini["codigo"].upper())
    _aplicar(s, p, excel)
    archivos.guardar(s, p, excel, "Visita y fotos")
    return p
