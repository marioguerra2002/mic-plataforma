"""Vigilancia de la normativa en el BOE, con su API de datos abiertos de legislación consolidada.

Solo avisa. La edición, la aplicabilidad y la verificación de cada norma las decide el técnico en la matriz del proyecto.
Las normas UNE, NFPA y similares no están en el BOE y no se pueden vigilar así.
"""
import asyncio
import datetime as dt
import logging
import re
import time

import httpx
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ..bd import Sesion, motor_bd
from ..config import ajustes
from ..modelos import CambioBoe, ConsultaBoe, Norma, NormaBoe, Proyecto
from ..motor import mic_core as m

registro = logging.getLogger("uvicorn.error")
RE_BOE = re.compile(r"BOE-[A-Z]-\d{4}-\d{1,6}")
VIGENTE = "Vigente"
PAUSAS = (2, 5)  # segundos entre intentos de una misma petición
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
REINTENTO = dt.timedelta(hours=1)
RONDA = 15 * 60  # segundos entre vistazos al calendario; así una consulta atrasada se hace al arrancar o al despertar el ordenador
CERROJO = 7_301_513  # evita dos comprobaciones a la vez


class NoResponde(m.ErrorMIC):
    pass


def ahora() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


# ---------- API del BOE ----------

def _pedir(cliente: httpx.Client, id_: str, que: str):
    for pausa in (*PAUSAS, None):  # el BOE devuelve de vez en cuando un 503 que se pasa solo
        try:
            r = cliente.get(f"{ajustes.boe_url}/id/{id_}/{que}", headers={"Accept": "application/json"})
        except httpx.HTTPError as e:
            if pausa is None:
                raise NoResponde("El BOE no responde. Comprueba la conexión a internet y vuelve a intentarlo.") from e
        else:
            if r.status_code < 500 or pausa is None:
                break
        time.sleep(pausa)
    if r.status_code == 404:
        raise m.ErrorMIC(f"El BOE no tiene texto consolidado de {id_}, así que no se puede vigilar.")
    if r.status_code != 200:
        raise NoResponde(f"El BOE ha respondido con el error {r.status_code}.")
    try:
        d = r.json()["data"]
    except (ValueError, KeyError, TypeError) as e:
        raise m.ErrorMIC("El BOE ha respondido con un formato que no se reconoce.") from e
    return d[0] if isinstance(d, list) and d else d or {}


def _texto(x) -> str:
    return str(x.get("texto") or "").strip() if isinstance(x, dict) else str(x or "").strip()


def _lista(x, clave) -> list[dict]:
    """El BOE envuelve las listas de varias formas: [{clave: [...]}], {clave: [...]} o un solo elemento."""
    if isinstance(x, list):
        return [z for y in x for z in _lista(y, clave)]
    if isinstance(x, dict):
        return _lista(x[clave], clave) if clave in x else [x]
    return []


def _dia(v) -> dt.date | None:
    try:
        return dt.datetime.strptime(str(v), "%Y%m%d").date()
    except ValueError:
        return None


def _fecha_disposicion(ref: dict) -> dt.date | None:
    """«…, por Real Decreto 770/2025, de 2 de septiembre» -> 2025-09-02. Solo si la disposición cambia la norma."""
    if re.search("CONFORMIDAD|DICTA", ref["relacion"].upper()):
        return None
    k = re.findall(r"/(\d{4}), de (\d{1,2}) de ([a-z]+)", ref["texto"].lower())
    try:
        return dt.date(int(k[-1][0]), MESES.index(k[-1][2]) + 1, int(k[-1][1])) if k else None
    except ValueError:
        return None


def leer(cliente: httpx.Client, id_: str) -> dict:
    d = _pedir(cliente, id_, "metadatos")
    titulo = _texto(d.get("titulo"))
    if not titulo:
        raise m.ErrorMIC("El BOE ha respondido con un formato que no se reconoce.")
    situacion = VIGENTE
    for campo, nombre in (("vigencia_agotada", "Vigencia agotada"), ("estatus_derogacion", "Derogada"), ("estatus_anulacion", "Anulada")):
        if d.get(campo) == "S":
            situacion = nombre
    a = _pedir(cliente, id_, "analisis")
    refs = _lista((a.get("referencias") or {}).get("posteriores") if isinstance(a, dict) else None, "posterior")
    posteriores = [{"id": str(x.get("id_norma") or ""), "relacion": _texto(x.get("relacion")), "texto": _texto(x.get("texto"))} for x in refs]
    # La «fecha_actualizacion» de los metadatos no sirve: el BOE la cambia también al retocar su base de datos. Cuenta la del último artículo
    # modificado y, como hay cambios que no llegan al texto consolidado (en el Código Técnico, los documentos básicos), la de la última disposición.
    bloques = _lista(_pedir(cliente, id_, "texto/indice"), "bloque")
    fechas = [_dia(b.get("fecha_actualizacion")) for b in bloques] + [_fecha_disposicion(x) for x in posteriores]
    actualizada = max((x for x in fechas if x), default=None)
    if actualizada is None:
        raise m.ErrorMIC("El BOE ha respondido con un formato que no se reconoce.")
    return {"titulo": titulo, "numero": _texto(d.get("numero_oficial")) or None, "situacion": situacion, "actualizada": actualizada, "posteriores": posteriores}


