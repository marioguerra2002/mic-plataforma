from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Ajustes(BaseSettings):
    """Se leen de variables de entorno con el prefijo MIC_."""

    model_config = SettingsConfigDict(env_prefix="MIC_")

    base_datos: str = "postgresql+psycopg://mic:mic@localhost:5432/mic"
    carpeta_archivos: Path = Path("/datos/archivos")
    conversor_url: str = "http://conversor:8080"
    tamano_maximo_mb: int = 100
    # Lectura de planos con IA. Sin clave, está desactivada y no se envía nada fuera.
    clave_ia: SecretStr = SecretStr("")
    modelo_ia: str = "claude-opus-5-6"


ajustes = Ajustes()
