"""Plano en planta, A3 a escala. Un mismo dibujo se escribe en DXF (editable en AutoCAD) y en PDF."""
import datetime as dt
import math
from pathlib import Path

import ezdxf
from ezdxf import units
from ezdxf.enums import TextEntityAlignment as Al
from reportlab.lib.colors import HexColor
from reportlab.pdfgen import canvas

from ..motor import mic_core as m
from .geometria import esquinas
from .red import TIPOS_EQUIPO, TIPOS_NODO

ESCALAS = [10, 20, 25, 50, 75, 100, 125, 150, 200, 250, 500, 1000]
A3 = (420, 297)
MARCO = (20, 10, 410, 287)
COLUMNA = 300  # a la derecha: leyenda, notas y cajetín
MM = 72 / 25.4
# capa: (color de AutoCAD, color del PDF, grosor en mm)
CAPAS = {"MIC-BASE": (8, "#a8b0b8", 0.13), "MIC-RECINTO": (7, "#1b232b", 0.5), "MIC-EQUIPOS": (30, "#9a5b13", 0.35), "MIC-OBSTACULOS": (9, "#5c6773", 0.35),
         "MIC-TUBERIA": (5, "#1f5fbf", 0.5), "MIC-NODOS": (1, "#b3261e", 0.25), "MIC-TEXTOS": (7, "#1b232b", 0.18),
         "MIC-COTAS": (8, "#5c6773", 0.18), "MIC-CAJETIN": (7, "#1b232b", 0.35)}


class LienzoPDF:
    def __init__(self, c, escala=None, origen=(0, 0)):
        """Con `escala`, las coordenadas son metros del recinto; sin ella, milímetros de papel."""
        self.c, self.k, self.o = c, (1000 / escala if escala else 1), origen

    def _p(self, x, y):
        return (self.o[0] + x * self.k) * MM, (self.o[1] + y * self.k) * MM

    def _capa(self, capa):
        _, color, grosor = CAPAS[capa]
        self.c.setStrokeColor(HexColor(color)); self.c.setFillColor(HexColor(color)); self.c.setLineWidth(grosor * MM)

    def polilinea(self, puntos, capa, cerrada=False):
        self._capa(capa)
        t = self.c.beginPath()
        t.moveTo(*self._p(*puntos[0]))
        for q in puntos[1:]:
            t.lineTo(*self._p(*q))
        if cerrada:
            t.close()
        self.c.drawPath(t)

    def circulo(self, x, y, r, capa, relleno=False):
        self._capa(capa)
        self.c.circle(*self._p(x, y), r * self.k * MM, fill=int(relleno))

    def texto(self, x, y, s, alto, capa="MIC-TEXTOS", ancla="izq", giro=0, negrita=False):
        self._capa(capa)
        self.c.saveState()
        self.c.translate(*self._p(x, y)); self.c.rotate(giro)
        self.c.setFont("Helvetica-Bold" if negrita else "Helvetica", alto * self.k * MM / 0.72)
        {"izq": self.c.drawString, "cen": self.c.drawCentredString, "der": self.c.drawRightString}[ancla](0, 0, s)
        self.c.restoreState()

    def cota(self, a, b, desplazamiento, alto):
        """Cota horizontal o vertical (según la dirección de a a b), separada del objeto."""
        vertical = abs(a[0] - b[0]) < 1e-9
        d = (desplazamiento, 0) if vertical else (0, desplazamiento)
        p, q = (a[0] + d[0], a[1] + d[1]), (b[0] + d[0], b[1] + d[1])
        self.polilinea([p, q], "MIC-COTAS"); self.polilinea([a, p], "MIC-COTAS"); self.polilinea([b, q], "MIC-COTAS")
        r = alto * 0.4
        for x, y in (p, q):
            self.polilinea([(x - r, y - r), (x + r, y + r)], "MIC-COTAS")
        cx, cy = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
        s = m.formatear(math.dist(a, b))
        if vertical:
            self.texto(cx - r, cy, s, alto, "MIC-COTAS", "cen", 90)
        else:
            self.texto(cx, cy + r, s, alto, "MIC-COTAS", "cen")


