"""Convenios institucionales (15 % permanente, sin fidelidad) y cancelaciones de las clientas."""
from datetime import date, datetime, time, timedelta

import pytest

from app.extensions import mail
from app.models.ajustes import Ajustes
from app.models.convenio import Convenio
from app.models.enums import ReservationStatus
from app.models.reservation import Reservation
from app.models.user import User
from app.services.reservas import ahora_local
from tests.conftest import PASSWORD
from tests.test_fidelidad import _historial, _ultima
from tests.test_reservas import reservar


@pytest.fixture
def convenios(db, datos):
    aunar = Convenio(nombre="Corporación Universitaria Autónoma de Nariño", sigla="AUNAR", descuento=15)
    usta = Convenio(nombre="Universidad Santo Tomás Seccional Villavicencio", sigla="USTA Villavicencio", descuento=15)
    db.session.add_all([aunar, usta])
    db.session.commit()
    return {"aunar": aunar.id, "usta": usta.id}


def _con_convenio(db, datos, convenios, estado="verificado", cliente="cliente"):
    u = db.session.get(User, datos[cliente])
    u.convenio_id, u.convenio_estado = convenios["aunar"], estado
    db.session.commit()
    return u


def _cita(db, datos, horas, cliente="cliente", servicio="s90", **extra):
    """Cita creada directamente, que empieza dentro de `horas` horas."""
    inicio = ahora_local() + timedelta(hours=horas)
    r = Reservation(date=inicio.date(), time=inicio.time().replace(second=0, microsecond=0),
                    end_time=(inicio + timedelta(minutes=90)).time().replace(second=0, microsecond=0),
                    client_id=datos[cliente], manicurista_id=datos["mani"], service_id=datos[servicio],
                    status=extra.pop("status", ReservationStatus.CONFIRMADO), precio_servicio=50000, **extra)
    db.session.add(r)
    db.session.commit()
    return r.id


# ================================================================ convenios
def test_registro_con_convenio_queda_por_verificar(app, datos, convenios, db):
    with mail.record_messages() as buzon:
        app.test_client().post("/auth/register", data={
            "name": "Laura Gómez", "email": "laura@correo.com", "phone": "300", "convenio": convenios["usta"],
            "password": PASSWORD, "confirm_password": PASSWORD})
    u = User.query.filter_by(email="laura@correo.com").one()
    assert u.convenio_id == convenios["usta"] and u.convenio_estado == "pendiente"
    assert u.convenio_vigente is None
    assert any("Convenio por verificar" in m.subject for m in buzon)


def test_registro_muestra_las_instituciones(app, datos, convenios):
    html = app.test_client().get("/auth/register").get_data(as_text=True)
    assert "AUNAR" in html and "USTA Villavicencio" in html


def test_sin_verificar_no_hay_descuento(como, datos, convenios, db):
    _con_convenio(db, datos, convenios, estado="pendiente")
    reservar(como("carla@test.com"), datos, servicio="s90")
    assert _ultima(db, datos).descuento_convenio == 0


def test_convenio_verificado_da_15_por_ciento(como, datos, convenios, db):
    _con_convenio(db, datos, convenios)
    c = como("carla@test.com")
    assert "15 % de descuento" in c.get("/client/reserve").get_data(as_text=True)
    reservar(c, datos, servicio="s90")
    r = _ultima(db, datos)
    assert r.descuento_convenio == 7500 and r.descuento_fidelidad == 0 and r.total == 42500


def test_convenio_no_se_acumula_con_fidelidad(como, datos, convenios, db):
    _historial(db, datos, 6)                     # tendría 30 % por fidelidad
    _con_convenio(db, datos, convenios)
    c = como("carla@test.com")
    reservar(c, datos, servicio="s90")
    r = _ultima(db, datos)
    assert r.descuento_convenio == 7500 and r.descuento_fidelidad == 0
    assert "Tu fidelidad" not in c.get("/client/mis-reservas").get_data(as_text=True)


def test_manicurista_verifica_y_se_aplica_a_citas_agendadas(como, datos, convenios, db):
    _con_convenio(db, datos, convenios, estado="pendiente")
    reservar(como("carla@test.com"), datos, servicio="s90")
    assert _ultima(db, datos).descuento_convenio == 0

    ana = como("ana@test.com")
    assert "Carla" in ana.get("/convenios/").get_data(as_text=True)
    with mail.record_messages() as buzon:
        assert ana.post(f"/convenios/{datos['cliente']}/verificar").status_code == 302
    assert _ultima(db, datos).descuento_convenio == 7500
    assert any(m.recipients == ["carla@test.com"] and "AUNAR" in m.subject for m in buzon)


