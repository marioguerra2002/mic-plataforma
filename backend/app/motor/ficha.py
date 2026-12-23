#!/usr/bin/env python3
"""Crea, actualiza y valida la ficha maestra MIC (Excel).

  ficha.py crear datos.json --salida CARPETA
  ficha.py actualizar FICHA.xlsx cambios.json --salida CARPETA
  ficha.py validar FICHA.xlsx [--json informe.json]
  ficha.py catalogo
"""
import argparse
import datetime as dt
import html
import json
import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import openpyxl
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation

import mic_core as m

AZUL, VERDE, CLARO = "17304A", "1F6F62", "E8F1EF"
COLOR_ESTADO = {"VALIDADO": "CFE8D5", "MEDIDO": "E3F1E6", "DOCUMENTADO": "E3F1E6", "HIPÓTESIS AUTORIZADA": "FFF0C2",
                "POR VALIDAR": "FFE0B8", "PENDIENTE": "F8D0CC", "BLOQUEADO": "DDDDDD"}
CAMPOS_DATO = {"id", "valor", "unidad", "estado", "fuente", "origen", "fecha", "validado_por", "fecha_validacion",
               "observaciones", "motivo", "decidido_por", "parametro", "grupo"}
CLAVES_TABLA = {
    "fuentes": dict(id="ID", documento="Documento", tipo="Tipo", revision="Revisión", fecha="Fecha", archivo="Archivo"),
    "normativa": dict(id="ID", referencia="Referencia", edicion="Edición", apartado="Apartado", aplicabilidad="Aplicabilidad",
                      requisito="Requisito", evidencia="Evidencia", verificacion="Verificación", responsable="Responsable",
                      fecha_consulta="Fecha consulta"),
}


def ficha_vacia(reglas, codigo):
    f = {"codigo": codigo, "revision": "R00", "datos": {}, "duplicados": [], **{h.lower(): [] for h in m.TABLAS}}
    for c in reglas["catalogo"]:
        f["datos"][c["id"]] = fila_catalogo(c, c["id"])
    f["datos"]["IDE-001"].update(valor=codigo, estado="DOCUMENTADO", origen="Código del expediente",
                                 fecha=dt.date.today().isoformat())
    return f


def fila_catalogo(c, id_):
    t = m.separar_id(id_)[1]
    d = dict.fromkeys(m.CLAVES)
    d.update(id=id_, grupo=c["grupo"], parametro=c["parametro"] + (f" ({t})" if t else ""), unidad=c["unidad"],
             criticidad=c["criticidad"], estado="BLOQUEADO" if c["grupo"] == "CALCULO" else "PENDIENTE")
    return d


