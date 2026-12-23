"""Peticiones a la API de Claude. Sin MIC_CLAVE_IA todo está desactivado y no se envía nada fuera."""
from typing import TypeVar

import anthropic
from pydantic import BaseModel, ValidationError

from ..config import ajustes
from ..motor import mic_core as m

T = TypeVar("T", bound=BaseModel)
MOTIVOS = {"max_tokens": "es demasiado largo", "refusal": "la IA lo ha rechazado"}


def activa() -> bool:
    return bool(ajustes.clave_ia.get_secret_value().strip())


def exigir(funcion: str) -> None:
    if not activa():
        raise m.ErrorMIC(f"{funcion} está desactivada: falta la clave de la API.")


def _cliente() -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=ajustes.clave_ia.get_secret_value().strip(), timeout=280, max_retries=1)


def preguntar(instrucciones: str, contenido: list[dict], esquema: type[T], fallo: str) -> T:
    """Devuelve la respuesta con la forma de `esquema`. `fallo` encabeza el error, como «No se ha podido leer el plano»."""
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
    texto = next((b.text for b in reversed(r.content) if b.type == "text"), "")
    try:
        return esquema.model_validate_json(texto)
    except ValidationError as e:
        raise m.ErrorMIC("La respuesta de la IA no tiene el formato esperado. No se ha cambiado nada; prueba otra vez.") from e
