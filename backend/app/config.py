from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Ajustes(BaseSettings):
    """Se leen de variables de entorno con el prefijo MIC_."""

    model_config = SettingsConfigDict(env_prefix="MIC_")

    base_datos: str = "postgresql+psycopg://mic:mic@localhost:5432/mic"
    carpeta_archivos: Path = Path("/datos/archivos")
    conversor_url: str = "http://conversor:8080"
    tamano_maximo_mb: int = 100
    # Nombres con los que se abre la web, separados por comas, además de localhost, una IP o un nombre .local.
    hosts: str = ""
    # Lectura de planos y revisión de la memoria con IA. Sin clave, está desactivada y no se envía nada fuera.
    clave_ia: SecretStr = SecretStr("")
    # Cada cuántos días se consulta en el BOE la normativa vigilada. Con 0 solo se consulta a mano.
    normativa_dias: int = Field(7, ge=0, le=365)
    boe_url: str = "https://www.boe.es/datosabiertos/api/legislacion-consolidada"
    modelo_ia: str = "claude-opus-5-6"
    # Modelo local (Ollama) para revisar la memoria. Sin nombre de modelo, no se usa.
    ia_local_modelo: str = ""
    ia_local_url: str = "http://host.docker.internal:11434"
    ia_local_contexto: int = Field(32_768, ge=8_192)
    ia_local_piensa: bool = False
    # Por debajo de esta confianza, lo que propone la IA hay que comprobarlo a mano antes de usarlo.
    confianza_minima: int = Field(80, ge=0, le=100)


ajustes = Ajustes()
