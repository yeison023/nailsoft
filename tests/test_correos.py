"""Correos de la plataforma (se capturan con Flask-Mail, no se envían)."""
import re

import pytest

from app.extensions import mail
from app.models.enums import ReservationStatus
from app.models.reservation import Reservation
from app.models.user import User
from tests.conftest import PASSWORD, login, proximo
from tests.test_reservas import reservar


@pytest.fixture
def buzon(app):
    with mail.record_messages() as enviados:
        yield enviados


def para(buzon, correo):
    return [m for m in buzon if m.recipients == [correo]]


def test_registro_envia_bienvenida(app, buzon):
    c = app.test_client()
    c.post("/auth/register", data={"name": "Lina Pérez", "email": "lina@test.com", "phone": "300",
                                   "password": PASSWORD, "confirm_password": PASSWORD})
    (m,) = para(buzon, "lina@test.com")
    assert "bienvenida" in m.subject.lower() and "Hola, Lina" in m.html and "Hola, Lina" in m.body


def test_nueva_reserva_avisa_a_clienta_manicurista_y_admin(como, datos, buzon):
    reservar(como("carla@test.com"), datos, location="DOMICILIO", address="Calle 5 # 6-7")
    (cli,) = para(buzon, "carla@test.com")
    assert "solicitud" in cli.subject and "pendiente de confirmación" in cli.html
    assert "Calle 5 # 6-7" in cli.html and "$60.000" in cli.html
    (mani,) = para(buzon, "ana@test.com")
    assert "Carla" in mani.subject and "3000000000" in mani.html
    assert len(para(buzon, "admin@test.com")) == 1
    assert para(buzon, "bea@test.com") == []


def test_confirmar_rechazar_y_finalizar_avisan_a_la_clienta(como, datos, buzon):
    reservar(como("carla@test.com"), datos)
    rid = Reservation.query.one().id
    ana = como("ana@test.com")
    buzon.clear()
    for estado, texto in [("CONFIRMADO", "confirmada"), ("FINALIZADO", "Gracias")]:
        ana.post("/manicurist/cambiar-estado", json={"id": rid, "estado": estado})
        assert texto in para(buzon, "carla@test.com")[-1].subject
    ana.post(f"/manicurist/reserva/{rid}/estado/RECHAZADO")
    assert "No pudimos" in para(buzon, "carla@test.com")[-1].subject
    # Volver a pendiente no escribe a la clienta
    n = len(buzon)
    ana.post("/manicurist/cambiar-estado", json={"id": rid, "estado": "PENDIENTE"})
    assert len(buzon) == n


def test_reprogramar_avisa_el_nuevo_horario(como, datos, buzon):
    reservar(como("carla@test.com"), datos, hora="09:00")
    rid = Reservation.query.one().id
    buzon.clear()
    como("ana@test.com").post(f"/manicurist/reprogramar/{rid}",
                              json={"start": f"{proximo(1).isoformat()}T11:00:00"})
    (m,) = para(buzon, "carla@test.com")
    assert "cambió" in m.subject and "11:00 a. m." in m.html and "9:00 a. m." in m.html


def test_admin_elimina_cita_futura_avisa(como, datos, buzon):
    reservar(como("carla@test.com"), datos)
    rid = Reservation.query.one().id
    buzon.clear()
    como("admin@test.com").post(f"/admin/reservas/eliminar/{rid}")
    assert "cancelada" in para(buzon, "carla@test.com")[0].subject
    assert len(para(buzon, "ana@test.com")) == 1


def test_admin_cambia_manicurista_avisa_a_la_nueva(como, datos, buzon):
    reservar(como("carla@test.com"), datos)
    r = Reservation.query.one()
    buzon.clear()
    como("admin@test.com").post(f"/admin/reservas/editar/{r.id}", data={
        "date": r.date.isoformat(), "start_time": "09:00", "service": datos["s60"],
        "manicurist": datos["mani2"], "location": "SPA", "status": "PENDIENTE"})
    assert "asignada" in para(buzon, "bea@test.com")[0].subject
    assert len(para(buzon, "carla@test.com")) == 1