def preparar(d, reglas, errores):
    """Comprueba un dato de entrada y lo convierte a la unidad del catálogo. No adivina nada."""
    i = str(d.get("id", ""))
    desconocidos = set(d) - CAMPOS_DATO
    if desconocidos:
        errores.append(f"{i}: campos no reconocidos: {', '.join(sorted(desconocidos))}.")
    base, t = m.separar_id(i)
    c = reglas["campos"].get(base)
    if not m.RE_ID.match(i) or (t and not (c or {}).get("repetible")):
        errores.append(f"«{i}»: identificador no válido. Formato AAA-000, y -T2, -T3… solo en datos de transformador.")
        return None
    if c is None and not d.get("parametro"):
        errores.append(f"{i}: no está en el catálogo. Si es un dato nuevo, indicar «parametro», «grupo» y «unidad».")
        return None
    r = {k: d.get(k) for k in CAMPOS_DATO}
    r["id"], r["estado"] = i, str(d.get("estado") or "").strip().upper()
    if c:
        r["parametro"], r["grupo"] = fila_catalogo(c, i)["parametro"], c["grupo"]
        u = d.get("unidad") or ""
        if c["tipo"] == "numero" and not m.vacio(d.get("valor")):
            if not m.es_numero(d["valor"]):
                errores.append(f"{i}: el valor debe ser un número JSON (1850, 12.5), no «{d['valor']}».")
                return None
            if not u:
                errores.append(f"{i}: falta la unidad en la que aparece el dato.")
            elif u != c["unidad"]:
                k = reglas["conversiones"].get(c["unidad"], {}).get(u)
                if k is None:
                    errores.append(f"{i}: no sé convertir «{u}» a «{c['unidad']}».")
                else:
                    nota = f"Valor original: {m.formatear(d['valor'])} {u}."
                    r["valor"] = round(d["valor"] * k, 3)
                    r["observaciones"] = f"{nota} {d.get('observaciones') or ''}".strip()
        elif c["tipo"] == "fecha" and not m.vacio(d.get("valor")):
            r["valor"] = m.fecha_iso(d["valor"])
            if not r["valor"]:
                errores.append(f"{i}: «{d['valor']}» no es una fecha (AAAA-MM-DD).")
        r["unidad"] = c["unidad"]
    if r["estado"] not in reglas["estados"]:
        errores.append(f"{i}: estado «{r['estado']}» no admitido. Opciones: {', '.join(reglas['estados'])}.")
    if m.vacio(r["valor"]):
        r["valor"] = None
        if r["estado"] not in ("PENDIENTE", "BLOQUEADO"):
            errores.append(f"{i}: sin valor solo puede estar PENDIENTE o BLOQUEADO.")
    else:
        if r["estado"] in ("PENDIENTE", "BLOQUEADO"):
            errores.append(f"{i}: tiene valor, así que no puede estar {r['estado']}. Si no es seguro, usar POR VALIDAR.")
        if m.vacio(r["fuente"]) and m.vacio(r["origen"]):
            errores.append(f"{i}: indicar de dónde sale el dato («fuente» u «origen»).")
        if r["estado"] in reglas["estados_con_responsable"] and m.vacio(r["validado_por"]):
            errores.append(f"{i}: {r['estado']} exige «validado_por» con el nombre del técnico que lo ha decidido.")
    for k in ("fecha", "fecha_validacion"):
        if not m.vacio(r[k]):
            iso = m.fecha_iso(r[k])
            if not iso:
                errores.append(f"{i}: «{r[k]}» no es una fecha (AAAA-MM-DD).")
            r[k] = iso
    return r


def igual(a, b):
    if m.es_numero(a) and m.es_numero(b):
        return abs(a - b) < 1e-6
    return re.sub(r"\s+", " ", m.formatear(a)).casefold() == re.sub(r"\s+", " ", m.formatear(b)).casefold()


def referencia(d):
    return " · ".join(str(x) for x in (d.get("fuente"), d.get("origen")) if x) or "sin fuente"


