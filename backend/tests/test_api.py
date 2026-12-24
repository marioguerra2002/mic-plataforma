import io
import zipfile

import ezdxf
import openpyxl
import pytest
from conftest import poner_textos
from pypdf import PdfReader


def datos(ficha):
    return {d["id"]: d for d in ficha["datos"]}


def completar_y_aprobar(cliente, u, cambios):
    r = cliente.post(f"{u}/ficha/cambios", json=cambios)
    assert r.status_code == 200, r.text
    r = cliente.post(f"{u}/ficha/aprobar", json={"nombre": "Técnico Ficticio", "fecha": "2026-12-19"})
    assert r.status_code == 200, r.text
    return r.json()


def bajar(cliente, u, d):
    r = cliente.get(f"{u}/documentos/{d['id']}")
    assert r.status_code == 200
    return r.content


# ---------- proyectos ----------

def test_codigo_incorrecto_o_repetido(cliente, ejemplo):
    assert cliente.post("/proyectos", json={"codigo": "26-1", "nombre": "x"}).status_code == 422
    assert cliente.post("/proyectos", json={"codigo": "MIC-26-901", "nombre": "x"}).status_code == 409


def test_borrar_exige_el_codigo(cliente, ejemplo):
    assert cliente.delete(f"/proyectos/{ejemplo['id']}", params={"codigo": "otro"}).status_code == 409
    assert cliente.get(f"/proyectos/{ejemplo['id']}").status_code == 200


# ---------- ficha ----------

def test_ficha_convierte_unidades_y_registra_contradicciones(cliente, ejemplo):
    f = cliente.get(f"/proyectos/{ejemplo['id']}/ficha").json()
    d = datos(f)
    assert d["PCI-021"]["valor"] == 2000 and "120 m³/h" in d["PCI-021"]["observaciones"]
    assert d["PCI-003"]["estado"] == "POR VALIDAR"
    assert f["discrepancias"][0]["valor_a"] == 1000 and f["discrepancias"][0]["valor_b"] == 1250
    assert d["PCI-030"]["estado"] == "PENDIENTE"


def test_no_se_aprueba_con_criticos(cliente, ejemplo):
    r = cliente.post(f"/proyectos/{ejemplo['id']}/ficha/aprobar", json={"nombre": "Alguien", "fecha": "2026-12-19"})
    assert r.status_code == 422 and "críticos" in r.json()["detail"]


def test_un_error_no_guarda_nada(cliente, ejemplo):
    u = f"/proyectos/{ejemplo['id']}/ficha"
    r = cliente.post(f"{u}/cambios", json={"datos": [
        {"id": "PCI-030", "valor": 70, "unidad": "m³", "estado": "DOCUMENTADO", "origen": "Plano"},
        {"id": "GEO-001", "valor": 5, "unidad": "m", "estado": "VALIDADO", "origen": "x"}]})
    assert r.status_code == 422 and "validado_por" in r.json()["detail"]
    assert datos(cliente.get(u).json())["PCI-030"]["valor"] is None


def test_revision_cerrada_no_cambia(cliente, ejemplo, cambios):
    u = f"/proyectos/{ejemplo['id']}"
    doc = completar_y_aprobar(cliente, u, cambios)
    assert doc["nombre"] == "MIC-26-901_FichaMaestra_R01.xlsx"
    hoja = openpyxl.load_workbook(io.BytesIO(bajar(cliente, u, doc)), data_only=True)["Resumen"]
    assert [hoja["B6"].value, hoja["B7"].value] == ["APROBADO", "Técnico Ficticio"]
    assert cliente.post(f"{u}/ficha/revision").status_code == 422
    f = cliente.post(f"{u}/ficha/cambios", json={"datos": [{
        "id": "PCI-030", "valor": 60, "unidad": "m³", "estado": "MEDIDO", "origen": "Nueva medición", "motivo": "Corrección", "decidido_por": "Técnico"}]}).json()
    assert f["revision"] == "R02" and f["estado"] == "EN ELABORACIÓN" and f["aprobado_por"] is None
    assert f["cambios"][0]["antes"].startswith("70 m³") and f["cambios"][0]["decidido_por"] == "Técnico"


def test_exportar_e_importar_conserva_la_ficha(cliente, ejemplo, cambios):
    u = f"/proyectos/{ejemplo['id']}"
    doc = completar_y_aprobar(cliente, u, cambios)
    antes, excel = cliente.get(f"{u}/ficha").json(), bajar(cliente, u, doc)
    cliente.delete(u, params={"codigo": "MIC-26-901"})
    r = cliente.post("/proyectos/importar", files={"archivo": ("ficha.xlsx", excel)})
    assert r.status_code == 201, r.text
    nuevo = f"/proyectos/{r.json()['id']}"
    despues = cliente.get(f"{nuevo}/ficha").json()
    for k in ("datos", "fuentes", "discrepancias", "normativa", "estado", "aprobado_por", "revision"):
        assert antes[k] == despues[k], k
    cliente.delete(nuevo, params={"codigo": "MIC-26-901"})


