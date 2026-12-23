"""Mediciones: las cantidades salen del plano y los precios los pone el técnico, indicando de dónde vienen."""
import datetime as dt
import hashlib
import json
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font

from ..modelos import Partida, Proyecto
from ..motor import ficha as motor_ficha
from ..motor import mic_core as m
from . import geometria

CAPITULOS = ["Tuberías", "Accesorios", "Boquillas y válvulas", "Equipos", "Otras partidas"]
CENTIMO = Decimal("0.01")
SIN_IMPUESTOS = "Suma de cantidad por precio. No incluye gastos generales, beneficio industrial ni impuestos."


def _redondear(v) -> Decimal:
    return Decimal(str(v)).quantize(CENTIMO, ROUND_HALF_UP)


def calculadas(esc: dict, f: dict) -> list[dict]:
    """Partidas que se deducen del trazado, sin precio. La clave cambia si cambia lo que se mide, para no arrastrar un precio de otra cosa."""
    filas: dict[str, dict] = {}

    def sumar(clave, capitulo, descripcion, unidad, cantidad, criterio, elemento):
        x = filas.setdefault(clave, {"clave": clave, "capitulo": capitulo, "descripcion": descripcion, "unidad": unidad, "cantidad": Decimal(0),
                                     "criterio": criterio, "elementos": []})
        x["cantidad"] += Decimal(str(cantidad))
        x["elementos"].append(elemento)

    dn_nodo = {}
    for t in sorted(esc["tramos"], key=lambda t: t["dn"]):
        material = t["material"] or "material sin indicar"
        sumar(f"tubo|{t['dn']}|{material}", CAPITULOS[0], f"Tubería DN{t['dn']}, {material}", "m", t["longitud"],
              "Longitud entre ejes de los puntos del plano, sin descontar accesorios ni sumar recortes.", t["etiqueta"])
        for k in ("desde", "hasta"):
            dn_nodo[t[k]] = max(t["dn"], dn_nodo.get(t[k], 0))
    etiqueta = {n["id"]: n["etiqueta"] for n in esc["nodos"]}
    for i, lista in esc["accesorios"].items():
        for a in lista:
            sumar(f"accesorio|{a}", CAPITULOS[1], a, "ud", 1, "Deducido del trazado o indicado en el punto. Lo confirma el técnico.", etiqueta[i])
    modelo = f["datos"].get("DIS-005")
    modelo = m.formatear(modelo["valor"]) if m.hay_valor(modelo) else "modelo sin indicar"
    for n in esc["nodos"]:
        if n["tipo"] == "boquilla":
            x = n["descripcion"] or modelo
            sumar(f"boquilla|{x}", CAPITULOS[2], f"Boquilla, {x}", "ud", 1, "Unidades en el plano.", n["etiqueta"])
        elif n["tipo"] == "valvula":
            x = ", ".join([n["descripcion"] or "tipo sin indicar", *([f"DN{dn_nodo[n['id']]}"] if n["id"] in dn_nodo else [])])
            sumar(f"valvula|{x}", CAPITULOS[2], f"Válvula, {x}", "ud", 1, "Unidades en el plano.", n["etiqueta"])
    for e in esc["equipos"]:
        if e["tipo"] in ("bomba", "deposito"):  # los transformadores y los obstáculos ya están allí: no se suministran
            x = e["descripcion"] or "modelo sin indicar"
            sumar(f"{e['tipo']}|{x}", CAPITULOS[3], f"{'Bomba' if e['tipo'] == 'bomba' else 'Depósito'}, {x}", "ud", 1,
                  "Unidades en el plano. Si ya existe, excluir la partida.", e["etiqueta"])
    for x in filas.values():
        x["cantidad"] = _redondear(x["cantidad"])
        x["elementos"].sort()
    return sorted(filas.values(), key=lambda x: CAPITULOS.index(x["capitulo"]))


