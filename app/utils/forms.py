import re

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_PASSWORD = 8


def limpiar(valor):
    return (valor or "").strip()


def normalizar_email(valor):
    return limpiar(valor).lower()


def validar_usuario(name, email, password=None, password_requerida=True):
    """Devuelve una lista de errores (vacía si todo está bien)."""
    errores = []
    if not name:
        errores.append("El nombre es obligatorio.")
    if not EMAIL_RE.match(email or ""):
        errores.append("El correo electrónico no es válido.")
    if password_requerida or password:
        if len(password or "") < MIN_PASSWORD:
            errores.append(f"La contraseña debe tener al menos {MIN_PASSWORD} caracteres.")
    return errores
