"""Mensajes de WhatsApp listos para enviar desde el panel."""
from urllib.parse import unquote

import pytest

from app.models.enums import ReservationStatus
from app.models.user import User
from app.utils.whatsapp import enlace, mensajes_cita, numero
from tests.test_fidelidad import _ultima
from tests.test_reservas import reservar


@pytest.mark.parametrize("celular, esperado", [
    ("3001234567", "573001234567"), ("300 123 4567", "573001234567"), ("+57 300-123-4567", "573001234567"),
    ("573001234567", "573001234567"), ("0057 3001234567", "573001234567"), ("+1 305 555 1234", "13055551234"),
    ("", None), (None, None), ("12345", None), ("6011234567", None),
])
def test_numero(celular, esperado):
    assert numero(celular) == esperado


def test_enlace_codifica_el_texto():
    assert enlace("3001234567", "Hola, Ana & co") == "https://wa.me/573001234567?text=Hola%2C%20Ana%20%26%20co"
    assert enlace("123", "x") is None


def _claves(r):
    return [o["clave"] for o in mensajes_cita(r)]


def test_mensajes_segun_estado(como, datos, db):
    db.session.get(User, datos["cliente"]).cellphone = "300 111 2233"
    db.session.commit()
    reservar(como("carla@test.com"), datos)
    r = _ultima(db, datos)
    assert _claves(r) == ["confirmar", "recordar", "escribir"]
    texto = unquote(mensajes_cita(r)[0]["url"])
    assert texto.startswith("https://wa.me/573001112233?text=Hola, Carla.") and r.service.nombre in texto
    r.status = ReservationStatus.RECHAZADO
    assert _claves(r) == ["rechazo", "escribir"]
    r.status, r.cancelacion_tardia = ReservationStatus.CANCELADO, True
    assert _claves(r) == ["cancelacion", "escribir"] and "sanción" in unquote(mensajes_cita(r)[0]["url"])
    r.status = ReservationStatus.FINALIZADO
    assert _claves(r) == ["gracias", "escribir"]


def test_pedir_abono_cuando_hay_sancion(como, datos, db):
    u = db.session.get(User, datos["cliente"])
    u.cellphone, u.sancion_pendiente = "3001112233", 15000
    db.session.commit()
    reservar(como("carla@test.com"), datos, servicio="s90")
    r = _ultima(db, datos)
    assert _claves(r)[0] == "abono" and "$25.000" in unquote(mensajes_cita(r)[0]["url"])


def test_sin_celular_no_hay_mensajes(como, datos, db):
    db.session.get(User, datos["cliente"]).cellphone = ""
    db.session.commit()
    reservar(como("carla@test.com"), datos)
    assert mensajes_cita(_ultima(db, datos)) == []


def test_botones_en_agenda_y_reservas(como, datos, db):
    db.session.get(User, datos["cliente"]).cellphone = "3001112233"
    db.session.commit()
    reservar(como("carla@test.com"), datos)
    rid = _ultima(db, datos).id
    ana = como("ana@test.com")
    assert "wa.me/573001112233" in ana.get("/manicurist/agenda").get_data(as_text=True)
    eventos = ana.get("/manicurist/agenda/eventos").get_json()
    assert any(o["url"].startswith("https://wa.me/573001112233") for e in eventos for o in e["extendedProps"]["whatsapp"])
    admin = como("admin@test.com")
    assert "wa.me/573001112233" in admin.get("/admin/reservas").get_data(as_text=True)
    assert "wa.me/573001112233" in admin.get(f"/admin/reservas/editar/{rid}").get_data(as_text=True)
