#!/usr/bin/env python3
"""Revisión cruzada de un expediente MIC contra su ficha maestra (puertas G1 a G5). Solo lee; no modifica nada.

  auditoria.py FICHA.xlsx --memoria M.docx [--anexo A] [--mediciones B] [--planos P] [--presupuesto Q]
               [--hallazgos hallazgos.json] --salida CARPETA

Anexo, mediciones, planos y presupuesto admiten .docx, .xlsx, .csv, .txt, .md y .pdf. Se pueden repetir.
"""
import argparse
import csv
import datetime as dt
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import openpyxl
from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph
from openpyxl.styles import Alignment, Font, PatternFill

import mic_core as m

PUERTAS = {"G1": "Datos", "G2": "Bases", "G3": "Cálculo", "G4": "Coordinación", "G5": "Emisión"}
CAMPOS_HALLAZGO = ("puerta", "evidencia", "discrepancia", "consecuencia", "accion", "criticidad")
RE_NUM = r"(?<![\w.,])(-?\d{1,3}(?:\.\d{3})+(?:,\d+)?|-?\d+(?:,\d+)?)"


def leer_documento(ruta):
    """Devuelve (texto del cuerpo, filas de tablas). Omite el anexo interno de revisión de la memoria."""
    ruta = Path(ruta)
    ext = ruta.suffix.lower()
    if ext == ".docx":
        doc, texto, filas = Document(ruta), [], []
        for e in doc.element.body.iterchildren():
            if e.tag.endswith("}p"):
                p = Paragraph(e, doc)
                if p.style.name == "Heading 1" and p.text.startswith("Anexo de revisión"):
                    break
                texto.append(p.text)
            elif e.tag.endswith("}tbl"):
                for f in Table(e, doc).rows:
                    celdas = [c.text.strip() for c in f.cells]
                    filas.append(celdas)
                    texto.append(" | ".join(celdas))
        for s in doc.sections:
            texto += [p.text for z in (s.header, s.footer) for p in z.paragraphs]
        return "\n".join(texto), filas
    if ext in (".xlsx", ".xlsm"):
        filas = [["" if v is None else m.formatear(v) for v in f] for ws in openpyxl.load_workbook(ruta, data_only=True)
                 for f in ws.iter_rows(values_only=True)]
        filas = [f for f in filas if any(f)]
        return "\n".join(" | ".join(f) for f in filas), filas
    if ext == ".csv":
        t = ruta.read_text(encoding="utf-8-sig")
        filas = list(csv.reader(t.splitlines(), delimiter=";" if t.count(";") >= t.count(",") else ","))
        return "\n".join(" | ".join(f) for f in filas), filas
    if ext == ".pdf":
        from pypdf import PdfReader
        t = "\n".join(p.extract_text() or "" for p in PdfReader(ruta).pages)
        if not t.strip():
            raise m.ErrorMIC(f"{ruta.name} no tiene texto (¿escaneado?). Revisarlo visualmente y aportar los hallazgos con --hallazgos.")
        return t, []
    if ext in (".txt", ".md"):
        return ruta.read_text(encoding="utf-8"), []
    raise m.ErrorMIC(f"No sé leer {ruta.name}. Exportarlo a PDF, Word, Excel o CSV.")


def plano(s):
    return re.sub(r"\s+", " ", str(s)).strip().casefold()


