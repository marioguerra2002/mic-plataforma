"""Programas de las skills MIC. Son los mismos que usa Claude: aquí no se duplica ninguna regla.

Los módulos se importan entre sí por su nombre corto (`import mic_core`), así que la carpeta se añade a la ruta.
"""
import sys
from pathlib import Path

CARPETA = Path(__file__).parent
if str(CARPETA) not in sys.path:
    sys.path.insert(0, str(CARPETA))

import auditoria  # noqa: E402
import ficha  # noqa: E402
import memoria  # noqa: E402
import mic_core  # noqa: E402

REGLAS = mic_core.cargar_reglas()
PLANTILLA_MEMORIA = CARPETA / "plantilla_memoria_MIC.docx"