def aplicar(ficha, entrada, reglas, rev, hoy, creacion=None):
    """creacion: si es el alta de la ficha (un solo apunte en Cambios). Por defecto, cuando rev es R01."""
    creacion = rev == "R01" if creacion is None else creacion
    errores = []
    permitidas = {"codigo", "datos", "motivo", *CLAVES_TABLA}
    if set(entrada) - permitidas:
        errores.append(f"Claves no reconocidas en el JSON: {', '.join(sorted(set(entrada) - permitidas))}.")
    if entrada.get("codigo") and entrada["codigo"] != ficha["codigo"]:
        errores.append(f"El código {entrada['codigo']} no es el de la ficha ({ficha['codigo']}).")

    for nombre, claves in CLAVES_TABLA.items():
        for x in entrada.get(nombre, []):
            if set(x) - set(claves) or not x.get("id"):
                errores.append(f"{nombre}: cada elemento necesita «id» y solo admite {', '.join(claves)}.")
                continue
            fila = {claves[k]: v for k, v in x.items()}
            actual = next((y for y in ficha[nombre] if y["ID"] == x["id"]), None)
            if actual is None:
                ficha[nombre].append({**dict.fromkeys(claves.values()), **fila})
            else:
                antes = dict(actual)
                actual.update(fila)
                if antes != actual:
                    ficha["cambios"].append({"Revisión": rev, "Fecha": hoy, "Dato": x["id"], "Antes": resumen(antes), "Después": resumen(actual),
                                             "Motivo": entrada.get("motivo") or "Actualización", "Decidido por": None})

    fuentes = {x["ID"] for x in ficha["fuentes"]}
    inicial = {}
    for bruto in entrada.get("datos", []):
        d = preparar(bruto, reglas, errores)
        if d is None:
            continue
        i = d["id"]
        if d["fuente"] and d["fuente"] not in fuentes:
            errores.append(f"{i}: la fuente {d['fuente']} no está en «fuentes».")
        t = m.separar_id(i)[1]
        if t:  # un transformador nuevo trae todas sus filas, para que se vean los huecos
            for c in reglas["catalogo"]:
                if c.get("repetible"):
                    ficha["datos"].setdefault(f"{c['id']}-{t}", fila_catalogo(c, f"{c['id']}-{t}"))
        nuevo = {**dict.fromkeys(m.CLAVES), **{k: v for k, v in d.items() if k in m.CLAVES}}
        c = reglas["campos"].get(m.separar_id(i)[0])
        nuevo["criticidad"] = c["criticidad"] if c else "opcional"
        viejo = ficha["datos"].get(i)
        inicial.setdefault(i, (dict(viejo) if viejo else None))
        abiertas = [x for x in ficha["discrepancias"] if x["Dato"] == i and x["Estado"] != "CERRADA"]
        hay = viejo is not None and not m.vacio(viejo["valor"])
        decidido = d["motivo"] and d["decidido_por"]
        if bool(d["motivo"]) != bool(d["decidido_por"]):
            errores.append(f"{i}: para sustituir un valor hacen falta «motivo» y «decidido_por».")
        if hay and nuevo["valor"] is None and not decidido:
            errores.append(f"{i}: ya tiene valor; para borrarlo hacen falta «motivo» y «decidido_por».")
            continue
        if hay and not decidido and not igual(viejo["valor"], nuevo["valor"]):
            # Dos fuentes se contradicen: no se elige, se registra.
            n = max([int(x["ID"][4:]) for x in ficha["discrepancias"]] or [0]) + 1
            ficha["discrepancias"].append({"ID": f"DCR-{n:03d}", "Dato": i, "Valor A": viejo["valor"], "Fuente A": referencia(viejo),
                                           "Valor B": nuevo["valor"], "Fuente B": referencia(nuevo), "Estado": "ABIERTA",
                                           "Resolución": None, "Decidido por": None})
            viejo["estado"] = "POR VALIDAR"
            viejo["validado_por"] = viejo["fecha_validacion"] = None
            continue
        if hay and abiertas and not decidido:
            continue  # repetir uno de los valores no resuelve la contradicción
        if decidido:
            for x in abiertas:
                x.update({"Estado": "CERRADA", "Resolución": d["motivo"], "Decidido por": d["decidido_por"]})
        ficha["datos"][i] = nuevo
        if decidido:
            nuevo["_motivo"], nuevo["_quien"] = d["motivo"], d["decidido_por"]
    if errores:
        raise m.ErrorMIC("La entrada tiene errores y no se ha generado nada:\n- " + "\n- ".join(errores))

    for i, antes in inicial.items():
        ahora = ficha["datos"][i]
        a, b = texto_cambio(antes), texto_cambio(ahora)
        motivo, quien = ahora.pop("_motivo", None), ahora.pop("_quien", None)
        if a != b and not creacion:
            ficha["cambios"].append({"Revisión": rev, "Fecha": hoy, "Dato": i, "Antes": a, "Después": b,
                                     "Motivo": motivo or entrada.get("motivo") or "Actualización", "Decidido por": quien})
    if creacion:
        ficha["cambios"].append({"Revisión": rev, "Fecha": hoy, "Dato": "Todos", "Antes": None, "Después": None,
                                 "Motivo": entrada.get("motivo") or "Creación de la ficha", "Decidido por": None})


def resumen(fila):
    return "; ".join(f"{k}: {m.formatear(v)}" for k, v in fila.items() if k != "ID" and not m.vacio(v))


def texto_cambio(d):
    return f"{m.con_unidad(d)} [{d['estado']}]".strip() if d and not m.vacio(d["valor"]) else f"[{d['estado']}]" if d else "sin dato"


# ---------- Excel ----------

def anadir(ws, fila):
    """Añade una fila de datos. Un texto de terceros que empiece por = se guarda como texto, no como fórmula."""
    ws.append(fila)
    for c in ws[ws.max_row]:
        if c.data_type == "f":
            c.data_type = "s"


