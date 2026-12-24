"""Red de tuberías y equipos: la tabla única de la que salen el plano y el modelo 3D."""
import math
import re

from sqlalchemy import delete
from sqlalchemy.orm import Session

from ..modelos import Equipo, Nodo, Proyecto, Tramo
from ..motor import REGLAS
from ..motor import mic_core as m
from . import geometria

# Diámetro nominal -> diámetro exterior en mm (tubo de acero, serie 1 de ISO 4200 / EN 10220).
DIAMETROS = {15: 21.3, 20: 26.9, 25: 33.7, 32: 42.4, 40: 48.3, 50: 60.3, 65: 76.1, 80: 88.9, 100: 114.3, 125: 139.7,
             150: 168.3, 200: 219.1, 250: 273.0, 300: 323.9}
TIPOS_NODO = {"union": "Unión", "boquilla": "Boquilla", "valvula": "Válvula", "suministro": "Suministro"}
TIPOS_EQUIPO = {"transformador": "Transformador", "bomba": "Bomba", "deposito": "Depósito", "obstaculo": "Obstáculo"}
PREFIJOS_EQUIPO = {"transformador": "TR", "bomba": "BO", "deposito": "DP", "obstaculo": "OB"}


def _numero(f, i):
    d = f["datos"].get(i)
    return float(d["valor"]) if m.hay_valor(d) and m.es_numero(d["valor"]) else None


def medidas_transformador(f, referencia):
    sufijo = "" if referencia in (None, "T1") else f"-{referencia}"
    return {k: _numero(f, f"{i}{sufijo}") for k, i in (("largo", "PCI-008"), ("ancho", "PCI-009"), ("alto", "PCI-010"))}


def contraste(p: Proyecto, f: dict) -> list[dict]:
    """Lo que el plano y la ficha cuentan distinto. Con el plano vacío no hay nada que comparar."""
    if not (p.nodos or p.equipos):
        return []
    out = []
    for i, n, que in (("DIS-006", sum(x.tipo == "boquilla" for x in p.nodos), "boquillas"),
                      ("PCI-013", sum(x.tipo == "transformador" for x in p.equipos), "transformadores")):
        v = _numero(f, i)
        if v is not None and v != n:
            out.append({"dato": i, "plano": n, "ficha": m.formatear(f["datos"][i]["valor"]), "texto": f"El plano tiene {n} {que} y la ficha dice {m.formatear(f['datos'][i]['valor'])} ({i})."})
    return out


def escena(p: Proyecto, f: dict) -> dict:
    """Todo lo necesario para dibujar. `faltan` lista lo que no se puede dibujar y por qué: no se inventan medidas."""
    faltan = []
    rec = {k: _numero(f, i) for k, i in (("largo", "GEO-003"), ("ancho", "GEO-004"), ("alto", "GEO-005"))}
    for k, i in (("largo", "GEO-003"), ("ancho", "GEO-004"), ("alto", "GEO-005")):
        if rec[k] is None:
            faltan.append({"dato": i, "texto": f"Falta el {k} del recinto."})
    transformadores = [t or "T1" for t in m.elementos(f["datos"])]
    equipos = []
    for e in p.equipos:
        x = {k: getattr(e, k) for k in ("etiqueta", "tipo", "referencia", "x", "y", "z", "giro", "largo", "ancho", "alto", "descripcion")}
        x["id"] = str(e.id)
        if e.tipo == "transformador":
            x.update(medidas_transformador(f, e.referencia))
        if not all(x[k] for k in ("largo", "ancho", "alto")):
            origen = "en la ficha (PCI-008 a PCI-010)" if e.tipo == "transformador" else "en sus propiedades"
            faltan.append({"dato": e.etiqueta, "texto": f"{e.etiqueta}: faltan medidas {origen}."})
        equipos.append(x)
    nodos = [{"id": str(n.id), **{k: getattr(n, k) for k in ("etiqueta", "tipo", "x", "y", "z", "giro", "inclinacion", "descripcion", "accesorio")}} for n in p.nodos]
    por_id = {n["id"]: n for n in nodos}
    tramos = []
    for t in p.tramos:
        a, b = por_id[str(t.desde)], por_id[str(t.hasta)]
        tramos.append({"id": str(t.id), "etiqueta": t.etiqueta, "desde": a["id"], "hasta": b["id"], "dn": t.dn, "material": t.material,
                       "exterior": DIAMETROS[t.dn], "longitud": round(math.dist([a[k] for k in "xyz"], [b[k] for k in "xyz"]), 3)})
    medidas = [d for d in f["datos"].values() if d["unidad"] == "m" and m.hay_valor(d) and m.es_numero(d["valor"])]
    return {"version": p.red_version, "recinto": rec, "transformadores": {t: medidas_transformador(f, t) for t in transformadores},
            "nodos": nodos, "tramos": tramos, "equipos": equipos, "faltan": faltan, "contraste": contraste(p, f),
            "accesorios": geometria.accesorios(nodos, tramos), "extremos_libres": geometria.extremos_libres(nodos, tramos),
            "separaciones": geometria.separaciones(equipos, rec, medidas)}


