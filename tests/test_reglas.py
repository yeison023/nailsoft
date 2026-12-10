"""Reglas del spa editables por el administrador (/admin/ajustes)."""
from datetime import time

from app.models.ajustes import Ajustes, HorarioAtencion, resumen_horario
from app.models.enums import ReservationStatus
from app.models.reservation import Reservation
from tests.conftest import proximo
from tests.test_reservas import reservar


def _form_reglas(**cambios):
    """Formulario completo con los valores por defecto (lun-sáb 7-20, domingo cerrado)."""
    form = {f"abierto_{d}": "on" for d in range(6)}
    for d in range(7):
        form[f"apertura_{d}"] = "07:00"
        form[f"cierre_{d}"] = "20:00"
    form.update(permite_domicilio="on", recargo_domicilio="20000", antelacion_minima_horas="0")
    form.update(fidelidad_activa="on", fidelidad_cantidad="6", fidelidad_descuento="30", fidelidad_dias="30",
                cancelacion_horas="12", sancion_valor="15000", abono_porcentaje="50")
    form.update(cambios)
    return {k: v for k, v in form.items() if v is not None}


def test_valores_por_defecto(app, datos):
    reglas = Ajustes.actual()
    assert reglas.recargo_domicilio == app.config["RECARGO_DOMICILIO"]
    assert reglas.permite_domicilio and not reglas.confirmacion_automatica
    assert resumen_horario() == ["Lunes a sábado · 7:00 a. m. – 8:00 p. m."]


def test_solo_el_admin_edita_las_reglas(como, datos):
    assert como("carla@test.com").get("/admin/ajustes").status_code == 403
    assert como("ana@test.com").post("/admin/ajustes", data=_form_reglas()).status_code == 403
    assert como("admin@test.com").get("/admin/ajustes").status_code == 200


def test_admin_cambia_horario_y_se_aplica(como, datos, db):
    admin = como("admin@test.com")
    # Abre el domingo de 9 a 13 y el sábado cierra a las 14
    r = admin.post("/admin/ajustes", data=_form_reglas(
        abierto_6="on", apertura_6="09:00", cierre_6="13:00", cierre_5="14:00"))
    assert r.status_code == 302
    db.session.expire_all()
    assert HorarioAtencion.del_dia(6).abierto
    assert HorarioAtencion.del_dia(5).cierre == time(14, 0)
    assert "Domingo · 9:00 a. m. – 1:00 p. m." in resumen_horario()

    c = como("carla@test.com")
    assert reservar(c, datos, fecha=proximo(6), hora="10:00").status_code == 302
    assert reservar(c, datos, fecha=proximo(6), hora="12:30").status_code == 400   # termina 13:30
    assert reservar(c, datos, fecha=proximo(5), hora="14:00").status_code == 400   # sábado ya cerró


def test_cerrar_un_dia(como, datos, db):
    como("admin@test.com").post("/admin/ajustes", data=_form_reglas(abierto_0=None))
    r = reservar(como("carla@test.com"), datos, fecha=proximo(0))
    assert r.status_code == 400 and "Los lunes no atendemos" in r.get_data(as_text=True)


def test_validaciones_del_formulario(como, datos):
    admin = como("admin@test.com")
    r = admin.post("/admin/ajustes", data=_form_reglas(apertura_1="18:00", cierre_1="09:00"))
    assert r.status_code == 400 and "posterior" in r.get_data(as_text=True)
    cerrado = {f"abierto_{d}": None for d in range(7)}
    assert admin.post("/admin/ajustes", data=_form_reglas(**cerrado)).status_code == 400
    assert admin.post("/admin/ajustes", data=_form_reglas(recargo_domicilio="-5")).status_code == 400


def test_recargo_editable_y_congelado(como, datos, db):
    c = como("carla@test.com")
    assert reservar(c, datos, location="DOMICILIO", address="Calle 1").status_code == 302
    como("admin@test.com").post("/admin/ajustes", data=_form_reglas(recargo_domicilio="35000"))
    assert reservar(c, datos, hora="11:00", location="DOMICILIO", address="Calle 1").status_code == 302
    recargos = [r.recargo_domicilio for r in Reservation.query.order_by(Reservation.id)]
    assert recargos == [20000, 35000]  # la primera conserva el recargo con que se hizo


def test_domicilio_deshabilitado(como, datos):
    como("admin@test.com").post("/admin/ajustes", data=_form_reglas(permite_domicilio=None))
    c = como("carla@test.com")
    r = reservar(c, datos, location="DOMICILIO", address="Calle 1")
    assert r.status_code == 400 and "domicilio" in r.get_data(as_text=True)
    assert reservar(c, datos).status_code == 302


def test_antelacion_minima(como, datos):
    from datetime import date, timedelta
    # Mañana (o el siguiente día abierto) queda a menos de 4 días: con 96 h de antelación se rechaza
    como("admin@test.com").post("/admin/ajustes", data=_form_reglas(antelacion_minima_horas="96"))
    dia = date.today() + timedelta(days=1)
    while not HorarioAtencion.del_dia(dia.weekday()).abierto:
        dia += timedelta(days=1)
    c = como("carla@test.com")
    r = reservar(c, datos, fecha=dia, hora="12:00")
    assert r.status_code == 400 and "anticipación" in r.get_data(as_text=True)
    assert reservar(c, datos, fecha=proximo(0)).status_code == 302  # a 7+ días sí


def test_confirmacion_automatica(como, datos, db):
    como("admin@test.com").post("/admin/ajustes", data=_form_reglas(confirmacion_automatica="on"))
    assert reservar(como("carla@test.com"), datos).status_code == 302
    assert Reservation.query.one().status == ReservationStatus.CONFIRMADO
