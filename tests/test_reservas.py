from datetime import time

from app.models.enums import LocationEnum, ReservationStatus
from app.models.reservation import Reservation
from tests.conftest import proximo

LUNES = proximo(0)


def reservar(c, datos, hora="09:00", fecha=None, mani="mani", servicio="s60", **extra):
    form = {
        "date": (fecha or LUNES).isoformat(),
        "time": hora,
        "manicurist": datos[mani],
        "service": datos[servicio],
        "location": "SPA",
    }
    form.update(extra)
    return c.post("/client/reserve", data=form)


def test_reserva_valida_calcula_fin_y_precio(como, datos, db):
    r = reservar(como("carla@test.com"), datos, hora="09:00", servicio="s90")
    assert r.status_code == 302
    res = Reservation.query.one()
    assert res.end_time == time(10, 30)
    assert res.precio_servicio == 50000 and res.recargo_domicilio == 0
    assert res.status == ReservationStatus.PENDIENTE


def test_cruce_con_cualquier_reserva_del_dia_no_solo_la_ultima(como, datos, db):
    """Error original: solo se comparaba contra la última reserva del día."""
    c = como("carla@test.com")
    assert reservar(c, datos, hora="09:00").status_code == 302   # 09:00-10:00
    assert reservar(c, datos, hora="15:00").status_code == 302   # 15:00-16:00
    r = reservar(como("diana@test.com"), datos, hora="09:30")    # choca con la primera
    assert r.status_code == 400
    assert "ya tiene una reserva" in r.get_data(as_text=True)
    assert Reservation.query.count() == 2


def test_reservas_contiguas_y_otra_manicurista_si_se_permiten(como, datos, db):
    c = como("carla@test.com")
    assert reservar(c, datos, hora="09:00").status_code == 302
    assert reservar(c, datos, hora="10:00").status_code == 302           # empieza cuando termina la otra
    assert reservar(c, datos, hora="09:00", mani="mani2").status_code == 302


def test_reserva_rechazada_libera_el_horario(como, datos, db):
    c = como("carla@test.com")
    reservar(c, datos, hora="09:00")
    Reservation.query.one().status = ReservationStatus.RECHAZADO
    db.session.commit()
    assert reservar(como("diana@test.com"), datos, hora="09:00").status_code == 302


def test_domingo_no_permitido(como, datos):
    r = reservar(como("carla@test.com"), datos, fecha=proximo(6))
    assert r.status_code == 400 and "Los domingos no atendemos" in r.get_data(as_text=True)


def test_sabado_permitido(como, datos):
    assert reservar(como("carla@test.com"), datos, fecha=proximo(5)).status_code == 302


def test_fuera_de_horario(como, datos):
    c = como("carla@test.com")
    assert reservar(c, datos, hora="06:30").status_code == 400
    assert reservar(c, datos, hora="20:00").status_code == 400
    # 19:00 + 90 min = 20:30 -> termina después del cierre
    assert reservar(c, datos, hora="19:00", servicio="s90").status_code == 400
    # 19:00 + 60 min = 20:00 -> justo al cierre, permitido
    assert reservar(c, datos, hora="19:00").status_code == 302


def test_fecha_pasada(como, datos):
    from datetime import date, timedelta
    r = reservar(como("carla@test.com"), datos, fecha=date.today() - timedelta(days=7))
    assert r.status_code == 400


def test_domicilio_exige_direccion_y_suma_recargo(como, datos, app):
    c = como("carla@test.com")
    assert reservar(c, datos, location="DOMICILIO").status_code == 400
    assert reservar(c, datos, location="DOMICILIO", address="Calle 1 # 2-3").status_code == 302
    res = Reservation.query.one()
    assert res.location == LocationEnum.DOMICILIO
    assert res.recargo_domicilio == app.config["RECARGO_DOMICILIO"]
    assert res.total == 40000 + app.config["RECARGO_DOMICILIO"]


def test_telefono_del_formulario_se_guarda(como, datos):
    reservar(como("carla@test.com"), datos, cellphone="3111111111")
    assert Reservation.query.one().cellphone == "3111111111"


def test_no_se_reserva_con_un_cliente_como_manicurista(como, datos):
    assert reservar(como("carla@test.com"), datos, mani="cliente2").status_code == 400


def test_precio_congelado_si_cambia_el_servicio(como, datos, db):
    from app.models.service import Service
    reservar(como("carla@test.com"), datos)
    db.session.get(Service, datos["s60"]).precio = 99999
    db.session.commit()
    assert Reservation.query.one().precio_servicio == 40000
