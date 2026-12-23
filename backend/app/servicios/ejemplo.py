"""Proyecto ficticio con el que se probaron las skills. Ningún valor es real ni sirve de referencia técnica."""
import json
import uuid
from pathlib import Path

from sqlalchemy.orm import Session

from ..esquemas import EquipoE, NodoE, TramoE
from ..modelos import Proyecto
from . import fichas, red

CARPETA = Path(__file__).parents[2] / "ejemplo"
CODIGO = "MIC-26-901"


def _json(nombre):
    return json.loads((CARPETA / nombre).read_text(encoding="utf-8"))


def _red():
    nodos, tramos = [], []

    def nodo(etiqueta, tipo, x, y, z, giro=0.0, inclinacion=0.0):
        nodos.append(NodoE(id=uuid.uuid4(), etiqueta=etiqueta, tipo=tipo, x=x, y=y, z=z, giro=giro, inclinacion=inclinacion))
        return nodos[-1]

    def tramo(a, b, dn):
        tramos.append(TramoE(id=uuid.uuid4(), etiqueta=f"T-{len(tramos) + 1:02d}", desde=a.id, hasta=b.id, dn=dn, material="Acero"))

    sum_, val = nodo("S-01", "suministro", 0.8, 0.6, 0.5), nodo("VA-01", "valvula", 1.6, 0.6, 0.5)
    pie = nodo("N-01", "union", 2.4, 0.6, 0.5)
    alto = nodo("N-02", "union", 2.4, 0.6, 3.2)
    tramo(sum_, val, 100); tramo(val, pie, 100); tramo(pie, alto, 100)
    colector, k = alto, 2
    for cx in (3.6, 8.6):  # un anillo de boquillas alrededor de cada transformador
        k += 1
        ramal = nodo(f"N-{k:02d}", "union", cx, 0.6, 3.2)
        tramo(colector, ramal, 80)
        colector, previo, primero = ramal, None, None
        for x, y, giro in ((cx, 2.4, 90), (cx + 1.7, 2.4, 120), (cx + 1.7, 4, 180), (cx + 1.7, 5.6, 240), (cx, 5.6, 270), (cx - 1.7, 5.6, 300),
                           (cx - 1.7, 4, 0), (cx - 1.7, 2.4, 60)):
            b = nodo(f"B-{sum(n.tipo == 'boquilla' for n in nodos) + 1:02d}", "boquilla", x, y, 3.2, giro, -35)
            tramo(previo or ramal, b, 50)
            primero, previo = primero or b, b
        tramo(previo, primero, 50)
    equipos = [EquipoE(id=uuid.uuid4(), etiqueta="TR-1", tipo="transformador", referencia="T1", x=3.6, y=4),
               EquipoE(id=uuid.uuid4(), etiqueta="TR-2", tipo="transformador", referencia="T2", x=8.6, y=4)]
    return nodos, tramos, equipos


def crear(s: Session) -> Proyecto:
    p = fichas.nuevo_proyecto(s, CODIGO, "Proyecto de ejemplo (ficticio)")
    fichas.aplicar_cambios(p, _json("01_datos.json"))
    p.etapa, p.textos = 4, _json("textos.json")
    s.flush()
    red.reemplazar(s, p, *_red())
    return p
