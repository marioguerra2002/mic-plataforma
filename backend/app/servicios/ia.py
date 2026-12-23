"""Peticiones a la IA: la API de Claude o un modelo local con Ollama. Sin configurar, todo está desactivado y no se envía nada."""
from typing import Literal, TypeVar

import anthropic
import httpx
from pydantic import BaseModel, ValidationError

from ..config import ajustes
from ..motor import mic_core as m

T = TypeVar("T", bound=BaseModel)
Origen = Literal["local", "claude"]
MOTIVOS = {"max_tokens": "es demasiado largo", "refusal": "la IA lo ha rechazado"}
SALIDA_LOCAL = 8_000  # tokens que se reservan para la respuesta del modelo local
LETRAS_POR_TOKEN = 3  # a la baja, para no pasarse


def hay_clave() -> bool:
    return bool(ajustes.clave_ia.get_secret_value().strip())


def para_planos() -> Origen | None:
    """Los planos solo se leen con Claude: los modelos locales no se han probado con ellos."""
    return "claude" if hay_clave() else None


def para_memoria() -> Origen | None:
    """Si hay un modelo local configurado se usa ese, y los textos no salen a internet."""
    return "local" if ajustes.ia_local_modelo.strip() else "claude" if hay_clave() else None


def exigir(origen: Origen | None, funcion: str) -> Origen:
    if origen is None:
        raise m.ErrorMIC(f"{funcion} está desactivada: falta configurar la IA.")
    return origen


def nombre(origen: Origen) -> str:
    return ajustes.ia_local_modelo.strip() if origen == "local" else ajustes.modelo_ia


def poco_segura(confianza: int | None) -> bool:
    return confianza is None or confianza < ajustes.confianza_minima


def preguntar(origen: Origen, instrucciones: str, contenido: list[dict], esquema: type[T], fallo: str) -> T:
    """Devuelve la respuesta con la forma de `esquema`. `fallo` encabeza el error, como «No se ha podido leer el plano»."""
    texto = (_local if origen == "local" else _claude)(instrucciones, contenido, esquema, fallo)
    try:
        return esquema.model_validate_json(texto)
    except ValidationError as e:
        raise m.ErrorMIC("La respuesta de la IA no tiene el formato esperado. No se ha cambiado nada; prueba otra vez.") from e


# ---------- API de Claude ----------

def _cliente() -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=ajustes.clave_ia.get_secret_value().strip(), timeout=280, max_retries=1)


def _claude(instrucciones: str, contenido: list[dict], esquema: type[BaseModel], fallo: str) -> str:
    try:
        with _cliente().beta.messages.stream(
            model=ajustes.modelo_ia,
            max_tokens=64_000,
            system=instrucciones,
            messages=[{"role": "user", "content": contenido}],
            output_config={"effort": "high", "format": {"type": "json_schema", "schema": anthropic.transform_schema(esquema)}},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        ) as flujo:
            r = flujo.get_final_message()
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as e:
        raise m.ErrorMIC("La API de Claude no acepta la clave. Revisa MIC_CLAVE_IA en el archivo .env.") from e
    except anthropic.RateLimitError as e:
        raise m.ErrorMIC("Se ha llegado al límite de uso de la API de Claude. Prueba más tarde.") from e
    except anthropic.APIStatusError as e:
        raise m.ErrorMIC(f"{fallo}: la API de Claude ha dado el error {e.status_code}. {e.message}") from e
    except anthropic.APIConnectionError as e:
        raise m.ErrorMIC("No se ha podido conectar con la API de Claude. Comprueba la conexión a internet.") from e
    if r.stop_reason != "end_turn":
        raise m.ErrorMIC(f"{fallo}: {MOTIVOS.get(r.stop_reason, 'la respuesta ha llegado incompleta')}. No se ha cambiado nada.")
    return next((b.text for b in reversed(r.content) if b.type == "text"), "")


# ---------- modelo local ----------

def _cliente_local() -> httpx.Client:
    return httpx.Client(base_url=ajustes.ia_local_url.rstrip("/"), timeout=httpx.Timeout(600, connect=5), trust_env=False)


def _local(instrucciones: str, contenido: list[dict], esquema: type[BaseModel], fallo: str) -> str:
    texto = "\n".join(c["text"] for c in contenido)
    # Ollama recorta sin avisar lo que no le cabe, y se revisaría solo una parte.
    if (len(instrucciones) + len(texto)) / LETRAS_POR_TOKEN + SALIDA_LOCAL > ajustes.ia_local_contexto:
        raise m.ErrorMIC(f"{fallo}: es demasiado largo para el modelo local. No se ha cambiado nada.")
    try:
        with _cliente_local() as c:
            r = c.post("/api/chat", json={
                "model": nombre("local"), "stream": False, "think": ajustes.ia_local_piensa, "format": esquema.model_json_schema(),
                "messages": [{"role": "system", "content": instrucciones}, {"role": "user", "content": texto}],
                "options": {"num_ctx": ajustes.ia_local_contexto, "num_predict": SALIDA_LOCAL, "temperature": 0}})
    except httpx.TimeoutException as e:
        raise m.ErrorMIC(f"{fallo}: el modelo local ha tardado demasiado. No se ha cambiado nada.") from e
    except httpx.HTTPError as e:
        raise m.ErrorMIC("El modelo local no responde. Comprueba que Ollama está abierto en este ordenador.") from e
    if r.status_code == 404:
        raise m.ErrorMIC(f"El modelo «{nombre('local')}» no está descargado en Ollama.")
    if r.status_code != 200:
        raise m.ErrorMIC(f"{fallo}: el modelo local ha dado el error {r.status_code}. No se ha cambiado nada.")
    d = r.json()
    if d.get("done_reason") != "stop":
        raise m.ErrorMIC(f"{fallo}: la respuesta ha llegado incompleta. No se ha cambiado nada.")
    return d["message"]["content"]
