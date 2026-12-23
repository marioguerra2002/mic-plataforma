"""Modo visita: qué se apunta en la instalación y cómo pasa a la ficha maestra.

La lista es provisional: sale del manual (págs. 4, 10 y 13), no de una hoja de visita real del despacho.
"""
from ..modelos import Proyecto
from ..motor import REGLAS
from ..motor import mic_core as m
from . import fichas

SECCIONES = [
    {"id": "existente", "titulo": "Qué hay", "campos": ["PCI-013", "PCI-014", "DOC-004"]},
    {"id": "recinto", "titulo": "Recinto", "campos": ["GEO-003", "GEO-004", "GEO-005", "GEO-002", "GEO-007"]},
    {"id": "transformadores", "titulo": "Transformador", "campos": [c["id"] for c in REGLAS["catalogo"] if c.get("repetible")]},
    {"id": "bombeo", "titulo": "Bomba y depósito", "campos": ["PCI-020", "PCI-023", "PCI-024", "PCI-021", "PCI-022", "PCI-030", "PCI-031", "GEO-008"]},
    {"id": "recorrido", "titulo": "Recorrido", "campos": ["GEO-001", "GEO-006"]},
]


def guardar(p: Proyecto, e) -> dict:
    if bool(e.codigo) == bool(e.nuevo):
        raise m.ErrorMIC("Indicar un dato de la lista o uno nuevo.")
    f = fichas.leer(p)
    d = {}
    if e.nuevo:
        codigo, _ = fichas.codigo_nuevo(p, e.nuevo.grupo, e.nuevo.parametro)
        d = {"parametro": e.nuevo.parametro, "grupo": e.nuevo.grupo}
    else:
        codigo = e.codigo
        if codigo not in f["datos"] and m.separar_id(codigo)[0] not in REGLAS["campos"]:
            raise m.ErrorMIC(f"El dato {codigo} no existe.")
        if m.separar_id(codigo)[0] not in REGLAS["campos"]:
            d = {k: f["datos"][codigo][k] for k in ("parametro", "grupo")}
    viejo = f["datos"].get(codigo)
    fecha = e.visita.fecha.isoformat()
    if m.vacio(e.valor):
        if not e.observaciones:
            raise m.ErrorMIC("Explica por qué no se ha podido medir.")
        if m.hay_valor(viejo):
            raise m.ErrorMIC(f"{codigo} ya tiene un valor. Si está mal, corrígelo en la ficha maestra.")
        fichas.aplicar_cambios(p, {"motivo": "Visita", "datos": [{**d, "id": codigo, "estado": "PENDIENTE", "unidad": e.unidad, "fecha": fecha,
                                                                  "observaciones": f"Visita del {m.fecha_es(fecha)}: {e.observaciones}"}]})
        return {"codigo": codigo, "contradiccion": False}
    if e.estado == "MEDIDO" and not e.visita.instrumento:
        raise m.ErrorMIC("Indica con qué instrumento se ha medido.")
    # La visita queda registrada como una fuente más, una por día y técnico.
    fuente, fuentes = fichas.fuente(f, f"Visita del {m.fecha_es(fecha)}, {e.visita.tecnico}", "Visita", e.visita.fecha, "Carpeta 02_Inspeccion")
    d |= {"id": codigo, "valor": e.valor, "unidad": e.unidad, "estado": e.estado, "fuente": fuente, "fecha": fecha, "observaciones": e.observaciones or None,
          "origen": f"Medido con {e.visita.instrumento}" if e.estado == "MEDIDO" else "Leído en la instalación"}
    if m.hay_valor(viejo) and viejo["fuente"] == fuente:  # el mismo técnico corrige lo que acaba de apuntar
        d |= {"motivo": "Corrección durante la visita", "decidido_por": e.visita.tecnico}
    fichas.aplicar_cambios(p, {"motivo": "Visita", "fuentes": fuentes, "datos": [d]})
    abierta = any(x.dato == codigo and x.estado != "CERRADA" for x in p.discrepancias)
    return {"codigo": codigo, "contradiccion": abierta}
