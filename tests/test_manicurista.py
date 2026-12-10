from app.models.enums import ReservationStatus
from app.models.reservation import Reservation
from tests.conftest import proximo
from tests.test_reservas import LUNES, reservar


def _dos_reservas(como, datos):
    c = como("carla@test.com")
    reservar(c, datos, hora="09:00")
    reservar(c, datos, hora="11:00")
    return Reservation.query.order_by(Reservation.time).all()


def test_reprogramar_funciona(como, datos, db):
    """Error original: asignaba start_time (propiedad de solo lectura) y fallaba con 500."""
    r1, _ = _dos_reservas(como, datos)
    m = como("ana@test.com")
    resp = m.post(f"/manicurist/reprogramar/{r1.id}", json={"start": f"{LUNES.isoformat()}T13:00:00-05:00"})
    assert resp.status_code == 200 and resp.get_json()["ok"]
    db.session.refresh(r1)
    assert r1.time.hour == 13 and r1.end_time.hour == 14


def test_reprogramar_valida_cruces(como, datos, db):
    r1, r2 = _dos_reservas(como, datos)
    m = como("ana@test.com")
    resp = m.post(f"/manicurist/reprogramar/{r1.id}", json={"start": f"{LUNES.isoformat()}T11:30:00"})
    assert resp.status_code == 400
    resp = m.post(f"/manicurist/reprogramar/{r1.id}", json={"start": f"{proximo(6).isoformat()}T10:00:00"})
    assert resp.status_code == 400  # domingo


def test_otra_manicurista_no_puede_tocar_la_reserva(como, datos):
    r1, _ = _dos_reservas(como, datos)
    resp = como("bea@test.com").post("/manicurist/cambiar-estado", json={"id": r1.id, "estado": "CONFIRMADO"})
    assert resp.status_code == 403


def test_cambiar_estado_y_estado_invalido(como, datos, db):
    r1, _ = _dos_reservas(como, datos)
    m = como("ana@test.com")
    assert m.post("/manicurist/cambiar-estado", json={"id": r1.id, "estado": "CONFIRMADO"}).status_code == 200
    assert m.post("/manicurist/cambiar-estado", json={"id": r1.id, "estado": "INVENTADO"}).status_code == 400
    db.session.refresh(r1)
    assert r1.status == ReservationStatus.CONFIRMADO


def test_no_se_reactiva_una_rechazada_si_su_horario_fue_ocupado(como, datos, db):
    c = como("carla@test.com")
    reservar(c, datos, hora="09:00")
    r1 = Reservation.query.one()
    m = como("ana@test.com")
    m.post("/manicurist/cambiar-estado", json={"id": r1.id, "estado": "RECHAZADO"})
    assert reservar(como("diana@test.com"), datos, hora="09:00").status_code == 302
    resp = m.post("/manicurist/cambiar-estado", json={"id": r1.id, "estado": "PENDIENTE"})
    assert resp.status_code == 400


def test_eventos_del_calendario(como, datos):
    _dos_reservas(como, datos)
    eventos = como("ana@test.com").get("/manicurist/agenda/eventos").get_json()
    assert len(eventos) == 2 and eventos[0]["extendedProps"]["precio"] == 40000