def lista(p: Proyecto, esc: dict, f: dict) -> dict:
    guardadas = {x.clave: x for x in p.partidas if x.clave}
    partidas = []

    def fila(base, g, manual=False, sobrante=False):
        precio, excluida = (g.precio, g.excluida) if g else (None, False)
        cuenta = not excluida and not sobrante
        importe = _redondear(base["cantidad"] * precio) if cuenta and precio is not None and base["cantidad"] is not None else None
        partidas.append({**base, "id": g.id if g else None, "precio": precio, "origen_precio": g.origen_precio if g else None,
                         "observaciones": g.observaciones if g else None, "excluida": excluida, "importe": importe, "manual": manual, "sobrante": sobrante})

    for x in calculadas(esc, f):
        fila(x, guardadas.pop(x["clave"], None))
    for g in p.partidas:
        if g.clave in guardadas or not g.clave:
            fila({"clave": g.clave, "capitulo": g.capitulo, "descripcion": g.descripcion, "unidad": g.unidad, "cantidad": g.cantidad, "criterio": g.criterio,
                  "elementos": []}, g, manual=not g.clave, sobrante=bool(g.clave))
    partidas.sort(key=lambda x: CAPITULOS.index(x["capitulo"]))
    validas = [x for x in partidas if not x["excluida"] and not x["sobrante"]]
    return {"partidas": partidas, "capitulos": CAPITULOS, "total": sum((x["importe"] for x in validas if x["importe"] is not None), Decimal(0)),
            "sin_precio": sum(x["precio"] is None for x in validas), "avisos": avisos(esc, f, partidas)}


def avisos(esc: dict, f: dict, partidas: list[dict]) -> list[str]:
    out = []
    n, d = sum(x["tipo"] == "boquilla" for x in esc["nodos"]), f["datos"].get("DIS-006")
    if n and m.hay_valor(d) and m.es_numero(d["valor"]) and d["valor"] != n:
        out.append(f"La ficha indica {m.formatear(d['valor'])} boquillas (DIS-006) y en el plano hay {n}.")
    if esc["extremos_libres"]:
        out.append(f"Extremos de tubo sin nada conectado: {', '.join(esc['extremos_libres'])}. Si llevan tapón, indícalo como accesorio en el plano.")
    sobran = [x["descripcion"] for x in partidas if x["sobrante"]]
    if sobran:
        out.append(f"Tenían precio, pero ya no están en el plano y no se suman: {'; '.join(sobran)}.")
    return out


def _comprobar_precio(e):
    if e.precio is not None and not e.origen_precio:
        raise m.ErrorMIC("Indica de dónde sale el precio: oferta, tarifa o base de precios, con su fecha.")


def guardar(p: Proyecto, esc: dict, f: dict, e, id_: int | None = None) -> None:
    _comprobar_precio(e)
    comunes = {"precio": e.precio, "origen_precio": e.origen_precio if e.precio is not None else None, "observaciones": e.observaciones or None, "excluida": e.excluida}
    if e.clave:
        base = next((x for x in calculadas(esc, f) if x["clave"] == e.clave), None)
        if base is None:
            raise m.ErrorMIC("Esa partida ya no sale del plano. Recarga la página.")
        x = next((g for g in p.partidas if g.clave == e.clave), None)
        if x is None:
            p.partidas.append(x := Partida(clave=e.clave))
        comunes |= {k: base[k] for k in ("capitulo", "descripcion", "unidad", "criterio")}
    else:
        if not (e.descripcion and e.unidad) or e.cantidad is None or e.capitulo not in CAPITULOS:
            raise m.ErrorMIC("Una partida necesita capítulo, descripción, unidad y cantidad.")
        if id_ is None:
            p.partidas.append(x := Partida())
        else:
            x = de_id(p, id_)
            if x.clave:
                raise m.ErrorMIC("La cantidad de esta partida sale del plano y no se escribe a mano.")
        comunes |= {"capitulo": e.capitulo, "descripcion": e.descripcion, "unidad": e.unidad, "cantidad": e.cantidad, "criterio": e.criterio or None}
    for k, v in comunes.items():
        setattr(x, k, v)


def de_id(p: Proyecto, id_: int) -> Partida:
    x = next((g for g in p.partidas if g.id == id_), None)
    if x is None:
        raise m.ErrorMIC("La partida ya no existe. Recarga la página.")
    return x


def huella(med: dict, f: dict) -> str:
    """Cambia si cambia una cantidad, un precio o la ficha."""
    return hashlib.sha256(json.dumps([m.huella(f), med["partidas"]], default=str, ensure_ascii=False).encode()).hexdigest()[:12]


