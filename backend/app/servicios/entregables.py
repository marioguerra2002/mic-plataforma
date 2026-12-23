"""Generación de memoria, auditoría, plano y modelo 3D como revisiones del expediente."""
import datetime as dt
import shutil

from docx import Document as Word
from sqlalchemy.orm import Session

from ..modelos import Auditoria, Documento, Proyecto
from ..motor import PLANTILLA_MEMORIA, REGLAS
from ..motor import auditoria as motor_auditoria
from ..motor import memoria as motor_memoria
from ..motor import mic_core as m
from . import archivos, conversor, fichas, mediciones, modelo3d, plano, planobase, red

SECCIONES = {"objeto": "1. Objeto", "antecedentes": "2. Antecedentes", "instalacion_existente": "5. Instalación existente",
             "instalacion_proyectada": "6. Instalación proyectada", "bases_diseno": "7. Bases de diseño",
             "solucion_adoptada": "9. Solución adoptada", "resultados_calculo": "10. Resultados de cálculo"}
# Tipo de documento del expediente -> tipo que entiende la auditoría
AUDITABLES = {"Anexo": "Anexo", "Mediciones": "Mediciones", "Plano": "Planos", "Presupuesto": "Presupuesto"}


def _memoria(p: Proyecto, f: dict, textos: dict, revision: str):
    return motor_memoria.Memoria(f, REGLAS, {k: v for k, v in textos.items() if v.strip()}, Word(str(PLANTILLA_MEMORIA)), revision,
                                 dt.date.today().isoformat())


def avisos_textos(p: Proyecto, textos: dict) -> list[str]:
    """Lo que impediría generar la memoria: cifras o normas a mano, conclusiones no permitidas, datos inexistentes."""
    try:
        _memoria(p, fichas.leer(p), textos, "R00").revisar_textos(list(SECCIONES))
    except m.ErrorMIC as e:
        return [x.removeprefix("- ") for x in str(e).split("\n")[1:]]
    return []


def generar_memoria(s: Session, p: Proyecto) -> Documento:
    f = fichas.leer(p)
    n = archivos.siguiente_revision(s, p, "Memoria")
    mem = _memoria(p, f, p.textos, fichas.rev(n))
    mem.generar()
    tmp = archivos.carpeta_temporal(p)
    try:
        ruta = tmp / f"{p.codigo}_Memoria_{fichas.rev(n)}.docx"
        mem.doc.save(str(ruta))
        return archivos.guardar(s, p, ruta, "Memoria", generado=True, revision=n, huella=m.huella(f), situacion=mem.situacion)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def huella_mediciones(p: Proyecto, f: dict) -> str:
    return mediciones.huella(mediciones.lista(p, red.escena(p, f), f), f)


def desactualizado(p: Proyecto, f: dict, d: Documento, h_mediciones=None) -> bool:
    """Se generó con datos que han cambiado después."""
    if not d.generado or not d.huella_ficha or d.tipo == "Auditoria":
        return False
    if d.tipo == "Mediciones":
        return d.huella_ficha != (h_mediciones or huella_mediciones(p, f))
    return d.huella_ficha != m.huella(f) or (d.red_version is not None and d.red_version != p.red_version)