class LienzoDXF:
    ANCLAS = {"izq": Al.LEFT, "cen": Al.CENTER, "der": Al.RIGHT}

    def __init__(self, layout):
        self.l = layout

    def polilinea(self, puntos, capa, cerrada=False):
        if len(puntos) == 2:
            self.l.add_line(*puntos, dxfattribs={"layer": capa})
        else:
            self.l.add_lwpolyline(puntos, close=cerrada, dxfattribs={"layer": capa})

    def circulo(self, x, y, r, capa, relleno=False):
        self.l.add_circle((x, y), r, dxfattribs={"layer": capa})
        if relleno:
            h = self.l.add_hatch(color=256, dxfattribs={"layer": capa})
            h.paths.add_edge_path().add_arc((x, y), r, 0, 360)

    def texto(self, x, y, s, alto, capa="MIC-TEXTOS", ancla="izq", giro=0, negrita=False):
        self.l.add_text(s, height=alto, rotation=giro, dxfattribs={"layer": capa, "style": "MIC-NEGRITA" if negrita else "MIC"}) \
            .set_placement((x, y), align=self.ANCLAS[ancla])

    def cota(self, a, b, desplazamiento, alto):
        vertical = abs(a[0] - b[0]) < 1e-9
        base = (a[0] + desplazamiento, a[1]) if vertical else (a[0], a[1] + desplazamiento)
        self.l.add_linear_dim(base=base, p1=a, p2=b, angle=90 if vertical else 0, dimstyle="MIC", dxfattribs={"layer": "MIC-COTAS"},
                              override={"dimtxt": alto, "dimtsz": alto * 0.4, "dimexe": alto * 0.4, "dimexo": 0, "dimgap": alto * 0.3,
                                        "dimdec": 2, "dimdsep": ord(","), "dimtad": 1, "dimlfac": 1}).render()


def con_medidas(e):
    return bool(e["largo"] and e["ancho"] and e["alto"])


def limites(esc):
    pts = [(n["x"], n["y"]) for n in esc["nodos"]]
    for e in esc["equipos"]:
        pts += esquinas(e) if con_medidas(e) else [(e["x"], e["y"])]
    r = esc["recinto"]
    if r["largo"] and r["ancho"]:
        pts += [(0, 0), (r["largo"], r["ancho"])]
    if not pts:
        raise m.ErrorMIC("No hay nada que dibujar: faltan las medidas del recinto y no hay tuberías ni equipos.")
    xs, ys = zip(*pts)
    return min(xs), min(ys), max(xs), max(ys)


def elegir_escala(lim, pedida=None):
    ancho, alto = COLUMNA - MARCO[0] - 50, MARCO[3] - MARCO[1] - 40
    necesaria = max((lim[2] - lim[0]) * 1000 / ancho, (lim[3] - lim[1]) * 1000 / alto)
    if pedida:
        if necesaria > pedida:
            raise m.ErrorMIC(f"A escala 1:{pedida} el dibujo no cabe en un A3. Usar escala automática o una mayor que 1:{math.ceil(necesaria)}.")
        return pedida
    for e in ESCALAS:
        if necesaria <= e:
            return e
    raise m.ErrorMIC("El dibujo no cabe en un A3 ni a escala 1:1000. Revisar las coordenadas.")


def simbolo(z, tipo, x, y, u, giro=0):
    """Símbolos de tamaño fijo en papel; `u` es un milímetro de papel en unidades del dibujo."""
    if tipo == "boquilla":
        g = math.radians(giro)
        z.circulo(x, y, 1.0 * u, "MIC-NODOS", True)
        for d in (-0.5, 0.5):
            z.polilinea([(x, y), (x + 3.4 * u * math.cos(g + d), y + 3.4 * u * math.sin(g + d))], "MIC-NODOS")
    elif tipo == "valvula":
        z.polilinea([(x - 2 * u, y - 1.3 * u), (x - 2 * u, y + 1.3 * u), (x + 2 * u, y - 1.3 * u), (x + 2 * u, y + 1.3 * u)], "MIC-NODOS", True)
    elif tipo == "suministro":
        z.polilinea([(x - 1.8 * u, y - 1.8 * u), (x + 1.8 * u, y - 1.8 * u), (x + 1.8 * u, y + 1.8 * u), (x - 1.8 * u, y + 1.8 * u)], "MIC-NODOS", True)
        z.circulo(x, y, 0.8 * u, "MIC-NODOS", True)
    else:
        z.circulo(x, y, 0.6 * u, "MIC-NODOS", True)


