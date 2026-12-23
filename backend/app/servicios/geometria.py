"""Lo que se deduce del trazado: accesorios de tubería y separaciones en planta."""
import math
import re

RECTO = 3  # grados de desvío por debajo de los cuales dos tubos se consideran alineados
PARED = "Pared más cercana"
TOLERANCIA_SEPARACION = 0.1  # m; el editor coloca los equipos en pasos de 10 cm
RE_SEPARACION = re.compile(r"^Separación entre (.+?) y (.+)$")
NINGUNO = "Ninguno"


# ---------- accesorios ----------

def _desvio(u, v):
    """Grados que gira el agua al pasar de un tubo a otro. `u` y `v` salen del mismo punto."""
    c = -sum(a * b for a, b in zip(u, v)) / (math.hypot(*u) * math.hypot(*v))
    return math.degrees(math.acos(max(-1, min(1, c))))


def _reduccion(a, b):
    return [f"Reducción DN{max(a, b)}×DN{min(a, b)}"] if a != b else []


def deducir(tipo: str, tubos: list[tuple[tuple, int]]) -> list[str]:
    """Accesorios de un punto según los tubos que llegan a él, dados como (dirección, DN)."""
    n = len(tubos)
    if n < 2:
        return []
    mayor = max(dn for _, dn in tubos)
    if n == 2:
        (u, a), (v, b) = tubos
        g = _desvio(u, v)
        out = [f"Codo {round(g)}° DN{mayor}"] if tipo in ("union", "boquilla") and g >= RECTO else []
        out += _reduccion(a, b)
    elif n == 3:
        g, i, j = min((_desvio(tubos[i][0], tubos[j][0]), i, j) for i, j in ((0, 1), (0, 2), (1, 2)))
        a, b, ramal = tubos[i][1], tubos[j][1], tubos[3 - i - j][1]
        paso = max(a, b)
        if g >= RECTO:
            out = [f"Derivación de 3 tubos DN{mayor}, a definir"]
        else:
            out = [f"Te DN{paso}" if ramal == paso else f"Te DN{paso} con ramal DN{ramal}"] + _reduccion(a, b)
    else:
        out = [f"Nudo de {n} tubos DN{mayor}, a definir"]
    if tipo == "boquilla":
        out.append(f"Toma para boquilla en DN{mayor}")
    return out


def accesorios(nodos: list[dict], tramos: list[dict]) -> dict[str, list[str]]:
    por_id = {n["id"]: n for n in nodos}
    llegan = {n["id"]: [] for n in nodos}
    for t in tramos:
        a, b = por_id[t["desde"]], por_id[t["hasta"]]
        d = tuple(b[k] - a[k] for k in "xyz")
        llegan[a["id"]].append((d, t["dn"]))
        llegan[b["id"]].append((tuple(-c for c in d), t["dn"]))
    out = {}
    for n in nodos:
        if n["accesorio"]:
            lista = [] if n["accesorio"].casefold() == NINGUNO.casefold() else [n["accesorio"]]
        else:
            lista = deducir(n["tipo"], llegan[n["id"]])
        if lista:
            out[n["id"]] = lista
    return out


def extremos_libres(nodos: list[dict], tramos: list[dict]) -> list[str]:
    """Uniones a las que llega un solo tubo y sin accesorio indicado: puede faltar un tapón o un tubo."""
    veces = {}
    for t in tramos:
        for k in ("desde", "hasta"):
            veces[t[k]] = veces.get(t[k], 0) + 1
    return [n["etiqueta"] for n in nodos if n["tipo"] == "union" and veces.get(n["id"]) == 1 and not n["accesorio"]]


# ---------- separaciones ----------

