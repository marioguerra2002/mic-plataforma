"""Modelo 3D generado con los datos del proyecto: STEP (sólidos), GLB (visores web) y DXF 3D (AutoCAD).

Los tubos se modelan macizos, con su diámetro exterior: sirve para ver recorridos y espacio ocupado, no para fabricar.
"""
import math
from pathlib import Path

from ezdxf.math import UCS, Vec3
from ezdxf.render import forms

from ..motor import mic_core as m
from .plano import con_medidas, nuevo_dxf

COLORES = {"suelo": (0.80, 0.82, 0.84), "tubo": (0.70, 0.13, 0.11), "nodo": (0.55, 0.10, 0.09), "boquilla": (0.85, 0.65, 0.20),
           "transformador": (0.42, 0.50, 0.56), "bomba": (0.16, 0.38, 0.68), "deposito": (0.45, 0.65, 0.80), "obstaculo": (0.62, 0.60, 0.56)}
CAPA = {"suelo": "MIC-RECINTO", "tubo": "MIC-TUBERIA", "nodo": "MIC-NODOS", "boquilla": "MIC-NODOS", "transformador": "MIC-EQUIPOS",
        "bomba": "MIC-EQUIPOS", "deposito": "MIC-EQUIPOS", "obstaculo": "MIC-OBSTACULOS"}
SUELO = 0.05


def direccion(n):
    g, i = math.radians(n["giro"]), math.radians(n["inclinacion"])
    return math.cos(i) * math.cos(g), math.cos(i) * math.sin(g), math.sin(i)


def piezas(esc: dict) -> list[dict]:
    """Descripción de cada pieza, en metros. La comparten todos los formatos."""
    out = []
    r = esc["recinto"]
    if r["largo"] and r["ancho"]:
        out.append({"nombre": "Suelo del recinto", "clase": "suelo", "forma": "caja", "centro": (r["largo"] / 2, r["ancho"] / 2, -SUELO),
                    "medidas": (r["largo"], r["ancho"], SUELO), "giro": 0})
    for e in esc["equipos"]:
        if not con_medidas(e):
            continue
        if e["tipo"] == "deposito":
            out.append({"nombre": e["etiqueta"], "clase": "deposito", "forma": "cilindro", "a": (e["x"], e["y"], e["z"]),
                        "b": (e["x"], e["y"], e["z"] + e["alto"]), "r": e["largo"] / 2})
        else:
            out.append({"nombre": e["etiqueta"], "clase": e["tipo"], "forma": "caja", "centro": (e["x"], e["y"], e["z"]),
                        "medidas": (e["largo"], e["ancho"], e["alto"]), "giro": e["giro"]})
    nodos = {n["id"]: n for n in esc["nodos"]}
    radio = {}
    for t in esc["tramos"]:
        rt = t["exterior"] / 2000
        for k in ("desde", "hasta"):
            radio[t[k]] = max(rt, radio.get(t[k], 0))
        a, b = (tuple(nodos[t[k]][c] for c in "xyz") for k in ("desde", "hasta"))
        out.append({"nombre": f"{t['etiqueta']} DN{t['dn']}", "clase": "tubo", "forma": "cilindro", "a": a, "b": b, "r": rt})
    for n in esc["nodos"]:
        p, rn = (n["x"], n["y"], n["z"]), radio.get(n["id"], 0.02)
        if n["tipo"] == "boquilla":
            d = direccion(n)
            out.append({"nombre": n["etiqueta"], "clase": "boquilla", "forma": "cono", "a": p, "b": tuple(c + 0.12 * v for c, v in zip(p, d)),
                        "r": rn * 1.15, "r2": max(rn * 1.8, 0.035)})
        out.append({"nombre": f"{n['etiqueta']} (unión)" if n["tipo"] == "boquilla" else n["etiqueta"], "clase": "nodo", "forma": "esfera", "a": p,
                    "r": rn * (1.6 if n["tipo"] in ("valvula", "suministro") else 1.0)})
    if not out:
        raise m.ErrorMIC("No hay nada que modelar: faltan las medidas del recinto y no hay tuberías ni equipos.")
    return out


# ---------- STEP y GLB ----------

def _solido(p):
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCone, BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakeSphere
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt

    def pnt(v):
        return gp_Pnt(*(c * 1000 for c in v))
    if p["forma"] == "caja":
        g, (l, a, h), (cx, cy, cz) = math.radians(p["giro"]), p["medidas"], p["centro"]
        co, si = math.cos(g), math.sin(g)
        esquina = (cx - l / 2 * co + a / 2 * si, cy - l / 2 * si - a / 2 * co, cz)
        return BRepPrimAPI_MakeBox(gp_Ax2(pnt(esquina), gp_Dir(0, 0, 1), gp_Dir(co, si, 0)), l * 1000, a * 1000, h * 1000).Shape()
    if p["forma"] == "esfera":
        return BRepPrimAPI_MakeSphere(pnt(p["a"]), p["r"] * 1000).Shape()
    d = [b - a for a, b in zip(p["a"], p["b"])]
    largo = math.hypot(*d) * 1000
    eje = gp_Ax2(pnt(p["a"]), gp_Dir(*d))
    if p["forma"] == "cono":
        return BRepPrimAPI_MakeCone(eje, p["r"] * 1000, p["r2"] * 1000, largo).Shape()
    return BRepPrimAPI_MakeCylinder(eje, p["r"] * 1000, largo).Shape()


