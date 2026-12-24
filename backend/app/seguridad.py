"""Impide que otra página abierta en el mismo navegador use la plataforma. No sustituye a tener usuarios y contraseña."""
import ipaddress
from urllib.parse import urlsplit

from fastapi.responses import JSONResponse

from .config import ajustes

LECTURA = {"GET", "HEAD", "OPTIONS"}


def _nombre(host: str) -> str:
    try:
        return (urlsplit(f"//{host}").hostname or "").rstrip(".")
    except ValueError:
        return ""


def host_admitido(host: str) -> bool:
    """El propio ordenador, una dirección IP o un nombre de la red local. Un dominio de internet podría apuntar aquí sin permiso (DNS rebinding)."""
    n = _nombre(host)
    if n == "localhost" or n.endswith(".local") or n in {x.strip().lower() for x in ajustes.hosts.split(",") if x.strip()}:
        return True
    try:
        ipaddress.ip_address(n)
        return True
    except ValueError:
        return False


class SoloDesdeLaPlataforma:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and (motivo := self._rechazo(scope)):
            return await JSONResponse({"detail": motivo}, 403)(scope, receive, send)
        await self.app(scope, receive, send)

    @staticmethod
    def _rechazo(scope) -> str | None:
        c = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        host = c.get("host", "")
        if not host_admitido(host):
            return "Esta dirección no está admitida. Si es la de la plataforma, añádela a MIC_HOSTS en el archivo .env."
        if scope["method"] in LECTURA:
            return None
        origen = c.get("origin")
        if c.get("sec-fetch-site") == "cross-site" or (origen is not None and urlsplit(origen).netloc.lower() != host.lower()):
            return "La petición viene de otra página web y no se ha aceptado."
        return None