def _enlace(mensaje):
    return re.search(r'href="https?://[^/]+(/auth/restablecer/[^"]+)"', mensaje.html).group(1)


def test_recuperar_contrasena_de_principio_a_fin(app, datos, buzon):
    c = app.test_client()
    r = c.post("/auth/recuperar", data={"email": "carla@test.com"})
    assert r.status_code == 302
    enlace = _enlace(para(buzon, "carla@test.com")[0])

    assert c.get(enlace).status_code == 200
    r = c.post(enlace, data={"password": "nueva-clave-99", "confirm_password": "nueva-clave-99"})
    assert r.status_code == 302
    assert login(c, "carla@test.com", "nueva-clave-99").status_code == 302
    assert "actualizada" in para(buzon, "carla@test.com")[-1].subject

    # El enlace es de un solo uso
    c2 = app.test_client()
    assert c2.post(enlace, data={"password": "otra-clave-99", "confirm_password": "otra-clave-99"}).status_code == 302
    assert login(app.test_client(), "carla@test.com", "otra-clave-99").status_code != 302


def test_recuperar_no_revela_si_el_correo_existe(app, datos, buzon):
    r1 = app.test_client().post("/auth/recuperar", data={"email": "nadie@test.com"}, follow_redirects=True)
    r2 = app.test_client().post("/auth/recuperar", data={"email": "carla@test.com"}, follow_redirects=True)
    assert "Si el correo está registrado" in r1.get_data(as_text=True)
    assert "Si el correo está registrado" in r2.get_data(as_text=True)
    assert len(buzon) == 1


def test_enlace_alterado_no_sirve(app, datos):
    r = app.test_client().get("/auth/restablecer/token-falso")
    assert r.status_code == 302 and "/auth/recuperar" in r.location


def test_admin_crea_usuario_sin_contrasena_y_recibe_invitacion(como, datos, buzon, app):
    admin = como("admin@test.com")
    r = admin.post("/admin/usuarios/nuevo", data={"name": "Yury Quevedo", "email": "yury@test.com",
                                                 "cellphone": "", "password": "", "role": "MANICURISTA"})
    assert r.status_code == 302
    (m,) = para(buzon, "yury@test.com")
    assert "Activa tu cuenta" in m.subject and "agenda" in m.html
    c = app.test_client()
    enlace = _enlace(m)
    assert "Crea tu contraseña" in c.get(enlace).get_data(as_text=True)
    c.post(enlace, data={"password": "clave-de-yury", "confirm_password": "clave-de-yury"})
    assert login(app.test_client(), "yury@test.com", "clave-de-yury").status_code == 302


def test_no_se_escribe_a_dominios_de_prueba(como, datos, buzon, db):
    u = db.session.get(User, datos["cliente"])
    u.email = "carla@nailsoft.test"
    db.session.commit()
    reservar(como("carla@nailsoft.test"), datos)
    assert para(buzon, "carla@nailsoft.test") == []
    assert len(para(buzon, "ana@test.com")) == 1


def test_el_logo_viaja_incrustado_en_el_correo(app, buzon):
    c = app.test_client()
    c.post("/auth/register", data={"name": "Lina", "email": "lina@test.com", "phone": "300",
                                   "password": PASSWORD, "confirm_password": PASSWORD})
    (m,) = para(buzon, "lina@test.com")
    assert 'src="cid:logo-yq"' in m.html and "static/img/logo" not in m.html
    (adjunto,) = m.attachments
    assert adjunto.disposition == "inline" and adjunto.content_type == "image/png"
    assert adjunto.data.startswith(b"\x89PNG") and dict(adjunto.headers or {})["Content-ID"] == "<logo-yq>"