def _documento_occ(lista):
    from OCP.Quantity import Quantity_Color, Quantity_TOC_sRGB
    from OCP.TCollection import TCollection_ExtendedString
    from OCP.TDataStd import TDataStd_Name
    from OCP.TDocStd import TDocStd_Document
    from OCP.XCAFDoc import XCAFDoc_ColorGen, XCAFDoc_ColorSurf, XCAFDoc_DocumentTool

    doc = TDocStd_Document(TCollection_ExtendedString("XmlXCAF"))
    XCAFDoc_DocumentTool.SetLengthUnit_s(doc, 0.001)
    formas, colores = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main()), XCAFDoc_DocumentTool.ColorTool_s(doc.Main())
    solidos = []
    for p in lista:
        s = _solido(p)
        solidos.append(s)
        et = formas.AddShape(s, False)
        TDataStd_Name.Set_s(et, TCollection_ExtendedString(p["nombre"], True))
        c = Quantity_Color(*COLORES[p["clase"]], Quantity_TOC_sRGB)
        colores.SetColor(et, c, XCAFDoc_ColorGen)
        colores.SetColor(et, c, XCAFDoc_ColorSurf)
    formas.UpdateAssemblies()
    return doc, solidos


def escribir_step(lista, ruta: Path):
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.STEPCAFControl import STEPCAFControl_Writer

    doc, _ = _documento_occ(lista)
    w = STEPCAFControl_Writer()
    w.SetNameMode(True)
    w.SetColorMode(True)
    if not w.Transfer(doc) or w.Write(str(ruta)) != IFSelect_RetDone:
        raise m.ErrorMIC("No se ha podido escribir el archivo STEP.")


def escribir_glb(lista, ruta: Path):
    from OCP.collections import IndexedDataMap_TCollection_AsciiString_TCollection_AsciiString as Metadatos
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.Message import Message_ProgressRange
    from OCP.RWGltf import RWGltf_CafWriter
    from OCP.RWMesh import RWMesh_CoordinateSystem_Zup
    from OCP.TCollection import TCollection_AsciiString

    doc, solidos = _documento_occ(lista)
    for s in solidos:
        BRepMesh_IncrementalMesh(s, 1.0, False, 0.35, True)
    w = RWGltf_CafWriter(TCollection_AsciiString(str(ruta)), True)
    ejes = w.ChangeCoordinateSystemConverter()  # glTF usa metros y el eje Y hacia arriba
    ejes.SetInputLengthUnit(0.001)
    ejes.SetInputCoordinateSystem(RWMesh_CoordinateSystem_Zup)
    if not w.Perform(doc, Metadatos(), Message_ProgressRange()):
        raise m.ErrorMIC("No se ha podido escribir el archivo GLB.")


# ---------- DXF 3D ----------

def escribir_dxf(lista, ruta: Path):
    doc = nuevo_dxf()
    esp = doc.modelspace()
    for p in lista:
        if p["forma"] == "caja":
            malla = forms.cube(center=False).translate(-0.5, -0.5, 0).scale(*p["medidas"]).rotate_z(math.radians(p["giro"])).translate(*p["centro"])
        elif p["forma"] == "esfera":
            malla = forms.sphere(12, 6, p["r"]).translate(*p["a"])
        else:
            malla = _tronco(p)
        malla.render_polyface(esp, dxfattribs={"layer": CAPA[p["clase"]]})
        if p["clase"] == "tubo":
            esp.add_line(p["a"], p["b"], dxfattribs={"layer": "MIC-EJES"})
    doc.layers.add("MIC-EJES", color=4)
    doc.saveas(ruta)


def _tronco(p):
    """Cilindro o cono entre dos puntos."""
    a, b = Vec3(p["a"]), Vec3(p["b"])
    z = (b - a).normalize()
    x = z.cross((0, 0, 1) if abs(z.z) < 0.9 else (1, 0, 0)).normalize()
    malla = forms.cylinder(16, p["r"], p.get("r2", p["r"]), (0, 0, (b - a).magnitude))
    return malla.transform(UCS(origin=a, ux=x, uz=z).matrix)


def generar(esc: dict, destino: Path, formatos: set[str]) -> list[Path]:
    lista = piezas(esc)
    salida = []
    for ext, f in (("step", escribir_step), ("glb", escribir_glb), ("dxf", escribir_dxf)):
        if ext in formatos:
            ruta = destino.with_suffix(f".{ext}")
            f(lista, ruta)
            salida.append(ruta)
    return salida
