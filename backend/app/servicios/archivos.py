"""Archivos del expediente: nombres, carpetas del manual y revisiones."""
import hashlib
import re
import shutil
import uuid
import zipfile
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import ajustes
from ..modelos import Documento, Proyecto
from ..motor import mic_core as m

CARPETAS = ["00_Encargo", "01_Datos_Recibidos", "02_Inspeccion", "03_Bases_Diseno", "04_Calculos", "05_Planos",
            "06_Memoria_y_Anexos", "07_Mediciones", "08_Revision_y_Emision", "09_Obra_y_Legalizacion", "10_Historico"]
GENERADOS = {"FichaMaestra": "03_Bases_Diseno", "Memoria": "06_Memoria_y_Anexos", "Auditoria": "08_Revision_y_Emision",
             "Plano": "05_Planos", "Modelo3D": "05_Planos", "Mediciones": "07_Mediciones"}
SUBIDOS = {"Presupuesto": "00_Encargo", "Plano recibido": "01_Datos_Recibidos", "Ficha técnica": "01_Datos_Recibidos",
           "Visita y fotos": "02_Inspeccion", "Anexo": "04_Calculos", "Plano": "05_Planos", "Memoria": "06_Memoria_y_Anexos",
           "Mediciones": "07_Mediciones", "Otro": "01_Datos_Recibidos"}
EXTENSIONES = {".pdf", ".docx", ".xlsx", ".xlsm", ".csv", ".txt", ".md", ".json", ".png", ".jpg", ".jpeg", ".webp", ".heic",
               ".dxf", ".dwg", ".step", ".stp", ".glb", ".stl", ".ifc", ".zip"}


def nombre_seguro(nombre: str) -> str:
    n = re.sub(r"[^\w .()\-]", "_", Path(nombre.replace("\\", "/")).name).strip(" .")
    if not n or Path(n).suffix.lower() not in EXTENSIONES:
        raise m.ErrorMIC(f"No se admite el archivo «{nombre}». Formatos: {', '.join(sorted(x[1:] for x in EXTENSIONES))}.")
    return n[-150:]


def ruta(d: Documento) -> Path:
    return ajustes.carpeta_archivos / str(d.proyecto_id) / str(d.id) / d.nombre


def comprobar_tamano_real(archivo: Path, tope_mb: int) -> None:
    """Un Excel o un Word van comprimidos: unos pocos KB pueden ocupar gigas al abrirlos."""
    if archivo.suffix.lower() not in {".xlsx", ".xlsm", ".docx"}:
        return
    try:
        with zipfile.ZipFile(archivo) as z:
            total = sum(x.file_size for x in z.infolist() if x.filename.lower().endswith((".xml", ".rels")))
    except zipfile.BadZipFile as e:
        raise m.ErrorMIC(f"{archivo.name} está dañado y no se puede abrir.") from e
    if total > tope_mb * 1024 * 1024:
        raise m.ErrorMIC(f"{archivo.name} tiene demasiado contenido para leerlo aquí. Quita las hojas y filas que sobren.")


def carpeta_temporal(p: Proyecto) -> Path:
    c = ajustes.carpeta_archivos / str(p.id) / f"tmp-{uuid.uuid4().hex}"
    c.mkdir(parents=True)
    return c


def siguiente_revision(s: Session, p: Proyecto, tipo: str) -> int:
    return (s.scalar(select(func.max(Documento.revision)).where(
        Documento.proyecto_id == p.id, Documento.tipo == tipo, Documento.generado)) or 0) + 1


def guardar(s: Session, p: Proyecto, origen: Path, tipo: str, *, nombre: str | None = None, generado=False, revision=None,
            huella=None, huella_textos=None, red_version=None, situacion=None, dato=None, id_=None) -> Documento:
    """Mueve el archivo a su sitio definitivo y lo registra. Un archivo guardado no se sobrescribe nunca."""
    nombre = nombre or origen.name
    existentes = set(s.scalars(select(Documento.nombre).where(Documento.proyecto_id == p.id, Documento.tipo == tipo)))
    if generado and nombre in existentes:
        raise m.ErrorMIC(f"{nombre} ya existe y las revisiones no se sobrescriben.")
    base, n = Path(nombre), 2
    while nombre in existentes:
        nombre, n = f"{base.stem} ({n}){base.suffix}", n + 1
    with origen.open("rb") as f:
        sha = hashlib.file_digest(f, "sha256").hexdigest()
    d = Documento(id=id_ or uuid.uuid4(), dato=dato, proyecto_id=p.id, tipo=tipo, nombre=nombre, revision=revision, generado=generado,
                  carpeta=(GENERADOS if generado else SUBIDOS)[tipo], tamano=origen.stat().st_size, sha256=sha,
                  huella_ficha=huella, huella_textos=huella_textos, red_version=red_version, situacion=situacion)
    destino = ruta(d)
    destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(origen, destino)
    s.add(d)
    s.flush()
    return d