# ---------- memoria y auditoría ----------

def test_memoria_y_auditoria(cliente, ejemplo, cambios):
    u = f"/proyectos/{ejemplo['id']}"
    borrador = cliente.post(f"{u}/memoria/generar").json()
    assert borrador["situacion"].startswith("BORRADOR")
    assert cliente.post(f"{u}/auditorias", json={"memoria": borrador["id"]}).json()["veredicto"].startswith("NO EMITIR")
    completar_y_aprobar(cliente, u, cambios)
    lista = {d["id"]: d for d in cliente.get(f"{u}/documentos").json()}
    assert lista[borrador["id"]]["desactualizado"]
    buena = cliente.post(f"{u}/memoria/generar").json()
    assert buena["situacion"] == "EN REVISIÓN" and buena["revision"] == 2
    a = cliente.post(f"{u}/auditorias", json={"memoria": buena["id"]}).json()
    assert a["incidencias"] == [] and a["veredicto"].startswith("REVISIÓN INCOMPLETA")


def test_textos_con_cifras_a_mano(cliente, ejemplo):
    p = f"/proyectos/{ejemplo['id']}"
    u = f"{p}/memoria"
    r = poner_textos(cliente, p, {"objeto": "Hay 1850 litros. Cumple la normativa."}).json()
    assert len(r["avisos"]) == 2
    assert cliente.post(f"{u}/generar").status_code == 422
    assert poner_textos(cliente, p, {"inventado": "x"}).status_code == 422


# ---------- documentos ----------

def test_subidas(cliente, ejemplo):
    u = f"/proyectos/{ejemplo['id']}"
    assert cliente.post(f"{u}/documentos", files={"archivo": ("x.html", b"<script>")}).status_code == 422
    r = cliente.post(f"{u}/documentos", files={"archivo": ("../../fuera.pdf", b"%PDF-1.4")}, data={"tipo": "Presupuesto"})
    assert r.status_code == 201 and r.json()["nombre"] == "fuera.pdf" and r.json()["carpeta"] == "00_Encargo"
    otro = cliente.post(f"{u}/documentos", files={"archivo": ("fuera.pdf", b"%PDF-1.5")}, data={"tipo": "Presupuesto"}).json()
    assert otro["nombre"] == "fuera (2).pdf"
    z = zipfile.ZipFile(io.BytesIO(cliente.get(f"{u}/expediente.zip").content))
    assert any(n.endswith("/00_Encargo/fuera (2).pdf") for n in z.namelist()) and any("10_Historico" in n for n in z.namelist())
    assert cliente.delete(f"{u}/documentos/{otro['id']}").status_code == 204
    generado = cliente.post(f"{u}/ficha/revision").json()
    assert cliente.delete(f"{u}/documentos/{generado['id']}").status_code == 409


# ---------- red, planos y 3D ----------

def red_para_guardar(r):
    return {"version": r["version"], "nodos": r["nodos"],
            "tramos": [{k: t[k] for k in ("id", "etiqueta", "desde", "hasta", "dn", "material")} for t in r["tramos"]],
            "equipos": [{**e, "largo": None, "ancho": None, "alto": None} if e["tipo"] == "transformador" else e for e in r["equipos"]]}


def test_red_valida_y_detecta_conflictos(cliente, ejemplo):
    u = f"/proyectos/{ejemplo['id']}/red"
    r = red_para_guardar(cliente.get(u).json())
    r["nodos"][0]["x"] += 0.5
    assert cliente.put(u, json=r).status_code == 200
    assert cliente.put(u, json=r).status_code == 409  # versión antigua
    r["version"] += 1
    r["tramos"][0]["dn"] = 77
    r["tramos"][1]["etiqueta"] = r["tramos"][0]["etiqueta"]
    m = cliente.put(u, json=r)
    assert m.status_code == 422 and "DN77" in m.json()["detail"] and "repetida" in m.json()["detail"]


def test_plano(cliente, ejemplo, cambios):
    u = f"/proyectos/{ejemplo['id']}"
    completar_y_aprobar(cliente, u, cambios)
    r = cliente.post(f"{u}/plano", json={"formatos": ["pdf", "dxf"]})
    assert r.status_code == 201, r.text
    por = {d["nombre"].rsplit(".")[-1]: d for d in r.json()}
    assert por["pdf"]["situacion"] == "EN REVISIÓN"
    pdf = PdfReader(io.BytesIO(bajar(cliente, u, por["pdf"])))
    assert round(float(pdf.pages[0].mediabox.width) / 72 * 25.4) == 420
    texto = " ".join(p.extract_text() for p in pdf.pages)
    assert "MIC-26-901" in texto and "B-16" in texto and "PENDIENTE" not in texto
    dxf = ezdxf.read(io.StringIO(bajar(cliente, u, por["dxf"]).decode()))
    assert not dxf.audit().errors
    recinto = dxf.modelspace().query('LWPOLYLINE[layer=="MIC-RECINTO"]').first
    assert max(x for x, *_ in recinto) == 12  # en metros, igual que GEO-003
    assert cliente.post(f"{u}/plano", json={"formatos": ["pdf"], "escala": 10}).status_code == 422
    # El plano PDF se puede auditar y su cajetín coincide con la ficha.
    a = cliente.post(f"{u}/auditorias", json={"otros": [por["pdf"]["id"]]}).json()
    assert a["incidencias"] == [], [i["evidencia"] for i in a["incidencias"]]