def reemplazar(s: Session, p: Proyecto, nodos: list, tramos: list, equipos: list) -> None:
    """Sustituye la red completa. El editor siempre envía el estado entero, ya numerado."""
    errores = []
    for grupo, lista in (("nodos", nodos), ("tramos", tramos), ("equipos", equipos)):
        vistos = set()
        for x in lista:
            if x.etiqueta in vistos:
                errores.append(f"La etiqueta «{x.etiqueta}» está repetida en {grupo}.")
            vistos.add(x.etiqueta)
    por_id = {n.id: n for n in nodos}
    uniones = set()
    for t in tramos:
        a, b = por_id.get(t.desde), por_id.get(t.hasta)
        if not a or not b:
            errores.append(f"{t.etiqueta}: uno de sus extremos no existe.")
            continue
        if math.dist((a.x, a.y, a.z), (b.x, b.y, b.z)) < 0.001:
            errores.append(f"{t.etiqueta}: {a.etiqueta} y {b.etiqueta} están en el mismo punto.")
        if t.dn not in DIAMETROS:
            errores.append(f"{t.etiqueta}: DN{t.dn} no está en la tabla de diámetros.")
        par = frozenset((t.desde, t.hasta))
        if par in uniones:
            errores.append(f"{t.etiqueta}: ya hay otro tubo entre {a.etiqueta} y {b.etiqueta}.")
        uniones.add(par)
    if errores:
        raise m.ErrorMIC("La red no se ha guardado:\n- " + "\n- ".join(errores))
    for clase in (Tramo, Nodo, Equipo):
        s.execute(delete(clase).where(clase.proyecto_id == p.id))
    s.expire(p, ["nodos", "tramos", "equipos"])
    s.add_all([Nodo(proyecto_id=p.id, **n.model_dump()) for n in nodos])
    s.add_all([Equipo(proyecto_id=p.id, **e.model_dump()) for e in equipos])
    s.flush()
    s.add_all([Tramo(proyecto_id=p.id, **t.model_dump()) for t in tramos])
    s.flush()
    p.red_version += 1
    s.expire(p, ["nodos", "tramos", "equipos"])


def anadir_equipo(s: Session, p: Proyecto, f: dict, e) -> Equipo:
    """Sitúa un equipo medido en la visita, sin tocar el resto. Repetir el envío no lo duplica."""
    previo = s.get(Equipo, e.id)
    if previo is not None:
        if previo.proyecto_id != p.id:
            raise m.ErrorMIC("Ese equipo es de otro proyecto.")
        return previo
    medidas, referencia = {"largo": e.largo, "ancho": e.ancho, "alto": e.alto}, None
    if e.tipo == "transformador":
        usadas = {x.referencia for x in p.equipos}
        existentes = [t or "T1" for t in m.elementos(f["datos"])]
        referencia = e.referencia or next((t for t in existentes if t not in usadas), "T1")
        if referencia not in existentes:
            raise m.ErrorMIC(f"La ficha no tiene datos del transformador {referencia}.")
        if referencia in usadas:
            raise m.ErrorMIC(f"El transformador {referencia} ya está en el plano. Muévelo desde Planos.")
        medidas = medidas_transformador(f, referencia)
    if e.tipo == "deposito":
        medidas["ancho"] = medidas["largo"]
    if not all(medidas.values()):
        raise m.ErrorMIC("Para situarlo hacen falta su largo, su ancho y su alto."
                         + (" Mide antes el transformador." if e.tipo == "transformador" else ""))
    prefijo = PREFIJOS_EQUIPO[e.tipo]
    numeros = [int(k[1]) for x in p.equipos if (k := re.fullmatch(rf"{prefijo}-(\d+)", x.etiqueta))]
    q = Equipo(id=e.id, proyecto_id=p.id, etiqueta=f"{prefijo}-{max(numeros, default=0) + 1}", tipo=e.tipo, referencia=referencia, descripcion=e.descripcion,
               x=round(e.a_izquierda + medidas["largo"] / 2, 3), y=round(e.a_abajo + medidas["ancho"] / 2, 3), z=e.altura, giro=0,
               **({} if e.tipo == "transformador" else medidas))
    s.add(q)
    p.red_version += 1
    s.flush()
    s.expire(p, ["equipos"])
    return q


def rotulo(p: Proyecto, f: dict, borrador: bool, revision: str) -> dict:
    """Datos del cajetín, con las mismas marcas de pendiente que la memoria."""
    return {"empresa": REGLAS["empresa"], "codigo": p.codigo, "revision": revision, "ficha": f["revision"],
            "titular": m.texto_dato(f, "IDE-002", REGLAS), "emplazamiento": m.texto_dato(f, "IDE-003", REGLAS),
            "tecnico": m.texto_dato(f, "IDE-005", REGLAS), "situacion": "BORRADOR, no emitir" if borrador else "EN REVISIÓN"}