def test_rechazar_y_quitar_convenio(como, datos, convenios, db):
    _con_convenio(db, datos, convenios, estado="pendiente")
    admin = como("admin@test.com")
    admin.post(f"/convenios/{datos['cliente']}/rechazar")
    db.session.expire_all()
    assert db.session.get(User, datos["cliente"]).convenio_estado == "rechazado"
    _con_convenio(db, datos, convenios)
    admin.post(f"/convenios/{datos['cliente']}/quitar")
    db.session.expire_all()
    assert db.session.get(User, datos["cliente"]).convenio_vigente is None


def test_solo_el_equipo_gestiona_convenios(como, datos, convenios):
    assert como("carla@test.com").get("/convenios/").status_code == 403
    form = {f"nombre_{convenios['aunar']}": "AUNAR", f"sigla_{convenios['aunar']}": "AUNAR",
            f"descuento_{convenios['aunar']}": "20"}
    assert como("ana@test.com").post("/convenios/instituciones", data=form).status_code == 403


def test_admin_edita_y_agrega_instituciones(como, datos, convenios, db):
    form = {}
    for clave, cid in convenios.items():
        c = db.session.get(Convenio, cid)
        form.update({f"nombre_{cid}": c.nombre, f"sigla_{cid}": c.sigla, f"descuento_{cid}": "20", f"activo_{cid}": "on"})
    form.update(nombre_nuevo="Universidad de los Llanos", sigla_nuevo="Unillanos", descuento_nuevo="10")
    como("admin@test.com").post("/convenios/instituciones", data=form)
    db.session.expire_all()
    assert db.session.get(Convenio, convenios["aunar"]).descuento == 20
    assert Convenio.query.filter_by(sigla="Unillanos").one().descuento == 10


def test_clienta_solicita_convenio_desde_mis_citas(como, datos, convenios, db):
    c = como("carla@test.com")
    assert "Solicitar descuento" in c.get("/client/mis-reservas").get_data(as_text=True)
    c.post("/client/convenio", data={"convenio": convenios["aunar"]})
    db.session.expire_all()
    assert db.session.get(User, datos["cliente"]).convenio_estado == "pendiente"
    assert "en verificación" in c.get("/client/mis-reservas").get_data(as_text=True)


def test_institucion_inactiva_no_da_descuento(como, datos, convenios, db):
    _con_convenio(db, datos, convenios)
    db.session.get(Convenio, convenios["aunar"]).activo = False
    db.session.commit()
    reservar(como("carla@test.com"), datos, servicio="s90")
    assert _ultima(db, datos).descuento_convenio == 0


# ================================================================ cancelaciones
def test_cancelar_con_tiempo_no_tiene_cargo_y_libera_el_horario(como, datos, db):
    c = como("carla@test.com")
    reservar(c, datos, hora="10:00")
    rid = _ultima(db, datos).id
    assert "no tiene ningún cargo" in c.get(f"/client/reservas/{rid}/cancelar").get_data(as_text=True)
    with mail.record_messages() as buzon:
        assert c.post(f"/client/reservas/{rid}/cancelar").status_code == 302
    db.session.expire_all()
    r = db.session.get(Reservation, rid)
    assert r.status == ReservationStatus.CANCELADO and not r.cancelacion_tardia
    assert db.session.get(User, datos["cliente"]).sancion_pendiente == 0
    assert any(m.recipients == ["carla@test.com"] and "Cancelaste" in m.subject for m in buzon)
    assert any(m.recipients == ["ana@test.com"] and "canceló" in m.subject for m in buzon)
    # El horario queda libre para otra clienta
    assert reservar(como("diana@test.com"), datos, hora="10:00").status_code == 302


