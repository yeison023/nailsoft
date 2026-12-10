"""Configuración de NailSoft.

Todos los secretos se leen de variables de entorno. En local se cargan desde
el archivo `.env` (ver `.env.example`); en Vercel se definen en
Project Settings -> Environment Variables.
"""
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.pool import NullPool

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _bool(name, default=False):
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "si", "sí")


def _database_url():
    url = os.getenv("DATABASE_URL", "").strip()
    if not url:
        # Base de datos local por defecto para desarrollo.
        return f"sqlite:///{(BASE_DIR / 'instance' / 'nailsoft.db').as_posix()}"
    # Supabase/Heroku entregan "postgres://" o "postgresql://": usamos el driver psycopg 3.
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


def _engine_options(url):
    if not url.startswith("postgresql"):
        return {}
    options = {"pool_pre_ping": True}
    if os.getenv("VERCEL"):
        # En serverless cada invocación es efímera: no mantenemos un pool propio,
        # delegamos en el pooler de Supabase (Supavisor, modo transacción, puerto 6543),
        # que no soporta sentencias preparadas.
        options["poolclass"] = NullPool
        options["connect_args"] = {"prepare_threshold": None}
    return options


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY")

    SQLALCHEMY_DATABASE_URI = _database_url()
    SQLALCHEMY_ENGINE_OPTIONS = _engine_options(SQLALCHEMY_DATABASE_URI)
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Sesión / cookies
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _bool("SESSION_COOKIE_SECURE", bool(os.getenv("VERCEL")))
    REMEMBER_COOKIE_SECURE = SESSION_COOKIE_SECURE

    # Tamaño máximo de una petición (fotos de servicios ya reducidas en el navegador)
    MAX_CONTENT_LENGTH = 4 * 1024 * 1024

    # Reglas de negocio
    TIMEZONE = os.getenv("APP_TIMEZONE", "America/Bogota")
    RECARGO_DOMICILIO = int(os.getenv("RECARGO_DOMICILIO", "20000"))

    # Dirección pública del sitio, para los enlaces de correos enviados desde la consola
    APP_URL = os.getenv("APP_URL", "http://localhost:5000").rstrip("/")

    # Correo (opcional; si no hay credenciales no se envían correos)
    MAIL_SERVER = os.getenv("MAIL_SERVER", "smtp.gmail.com")
    MAIL_PORT = int(os.getenv("MAIL_PORT", "587"))
    MAIL_USE_TLS = _bool("MAIL_USE_TLS", True)
    # Nunca volcar la conversación SMTP: incluye las credenciales codificadas en base64.
    MAIL_DEBUG = False
    MAIL_USERNAME = os.getenv("MAIL_USERNAME")
    MAIL_PASSWORD = os.getenv("MAIL_PASSWORD")
    # Remitente con nombre visible: "Yury Quevedo Nails <correo@gmail.com>"
    MAIL_DEFAULT_SENDER = os.getenv("MAIL_DEFAULT_SENDER") or (
        ("Yury Quevedo Nails", MAIL_USERNAME) if MAIL_USERNAME else None)


class TestConfig(Config):
    TESTING = True
    SECRET_KEY = "clave-solo-para-pruebas"
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    SQLALCHEMY_ENGINE_OPTIONS = {}
    WTF_CSRF_ENABLED = False
    SESSION_COOKIE_SECURE = False
    MAIL_SUPPRESS_SEND = True
    MAIL_DEFAULT_SENDER = ("Yury Quevedo Nails", "spa@test.com")
