"""Envío de correos con Flask-Mail (Gmail por SMTP con contraseña de aplicación).

- Si no hay credenciales (MAIL_USERNAME vacío) no se envía nada; en modo debug
  el correo se escribe en la consola del servidor para poder probar los enlaces.
- Un fallo de SMTP nunca rompe la petición: se registra en el log y se sigue.
- Las direcciones de dominios reservados (.test, .example, .invalid, .localhost)
  se omiten: son cuentas de prueba que no reciben correo.
"""
import html
import re
from functools import lru_cache
from pathlib import Path

from flask import current_app, render_template
from flask_mail import Message

from app.extensions import mail

DOMINIOS_DE_PRUEBA = (".test", ".example", ".invalid", ".localhost")

# El logo viaja DENTRO del correo (imagen incrustada "cid:"), así se ve aunque el sitio
# corra en localhost o el cliente de correo bloquee imágenes externas.
LOGO_CID = "logo-yq"


@lru_cache(maxsize=1)
def _logo(carpeta_static):
    return (Path(carpeta_static) / "img" / "logo-correo.png").read_bytes()


def _entregable(correo):
    correo = (correo or "").strip().lower()
    return bool(correo) and "@" in correo and not correo.endswith(DOMINIOS_DE_PRUEBA)


def html_a_texto(contenido):
    """Versión en texto plano del correo (para clientes de correo sin HTML)."""
    contenido = re.sub(r"(?is)<(style|head)\b.*?</\1>", "", contenido)
    contenido = re.sub(r"(?is)<a\b[^>]*>\s*(<img[^>]*>\s*)?</a>", "", contenido)  # enlaces sin texto (logo)
    contenido = re.sub(r'(?is)<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', r"\2 (\1)", contenido)
    contenido = re.sub(r"(?i)<br\s*/?>|</(p|tr|h1|h2|div|li)>", "\n", contenido)
    contenido = html.unescape(re.sub(r"<[^>]+>", "", contenido))
    lineas = [re.sub(r"[ \t]+", " ", linea).strip() for linea in contenido.splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lineas)).strip()


def enviar_correo(destinos, asunto, plantilla, **contexto):
    """Renderiza `emails/<plantilla>.html` y lo envía a cada destino por separado.

    Devuelve cuántos correos se enviaron.
    """
    if isinstance(destinos, str):
        destinos = [destinos]
    destinos = list(dict.fromkeys(d.strip().lower() for d in destinos if _entregable(d)))
    if not destinos:
        return 0

    cuerpo_html = render_template(f"emails/{plantilla}.html", asunto=asunto, **contexto)
    cuerpo_texto = html_a_texto(cuerpo_html)

    configurado = current_app.config.get("MAIL_USERNAME") and current_app.config.get("MAIL_PASSWORD")
    if not configurado and not current_app.testing:
        if current_app.debug:
            current_app.logger.warning("Correo sin enviar (falta MAIL_USERNAME o MAIL_PASSWORD) a %s: %s\n%s",
                                       ", ".join(destinos), asunto, cuerpo_texto)
        return 0

    enviados = 0
    try:
        with mail.connect() as conexion:
            for destino in destinos:
                msg = Message(asunto, recipients=[destino], body=cuerpo_texto, html=cuerpo_html)
                msg.attach("logo.png", "image/png", _logo(current_app.static_folder), "inline",
                           headers={"Content-ID": f"<{LOGO_CID}>"})
                conexion.send(msg)
                enviados += 1
    except Exception:  # noqa: BLE001 - un fallo de SMTP no debe tumbar la reserva
        current_app.logger.exception("No se pudo enviar el correo «%s» a %s", asunto, destinos)
    return enviados


# Compatibilidad con el nombre anterior
def enviar_email(destino, asunto, cuerpo):
    return enviar_correo(destino, asunto, "simple", texto=cuerpo)
