"""Revisión de la memoria con IA, con respuestas simuladas."""
import json
import math
import time

import httpx
import pytest
from conftest import poner_textos

TEXTOS = {"objeto": "Se protejen los transformadores de {{IDE-002}}.\nSon dos equipos.",
          "solucion_adoptada": "Se elige agua pulverizada.\nLa red es de acero.\nLa red es de acero."}


def h(apartado, tipo, frase, propuesta, problema="Problema ficticio.", confianza=90):
    return {"apartado": apartado, "tipo": tipo, "frase": frase, "problema": problema, "propuesta": propuesta, "confianza": confianza}


@pytest.fixture
def u(cliente, ejemplo):
    u = f"/proyectos/{ejemplo['id']}"
    assert poner_textos(cliente, u, TEXTOS).status_code == 200
    return u


def lanzar(cliente, u):
    """Pide la revisión y espera a que acabe, como la web."""
    r = cliente.post(f"{u}/memoria/revision")
    assert r.status_code == 202, r.text
    for _ in range(200):
        x = cliente.get(f"{u}/memoria").json()
        if x["revisando"] is None:
            return x
        time.sleep(0.05)
    raise AssertionError("la revisión no termina")


def revisar(cliente, u, ia, *hallazgos):
    ia["texto"] = json.dumps({"hallazgos": hallazgos, "confianza": 85})
    x = lanzar(cliente, u)
    assert x["fallo_revision"] is None
    return x


ORTOGRAFIA = h("objeto", "ortografia", "Se protejen los transformadores de {{IDE-002}}.", "Se protegen los transformadores de {{IDE-002}}.")


def test_desactivada_sin_clave(cliente, u):
    r = cliente.post(f"{u}/memoria/revision")
    assert r.status_code == 422 and "desactivada" in r.json()["detail"] and cliente.get(f"{u}/memoria").json()["revision"] is None


def test_solo_ofrece_correcciones_seguras(cliente, u, ia):
    r = revisar(cliente, u, ia, ORTOGRAFIA,
                h("objeto", "contradiccion", "Son dos equipos.", "Son tres equipos."),
                h("objeto", "confuso", "Son dos  equipos.", "Son dos equipos de 5 m."),
                h("solucion_adoptada", "incompleto", "Se elige agua pulverizada.", "Se elige agua pulverizada, que cumple la normativa vigente."),
                h("solucion_adoptada", "ajeno", "La red es de acero.", "La red es de tubo."),
                h("objeto", "confuso", "Frase que no existe.", "Otra."), h("inventado", "confuso", "Son dos equipos.", None))
    assert r["textos"] == TEXTOS  # revisar no cambia nada
    x = r["revision"]["hallazgos"]
    assert len(x) == 5 and x[0]["propuesta"] and [y["propuesta"] for y in x[1:]] == [None, None, x[3]["propuesta"], None]
    assert x[2]["frase"] == "Son dos equipos."
    pregunta = ia["peticiones"][0]["messages"][0]["content"][0]["text"]
    ficha = {d["id"]: d for d in cliente.get(f"{u}/ficha").json()["datos"]}
    assert "Se protejen" in pregunta and str(ficha["IDE-002"]["valor"]) not in pregunta and str(ficha["IDE-003"]["valor"]) not in pregunta


def test_aceptar_descartar_y_auditoria(cliente, u, ia):
    revisar(cliente, u, ia, ORTOGRAFIA, h("objeto", "contradiccion", "Son dos equipos.", None, "En otra parte se habla de uno."),
            h("solucion_adoptada", "incompleto", "Se elige agua pulverizada.", None))
    r = cliente.post(f"{u}/memoria/revision/1", json={"decision": "aceptado"})  # cita el titular, que es un dato crítico
    assert r.status_code == 422 and "dato crítico" in r.json()["detail"]
    r = cliente.post(f"{u}/memoria/revision/1", json={"decision": "aceptado", "comprobado": True}).json()
    assert r["textos"]["objeto"].startswith("Se protegen") and r["revision"]["al_dia"] and r["revision"]["hallazgos"][0]["estado"] == "aceptado"
    assert cliente.post(f"{u}/memoria/revision/1", json={"decision": "aceptado"}).status_code == 422
    assert cliente.post(f"{u}/memoria/revision/2", json={"decision": "aceptado"}).status_code == 422
    assert cliente.post(f"{u}/memoria/revision/99", json={"decision": "descartado"}).status_code == 422
    cliente.post(f"{u}/memoria/revision/3", json={"decision": "descartado"})
    doc = cliente.post(f"{u}/memoria/generar").json()
    a = cliente.post(f"{u}/auditorias", json={"memoria": doc["id"], "otros": []}).json()
    suyas = [i for i in a["incidencias"] if i["codigo"] == "revision_ia"]
    assert len(suyas) == 1 and "En otra parte" in suyas[0]["discrepancia"] and suyas[0]["criticidad"] == "leve"
    assert any("3 hallazgos, 1 sin resolver" in x for x in a["comprobado"])
    # Lo descartado no vuelve a salir; lo que se corrige a mano deja de estar pendiente.
    r = revisar(cliente, u, ia, h("solucion_adoptada", "incompleto", "Se elige agua pulverizada.", None), h("objeto", "contradiccion", "Son dos equipos.", None))
    assert [x["estado"] for x in r["revision"]["hallazgos"]] == ["pendiente", "descartado"]
    r = poner_textos(cliente, u, {**r["textos"], "objeto": "Un equipo."}).json()
    assert r["revision"]["hallazgos"][0]["estado"] == "cambiado" and r["revision"]["al_dia"] is False