def auditar(s: Session, p: Proyecto, memoria: Documento | None, otros: list[Documento]) -> Auditoria:
    from . import revision  # usa a su vez los avisos de este módulo
    f = fichas.leer(p)
    a, tipos = motor_auditoria.Auditoria(f, REGLAS), set()
    if memoria is not None and not memoria.nombre.lower().endswith(".docx"):
        raise m.ErrorMIC("La memoria debe ser el Word (.docx).")
    lista = [("Memoria", memoria)] if memoria else []
    for d in otros:
        if d.tipo not in AUDITABLES:
            raise m.ErrorMIC(f"{d.nombre}: un documento de tipo «{d.tipo}» no se puede auditar.")
        lista.append((AUDITABLES[d.tipo], d))
    for tipo, d in lista:
        a.documento(tipo, archivos.ruta(d))
        tipos.add(tipo)
        if tipo != "Memoria" and desactualizado(p, f, d):  # la memoria lo comprueba el motor
            a.add("documento_desactualizado", "G4", d.nombre, "Los datos, el trazado o los precios han cambiado desde que se generó.",
                  "Las cantidades pueden no coincidir con el resto del expediente.", f"Volver a generar {tipo.lower()}.")
    if memoria:
        revision.a_auditoria(p, a)
    a.cerrar(tipos, False)
    n = archivos.siguiente_revision(s, p, "Auditoria")
    tmp = archivos.carpeta_temporal(p)
    try:
        ruta = tmp / f"{p.codigo}_Auditoria_{fichas.rev(n)}.xlsx"
        motor_auditoria.escribir(a, ruta, [d.nombre for _, d in lista])
        doc = archivos.guardar(s, p, ruta, "Auditoria", generado=True, revision=n, huella=m.huella(f), situacion=a.veredicto)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    x = Auditoria(proyecto_id=p.id, documento_id=doc.id, revision=n, ficha_revision=p.ficha_revision, veredicto=a.veredicto, puertas=a.puertas,
                  incidencias=a.incs, comprobado=a.hecho, no_comprobado=a.no_hecho)
    s.add(x)
    s.flush()
    s.refresh(x)
    return x


def _con_dwg(formatos: set[str], generar) -> list:
    """El DWG se obtiene del DXF; si solo se ha pedido DWG, el DXF intermedio no se guarda."""
    pedidos = set(formatos)
    if "dwg" in pedidos:
        formatos = (pedidos - {"dwg"}) | {"dxf"}
    rutas = generar(formatos)
    if "dwg" in pedidos:
        dxf = next(r for r in rutas if r.suffix == ".dxf")
        dwg = dxf.with_suffix(".dwg")
        dwg.write_bytes(conversor.dxf_a_dwg(dxf.read_bytes()))
        rutas.append(dwg)
        if "dxf" not in pedidos:
            rutas.remove(dxf)
    return rutas


def _entregar(s, p, tipo, formatos, generar) -> list[Documento]:
    f, incs = fichas.situacion(p)
    esc = red.escena(p, f)
    borrador = fichas.es_borrador(incs) or bool(esc["faltan"])
    n = archivos.siguiente_revision(s, p, tipo)
    tmp = archivos.carpeta_temporal(p)
    try:
        destino = tmp / f"{p.codigo}_{tipo}_{fichas.rev(n)}"
        rutas = _con_dwg(formatos, lambda fs: generar(esc, red.rotulo(p, f, borrador, fichas.rev(n)), destino, fs))
        return [archivos.guardar(s, p, r, tipo, generado=True, revision=n, huella=m.huella(f), red_version=p.red_version,
                                 situacion="BORRADOR, no emitir" if borrador else "EN REVISIÓN") for r in rutas]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def generar_plano(s: Session, p: Proyecto, formatos: set[str], escala: int | None) -> list[Documento]:
    b = p.plano_base
    base = planobase.colocar(b.geometria, b.dx, b.dy, b.escala) if b and b.visible else None
    return _entregar(s, p, "Plano", formatos, lambda esc, rot, destino, fs: plano.generar(esc, rot, destino, fs, base, escala))


def generar_modelo(s: Session, p: Proyecto, formatos: set[str]) -> list[Documento]:
    return _entregar(s, p, "Modelo3D", formatos, lambda esc, rot, destino, fs: modelo3d.generar(esc, destino, fs))


def generar_mediciones(s: Session, p: Proyecto) -> Documento:
    f, incs = fichas.situacion(p)
    esc = red.escena(p, f)
    med = mediciones.lista(p, esc, f)
    borrador = fichas.es_borrador(incs) or bool(esc["faltan"])
    n = archivos.siguiente_revision(s, p, "Mediciones")
    tmp = archivos.carpeta_temporal(p)
    try:
        rot = red.rotulo(p, f, borrador, fichas.rev(n))
        ruta = tmp / f"{p.codigo}_Mediciones_{fichas.rev(n)}.xlsx"
        mediciones.escribir(med, rot, ruta)
        return archivos.guardar(s, p, ruta, "Mediciones", generado=True, revision=n, huella=mediciones.huella(med, f), red_version=p.red_version,
                                situacion=rot["situacion"])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
