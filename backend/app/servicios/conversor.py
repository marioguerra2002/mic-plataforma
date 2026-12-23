"""Cliente del servicio que convierte entre DWG y DXF."""
import httpx

from ..config import ajustes
from ..motor import mic_core as m


def _convertir(destino: str, contenido: bytes) -> bytes:
    try:
        r = httpx.post(f"{ajustes.conversor_url}/{destino}", content=contenido, timeout=120, trust_env=False)
    except httpx.HTTPError as e:
        raise m.ErrorMIC("El conversor de DWG no responde. Mientras tanto se puede usar DXF.") from e
    if r.status_code != 200:
        raise m.ErrorMIC("El conversor no ha podido leer el plano. Guardarlo como DXF en AutoCAD y subirlo de nuevo.")
    return r.content


def dxf_a_dwg(contenido: bytes) -> bytes:
    return _convertir("dwg", contenido)


def dwg_a_dxf(contenido: bytes) -> bytes:
    return _convertir("dxf", contenido)