def dibujar_planta(z, esc, u, base=None):
    """Dibuja en metros. `u` es un milímetro de papel."""
    for pts in (base or {}).get("polilineas", []):
        if len(pts) > 1:
            z.polilinea(pts, "MIC-BASE")
    for t in (base or {}).get("textos", []):
        z.texto(t["x"], t["y"], t["s"], t["h"], "MIC-BASE", giro=t["g"])
    r = esc["recinto"]
    if r["largo"] and r["ancho"]:
        z.polilinea([(0, 0), (r["largo"], 0), (r["largo"], r["ancho"]), (0, r["ancho"])], "MIC-RECINTO", True)
        z.cota((0, 0), (r["largo"], 0), -12 * u, 2.5 * u)
        z.cota((0, 0), (0, r["ancho"]), -12 * u, 2.5 * u)
    for e in esc["equipos"]:
        capa = "MIC-OBSTACULOS" if e["tipo"] == "obstaculo" else "MIC-EQUIPOS"
        if con_medidas(e):
            if e["tipo"] == "deposito":
                z.circulo(e["x"], e["y"], e["largo"] / 2, capa)
            else:
                q = esquinas(e)
                z.polilinea(q, capa, True)
                if e["tipo"] == "obstaculo":  # aspa: no es parte de la instalación
                    z.polilinea([q[0], q[2]], capa)
                    z.polilinea([q[1], q[3]], capa)
        z.texto(e["x"], e["y"] - 1.2 * u, e["etiqueta"], 2.5 * u, capa, "cen", negrita=True)
    nodos = {n["id"]: n for n in esc["nodos"]}
    verticales = {}
    for t in esc["tramos"]:
        a, b = nodos[t["desde"]], nodos[t["hasta"]]
        largo = math.hypot(b["x"] - a["x"], b["y"] - a["y"])
        s = f"{t['etiqueta']} DN{t['dn']}"
        if largo < 0.01:  # tubo vertical: en planta es un punto
            n = verticales[(round(a["x"], 2), round(a["y"], 2))] = verticales.get((round(a["x"], 2), round(a["y"], 2)), 0) + 1
            z.circulo(a["x"], a["y"], 1.6 * u, "MIC-TUBERIA")
            z.texto(a["x"] + 2.4 * u, a["y"] - (1 + 2.6 * n) * u, f"{s} vertical", 1.8 * u, "MIC-TUBERIA")
            continue
        z.polilinea([(a["x"], a["y"]), (b["x"], b["y"])], "MIC-TUBERIA")
        if largo < 14 * u:
            continue  # no cabe el texto; el tramo está en la tabla
        g = math.degrees(math.atan2(b["y"] - a["y"], b["x"] - a["x"]))
        g = g - 180 if g > 90.01 else g + 180 if g <= -89.99 else g
        nx, ny = -math.sin(math.radians(g)), math.cos(math.radians(g))
        z.texto((a["x"] + b["x"]) / 2 + nx * u, (a["y"] + b["y"]) / 2 + ny * u, s, 1.8 * u, "MIC-TUBERIA", "cen", g)
    for n in esc["nodos"]:
        simbolo(z, n["tipo"], n["x"], n["y"], u, n["giro"])
        if n["tipo"] != "union":
            z.texto(n["x"] + 1.8 * u, n["y"] + 4 * u, n["etiqueta"], 1.8 * u, "MIC-NODOS")


def partir(s, n):
    out = [""]
    for p in str(s).split():
        if out[-1] and len(out[-1]) + len(p) + 1 > n:
            out.append(p)
        else:
            out[-1] = f"{out[-1]} {p}".strip()
    return out


def marco(z, titulo, rot, escala, hoja):
    x0, y0, x1, y1 = MARCO
    z.polilinea([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], "MIC-CAJETIN", True)
    c = COLUMNA
    z.polilinea([(c, y0), (c, y1)], "MIC-CAJETIN")
    filas = [("Expediente", rot["codigo"]), ("Titular", rot["titular"]), ("Emplazamiento", rot["emplazamiento"]), ("Técnico responsable", rot["tecnico"]),
             ("Plano", titulo), ("Escala", escala), ("Revisión y fecha", f"{rot['revision']}, {dt.date.today():%d/%m/%Y}"),
             ("Ficha maestra", rot["ficha"]), ("Hoja", hoja)]
    y = y0 + 5
    for nombre, v in reversed(filas):
        lineas = partir(v, 40)
        for k, s in enumerate(lineas):  # de arriba abajo, para que el PDF se lea en orden
            z.texto(c + 36, y + 4 * (len(lineas) - 1 - k), s, 2.3)
        y += 4 * len(lineas)
        z.texto(c + 3, y - 4, nombre, 2, "MIC-COTAS")
        y += 1.6
        z.polilinea([(c, y - 0.8), (x1, y - 0.8)], "MIC-COTAS")
        y += 2.2
    z.texto(c + 3, y + 1, rot["empresa"], 2.6, negrita=True)
    y += 6
    z.polilinea([(c, y), (x1, y)], "MIC-CAJETIN")
    z.texto(c + 3, y + 3.5, rot["situacion"], 4, "MIC-NODOS" if "BORRADOR" in rot["situacion"] else "MIC-TEXTOS", negrita=True)
    z.polilinea([(c, y + 11), (x1, y + 11)], "MIC-CAJETIN")