def tabla(ws, columnas, filas, anchos):
    ws.append(columnas)
    for f in filas:
        anadir(ws, f)
    raya = Border(bottom=Side(style="thin", color="D5DEE3"))
    for c in ws[1]:
        c.font, c.fill = Font(name="Calibri", bold=True, color="FFFFFF"), PatternFill("solid", fgColor=AZUL)
        c.alignment = Alignment(vertical="center", wrap_text=True)
    for fila in ws.iter_rows(min_row=2):
        for c in fila:
            c.border, c.alignment = raya, Alignment(vertical="top", wrap_text=True)
    for k, a in enumerate(anchos):
        ws.column_dimensions[openpyxl.utils.get_column_letter(k + 1)].width = a
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{openpyxl.utils.get_column_letter(len(columnas))}{max(ws.max_row, 2)}"
    ws.page_setup.orientation, ws.page_setup.paperSize, ws.page_setup.fitToHeight = "landscape", 9, 0
    ws.sheet_properties.pageSetUpPr = openpyxl.worksheet.properties.PageSetupProperties(fitToPage=True)
    ws.print_title_rows = "1:1"


def lista(ws, rango, opciones):
    v = DataValidation(type="list", formula1='"' + ",".join(opciones) + '"', allow_blank=True, showErrorMessage=True)
    v.error = "Elegir una opción de la lista."
    ws.add_data_validation(v)
    v.add(rango)


