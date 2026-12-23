"""Revisión de la memoria con IA, con respuestas simuladas."""
import json

import httpx
import pytest

TEXTOS = {"objeto": "Se protejen los transformadores de {{IDE-002}}.\nSon dos equipos.",
          "solucion_adoptada": "Se elige agua pulverizada.\nLa red es de acero.\nLa red es de acero."}


def h(apartado, tipo, frase, propuesta, problema="Problema ficticio.", confianza=90):
    return {"apartado": apartado, "tipo": tipo, "frase": frase, "problema": problema, "propuesta": propuesta, "confianza": confianza}


@pytest.fixture
def u(cliente, ejemplo):
    u = f"/proyectos/{ejemplo['id']}"
    assert cliente.put(f"{u}/memoria", json={"textos": TEXTOS}).status_code == 200
    return u


def revisar(cliente, u, ia, *hallazgos):
    ia["texto"] = json.dumps({"hallazgos": hallazgos, "confianza": 85})
    r = cliente.post(f"{u}/memoria/revision")
    assert r.status_code == 200, r.text
    return r.json()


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
    r = cliente.put(f"{u}/memoria", json={"textos": {**r["textos"], "objeto": "Un equipo."}}).json()
    assert r["revision"]["hallazgos"][0]["estado"] == "cambiado" and r["revision"]["al_dia"] is False


def test_auditoria_sin_revision_lo_dice(cliente, u):
    doc = cliente.post(f"{u}/memoria/generar").json()
    a = cliente.post(f"{u}/auditorias", json={"memoria": doc["id"], "otros": []}).json()
    assert any("Revisión con IA" in x for x in a["no_comprobado"])


def test_memoria_vacia_no_se_envia(cliente, u, ia):
    cliente.put(f"{u}/memoria", json={"textos": {}})
    assert cliente.post(f"{u}/memoria/revision").status_code == 422 and not ia["peticiones"]


def test_poca_confianza_pide_revision_manual(cliente, u, ia):
    dudoso = h("solucion_adoptada", "confuso", "Se elige agua pulverizada.", "El sistema elegido es de agua pulverizada.", confianza=79)
    ia["texto"] = json.dumps({"hallazgos": [dudoso, h("objeto", "confuso", "Son dos equipos.", "Los equipos son dos.", confianza=80)], "confianza": 40})
    r = cliente.post(f"{u}/memoria/revision").json()["revision"]
    assert r["poco_segura"] and r["modelo"] == "claude-opus-5-6" and [x["motivos"] for x in r["hallazgos"]] == [["la IA no está segura"], []]
    doc = cliente.post(f"{u}/memoria/generar").json()
    a = cliente.post(f"{u}/auditorias", json={"memoria": doc["id"], "otros": []}).json()
    assert sum("Revisión manual" in i["discrepancia"] for i in a["incidencias"]) == 1 and any("releerla entera" in x for x in a["no_comprobado"])
    assert cliente.post(f"{u}/memoria/revision/2", json={"decision": "aceptado"}).status_code == 200
    assert cliente.post(f"{u}/memoria/revision/1", json={"decision": "aceptado"}).status_code == 422
    assert cliente.post(f"{u}/memoria/revision/1", json={"decision": "aceptado", "comprobado": True}).status_code == 200


@pytest.fixture
def local(monkeypatch):
    """Sustituye Ollama por una respuesta fija."""
    from app.servicios import ia as serv
    x = {"estado": 200, "cuerpo": {"message": {"content": json.dumps({"hallazgos": [], "confianza": 90})}, "done_reason": "stop"}, "peticiones": []}

    def contestar(q):
        x["peticiones"].append(json.loads(q.content))
        if x["estado"] is None:
            raise httpx.ConnectError("no")
        return httpx.Response(x["estado"], json=x["cuerpo"])
    monkeypatch.setattr(serv.ajustes, "ia_local_modelo", "modelo-ficticio")
    monkeypatch.setattr(serv, "_cliente_local", lambda: httpx.Client(base_url="http://local", transport=httpx.MockTransport(contestar)))
    return x


def test_modelo_local_tiene_preferencia(cliente, u, ia, local):
    assert cliente.get("/catalogo").json()["ia"] == {"planos": "claude", "memoria": "local", "confianza_minima": 80}
    r = cliente.post(f"{u}/memoria/revision").json()["revision"]
    assert r["modelo"] == "modelo-ficticio" and not ia["peticiones"]
    q = local["peticiones"][0]
    assert q["options"]["num_ctx"] == 32768 and "hallazgos" in q["format"]["properties"] and "Se protejen" in q["messages"][1]["content"]


@pytest.mark.parametrize("cambio, texto", [({"estado": None}, "Ollama está abierto"), ({"estado": 404}, "no está descargado"),
                                           ({"cuerpo": {"message": {"content": "{"}, "done_reason": "length"}}, "incompleta"),
                                           ({"cuerpo": {"message": {"content": "{}"}, "done_reason": "stop"}}, "formato")])
def test_modelo_local_que_falla_se_explica(cliente, u, local, cambio, texto):
    local.update(cambio)
    r = cliente.post(f"{u}/memoria/revision")
    assert r.status_code == 422 and texto in r.json()["detail"], r.text


def test_memoria_que_no_cabe_no_se_recorta(cliente, u, local):
    largo = "Texto largo. " * 1400
    assert cliente.put(f"{u}/memoria", json={"textos": dict.fromkeys(("objeto", "antecedentes", "bases_diseno", "solucion_adoptada", "resultados_calculo"), largo)}).status_code == 200
    r = cliente.post(f"{u}/memoria/revision")
    assert r.status_code == 422 and "demasiado largo" in r.json()["detail"] and not local["peticiones"]