def test_auditoria_sin_revision_lo_dice(cliente, u):
    doc = cliente.post(f"{u}/memoria/generar").json()
    a = cliente.post(f"{u}/auditorias", json={"memoria": doc["id"], "otros": []}).json()
    assert any("Revisión con IA" in x for x in a["no_comprobado"])


def test_memoria_vacia_no_se_envia(cliente, u, ia):
    poner_textos(cliente, u, {})
    assert cliente.post(f"{u}/memoria/revision").status_code == 422 and not ia["peticiones"]


def test_poca_confianza_pide_revision_manual(cliente, u, ia):
    dudoso = h("solucion_adoptada", "confuso", "Se elige agua pulverizada.", "El sistema elegido es de agua pulverizada.", confianza=79)
    ia["texto"] = json.dumps({"hallazgos": [dudoso, h("objeto", "confuso", "Son dos equipos.", "Los equipos son dos.", confianza=80)], "confianza": 40})
    r = lanzar(cliente, u)["revision"]
    assert r["poco_segura"] and r["modelo"] == "claude-opus-5-6" and [x["motivos"] for x in r["hallazgos"]] == [["la IA no está segura"], []]
    doc = cliente.post(f"{u}/memoria/generar").json()
    a = cliente.post(f"{u}/auditorias", json={"memoria": doc["id"], "otros": []}).json()
    assert sum("Revisión manual" in i["discrepancia"] for i in a["incidencias"]) == 1 and any("releerla entera" in x for x in a["no_comprobado"])
    assert cliente.post(f"{u}/memoria/revision/2", json={"decision": "aceptado"}).status_code == 200
    assert cliente.post(f"{u}/memoria/revision/1", json={"decision": "aceptado"}).status_code == 422
    assert cliente.post(f"{u}/memoria/revision/1", json={"decision": "aceptado", "comprobado": True}).status_code == 200


def veredicto(tipo="ninguno", problema="", propuesta=None):
    return {"analisis": "a", "tipo": tipo, "problema": problema, "propuesta": propuesta, "confianza": 100}


@pytest.fixture
def local(monkeypatch):
    """Sustituye Ollama. Contesta «ninguno» a todas las frases que se le piden, salvo a las que estén en `dice`."""
    from app.servicios import ia as serv
    x = {"estado": 200, "error": None, "fin": "stop", "contenido": None, "dice": {}, "probabilidad": 1.0, "peticiones": [], "maximo": 99, "espera": 0}

    def contestar(q):
        d = json.loads(q.content)
        x["peticiones"].append(d)
        time.sleep(x["espera"])
        if x["estado"] is None:
            raise httpx.ConnectError("no")
        if x["estado"] != 200:
            return httpx.Response(x["estado"], json={"error": x["error"]})
        pedidas = d["format"]["required"]
        if len(pedidas) > x["maximo"]:
            return httpx.Response(400, json={"error": "the input length exceeds the context length"})
        tipos = d["format"]["properties"][pedidas[0]]["properties"]["tipo"]["enum"]
        frases = {n: f for a in json.loads(d["messages"][1]["content"].split("<memoria>")[1].removesuffix("</memoria>")) for n, f in a["frases"].items()}
        v = {n: next((y for y in x["dice"].get(frases[n], []) if y["tipo"] in tipos), veredicto()) for n in pedidas}
        trozos = [t for n in pedidas for t in ('{"', "tipo", '":', ' "', v[n]["tipo"], '"}')]
        lp = [{"token": t, "logprob": math.log(x["probabilidad"])} for t in trozos]
        return httpx.Response(200, json={"message": {"content": x["contenido"] or json.dumps(v)}, "done_reason": x["fin"], "logprobs": lp})
    monkeypatch.setattr(serv.ajustes, "ia_local_modelo", "gemma4:26b")
    monkeypatch.setattr(serv, "_cliente_local", lambda: httpx.Client(base_url="http://local", transport=httpx.MockTransport(contestar)))
    return x


DICE = {"Se protejen los transformadores de {{IDE-002}}.": [veredicto("ortografia", "Es «protegen».", "Se protegen los transformadores de {{IDE-002}}.")],
        "Son dos equipos.": [veredicto("confuso", "No se sabe cuáles.", "Los equipos son dos."), veredicto("contradiccion", "La ficha dice uno.", "Son tres equipos.")],
        "Se elige agua pulverizada.": [veredicto("incompleto", "No dice por qué.", "Se elige agua pulverizada por eso."), veredicto("ajeno", "Habla de otra cosa.", "Se elige otra agua.")]}