class Auditoria:
    def __init__(self, ficha, reglas):
        self.f, self.r = ficha, reglas
        self.incs = m.validar(ficha, reglas) + m.bloqueos_ficha(ficha, reglas)
        self.hecho = ["Ficha maestra: campos, unidades, estados, evidencias, normativa y coherencia de cálculo."]
        self.no_hecho = []

    def add(self, *a, **k):
        self.incs.append(m.incidencia(self.r, *a, **k))

    def documento(self, tipo, ruta):
        nombre = Path(ruta).name
        texto, filas = leer_documento(ruta)
        es_memoria = tipo == "Memoria"
        self.hecho.append(f"{tipo} ({nombre}): identificación, valores con ID, cifras con unidad, marcas, normas y conclusiones.")

        # Identificación
        t = plano(texto)
        faltan = [] if self.f["codigo"] in texto else ["código"]
        for i, n in (("IDE-002", "titular"), ("IDE-003", "emplazamiento")):
            d = self.f["datos"].get(i)
            if m.utilizable(d, self.r) and plano(d["valor"]) not in t:
                faltan.append(n)
        if faltan:
            self.add("identificacion_ausente", "G4", nombre, f"No aparece igual que en la ficha: {', '.join(faltan)}.",
                     "El documento puede ser de otro proyecto o de otra versión.", "Corregir la identificación.")
        otros = sorted(set(m.RE_CODIGO.findall(texto)) - {self.f["codigo"]})
        if otros:
            self.add("otro_expediente", "G4", nombre, f"Aparece otro expediente: {', '.join(otros)}.",
                     "Puede haber textos heredados de otro cliente.", "Localizar y retirar los restos.")

        # Valores junto a su ID
        for f in filas:
            i = next((c.strip() for c in f if c.strip() in self.f["datos"]), None)
            if not i:
                continue
            d, esp = self.f["datos"][i], m.texto_dato(self.f, i, self.r)
            resto = [plano(c) for c in f if c.strip() != i]
            if plano(esp) in resto or (d["valor"] is not None and m.hay_valor(d) and (
                    plano(m.con_unidad(d)) in resto or (plano(m.formatear(d["valor"])) in resto and plano(d["unidad"] or "") in [*resto, ""]))):
                continue
            self.add("valor_distinto", "G4", f"{nombre}, fila {i}: «{' | '.join(c for c in f if c.strip())}»",
                     f"La ficha dice «{esp}».", "Los documentos no coinciden.", "Corregir el origen del dato y regenerar el documento.", i)

        # Cifras con unidad en cualquier parte del texto
        validas, libre = {}, []
        for d in self.f["datos"].values():
            if m.es_numero(d["valor"]) and d["unidad"]:
                validas.setdefault(d["unidad"], set()).add(round(float(d["valor"]), 3))
            elif isinstance(d["valor"], str):
                libre.append(plano(d["valor"]))
        libre += [plano(m.formatear(v)) for n in self.f["normativa"] for v in n.values() if v]
        unidades = sorted({*self.r["conversiones"], *(u for c in self.r["conversiones"].values() for u in c), "kg", "mm", "ud"}, key=len, reverse=True)
        vistos = {}
        for linea in texto.split("\n"):
            if any(c.strip() in self.f["datos"] for c in linea.split("|")):
                continue  # ya comprobada por su ID
            for k in re.finditer(RE_NUM + r"\s*(" + "|".join(map(re.escape, unidades)) + r")(?![\w/·²³])", linea):
                n, u = m.numero_es(k[1]), k[2]
                conv = [(round(n * self.r["conversiones"][c][u], 3), c) for c in self.r["conversiones"] if u in self.r["conversiones"][c]]
                if any(abs(n2 - v) < 0.0011 for n2, c in [(n, u), *conv] for v in validas.get(c, ())) or any(plano(k[0]) in x for x in libre):
                    continue
                vistos.setdefault(plano(k[0]), (k[0], linea.strip()))
        for cifra, linea in vistos.values():
            corte = linea if len(linea) < 160 else "…" + linea[max(0, linea.find(cifra) - 70):linea.find(cifra) + 80] + "…"
            self.add("cifra_sin_respaldo" if es_memoria else "cifra_a_comprobar", "G4", f"{nombre}: «{corte}»",
                     f"«{cifra}» no corresponde a ningún dato de la ficha.", "Puede ser un valor antiguo, editado a mano o sin origen.",
                     "Llevar el dato a la ficha y regenerar, o corregir la cifra.")

        # Marcas, conclusiones y normas
        marcas = sorted(set(re.findall(r"\[(?:PENDIENTE|POR VALIDAR)[^\]]*\]|\{\{[^}]*\}\}", texto)))
        if marcas:
            self.add("marca_pendiente", "G5", nombre, f"Quedan {len(marcas)} marcas sin resolver: {', '.join(marcas[:8])}{'…' if len(marcas) > 8 else ''}.",
                     "El documento está incompleto.", "Completar la ficha y regenerar.")
        for pat in self.r["frases_prohibidas"]:
            for x in {k[0] for k in re.finditer(pat, texto, re.I)}:
                self.add("conclusion_sin_evidencia", "G2", f"{nombre}: «{x}»", "Se afirma una conformidad que solo puede declarar el técnico.",
                         "Conclusión sin respaldo documentado.", "Retirarla o que el técnico la justifique con su evidencia.")
        refs = " ".join(plano(n["Referencia"]) for n in self.f["normativa"])
        for x in sorted({k[0].strip(" .,-:") for k in re.finditer(self.r["patrones_normas"], texto)}):
            if plano(x) not in refs and not any(plano(x) in v for v in libre):
                self.add("norma_sin_respaldo", "G2", f"{nombre}: «{x}»", "La norma no está en la matriz normativa de la ficha.",
                         "Puede ser una cita heredada, antigua o inventada.", "Que el técnico la añada a la matriz o la retire.")

        patron = rf"{re.escape(self.f['codigo'])}_\w+_R\d{{2}}\.\w+"
        if not re.fullmatch(patron, nombre):
            self.add("nombre_archivo", "G5", nombre, "El nombre no sigue la convención MIC-26-XXX_TipoDocumento_R01.", "Dificulta el control de versiones.", "Renombrar el archivo.")
        if es_memoria:
            self.memoria(ruta, nombre)

    def memoria(self, ruta, nombre):
        doc = Document(ruta)
        k = dict(x.split("=", 1) for x in (doc.core_properties.keywords or "").split(";") if "=" in x)
        if not k.get("huella"):
            self.no_hecho.append(f"No se sabe con qué revisión de la ficha se generó {nombre}: no lleva la huella de la skill mic-memoria.")
        elif k["huella"] != m.huella(self.f):
            self.add("documento_desactualizado", "G4", nombre, f"Se generó con la ficha {k.get('ficha')} y sus datos no son los de la ficha actual ({self.f['revision']}).",
                     "La memoria puede contener datos superados.", "Regenerar la memoria con la ficha actual.")
        s = doc.sections[0]
        if abs(s.page_width.cm - 21) > 0.1 or abs(s.page_height.cm - 29.7) > 0.1:
            self.add("formato", "G5", nombre, "El tamaño de página no es A4.", "No sigue el formato del despacho.", "Cambiar a A4.")
        st = doc.styles["Normal"]
        if st.font.name != "Georgia" or not st.font.size or st.font.size.pt != 11:
            self.add("formato", "G5", nombre, "El texto base no es Georgia 11.", "No sigue el formato del despacho.", "Usar la plantilla MIC.")

    def hallazgos(self, lista):
        for k, h in enumerate(lista, 1):
            if set(h) != set(CAMPOS_HALLAZGO) or h["puerta"] not in PUERTAS or h["criticidad"] not in ("critico", "leve") or not all(str(v).strip() for v in h.values()):
                raise m.ErrorMIC(f"Hallazgo {k}: debe tener {', '.join(CAMPOS_HALLAZGO)}, con puerta G1-G5 y criticidad critico o leve.")
            self.incs.append({"codigo": "revision_ia", "dato": "", **h})
        self.hecho.append(f"Lectura completa de los documentos por la IA: {len(lista)} hallazgos.")

    def cerrar(self, tipos, leido):
        for t in ("Memoria", "Anexo", "Mediciones", "Planos", "Presupuesto"):
            if t not in tipos:
                self.no_hecho.append(f"{t}: no se ha aportado.")
        if not leido:
            self.no_hecho.append("Lectura completa de los documentos (sentido, contradicciones de texto): no se ha hecho.")
        self.no_hecho += ["Validez del motor de cálculo frente a casos conocidos: la comprueba el técnico.",
                          "Punto de funcionamiento con la curva real de la bomba: solo se han comparado valores nominales.",
                          "Vigencia de las normas: la comprueba el técnico en la fuente oficial.",
                          "Firma, visado y trámites: corresponden al técnico."]
        faltan = {"G4": {"Memoria", "Anexo", "Mediciones", "Planos"} - tipos, "G5": {"Memoria"} - tipos}
        self.puertas = {}
        for g in PUERTAS:
            x = [i for i in self.incs if i["puerta"] == g]
            self.puertas[g] = ("NO SUPERADA" if m.criticas(x) else "INCOMPLETA" if faltan.get(g) else "CON AVISOS" if x else "SIN FALLOS")
        n = len(m.criticas(self.incs))
        self.veredicto = (f"NO EMITIR: {n} fallos críticos" if n > 1 else "NO EMITIR: 1 fallo crítico" if n else
                          "REVISIÓN INCOMPLETA: sin fallos críticos en lo comprobado" if "INCOMPLETA" in self.puertas.values() else
                          "SIN FALLOS CRÍTICOS: la decisión de emitir es del técnico")
        self.incs.sort(key=lambda i: (i["criticidad"] != "critico", i["puerta"]))
        for k, i in enumerate(self.incs, 1):
            i["id"] = f"INC-{k:03d}"