def test_plano_de_fondo(cliente, ejemplo):
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 0
    doc.modelspace().add_lwpolyline([(450_000, 3_000_000), (462_000, 3_000_000), (462_000, 3_008_000)])
    doc.modelspace().add_circle((455_000, 3_004_000), 500)
    s = io.StringIO()
    doc.write(s)
    u = f"/proyectos/{ejemplo['id']}"
    d = cliente.post(f"{u}/documentos", files={"archivo": ("base.dxf", s.getvalue().encode())}, data={"tipo": "Plano recibido"}).json()
    r = cliente.post(f"{u}/plano-base", json={"documento_id": d["id"]})
    assert r.status_code == 422 and "unidad" in r.json()["detail"]
    r = cliente.post(f"{u}/plano-base", json={"documento_id": d["id"], "unidad": "mm"}).json()
    assert r["base"]["ancho"] == 12 and r["base"]["alto"] == 8
    r = cliente.post(f"{u}/plano", json={"formatos": ["dxf"]}).json()
    dxf = ezdxf.read(io.StringIO(bajar(cliente, u, r[0]).decode()))
    assert len(dxf.modelspace().query('*[layer=="MIC-BASE"]')) == 2


def test_modelo_3d(cliente, ejemplo, cambios):
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    from OCP.STEPControl import STEPControl_Reader
    u = f"/proyectos/{ejemplo['id']}"
    completar_y_aprobar(cliente, u, cambios)
    r = cliente.post(f"{u}/modelo", json={"formatos": ["step", "glb", "dxf"]})
    assert r.status_code == 201, r.text
    por = {d["nombre"].rsplit(".")[-1]: bajar(cliente, u, d) for d in r.json()}
    assert por["glb"][:4] == b"glTF"
    assert b"T-01 DN100" in por["step"] and b"TR-2" in por["step"]
    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".step") as f:
        f.write(por["step"]); f.flush()
        lector = STEPControl_Reader()
        lector.ReadFile(f.name); lector.TransferRoots()
        caja = Bnd_Box()
        BRepBndLib.AddOptimal_s(lector.OneShape(), caja)
        a, b = caja.CornerMin(), caja.CornerMax()
    assert b.X() - a.X() == pytest.approx(12000, abs=1) and b.Y() - a.Y() == pytest.approx(8000, abs=1)
    dxf = ezdxf.read(io.StringIO(por["dxf"].decode()))
    assert not dxf.audit().errors and len(dxf.modelspace().query("LINE")) > 15


def test_medidas_que_faltan_no_se_inventan(cliente, ejemplo):
    u = f"/proyectos/{ejemplo['id']}"
    r = cliente.get(f"{u}/red").json()
    assert [f["dato"] for f in r["faltan"]] == ["TR-2"]
    d = cliente.post(f"{u}/plano", json={"formatos": ["pdf"]}).json()[0]
    assert d["situacion"].startswith("BORRADOR")


def test_dwg_ida_y_vuelta(cliente, ejemplo):
    """Necesita el conversor en marcha (MIC_CONVERSOR_URL)."""
    import httpx

    from app.config import ajustes
    try:
        httpx.get(f"{ajustes.conversor_url}/salud", trust_env=False, timeout=2)
    except httpx.HTTPError:
        pytest.skip("El conversor de DWG no está en marcha.")
    u = f"/proyectos/{ejemplo['id']}"
    r = cliente.post(f"{u}/plano", json={"formatos": ["dwg"]})
    assert r.status_code == 201, r.text
    assert [d["nombre"] for d in r.json()] == ["MIC-26-901_Plano_R01.dwg"]
    dwg = bajar(cliente, u, r.json()[0])
    assert dwg[:6] == b"AC1032"
    d = cliente.post(f"{u}/documentos", files={"archivo": ("base.dwg", dwg)}, data={"tipo": "Plano recibido"}).json()
    r = cliente.post(f"{u}/plano-base", json={"documento_id": d["id"]})
    assert r.status_code == 200, r.text
    assert r.json()["base"]["ancho"] > 12
    r = cliente.post(f"{u}/modelo", json={"formatos": ["dwg"]})
    assert r.status_code == 201, r.text
