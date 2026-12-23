"""Lee el plano recibido (DXF, o DWG convertido) y lo reduce a líneas y textos en metros para verlo de fondo."""
import math
from pathlib import Path

from ezdxf import recover
from ezdxf.disassemble import recursive_decompose
from ezdxf.lldxf.const import DXFError
from ezdxf.path import make_path

from ..motor import mic_core as m
from . import conversor

UNIDADES = {"mm": 0.001, "cm": 0.01, "m": 1.0}
INSUNITS = {4: 0.001, 5: 0.01, 6: 1.0, 1: 0.0254, 2: 0.3048}
MAX_PUNTOS = 200_000


def leer(ruta: Path, unidad: str | None, tmp: Path) -> dict:
    if ruta.suffix.lower() == ".dwg":
        dxf = tmp / "base.dxf"
        dxf.write_bytes(conversor.dwg_a_dxf(ruta.read_bytes()))
        ruta = dxf
    try:
        doc, _ = recover.readfile(ruta)
    except (OSError, DXFError) as e:
        raise m.ErrorMIC("El archivo no es un DXF válido.") from e
    k = UNIDADES.get(unidad) or INSUNITS.get(doc.header.get("$INSUNITS", 0))
    if not k:
        raise m.ErrorMIC("El plano no dice en qué unidad está dibujado. Indicar si son milímetros, centímetros o metros.")
    lineas, textos, puntos, omitidas = [], [], 0, 0
    apagadas = {c.dxf.name for c in doc.layers if c.is_off() or c.is_frozen()}
    for e in recursive_decompose(doc.modelspace()):
        if e.dxf.get("layer", "0") in apagadas or e.dxf.get("invisible", 0):
            continue
        tipo = e.dxftype()
        try:
            if tipo in ("TEXT", "ATTRIB", "MTEXT"):
                s = e.plain_text() if tipo != "MTEXT" else e.plain_text().replace("\n", " ")
                h = e.dxf.char_height if tipo == "MTEXT" else e.dxf.height
                if s.strip():
                    x, y, _z = e.dxf.insert
                    textos.append({"x": round(x * k, 3), "y": round(y * k, 3), "s": s[:200], "h": round(h * k, 3), "g": round(e.dxf.get("rotation", 0), 1)})
                continue
            pts = [(round(v.x * k, 3), round(v.y * k, 3)) for sub in make_path(e).sub_paths() for v in sub.flattening(0.01 / k)]
        except (TypeError, ValueError, AttributeError, DXFError):
            omitidas += 1
            continue
        limpio = [q for i, q in enumerate(pts) if i == 0 or q != pts[i - 1]]
        if len(limpio) < 2 or not all(math.isfinite(c) for q in limpio for c in q):
            continue
        puntos += len(limpio)
        if puntos > MAX_PUNTOS:
            raise m.ErrorMIC("El plano es demasiado grande para verlo de fondo. Dejar solo la zona del proyecto y subirlo de nuevo.")
        lineas.append(limpio)
    if not lineas:
        raise m.ErrorMIC("El plano no tiene líneas que mostrar en el espacio modelo.")
    xs, ys = [q[0] for l in lineas for q in l], [q[1] for l in lineas for q in l]
    # Muchos planos usan coordenadas de terreno enormes: se lleva la esquina inferior izquierda al origen.
    x0, y0 = min(xs), min(ys)
    return {"polilineas": [[(round(x - x0, 3), round(y - y0, 3)) for x, y in l] for l in lineas],
            "textos": [{**t, "x": round(t["x"] - x0, 3), "y": round(t["y"] - y0, 3)} for t in textos],
            "ancho": round(max(xs) - x0, 3), "alto": round(max(ys) - y0, 3), "omitidas": omitidas}


def colocar(geo: dict, dx: float, dy: float, escala: float) -> dict:
    """Aplica el desplazamiento y la escala que se han ajustado en el editor."""
    return {"polilineas": [[(x * escala + dx, y * escala + dy) for x, y in l] for l in geo["polilineas"]],
            "textos": [{**t, "x": t["x"] * escala + dx, "y": t["y"] * escala + dy, "h": t["h"] * escala} for t in geo["textos"]]}