# ---------- comprobación ----------

def _fecha(d: dt.date) -> str:
    return d.strftime("%d/%m/%Y")


def _apuntar(s: Session, n: NormaBoe, d: dict) -> bool:
    """Guarda la respuesta y, si ya había otra anterior, anota qué ha cambiado."""
    textos = []
    if n.consultada:
        if n.situacion != d["situacion"]:
            textos.append(f"Ahora consta como «{d['situacion']}». Antes, «{n.situacion}».")
        textos += [" ".join(t for t in (x["relacion"], x["texto"], f"({x['id']})" if x["id"] else "") if t) for x in d["posteriores"] if x not in n.posteriores]
        if not textos and n.actualizada != d["actualizada"]:
            textos.append(f"El texto consolidado tiene cambios con fecha {_fecha(d['actualizada'])}.")
    if textos:
        s.add(CambioBoe(norma_id=n.id, detectado=ahora(), textos=textos))
    for k, v in d.items():
        setattr(n, k, v)
    n.consultada = n.intentada = ahora()
    n.error = None
    return bool(textos)


def comprobar(ids: list[str] | None = None, automatica: bool = False) -> dict:
    """Consulta las normas en el BOE, de una en una y fuera de las transacciones, para no bloquear la base de datos mientras responde."""
    with motor_bd.connect().execution_options(isolation_level="AUTOCOMMIT") as candado:
        if not candado.scalar(text("select pg_try_advisory_lock(:c)"), {"c": CERROJO}):
            raise m.ErrorMIC("Ya se está comprobando la normativa. Espera un momento.")
        try:
            if ids is None:
                with Sesion() as s:
                    ids = list(s.scalars(select(NormaBoe.id).order_by(NormaBoe.id)))
            r = {"comprobadas": 0, "cambiadas": 0, "fallidas": 0}
            caido, seguidas = None, 0
            with httpx.Client(timeout=30, follow_redirects=True) as cliente:
                for i in ids:
                    d, error = None, caido
                    if not caido:
                        try:
                            d, seguidas = leer(cliente, i), 0
                        except NoResponde as e:
                            error, seguidas = str(e), seguidas + 1
                            caido = error if seguidas == 2 else None  # dos seguidas: no se insiste con las demás
                        except m.ErrorMIC as e:
                            error = str(e)
                    with Sesion.begin() as s:
                        n = s.get(NormaBoe, i, with_for_update=True)
                        if n is None:
                            continue
                        if d:
                            r["comprobadas"] += 1
                            r["cambiadas"] += _apuntar(s, n, d)
                        else:
                            r["fallidas"] += 1
                            n.intentada, n.error = ahora(), error
            if ids:
                with Sesion.begin() as s:
                    s.add(ConsultaBoe(momento=ahora(), automatica=automatica, **r))
            return r
        finally:
            candado.execute(text("select pg_advisory_unlock(:c)"), {"c": CERROJO})


def pendientes() -> list[str]:
    """Normas a las que ya les toca: nunca consultadas o consultadas hace más de los días configurados."""
    t = ahora()
    with Sesion() as s:
        return [n.id for n in s.scalars(select(NormaBoe).order_by(NormaBoe.id))
                if (n.consultada is None or t - n.consultada >= dt.timedelta(days=ajustes.normativa_dias)) and (n.intentada is None or t - n.intentada >= REINTENTO)]


async def vigilar() -> None:
    await asyncio.sleep(10)
    while True:
        try:
            if ids := await asyncio.to_thread(pendientes):
                r = await asyncio.to_thread(comprobar, ids, True)
                registro.info("Normativa consultada en el BOE: %s", r)
        except m.ErrorMIC as e:
            registro.info("Normativa: %s", e)
        except Exception:  # un fallo aquí no debe apagar la vigilancia
            registro.exception("No se ha podido comprobar la normativa.")
        await asyncio.sleep(RONDA)


# ---------- lista vigilada ----------