def test_cancelar_tarde_genera_sancion_y_abono_en_la_siguiente(como, datos, db):
    rid = _cita(db, datos, horas=5)
    c = como("carla@test.com")
    assert "15.000" in c.get(f"/client/reservas/{rid}/cancelar").get_data(as_text=True)
    c.post(f"/client/reservas/{rid}/cancelar")
    db.session.expire_all()
    assert db.session.get(Reservation, rid).cancelacion_tardia
    assert db.session.get(User, datos["cliente"]).sancion_pendiente == 15000

    # Aunque la confirmación sea automática, la siguiente queda pendiente hasta recibir el abono
    reglas = db.session.get(Ajustes, 1)
    reglas.confirmacion_automatica = True
    db.session.commit()
    assert "sanción" in c.get("/client/reserve").get_data(as_text=True)
    reservar(c, datos, servicio="s90")
    r = _ultima(db, datos)
    assert r.sancion == 15000 and r.abono_requerido == 25000 and r.total == 65000
    assert r.status == ReservationStatus.PENDIENTE
    assert db.session.get(User, datos["cliente"]).sancion_pendiente == 0
    assert "Enviar abono" in c.get("/client/mis-reservas").get_data(as_text=True)

    # La manicurista no puede confirmar sin indicar que recibió el abono
    ana = como("ana@test.com")
    r1 = ana.post("/manicurist/cambiar-estado", json={"id": r.id, "estado": "CONFIRMADO"})
    assert r1.status_code == 400 and "abono" in r1.get_json()["error"]
    r2 = ana.post("/manicurist/cambiar-estado", json={"id": r.id, "estado": "CONFIRMADO", "abono_recibido": True})
    assert r2.status_code == 200
    db.session.expire_all()
    r = db.session.get(Reservation, r.id)
    assert r.status == ReservationStatus.CONFIRMADO and r.abono_recibido


def test_el_abono_es_sobre_el_servicio_con_descuento(como, datos, convenios, db):
    _con_convenio(db, datos, convenios)
    db.session.get(User, datos["cliente"]).sancion_pendiente = 15000
    db.session.commit()
    reservar(como("carla@test.com"), datos, servicio="s90")
    r = _ultima(db, datos)
    assert r.descuento_convenio == 7500 and r.abono_requerido == 21250 and r.total == 57500


def test_si_rechazan_la_cita_con_sancion_la_sancion_vuelve(como, datos, db):
    db.session.get(User, datos["cliente"]).sancion_pendiente = 15000
    db.session.commit()
    reservar(como("carla@test.com"), datos)
    rid = _ultima(db, datos).id
    como("ana@test.com").post("/manicurist/cambiar-estado", json={"id": rid, "estado": "RECHAZADO"})
    db.session.expire_all()
    assert db.session.get(User, datos["cliente"]).sancion_pendiente == 15000
    assert db.session.get(Reservation, rid).sancion == 0


def test_cancelar_tarde_una_cita_con_sancion_acumula(como, datos, db):
    rid = _cita(db, datos, horas=3, sancion=15000, abono_requerido=25000)
    como("carla@test.com").post(f"/client/reservas/{rid}/cancelar")
    db.session.expire_all()
    assert db.session.get(User, datos["cliente"]).sancion_pendiente == 30000


def test_no_se_cancela_una_cita_ajena_ni_pasada(como, datos, db):
    rid = _cita(db, datos, horas=48)
    assert como("diana@test.com").post(f"/client/reservas/{rid}/cancelar").status_code == 404
    pasada = _cita(db, datos, horas=-2, status=ReservationStatus.CONFIRMADO)
    como("carla@test.com").post(f"/client/reservas/{pasada}/cancelar")
    db.session.expire_all()
    assert db.session.get(Reservation, pasada).status == ReservationStatus.CONFIRMADO


def test_las_horas_y_la_sancion_son_editables(como, datos, db):
    reglas = Ajustes.actual()
    reglas.cancelacion_horas, reglas.sancion_valor = 4, 20000
    db.session.commit()
    rid = _cita(db, datos, horas=5)                       # con 4 h de regla, 5 h es a tiempo
    como("carla@test.com").post(f"/client/reservas/{rid}/cancelar")
    db.session.expire_all()
    assert db.session.get(User, datos["cliente"]).sancion_pendiente == 0
    rid = _cita(db, datos, horas=2)
    como("carla@test.com").post(f"/client/reservas/{rid}/cancelar")
    db.session.expire_all()
    assert db.session.get(User, datos["cliente"]).sancion_pendiente == 20000


def test_pagina_de_politicas(app, datos, convenios):
    html = app.test_client().get("/fidelidad").get_data(as_text=True)
    assert "Política de cancelación" in html and "12 horas" in html and "$15.000" in html
    assert "Convenios institucionales" in html and "AUNAR" in html and "No es acumulable" in html