def leyenda(z, esc):
    x, y = COLUMNA + 3, MARCO[3] - 8
    z.texto(x, y, "Leyenda", 3, negrita=True)
    y -= 8
    for tipo in TIPOS_NODO:
        if any(n["tipo"] == tipo for n in esc["nodos"]):
            simbolo(z, tipo, x + 4, y + 0.8, 1)
            z.texto(x + 12, y, TIPOS_NODO[tipo], 2.3)
            y -= 7
    for s, capa, usa in (("Tubería", "MIC-TUBERIA", esc["tramos"]), ("Equipo", "MIC-EQUIPOS", any(e["tipo"] != "obstaculo" for e in esc["equipos"])),
                          ("Obstáculo", "MIC-OBSTACULOS", any(e["tipo"] == "obstaculo" for e in esc["equipos"]))):
        if usa:
            z.polilinea([(x, y + 0.8), (x + 8, y + 0.8)], capa)
            z.texto(x + 12, y, s, 2.3)
            y -= 7
    y -= 3
    z.texto(x, y, "Notas", 3, negrita=True)
    y -= 6
    notas = ["Cotas en metros. Alturas en la tabla de nodos.", "El trazado recoge los datos introducidos. No incluye comprobación hidráulica."]
    notas += [f["texto"] for f in [*esc["faltan"], *esc["contraste"]]]
    for nota in notas[:14]:
        for linea in partir(nota, 58):
            z.texto(x, y, linea, 2.1)
            y -= 3.6
        y -= 1.4


def tablas(esc):
    """Tablas del plano: (título, cabecera, filas, anchos en mm)."""
    f = m.formatear
    et = {n["id"]: n["etiqueta"] for n in esc["nodos"]}
    accesorios = [[et[n["id"]], s] for n in esc["nodos"] for s in esc["accesorios"].get(n["id"], [])]
    separaciones = [[s["a"], s["b"], "" if s["plano"] is None else f(s["plano"]), "" if s["medida"] is None else f(s["medida"])] for s in esc["separaciones"]]
    todas = [("Tramos", ["Tramo", "Desde", "Hasta", "DN (mm)", "Ø ext. (mm)", "Longitud (m)", "Material"],
             [[t["etiqueta"], et[t["desde"]], et[t["hasta"]], str(t["dn"]), f(t["exterior"]), f(t["longitud"]), t["material"] or "Sin indicar"] for t in esc["tramos"]],
             [18, 18, 18, 17, 20, 22, 22]),
            ("Nodos", ["Nodo", "Tipo", "X (m)", "Y (m)", "Altura (m)"],
             [[n["etiqueta"], TIPOS_NODO[n["tipo"]], f(n["x"]), f(n["y"]), f(n["z"])] for n in esc["nodos"]], [18, 26, 18, 18, 22]),
            ("Equipos", ["Equipo", "Tipo", "Largo (m)", "Ancho (m)", "Alto (m)", "Descripción"],
             [[e["etiqueta"], TIPOS_EQUIPO[e["tipo"]], *(f(e[k]) or "Falta" for k in ("largo", "ancho", "alto")), partir(e["descripcion"] or "", 28)[0]] for e in esc["equipos"]],
             [22, 24, 18, 18, 16, 37]),
             ("Accesorios deducidos del trazado", ["Punto", "Accesorio"], accesorios, [22, 100]),
             ("Separaciones en planta", ["Entre", "Y", "En el plano (m)", "Medida (m)"], separaciones, [30, 42, 28, 28])]
    return [t for t in todas if t[2] or t[0] in ("Tramos", "Nodos", "Equipos")]