def anadir(s: Session, texto: str) -> NormaBoe:
    k = RE_BOE.search(texto.upper())
    if not k:
        raise m.ErrorMIC("No encuentro el identificador del BOE. Tiene la forma BOE-A-2017-6606 y aparece en la página de la norma.")
    if s.get(NormaBoe, k[0]):
        raise m.ErrorMIC(f"{k[0]} ya se vigila.")
    with httpx.Client(timeout=30, follow_redirects=True) as cliente:
        d = leer(cliente, k[0])
    n = NormaBoe(id=k[0], **d, consultada=ahora(), intentada=ahora())
    s.add(n)
    s.flush()
    return n


def _corresponde(n: Norma, vigiladas: dict[str, NormaBoe]) -> NormaBoe | None:
    if n.boe is not None:
        return vigiladas.get(n.boe)
    ref = n.referencia or ""
    return next((v for v in vigiladas.values() if v.id in ref.upper() or (v.numero and re.search(rf"(?<!\d){re.escape(v.numero)}(?!\d)", ref))), None)


def _vigiladas(s: Session) -> dict[str, NormaBoe]:
    return {n.id: n for n in s.scalars(select(NormaBoe).order_by(NormaBoe.id))}


def _aviso(n: Norma, v: NormaBoe) -> str | None:
    """Qué debe mirar el técnico. Se apaga al poner una fecha de consulta posterior al cambio, salvo si la norma ya no está vigente."""
    if (n.aplicabilidad or "").casefold() == "no aplica" or not v.consultada:
        return None
    if v.situacion != VIGENTE:
        return f"Consta en el BOE como «{v.situacion}»."
    if n.fecha_consulta is None:
        return "Falta la fecha en la que se consultó."
    if v.actualizada > n.fecha_consulta:
        return f"Se modificó el {_fecha(v.actualizada)}, después de tu consulta."
    if any(c.detectado.date() > n.fecha_consulta for c in v.cambios):
        return "Se han detectado cambios después de tu consulta."
    return None


def con_avisos(s: Session, p: Proyecto, filas: list[dict]) -> list[dict]:
    vigiladas, normas = _vigiladas(s), {n.codigo: n for n in p.normativa}
    out = []
    for f in filas:
        n = normas[f["id"]]
        v = _corresponde(n, vigiladas)
        out.append({**f, "boe": n.boe, "vigilada": v and v.id, "comprobada": v and v.consultada, "aviso": _aviso(n, v) if v else None,
                    "cambios_boe": [t for c in v.cambios if n.fecha_consulta is None or c.detectado.date() >= n.fecha_consulta for t in c.textos] if v else []})
    return out


def enlazar(s: Session, p: Proyecto, codigo: str, boe: str | None) -> None:
    n = next((x for x in p.normativa if x.codigo == codigo), None)
    if n is None:
        raise m.ErrorMIC(f"No existe la norma {codigo}.")
    if boe and s.get(NormaBoe, boe) is None:
        raise m.ErrorMIC(f"{boe} no está entre las normas que se vigilan.")
    n.boe = boe


def panorama(s: Session) -> dict:
    vigiladas = _vigiladas(s)
    usos = {i: [] for i in vigiladas}
    for n, codigo, id_ in s.execute(select(Norma, Proyecto.codigo, Proyecto.id).join(Proyecto, Proyecto.id == Norma.proyecto_id).order_by(Proyecto.codigo, Norma.codigo)):
        if v := _corresponde(n, vigiladas):
            usos[v.id].append({"proyecto": id_, "codigo": codigo, "norma": n.codigo, "aviso": _aviso(n, v)})
    ultimas = [v.consultada for v in vigiladas.values()]
    return {"dias": ajustes.normativa_dias, "avisos": sum(bool(u["aviso"]) for x in usos.values() for u in x),
            "proxima": min(ultimas) + dt.timedelta(days=ajustes.normativa_dias) if ajustes.normativa_dias and ultimas and all(ultimas) else None,
            "normas": [{"id": v.id, "titulo": v.titulo, "situacion": v.situacion, "actualizada": v.actualizada, "consultada": v.consultada, "error": v.error,
                        "usos": usos[v.id], "cambios": [{"detectado": c.detectado, "textos": c.textos} for c in v.cambios[:10]],
                        "url": f"https://www.boe.es/buscar/act.php?id={v.id}"} for v in vigiladas.values()],
            "consultas": [{k: getattr(c, k) for k in ("momento", "automatica", "comprobadas", "cambiadas", "fallidas")}
                          for c in s.scalars(select(ConsultaBoe).order_by(ConsultaBoe.id.desc()).limit(10))]}