def escribir(med: dict, rot: dict, ruta: Path) -> None:
    validas = [x for x in med["partidas"] if not x["excluida"] and not x["sobrante"]]
    if not validas:
        raise m.ErrorMIC("No hay nada que medir: dibuja la instalación en Planos o añade una partida.")
    wb = openpyxl.Workbook()
    res, ws = wb.active, wb.create_sheet("Mediciones")
    res.title = "Resumen"
    capitulos = [c for c in CAPITULOS if any(x["capitulo"] == c for x in validas)]
    columnas = ["Nº", "Capítulo", "Descripción", "Unidad", "Cantidad", "Precio (€)", "Importe (€)", "Origen del precio", "Criterio de medición", "Elementos del plano",
                "Observaciones"]
    filas = [[f"{capitulos.index(x['capitulo']) + 1}.{k}", x["capitulo"], x["descripcion"], x["unidad"], float(x["cantidad"]),
              None if x["precio"] is None else float(x["precio"]), None, x["origen_precio"] or "Sin precio", x["criterio"],
              ", ".join(x["elementos"]) or "Partida añadida a mano", x["observaciones"]]
             for c in capitulos for k, x in enumerate((y for y in validas if y["capitulo"] == c), 1)]
    motor_ficha.tabla(ws, columnas, filas, [7, 22, 42, 9, 11, 12, 13, 34, 44, 40, 34])
    importes, resumen = {}, {}
    ordenadas = [y for c in capitulos for y in validas if y["capitulo"] == c]
    for n, x in enumerate(ordenadas, 2):
        ws[f"G{n}"] = f'=IF(F{n}="","",ROUND(E{n}*F{n},2))'
        importes[f"G{n}"] = "" if x["importe"] is None else x["importe"]
        for c in "EFG":
            ws[f"{c}{n}"].number_format = "#,##0.00"
    fin = len(ordenadas) + 1
    for k, v in (("Documento", "Mediciones"), ("Empresa", rot["empresa"]), ("Código", rot["codigo"]), ("Titular", rot["titular"]), ("Emplazamiento", rot["emplazamiento"]),
                 ("Técnico responsable", rot["tecnico"]), ("Revisión", rot["revision"]), ("Fecha", dt.date.today().isoformat()), ("Ficha maestra", rot["ficha"]),
                 ("Situación", rot["situacion"]), (None, None), ("Capítulo", "Importe (€)")):
        motor_ficha.anadir(res, [k, v])
    ini = res.max_row + 1
    for c in capitulos:
        res.append([c, f'=SUMIF(Mediciones!$B$2:$B${fin},A{res.max_row + 1},Mediciones!$G$2:$G${fin})'])
        resumen[f"B{res.max_row}"] = sum((x["importe"] for x in ordenadas if x["capitulo"] == c and x["importe"] is not None), Decimal(0))
    res.append(["Total parcial" if med["sin_precio"] else "Total", f"=SUM(B{ini}:B{res.max_row})"])
    resumen[f"B{res.max_row}"] = med["total"]
    for n in range(ini, res.max_row + 1):
        res[f"B{n}"].number_format = "#,##0.00"
    notas = [SIN_IMPUESTOS, "Las cantidades salen del plano. Los accesorios son una propuesta: los confirma el técnico."]
    if med["sin_precio"]:
        notas.insert(0, f"Partidas sin precio, no incluidas en el total: {med['sin_precio']}.")
    notas += med["avisos"] + [f"Excluida: {x['descripcion']}{'. ' + x['observaciones'] if x['observaciones'] else ''}" for x in med["partidas"] if x["excluida"]]
    res.append([])
    for n in notas:
        motor_ficha.anadir(res, ["Nota", n])
    for f in res.iter_rows():
        f[0].font = Font(name="Calibri", bold=True, color=motor_ficha.VERDE)
        for c in f[:2]:
            c.alignment = Alignment(vertical="top", horizontal="left", wrap_text=True)
    res.column_dimensions["A"].width, res.column_dimensions["B"].width = 28, 80
    wb.save(ruta)
    motor_ficha.valores_en_cache(ruta, "Mediciones", importes)
    motor_ficha.valores_en_cache(ruta, "Resumen", resumen)
