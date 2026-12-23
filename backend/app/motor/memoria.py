#!/usr/bin/env python3
"""Genera la memoria Word a partir de la ficha maestra, la plantilla y los textos.

  memoria.py FICHA.xlsx textos.json --salida CARPETA [--revision R01] [--plantilla X.docx]

Los textos no llevan cifras ni normas escritas a mano: se citan con {{ID}} y las pone este programa.
"""
import argparse
import copy
import datetime as dt
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor
from docx.text.paragraph import Paragraph

import mic_core as m

RE_TOKEN = re.compile(r"\{\{([^{}]+)\}\}")
RE_BLOQUE = re.compile(r"^\s*\{\{(TEXTO:\w+|TABLA:\w+|INDICE|REVISION_INTERNA)\}\}\s*$")
FUENTE = "Georgia"


class Memoria:
    def __init__(self, ficha, reglas, textos, doc, revision, fecha):
        self.f, self.r, self.textos, self.doc = ficha, reglas, textos, doc
        self.revision, self.fecha = revision, fecha
        self.normas = {str(n["ID"]): n for n in ficha["normativa"]}
        self.usados, self.incs = [], []
        self.sin_texto = []

    # ----- valores -----
    def clase(self, d):
        if not m.utilizable(d, self.r):
            return "PENDIENTE"
        if d["estado"] == "HIPÓTESIS AUTORIZADA":
            return "HIPÓTESIS"
        return "RESULTADO" if d["grupo"] == "CALCULO" else "HECHO"

    def valor(self, i):
        if i not in self.usados:
            self.usados.append(i)
        return m.texto_dato(self.f, i, self.r)

    def token(self, t):
        fijos = {"EMPRESA": self.r["empresa"], "CODIGO": self.f["codigo"], "REVISION": self.revision,
                 "FECHA": m.fecha_es(self.fecha), "SITUACION": self.situacion}
        if t in fijos:
            return fijos[t]
        if t in self.normas:
            n = self.normas[t]
            return " ".join(str(x) for x in (n["Referencia"], n["Edición"] and f"({n['Edición']})") if x)
        if m.RE_ID.match(t):
            return self.valor(t)
        raise m.ErrorMIC(f"Marca desconocida: {{{{{t}}}}}.")

    def rellenar(self, s):
        return RE_TOKEN.sub(lambda k: self.token(k[1].strip()), s)

    # ----- control de textos -----
    def revisar_textos(self, secciones):
        err = []
        for k in self.textos:
            if k not in secciones:
                err.append(f"«{k}» no es un apartado de la plantilla. Hay: {', '.join(secciones)}.")
        ids = {c["id"] for c in self.r["catalogo"]} | set(self.f["datos"]) | set(self.normas)
        for k, s in self.textos.items():
            for t in RE_TOKEN.findall(s):
                if t.strip() not in ids:
                    err.append(f"{k}: {{{{{t}}}}} no existe en la ficha.")
            limpio = re.sub(r"\bT\d+\b", "", RE_TOKEN.sub(" ", s))
            for x in re.findall(r"\S*\d\S*", limpio):
                err.append(f"{k}: cifra escrita a mano «{x}». Citarla con {{{{ID}}}} o quitarla.")
            for x in re.finditer(self.r["patrones_normas"], limpio):
                err.append(f"{k}: norma escrita a mano «{x[0].strip()}». Citarla con el ID de la hoja Normativa.")
            for pat in self.r["frases_prohibidas"]:
                for x in re.finditer(pat, limpio, re.I):
                    err.append(f"{k}: conclusión no permitida «{x[0]}». Eso solo lo puede afirmar el técnico.")
        if err:
            raise m.ErrorMIC("Textos rechazados, no se ha generado la memoria:\n- " + "\n- ".join(err))

    # ----- construcción -----
    def parrafo_tras(self, ref, texto="", estilo=None):
        p = copy.deepcopy(self.doc.paragraphs[0]._p)
        for h in list(p):
            p.remove(h)
        ref.addnext(p)
        q = Paragraph(p, self.doc._body)
        if estilo:
            q.style = self.doc.styles[estilo]
        if texto:
            self.con_marcas(q, texto)
        return q

    def con_marcas(self, p, texto):
        """Escribe el texto resaltando en rojo las marcas de pendiente."""
        for trozo in re.split(r"(\[(?:PENDIENTE|POR VALIDAR): [^\]]+\])", texto):
            if trozo:
                r = p.add_run(trozo)
                if trozo.startswith("["):
                    r.bold, r.font.color.rgb = True, RGBColor(0xB0, 0x2A, 0x1E)

    def tabla_tras(self, ref, cab, filas, anchos):
        t = self.doc.add_table(rows=0, cols=len(cab))
        t.autofit = False
        pr = t._tbl.tblPr
        b = OxmlElement("w:tblBorders")
        for k in ("top", "bottom", "insideH"):
            e = OxmlElement(f"w:{k}")
            for a, v in (("val", "single"), ("sz", "4"), ("space", "0"), ("color", "C9D3D9")):
                e.set(qn(f"w:{a}"), v)
            b.append(e)
        pr.append(b)
        ind = OxmlElement("w:tblInd")
        ind.set(qn("w:w"), "108")
        ind.set(qn("w:type"), "dxa")
        pr.insert_element_before(ind, "w:tblBorders", "w:tblLayout", "w:tblCellMar", "w:tblLook")
        pr.remove(b)
        pr.insert_element_before(b, "w:shd", "w:tblLayout", "w:tblCellMar", "w:tblLook")
        total = self.doc.sections[0].page_width - self.doc.sections[0].left_margin - self.doc.sections[0].right_margin
        suma = sum(anchos)
        for g, a in zip(t._tbl.tblGrid.findall(qn("w:gridCol")), anchos):
            g.set(qn("w:w"), str(int(total * a / suma / 635)))
        for k, fila in enumerate([cab, *filas]):
            row = t.add_row()
            trp = row._tr.get_or_add_trPr()
            trp.append(OxmlElement("w:cantSplit"))
            if k == 0:
                trp.append(OxmlElement("w:tblHeader"))
            for c, v, a in zip(row.cells, fila, anchos):
                c.width = int(total * a / suma)
                p = c.paragraphs[0]
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT
                p.paragraph_format.space_after = p.paragraph_format.space_before = Pt(2)
                p.paragraph_format.line_spacing = 1
                self.con_marcas(p, "" if v is None else m.formatear(v))
                for r in p.runs:
                    r.font.size = Pt(9)
                    if k == 0:
                        r.bold, r.font.color.rgb = True, RGBColor(255, 255, 255)
                if k == 0:
                    sh = OxmlElement("w:shd")
                    for a2, v2 in (("val", "clear"), ("color", "auto"), ("fill", "17304A")):
                        sh.set(qn(f"w:{a2}"), v2)
                    c._tc.get_or_add_tcPr().append(sh)
        ref.addnext(t._tbl)
        sep = self.parrafo_tras(t._tbl)
        sep.paragraph_format.space_after = Pt(4)
        return sep._p

    def filas_grupo(self, grupo):
        out = []
        for i, d in sorted(self.f["datos"].items(), key=lambda x: (m.separar_id(x[0])[1] or "", x[0])):
            if d["grupo"] != grupo or (not m.hay_valor(d) and m.criticidad(d, self.r) == "opcional"):
                continue
            out.append([i, d["parametro"], self.valor(i), self.clase(d)])
        return out

    def bloque(self, p, marca):
        ref = p._p
        if marca.startswith("TEXTO:"):
            k = marca[6:]
            texto = self.textos.get(k, "").strip()
            if not texto:
                self.sin_texto.append(k)
                texto = f"[PENDIENTE: redacción de «{k}»]"
            for parte in [x.strip() for x in re.split(r"\n+", texto) if x.strip()]:
                vineta = parte.startswith("- ")
                q = self.parrafo_tras(ref, self.rellenar(parte[2:] if vineta else parte), "List Bullet" if vineta else None)
                ref = q._p
        elif marca.startswith("TABLA:"):
            ref = self.tabla(ref, marca[6:])
        elif marca == "INDICE":
            self.indice(ref)
        elif marca == "REVISION_INTERNA":
            self.revision_interna(ref)
        p._p.getparent().remove(p._p)

    def tabla(self, ref, n):
        if n == "PORTADA":
            return self.tabla_tras(ref, ["Documento", self.f["codigo"]], [
                ["Titular", self.valor("IDE-002")], ["Emplazamiento", self.valor("IDE-003")],
                ["Técnico responsable", self.valor("IDE-005")], ["Revisión de la memoria", self.revision],
                ["Fecha", m.fecha_es(self.fecha)], ["Ficha maestra de origen", f"{self.f['revision']} (huella {m.huella(self.f)})"],
                ["Situación", self.situacion], ["Aprobado por", "Sin aprobar"]], [4, 9])
        if n == "NORMATIVA":
            fs = [[x["ID"], x["Referencia"], x["Edición"], x["Apartado"], x["Aplicabilidad"], x["Verificación"]] for x in self.f["normativa"]]
            return self.tabla_tras(ref, ["ID", "Referencia", "Edición", "Apartado", "Aplicabilidad", "Verificación"], fs, [2, 5, 2.5, 2.5, 2.6, 2.6]) \
                if fs else self.parrafo_tras(ref, "[PENDIENTE: matriz normativa]")._p
        if n == "FUENTES":
            fs = [[x["ID"], x["Documento"], x["Revisión"], m.fecha_es(x["Fecha"])] for x in self.f["fuentes"]]
            return self.tabla_tras(ref, ["ID", "Documento", "Revisión", "Fecha"], fs, [2.2, 8, 2.5, 2.5]) if fs else ref
        fs = self.filas_grupo(n)
        if not fs:
            raise m.ErrorMIC(f"La plantilla pide la tabla «{n}», que no existe en la ficha.")
        return self.tabla_tras(ref, ["ID", "Parámetro", "Valor", "Clase"], fs, [2.4, 5.4, 5.6, 3])

    def indice(self, ref):
        """Índice de Word con los títulos ya escritos; Word pone las páginas al actualizarlo."""
        tit = [(p.text, 1 if p.style.name == "Heading 1" else 2) for p in self.doc.paragraphs if p.style.name in ("Heading 1", "Heading 2")]
        if any(True for p in self.doc.paragraphs if "{{REVISION_INTERNA}}" in p.text) and self.borrador:
            tit.append(("Anexo de revisión (retirar al emitir)", 1))

        def fld(p, tipo, codigo=None):
            r = p.add_run()
            e = OxmlElement("w:instrText" if codigo else "w:fldChar")
            if codigo:
                e.set(qn("xml:space"), "preserve")
                e.text = codigo
            else:
                e.set(qn("w:fldCharType"), tipo)
            r._r.append(e)
        for k, (t, n) in enumerate(tit):
            p = self.parrafo_tras(ref)
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_after = Pt(3)
            p.paragraph_format.left_indent = Pt(14 * (n - 1))
            if k == 0:
                fld(p, "begin"); fld(p, None, ' TOC \\o "1-2" \\h \\z \\u '); fld(p, "separate")
            p.add_run(t).bold = n == 1
            if k == len(tit) - 1:
                fld(p, "end")
            ref = p._p
        u = OxmlElement("w:updateFields")
        u.set(qn("w:val"), "true")
        self.doc.settings.element.append(u)

    def revision_interna(self, ref):
        if not self.borrador:
            return
        p = self.parrafo_tras(ref, "Anexo de revisión (retirar al emitir)", "Heading 1")
        p.paragraph_format.page_break_before = True
        p = self.parrafo_tras(p._p, "Lista de incidencias de la ficha. Las críticas mantienen el proyecto en borrador.")
        fs = [["Crítica" if i["criticidad"] == "critico" else "Aviso", i["dato"] or i["puerta"], i["discrepancia"], i["accion"]]
              for i in sorted(self.incs, key=lambda i: i["criticidad"] != "critico")]
        ref = self.tabla_tras(p._p, ["Tipo", "Dato", "Incidencia", "Acción"], fs, [1.8, 2.6, 6, 6]) if fs else p._p
        p = self.parrafo_tras(ref, "Evidencia de los datos utilizados.")
        fs = [[i, d["estado"], " · ".join(str(x) for x in (d["fuente"], d["origen"]) if x), m.fecha_es(d["fecha"])]
              for i in self.usados if m.hay_valor(d := self.f["datos"].get(i))]
        self.tabla_tras(p._p, ["Dato", "Estado", "Fuente", "Fecha"], fs, [2.6, 4, 7, 2.6])

    def en_linea(self, p):
        """Sustituye las marcas conservando el formato, aunque Word las haya partido en varios trozos."""
        while (k := RE_TOKEN.search("".join(r.text for r in p.runs))):
            nuevo, pos = self.token(k[1].strip()), 0
            for r in p.runs:
                a, b = pos, pos + len(r.text)
                pos = b
                if b <= k.start() or a >= k.end():
                    continue
                izq, der = r.text[:max(0, k.start() - a)], r.text[max(0, k.end() - a):] if b > k.end() else ""
                r.text = izq + (nuevo if a <= k.start() < b else "") + der

    def generar(self):
        cuerpo = list(self.doc.paragraphs)
        secciones = [k[1][6:] for p in cuerpo if (k := RE_BLOQUE.match(p.text)) and k[1].startswith("TEXTO:")]
        self.revisar_textos(secciones)
        self.incs = m.validar(self.f, self.r) + m.bloqueos_ficha(self.f, self.r)
        faltan = [s for s in secciones if not self.textos.get(s, "").strip()]
        self.borrador = bool(m.criticas(self.incs) or faltan)
        self.situacion = "BORRADOR, no emitir" if self.borrador else "EN REVISIÓN"
        for p in cuerpo:
            if (k := RE_BLOQUE.match(p.text)):
                self.bloque(p, k[1])
            elif RE_TOKEN.search(p.text):
                self.en_linea(p)
        for t in self.doc.tables:  # tablas propias de la plantilla
            for fila in t.rows:
                for c in fila.cells:
                    for p in c.paragraphs:
                        if RE_TOKEN.search(p.text):
                            self.en_linea(p)
        for s in self.doc.sections:
            for zona in (s.header, s.footer, s.first_page_header, s.first_page_footer):
                if not zona.is_linked_to_previous:
                    for p in zona.paragraphs:
                        self.en_linea(p)
        cp = self.doc.core_properties
        cp.title, cp.author = f"Memoria {self.f['codigo']} {self.revision}", ""
        cp.keywords = f"codigo={self.f['codigo']};ficha={self.f['revision']};huella={m.huella(self.f)};reglas={self.r['version']}"


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("ficha")
    p.add_argument("textos")
    p.add_argument("--salida", default=".")
    p.add_argument("--revision", default="R01")
    p.add_argument("--fecha", default=dt.date.today().isoformat())
    p.add_argument("--plantilla", default=str(Path(__file__).parent.parent / "assets" / "plantilla_memoria_MIC.docx"))
    p.add_argument("--reglas")
    a = p.parse_args()
    if not m.RE_REVISION.match(a.revision) or not m.fecha_iso(a.fecha):
        raise m.ErrorMIC("La revisión debe ser Rxx y la fecha AAAA-MM-DD.")
    reglas, ficha = m.cargar_reglas(a.reglas), m.leer_ficha(a.ficha)
    if not m.RE_CODIGO.fullmatch(ficha["codigo"]):
        raise m.ErrorMIC("La ficha no tiene un código MIC válido.")
    ruta = Path(a.salida) / f"{ficha['codigo']}_Memoria_{a.revision}.docx"
    if ruta.exists():
        raise m.ErrorMIC(f"{ruta.name} ya existe y las revisiones no se sobrescriben. Usar la siguiente con --revision.")
    mem = Memoria(ficha, reglas, json.loads(Path(a.textos).read_text(encoding="utf-8")), Document(a.plantilla), a.revision, a.fecha)
    mem.generar()
    ruta.parent.mkdir(parents=True, exist_ok=True)
    mem.doc.save(ruta)
    print(f"Creado: {ruta}\nSituación: {mem.situacion}\nCríticos: {len(m.criticas(mem.incs))} · Avisos: {len(mem.incs) - len(m.criticas(mem.incs))}")
    if mem.sin_texto:
        print("Apartados sin redactar: " + ", ".join(mem.sin_texto))
    if ficha["version_reglas"] != reglas["version"]:
        print(f"AVISO: la ficha usa las reglas {ficha['version_reglas']} y esta skill las {reglas['version']}.")
    for i in m.criticas(mem.incs):
        print(f"- {i['dato'] or i['puerta']}: {i['discrepancia']} → {i['accion']}")


if __name__ == "__main__":
    try:
        main()
    except (m.ErrorMIC, json.JSONDecodeError, FileNotFoundError) as e:
        sys.exit(f"ERROR: {e}")