def test_modelo_local_lee_dos_veces_y_usa_el_acierto_medido(cliente, u, ia, local, ejemplo):
    assert cliente.get("/catalogo").json()["ia"] == {"planos": "claude", "memoria": "local", "confianza_minima": 80}
    local["dice"] = DICE
    x = lanzar(cliente, u)
    r = x["revision"]
    assert x["textos"] == TEXTOS and r["modelo"] == "gemma4:26b" and r["partes"] == 1 and r["confianza"] is None and not ia["peticiones"]
    assert [(h["tipo"], h["confianza"], bool(h["propuesta"]), h["motivos"]) for h in r["hallazgos"]] == [
        ("Ortografía", 98, True, ["la frase usa un dato crítico"]), ("Frase confusa", 89, True, []),
        ("Explicación incompleta", 62, True, ["la IA no está segura"]), ("Contradicción", 99, False, []),  # cambiaba una cantidad
        ("No encaja con el proyecto", 71, True, ["la IA no está segura"])]
    red, coh = local["peticiones"]
    assert red["options"] == {"num_ctx": 8192, "num_predict": 4500, "temperature": 0.2} and red["think"] is False and red["truncate"] is False
    assert "<ficha>" not in red["messages"][1]["content"] and "dato reservado" in coh["messages"][1]["content"]
    ficha = {d["id"]: d for d in cliente.get(f"{u}/ficha").json()["datos"]}
    assert str(ficha["IDE-002"]["valor"]) not in coh["messages"][1]["content"]
    doc = cliente.post(f"{u}/memoria/generar").json()
    a = cliente.post(f"{u}/auditorias", json={"memoria": doc["id"], "otros": []}).json()
    assert any("1 o 2 de cada 10" in t for t in a["no_comprobado"])


def test_modelo_local_poco_probable_o_sin_medir_pide_comprobar(cliente, u, local, monkeypatch):
    from app.servicios import ia as serv
    local.update(dice=DICE, probabilidad=0.5)
    assert {h["confianza"] for h in lanzar(cliente, u)["revision"]["hallazgos"]} == {50}
    monkeypatch.setattr(serv.ajustes, "ia_local_modelo", "otro")
    assert all(h["confianza"] is None and "la IA no está segura" in h["motivos"] for h in lanzar(cliente, u)["revision"]["hallazgos"])


@pytest.mark.parametrize("cambio, texto", [({"estado": None}, "Ollama está abierto"), ({"estado": 404}, "no está descargado"), ({"estado": 500}, "error 500"),
                                           ({"fin": "load"}, "incompleta"), ({"contenido": "{}"}, "formato"), ({"maximo": 0}, "demasiado largas"),
                                           ({"fin": "length"}, "demasiado largas")])
def test_modelo_local_que_falla_se_explica(cliente, u, local, cambio, texto):
    local.update(cambio)
    x = lanzar(cliente, u)
    assert texto in x["fallo_revision"] and x["revision"] is None
    local.update(estado=200, fin="stop", contenido=None, maximo=99)
    assert lanzar(cliente, u)["fallo_revision"] is None


def test_memoria_larga_se_lee_por_partes(cliente, u, local):
    largo = "\n".join(f"- La zona {{{{GEO-00{k % 3 + 2}}}}} queda descrita {'muy ' * k}bien." for k in range(60))
    assert poner_textos(cliente, u, {"objeto": largo, "antecedentes": "Se protejen."}).json()["lectura_local"] == {"segundos": 244, "partes": 3}
    local["dice"] = {"Se protejen.": [veredicto("ortografia", "Falta.", "Se protegen.")]}
    x = lanzar(cliente, u)
    assert x["revision"]["partes"] == 3 and len(x["revision"]["hallazgos"]) == 1 and len(local["peticiones"]) == 6
    pedidas = [n for q in local["peticiones"][:3] for n in q["format"]["required"]]
    assert pedidas == [str(n) for n in range(1, 62)]  # ninguna se queda sin leer
    local.update(maximo=12)  # si no cabe, se divide más
    assert lanzar(cliente, u)["revision"]["partes"] == 6


def test_revision_en_marcha(cliente, u, local):
    local["espera"] = 0.4
    x = cliente.post(f"{u}/memoria/revision").json()
    assert x["revisando"]["total"] == 2 and "ya se está revisando" in cliente.post(f"{u}/memoria/revision").json()["detail"]
    assert poner_textos(cliente, u, {**TEXTOS, "objeto": "Otro texto."}).status_code == 200  # se puede seguir escribiendo
    while (x := cliente.get(f"{u}/memoria").json())["revisando"]:
        time.sleep(0.05)
    assert x["textos"]["objeto"] == "Otro texto." and x["revision"]["al_dia"] is False