def escribir(a, ruta, docs):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Resumen"
    azul = PatternFill("solid", fgColor="17304A")

    def cab(w, n):
        for c in w[w.max_row][:n]:
            c.font, c.fill = Font(name="Calibri", bold=True, color="FFFFFF"), azul
    rojo = bool(m.criticas(a.incs))
    ws.append(["Resultado", a.veredicto])
    ws["B1"].font = Font(name="Calibri", bold=True, size=14, color="B02A1E" if rojo else "1F6F62")
    for f in (["Expediente", a.f["codigo"]], ["Ficha", f"{a.f['revision']} (huella {m.huella(a.f)})"], ["Documentos", "; ".join(docs) or "Ninguno"],
              ["Fecha", dt.date.today().isoformat()], ["Reglas", f"{a.r['version']}. {a.r['provisional']}"],
              ["Fallos críticos", len(m.criticas(a.incs))], ["Avisos", len(a.incs) - len(m.criticas(a.incs))], []):
        ws.append(f)
    ws.append(["Puerta", "Situación"]); cab(ws, 2)
    for g, n in PUERTAS.items():
        ws.append([f"{g} · {n}", a.puertas[g]])
        ws.cell(ws.max_row, 2).fill = PatternFill("solid", fgColor={"NO SUPERADA": "F8D0CC", "CON AVISOS": "FFF0C2", "INCOMPLETA": "DDDDDD", "SIN FALLOS": "CFE8D5"}[a.puertas[g]])
    for t, l in (("Comprobado", a.hecho), ("No comprobado", a.no_hecho)):
        ws.append([]); ws.append([t, ""]); cab(ws, 2)
        for x in l:
            ws.append(["", x])
    ws.append([]); ws.append(["Aviso", "Esta revisión ayuda al técnico y no equivale a una aprobación. No se ha modificado ningún documento."])
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 24, 105
    w2 = wb.create_sheet("Incidencias")
    w2.append(["ID", "Criticidad", "Puerta", "Dato", "Evidencia", "Discrepancia", "Consecuencia", "Acción correctiva", "Origen", "Decisión del técnico"]); cab(w2, 10)
    for i in a.incs:
        w2.append([i["id"], "Crítica" if i["criticidad"] == "critico" else "Leve", i["puerta"], i["dato"], i["evidencia"], i["discrepancia"],
                   i["consecuencia"], i["accion"], "Lectura de la IA" if i["codigo"] == "revision_ia" else "Comprobación automática", None])
        w2.cell(w2.max_row, 2).fill = PatternFill("solid", fgColor="F8D0CC" if i["criticidad"] == "critico" else "FFF0C2")
    for k, n in zip("ABCDEFGHIJ", (10, 11, 9, 12, 44, 48, 34, 44, 18, 26)):
        w2.column_dimensions[k].width = n
    w2.freeze_panes = "A2"
    w2.auto_filter.ref = f"A1:J{w2.max_row}"
    for w in (ws, w2):
        w.page_setup.orientation, w.page_setup.paperSize, w.page_setup.fitToHeight = "landscape", 9, 0
        w.sheet_properties.pageSetUpPr = openpyxl.worksheet.properties.PageSetupProperties(fitToPage=True)
        for f in w.iter_rows():
            for c in f:
                c.alignment = Alignment(vertical="top", horizontal="left", wrap_text=True)
                if c.data_type == "f":
                    c.data_type = "s"
        if w is ws:
            for f in w.iter_rows(max_col=1):
                if f[0].fill.fgColor.rgb != "0017304A":
                    f[0].font = Font(name="Calibri", bold=True, color="1F6F62")
    wb.save(ruta)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("ficha")
    for t in ("memoria", "anexo", "mediciones", "planos", "presupuesto"):
        p.add_argument(f"--{t}", action="append", default=[])
    p.add_argument("--hallazgos")
    p.add_argument("--salida", default=".")
    p.add_argument("--revision", default="R01")
    p.add_argument("--reglas")
    x = p.parse_args()
    if not m.RE_REVISION.match(x.revision):
        raise m.ErrorMIC("La revisión debe ser Rxx.")
    reglas, ficha = m.cargar_reglas(x.reglas), m.leer_ficha(x.ficha)
    ruta = Path(x.salida) / f"{ficha['codigo']}_Auditoria_{x.revision}.xlsx"
    if ruta.exists():
        raise m.ErrorMIC(f"{ruta.name} ya existe. Usar la siguiente revisión con --revision.")
    a, tipos, docs = Auditoria(ficha, reglas), set(), []
    if ficha["version_reglas"] != reglas["version"]:
        a.no_hecho.append(f"La ficha usa las reglas {ficha['version_reglas']} y esta skill las {reglas['version']}.")
    for t in ("memoria", "anexo", "mediciones", "planos", "presupuesto"):
        for r in getattr(x, t):
            if t == "memoria" and Path(r).suffix.lower() != ".docx":
                raise m.ErrorMIC("La memoria debe ser el Word (.docx).")
            a.documento(t.capitalize(), r)
            tipos.add(t.capitalize()); docs.append(Path(r).name)
    if x.hallazgos:
        a.hallazgos(json.loads(Path(x.hallazgos).read_text(encoding="utf-8")))
    a.cerrar(tipos, bool(x.hallazgos))
    ruta.parent.mkdir(parents=True, exist_ok=True)
    escribir(a, ruta, docs)
    ruta.with_suffix(".json").write_text(json.dumps({"codigo": ficha["codigo"], "ficha": ficha["revision"], "huella": m.huella(ficha), "veredicto": a.veredicto,
        "puertas": a.puertas, "incidencias": a.incs, "comprobado": a.hecho, "no_comprobado": a.no_hecho}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Creado: {ruta}\n{a.veredicto}\n" + " · ".join(f"{g} {v}" for g, v in a.puertas.items()))
    for i in a.incs:
        print(f"- {i['id']} [{'CRÍTICA' if i['criticidad'] == 'critico' else 'leve'}, {i['puerta']}] {i['evidencia']}: {i['discrepancia']}")


if __name__ == "__main__":
    try:
        main()
    except (m.ErrorMIC, json.JSONDecodeError, FileNotFoundError) as e:
        sys.exit(f"ERROR: {e}")