def hojas_tablas(esc):
    """Reparte las tablas en columnas de 135 mm, dos por hoja. Devuelve hojas -> [(x, y, título, cabecera, filas, anchos)]."""
    hojas, x, y = [[]], MARCO[0] + 4, MARCO[3] - 8
    for titulo, cab, filas, anchos in tablas(esc):
        pend, primera = filas, True
        while pend:
            caben = int((y - 14 - MARCO[1]) // 5)
            if caben < 3:
                x, y = x + 140, MARCO[3] - 8
                if x + 135 > COLUMNA:
                    hojas.append([])
                    x = MARCO[0] + 4
                continue
            hojas[-1].append((x, y, titulo if primera else f"{titulo} (sigue)", cab, pend[:caben], anchos))
            y -= 5 * min(caben, len(pend)) + 20
            pend, primera = pend[caben:], False
    return [h for h in hojas if h]


def dibujar_tabla(z, x, y, titulo, cab, filas, anchos):
    z.texto(x, y, titulo, 3, negrita=True)
    y -= 7
    total = sum(anchos)
    for k, fila in enumerate([cab, *filas]):
        cx = x
        for v, a in zip(fila, anchos):
            z.texto(cx + 1, y, v, 2, negrita=k == 0)
            cx += a
        z.polilinea([(x, y - 1.6), (x + total, y - 1.6)], "MIC-CAJETIN" if k == 0 else "MIC-COTAS")
        y -= 5


def generar(esc: dict, rot: dict, destino: Path, formatos: set[str], base: dict | None = None, escala: int | None = None) -> list[Path]:
    """Escribe `destino` con las extensiones pedidas (dxf, pdf)."""
    lim = limites(esc)
    e = elegir_escala(lim, escala)
    u = e / 1000
    centro_papel = ((MARCO[0] + COLUMNA) / 2 + 5, (MARCO[1] + MARCO[3]) / 2 + 5)
    centro = ((lim[0] + lim[2]) / 2, (lim[1] + lim[3]) / 2)
    hojas = hojas_tablas(esc)
    n = 1 + len(hojas)
    salida = []
    if "pdf" in formatos:
        ruta = destino.with_suffix(".pdf")
        c = canvas.Canvas(str(ruta), pagesize=(A3[0] * MM, A3[1] * MM))
        c.setTitle(destino.name); c.setAuthor("")
        papel = LienzoPDF(c)
        c.saveState()
        recorte = c.beginPath()
        recorte.rect(MARCO[0] * MM, MARCO[1] * MM, (COLUMNA - MARCO[0]) * MM, (MARCO[3] - MARCO[1]) * MM)
        c.clipPath(recorte, stroke=0)
        dibujar_planta(LienzoPDF(c, e, (centro_papel[0] - centro[0] / u, centro_papel[1] - centro[1] / u)), esc, u, base)
        c.restoreState()
        marco(papel, "Planta de la instalación", rot, f"1:{e} (A3)", f"1 de {n}")
        leyenda(papel, esc)
        c.showPage()
        for k, h in enumerate(hojas, 2):
            for t in h:
                dibujar_tabla(papel, *t)
            marco(papel, "Tablas de la instalación", rot, "Sin escala", f"{k} de {n}")
            c.showPage()
        c.save()
        salida.append(ruta)
    if "dxf" in formatos:
        doc = nuevo_dxf()
        dibujar_planta(LienzoDXF(doc.modelspace()), esc, u, base)
        for k in range(1, n + 1):
            l = doc.layout("Layout1") if k == 1 else doc.layouts.new(f"Tablas {k - 1}")
            l.page_setup(size=A3, margins=(0, 0, 0, 0), units="mm")
            z = LienzoDXF(l)
            if k == 1:
                medio = ((MARCO[0] + COLUMNA) / 2, (MARCO[1] + MARCO[3]) / 2)
                ancho, alto = COLUMNA - MARCO[0], MARCO[3] - MARCO[1]
                vista = (centro[0] + (medio[0] - centro_papel[0]) * u, centro[1] + (medio[1] - centro_papel[1]) * u)
                l.add_viewport(center=medio, size=(ancho, alto), view_center_point=vista, view_height=alto * u)
                marco(z, "Planta de la instalación", rot, f"1:{e} (A3)", f"1 de {n}")
                leyenda(z, esc)
            else:
                for t in hojas[k - 2]:
                    dibujar_tabla(z, *t)
                marco(z, "Tablas de la instalación", rot, "Sin escala", f"{k} de {n}")
        doc.layouts.rename("Layout1", "Planta")
        doc.set_modelspace_vport(height=(lim[3] - lim[1]) * 1.4 or 10, center=centro)
        ruta = destino.with_suffix(".dxf")
        doc.saveas(ruta)
        salida.append(ruta)
    return salida


def nuevo_dxf():
    doc = ezdxf.new("R2010", setup=["linetypes"])
    doc.units = units.M
    for capa, (color, _, grosor) in CAPAS.items():
        doc.layers.add(capa, color=color, lineweight=int(grosor * 100))
    doc.styles.add("MIC", font="arial.ttf")
    doc.styles.add("MIC-NEGRITA", font="arialbd.ttf")
    est = doc.dimstyles.duplicate_entry("Standard", "MIC")
    est.dxf.dimtxsty = "MIC"
    doc.header["$DIMSTYLE"] = "MIC"
    return doc
