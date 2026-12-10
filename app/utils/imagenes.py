"""Validación de las fotos de servicios (sin dependencias: se revisa la firma del archivo).

El navegador ya reduce la foto antes de subirla (ver admin/_imagen_servicio.html);
aquí solo se comprueba que sea una imagen real y que no sea demasiado pesada.
"""
from pathlib import Path

from flask import current_app

MAX_BYTES = 1_500_000

FIRMAS = (
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
)


def tipo_de_imagen(datos):
    for firma, tipo in FIRMAS:
        if datos.startswith(firma):
            return tipo
    if datos[:4] == b"RIFF" and datos[8:12] == b"WEBP":
        return "image/webp"
    return None


def leer_imagen_subida(archivo):
    """Devuelve (bytes, tipo) o lanza ValueError con un mensaje para la administradora."""
    datos = archivo.read(MAX_BYTES + 1)
    if not datos:
        raise ValueError("El archivo de la imagen está vacío.")
    if len(datos) > MAX_BYTES:
        raise ValueError("La imagen pesa más de 1,5 MB. Usa una foto más liviana.")
    tipo = tipo_de_imagen(datos)
    if not tipo:
        raise ValueError("La imagen debe ser JPG, PNG o WebP.")
    return datos, tipo


def leer_foto_galeria(archivo):
    """Foto de la galería del spa (static/img/trabajo-<archivo>.jpg)."""
    from app.routes.public import GALERIA

    if archivo not in {a for a, _, _ in GALERIA}:
        raise ValueError("La foto elegida no existe.")
    ruta = Path(current_app.static_folder) / "img" / f"trabajo-{archivo}.jpg"
    return ruta.read_bytes(), "image/jpeg"
