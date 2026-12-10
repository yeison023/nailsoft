"""Enlaces firmados para crear o restablecer la contraseña.

El token incluye un fragmento del hash actual de la contraseña: en cuanto la
persona la cambia, cualquier enlace anterior deja de servir (son de un solo uso).
"""
from flask import current_app
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from app.extensions import db
from app.models.user import User

SALT = "yq-contrasena"
VIGENCIA = {
    "recuperar": 60 * 60,           # 1 hora
    "invitacion": 7 * 24 * 60 * 60,  # 7 días para cuentas nuevas creadas por el admin
}


def _serializer():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt=SALT)


def _huella(user):
    return (user.password or "")[-16:]


def generar_token(user, tipo="recuperar"):
    return _serializer().dumps({"id": user.id, "h": _huella(user), "t": tipo})


def leer_token(token):
    """Devuelve (usuario, tipo) o (None, motivo) si el enlace no sirve."""
    try:
        datos, emitido = _serializer().loads(token, max_age=max(VIGENCIA.values()), return_timestamp=True)
    except SignatureExpired:
        return None, "vencido"
    except BadSignature:
        return None, "invalido"

    tipo = datos.get("t", "recuperar")
    from datetime import datetime, timezone
    edad = (datetime.now(timezone.utc) - emitido).total_seconds()
    if edad > VIGENCIA.get(tipo, VIGENCIA["recuperar"]):
        return None, "vencido"

    user = db.session.get(User, datos.get("id"))
    if not user or not user.activo or _huella(user) != datos.get("h"):
        return None, "usado"
    return user, tipo
