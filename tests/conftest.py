from datetime import date, timedelta

import pytest

from app import create_app
from app.config import TestConfig
from app.extensions import db as _db
from app.models.enums import RoleEnum
from app.models.service import Service
from app.models.user import User

PASSWORD = "clave-segura-123"


@pytest.fixture
def app():
    app = create_app(TestConfig)

    # Las pruebas mantienen un app context abierto (para usar db.session); Flask lo
    # reutiliza en cada petición y Flask-Login cachearía el usuario en `g`.
    # Se limpia para que cada cliente de prueba use su propia sesión.
    @app.before_request
    def _limpiar_usuario_cacheado():
        from flask import g
        g.pop("_login_user", None)

    with app.app_context():
        _db.create_all()
        yield app
        _db.session.remove()
        _db.drop_all()


@pytest.fixture
def db(app):
    return _db


def _crear_usuario(nombre, email, rol, telefono="3000000000"):
    u = User(name=nombre, email=email, role=rol, cellphone=telefono)
    u.set_password(PASSWORD)
    _db.session.add(u)
    _db.session.commit()
    return u


@pytest.fixture
def datos(app):
    """Usuarios y servicios base para las pruebas."""
    admin = _crear_usuario("Admin", "admin@test.com", RoleEnum.ADMIN)
    mani = _crear_usuario("Ana", "ana@test.com", RoleEnum.MANICURISTA)
    mani2 = _crear_usuario("Bea", "bea@test.com", RoleEnum.MANICURISTA)
    cliente = _crear_usuario("Carla", "carla@test.com", RoleEnum.CLIENTE)
    cliente2 = _crear_usuario("Diana", "diana@test.com", RoleEnum.CLIENTE)
    s60 = Service(nombre="Manicura spa", precio=40000, duracion=60)
    s90 = Service(nombre="Semipermanente", precio=50000, duracion=90)
    _db.session.add_all([s60, s90])
    _db.session.commit()
    return dict(admin=admin.id, mani=mani.id, mani2=mani2.id, cliente=cliente.id,
                cliente2=cliente2.id, s60=s60.id, s90=s90.id)


def proximo(dia_semana):
    """Próxima fecha (a partir de mañana + 1 semana) que cae en ese día (0=lunes)."""
    d = date.today() + timedelta(days=7)
    while d.weekday() != dia_semana:
        d += timedelta(days=1)
    return d


def login(client, email, password=PASSWORD):
    return client.post("/auth/login", data={"email": email, "password": password})


@pytest.fixture
def como(app):
    """como('carla@test.com') -> cliente HTTP con sesión iniciada."""
    def _como(email):
        c = app.test_client()
        r = login(c, email)
        assert r.status_code == 302, "no pudo iniciar sesión"
        return c
    return _como
