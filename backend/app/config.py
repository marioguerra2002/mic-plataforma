from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Ajustes(BaseSettings):
    """Se leen de variables de entorno con el prefijo MIC_."""

    model_config = SettingsConfigDict(env_prefix="MIC_")

    base_datos: str = "postgresql+psycopg://mic:mic@localhost:5432/mic"
    carpeta_archivos: Path = Path("/datos/archivos")
    conversor_url: str = "http://conversor:8080"
    tamano_maximo_mb: int = 100


ajustes = Ajustes()