def esquinas(e: dict) -> list[tuple[float, float]]:
    """Esquinas en planta de un equipo, girado alrededor de su centro."""
    g = math.radians(e["giro"])
    return [(e["x"] + sx * e["largo"] / 2 * math.cos(g) - sy * e["ancho"] / 2 * math.sin(g),
             e["y"] + sx * e["largo"] / 2 * math.sin(g) + sy * e["ancho"] / 2 * math.cos(g)) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]


def _a_segmento(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy)))
    return math.dist(p, (a[0] + t * dx, a[1] + t * dy))


def _lados(q):
    return list(zip(q, q[1:] + q[:1]))


def _dentro(p, q):
    return all((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]) >= 0 for a, b in _lados(q))


def _se_solapan(q, r):
    """Dos rectángulos se solapan si ningún lado de ellos los separa."""
    for a, b in _lados(q) + _lados(r):
        n = (a[1] - b[1], b[0] - a[0])
        x, y = ([n[0] * p[0] + n[1] * p[1] for p in s] for s in (q, r))
        if max(x) < min(y) or max(y) < min(x):
            return False
    return True


def separacion(a: dict, b: dict) -> float:
    """Hueco en planta entre dos equipos; 0 si se tocan o se solapan. Los depósitos son redondos."""
    if a["tipo"] == "deposito" and b["tipo"] == "deposito":
        return max(0.0, math.dist((a["x"], a["y"]), (b["x"], b["y"])) - (a["largo"] + b["largo"]) / 2)
    if b["tipo"] == "deposito":
        a, b = b, a
    if a["tipo"] == "deposito":
        c, q = (a["x"], a["y"]), esquinas(b)
        return 0.0 if _dentro(c, q) else max(0.0, min(_a_segmento(c, *l) for l in _lados(q)) - a["largo"] / 2)
    q, r = esquinas(a), esquinas(b)
    if _se_solapan(q, r):
        return 0.0
    return min(_a_segmento(p, *l) for x, y in ((q, r), (r, q)) for p in x for l in _lados(y))


def a_pared(e: dict, recinto: dict) -> float | None:
    """Distancia a la pared más cercana. Nada si faltan medidas o el equipo se sale del recinto."""
    if not (recinto["largo"] and recinto["ancho"]):
        return None
    if e["tipo"] == "deposito":
        r = e["largo"] / 2
        q = [(e["x"] - r, e["y"] - r), (e["x"] + r, e["y"] + r)]
    else:
        q = esquinas(e)
    d = min(v for x, y in q for v in (x, recinto["largo"] - x, y, recinto["ancho"] - y))
    return d if d >= -1e-9 else None


def separaciones(equipos: list[dict], recinto: dict, medidas: list[dict]) -> list[dict]:
    """Separación en el plano entre equipos, junto a la medida en la visita si la hay."""
    con_medidas = [e for e in equipos if e["largo"] and e["ancho"]]
    out = []
    for i, a in enumerate(con_medidas):
        if a["tipo"] != "obstaculo" and (d := a_pared(a, recinto)) is not None:
            out.append({"a": a["etiqueta"], "b": PARED, "plano": d})
        for b in con_medidas[i + 1:]:
            if "obstaculo" != a["tipo"] or "obstaculo" != b["tipo"]:
                out.append({"a": a["etiqueta"], "b": b["etiqueta"], "plano": separacion(a, b)})
    for x in out:
        x.update(plano=round(x["plano"], 3), medida=None, dato=None, difiere=False)
    por_par = {frozenset((x["a"].casefold(), x["b"].casefold())): x for x in out}
    for d in medidas:
        k = RE_SEPARACION.match(str(d["parametro"] or ""))
        if not k:
            continue
        x = por_par.get(frozenset(s.strip().casefold() for s in k.groups()))
        if x is None:
            out.append(x := {"a": k[1], "b": k[2], "plano": None})
        x.update(medida=d["valor"], dato=d["id"], difiere=x["plano"] is not None and abs(x["plano"] - d["valor"]) > TOLERANCIA_SEPARACION + 1e-9)
    return out