def escribir(ficha, reglas, ruta, incs, base=None):
    if ruta.exists():
        raise m.ErrorMIC(f"{ruta.name} ya existe y las revisiones no se sobrescriben.")
    wb = openpyxl.load_workbook(base) if base else openpyxl.Workbook()
    propias = ["Resumen", "Ficha", "Pendientes", *m.TABLAS, "Ayuda"]
    ajenas = [h for h in wb.sheetnames if h not in propias and h != "Sheet"]
    for h in wb.sheetnames:
        if h not in ajenas:
            wb.remove(wb[h])
    hojas = {h: wb.create_sheet(h, k) for k, h in enumerate(propias)}

    orden = {c["id"]: k for k, c in enumerate(reglas["catalogo"])}
    filas = sorted(ficha["datos"].values(), key=lambda d: (
        orden.get(m.separar_id(d["id"])[0], 999) if not m.separar_id(d["id"])[1] else orden["PCI-012"] + int(d["id"][9:]) / 100, d["id"]))
    ws = hojas["Ficha"]
    tabla(ws, m.COLUMNAS, [[d[k] for k in m.CLAVES] for d in filas], [12, 18, 34, 28, 11, 13, 22, 11, 32, 12, 22, 13, 40])
    n = ws.max_row
    for fila in ws.iter_rows(min_row=2):
        fila[0].font = Font(name="Calibri", bold=True, color=VERDE)
        if m.es_numero(fila[3].value):
            fila[3].number_format = "#,##0.###" if fila[3].value % 1 else "#,##0"
        fila[3].alignment = Alignment(horizontal="left", vertical="top", wrap_text=True)
    ws.freeze_panes = "D2"
    lista(ws, f"G2:G{n + 200}", reglas["estados"])
    for e, col in COLOR_ESTADO.items():
        ws.conditional_formatting.add(f"G2:G{n + 200}", FormulaRule(formula=[f'$G2="{e}"'], fill=PatternFill("solid", bgColor=col)))

    pend = [i for i in incs if i["dato"] and i["puerta"] in ("G1", "G3")]
    tabla(hojas["Pendientes"], ["Dato", "Importancia", "Qué pasa", "Qué hay que hacer"],
          [[i["dato"], "Crítico" if i["criticidad"] == "critico" else "Aviso", i["discrepancia"], i["accion"]]
           for i in sorted(pend, key=lambda i: i["criticidad"] != "critico")], [14, 13, 60, 80])
    anchos = {"Fuentes": [11, 40, 20, 12, 13, 40], "Discrepancias": [11, 12, 20, 34, 20, 34, 12, 40, 22],
              "Normativa": [11, 34, 16, 16, 16, 44, 34, 16, 22, 15], "Cambios": [10, 13, 12, 36, 36, 40, 22]}
    for h, cols in m.TABLAS.items():
        tabla(hojas[h], cols, [[f.get(c) for c in cols] for f in ficha[h.lower()]], anchos[h])
    lista(hojas["Discrepancias"], "G2:G300", ["ABIERTA", "CERRADA"])
    lista(hojas["Normativa"], "E2:E300", ["Aplica", "No aplica", "Por verificar"])
    lista(hojas["Normativa"], "H2:H300", ["Pendiente", "Conforme", "No conforme", "No aplica"])
    tabla(hojas["Ayuda"], ["Concepto", "Significado"],
          [*[[k, v] for k, v in reglas["estados"].items()],
           ["Crítico", "Si falta, el proyecto queda en borrador."],
           ["Obligatorio", "Si falta, se avisa y la memoria lleva una marca de pendiente."],
           ["Opcional", "Si falta, no se avisa."],
           ["IDs terminados en -T2, -T3…", "Datos del segundo transformador, del tercero, etc. El primero no lleva sufijo."],
           ["Reglas provisionales", reglas["provisional"]]], [30, 90])

    ws = hojas["Resumen"]
    letra = {"estado": "G", "crit": "F"}
    cuenta = {e: sum(d["estado"] == e for d in filas) for e in reglas["estados"]}
    faltan = sum(d["criticidad"] == "critico" and d["estado"] in ("PENDIENTE", "BLOQUEADO", "POR VALIDAR") for d in filas)
    meta = [("Código", ficha["codigo"]), ("Titular", ficha["datos"]["IDE-002"]["valor"]), ("Documento", "Ficha maestra del proyecto"),
            ("Revisión", ficha["revision"]), ("Fecha", dt.date.today().isoformat()), ("Estado del documento", ficha.get("estado") or "EN ELABORACIÓN"),
            ("Aprobado por", ficha.get("aprobado_por") or None), ("Fecha de aprobación", ficha.get("fecha_aprobacion")), ("Versión de reglas", reglas["version"])]
    for k, v in meta:
        anadir(ws, [k, v])
    ws.append([])
    ws.append(["Situación de los datos", "Cantidad"])
    formulas = {}
    ini = ws.max_row + 1
    rng = f"Ficha!${letra['estado']}$2:${letra['estado']}${n + 200}"
    rcr = f"Ficha!${letra['crit']}$2:${letra['crit']}${n + 200}"
    for e in reglas["estados"]:
        ws.append([e, f'=COUNTIF({rng},"{e}")'])
        formulas[f"B{ws.max_row}"] = cuenta[e]
    ws.append(["Críticos sin cerrar", "=" + "+".join(f'COUNTIFS({rcr},"critico",{rng},"{e}")' for e in ("PENDIENTE", "BLOQUEADO", "POR VALIDAR"))])
    formulas[f"B{ws.max_row}"] = faltan
    ws.append([])
    ws.append(["Aviso", "La aprobación la escribe el técnico en esta hoja: estado APROBADO, nombre y fecha. " + reglas["provisional"]])
    for fila in ws.iter_rows():
        fila[0].font = Font(name="Calibri", bold=True, color=VERDE)
        for c in fila[:2]:
            c.alignment = Alignment(vertical="top", wrap_text=True, horizontal="left")
    for c in ws[ini - 1][:2]:
        c.font, c.fill = Font(name="Calibri", bold=True, color="FFFFFF"), PatternFill("solid", fgColor=AZUL)
    for k in (6, 7, 8):
        ws[f"B{k}"].fill = PatternFill("solid", fgColor=CLARO)
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 28, 70
    ws.page_setup.paperSize, ws.page_setup.fitToHeight = 9, 0
    ws.sheet_properties.pageSetUpPr = openpyxl.worksheet.properties.PageSetupProperties(fitToPage=True)
    lista(ws, "B6", reglas["estados_documento"])
    wb.active = 0
    ruta.parent.mkdir(parents=True, exist_ok=True)
    wb.save(ruta)
    valores_en_cache(ruta, "Resumen", formulas)
    return ajenas


def valores_en_cache(ruta, hoja, valores):
    """openpyxl no guarda el resultado de las fórmulas; sin él, las vistas previas las muestran vacías."""
    idx = openpyxl.load_workbook(ruta, read_only=True).sheetnames.index(hoja) + 1
    tmp = ruta.with_suffix(".tmp")
    with zipfile.ZipFile(ruta) as zi, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zo:
        for it in zi.infolist():
            b = zi.read(it.filename)
            if it.filename == f"xl/worksheets/sheet{idx}.xml":
                s = b.decode("utf-8")
                for celda, v in valores.items():
                    s = re.sub(rf'(<c r="{celda}"[^>]*>\s*<f>.*?</f>\s*)<v\s*/>|(<c r="{celda}"[^>]*>\s*<f>.*?</f>\s*)<v></v>',
                               lambda k: (k[1] or k[2]) + f"<v>{html.escape(str(v))}</v>", s, flags=re.S)
                b = s.encode("utf-8")
            zo.writestr(it, b)
    tmp.replace(ruta)


# ---------- órdenes ----------

def informe(ficha, incs):
    c = m.criticas(incs)
    print(f"\nFicha {ficha['codigo']} {ficha['revision']}: {len(c)} fallos críticos y {len(incs) - len(c)} avisos.")
    for t, g in (("CRÍTICOS", c), ("AVISOS", [i for i in incs if i not in c])):
        if g:
            print(f"\n{t}")
            for i in g:
                print(f"- [{i['puerta']}] {i['dato'] or i['evidencia']}: {i['discrepancia']} → {i['accion']}")
    print("\nResultado: " + ("BORRADOR. Hay que cerrar los críticos." if c else "sin fallos críticos. Falta la aprobación del técnico en la hoja Resumen."
                             if m.bloqueos_ficha(ficha, REGLAS) else "ficha aprobada y sin fallos críticos."))


def main():
    global REGLAS
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--reglas", help="JSON de reglas alternativo")
    s = p.add_subparsers(dest="orden", required=True)
    q = s.add_parser("crear"); q.add_argument("datos"); q.add_argument("--salida", default=".")
    q = s.add_parser("actualizar"); q.add_argument("ficha"); q.add_argument("datos"); q.add_argument("--salida", default=".")
    q = s.add_parser("validar"); q.add_argument("ficha"); q.add_argument("--json")
    s.add_parser("catalogo")
    a = p.parse_args()
    REGLAS = m.cargar_reglas(a.reglas)
    if a.orden == "catalogo":
        for c in REGLAS["catalogo"]:
            print(f"{c['id']}{' (repetible)' if c.get('repetible') else ''} | {c['grupo']} | {c['parametro']} | {c['unidad'] or '-'} | {c['tipo']} | {c['criticidad']}")
        return
    if a.orden == "validar":
        f = m.leer_ficha(a.ficha)
        incs = m.validar(f, REGLAS)
        informe(f, incs)
        if a.json:
            Path(a.json).write_text(json.dumps({"codigo": f["codigo"], "revision": f["revision"], "huella": m.huella(f), "incidencias": incs},
                                               ensure_ascii=False, indent=1), encoding="utf-8")
        return
    entrada = json.loads(Path(a.datos).read_text(encoding="utf-8"))
    if a.orden == "crear":
        cod = str(entrada.get("codigo") or "")
        if not m.RE_CODIGO.fullmatch(cod):
            raise m.ErrorMIC(f"«codigo» debe tener la forma MIC-26-001 y es «{cod}». Pedírselo al técnico, no inventarlo.")
        f, rev, base = ficha_vacia(REGLAS, cod), "R01", None
    else:
        f, base = m.leer_ficha(a.ficha), a.ficha
        if not m.RE_REVISION.match(f["revision"]) or f["duplicados"]:
            raise m.ErrorMIC("La ficha tiene IDs duplicados o una revisión que no es Rxx. Corregirla antes de actualizar.")
        rev = f"R{int(f['revision'][1:]) + 1:02d}"
    aplicar(f, entrada, REGLAS, rev, dt.date.today().isoformat())
    f.update(revision=rev, estado="EN ELABORACIÓN", aprobado_por="", fecha_aprobacion=None)
    incs = m.validar(f, REGLAS)
    ruta = Path(a.salida) / f"{f['codigo']}_FichaMaestra_{rev}.xlsx"
    ajenas = escribir(f, REGLAS, ruta, incs, base)
    print(f"Creado: {ruta}")
    if ajenas:
        print(f"Se conservan las hojas añadidas a mano: {', '.join(ajenas)}.")
    informe(f, incs)


if __name__ == "__main__":
    try:
        main()
    except (m.ErrorMIC, json.JSONDecodeError, FileNotFoundError) as e:
        sys.exit(f"ERROR: {e}")
