"""Programa de fidelidad: tras 6 citas finalizadas del mismo servicio, la 7.ª tiene 30 % de descuento."""
from datetime import date, time, timedelta

from app.models.ajustes import Ajustes
from app.models.enums import ReservationStatus
from app.models.reservation import Reservation
from app.services import fidelidad
from app.services.reservas import cambiar_estado
from tests.conftest import proximo
from tests.test_reservas import reservar


def _historial(db, datos, cantidad, servicio="s90", cliente="cliente", hasta=3, cada=7):
    """Crea `cantidad` citas FINALIZADAS en el pasado, una cada `cada` días;
    la última fue hace `hasta` días."""
    precio = 50000 if servicio == "s90" else 40000
    for i in range(cantidad):
        db.session.add(Reservation(
            date=date.today() - timedelta(days=hasta + cada * (cantidad - 1 - i)), time=time(9), end_time=time(10, 30),
            client_id=datos[cliente], manicurista_id=datos["mani"], service_id=datos[servicio],
            status=ReservationStatus.FINALIZADO, precio_servicio=precio))
    db.session.commit()


def _ultima(db, datos, cliente="cliente"):
    db.session.expire_all()
    return Reservation.query.filter_by(client_id=datos[cliente]).order_by(Reservation.id.desc()).first()


def test_la_septima_cita_del_mismo_servicio_tiene_30_por_ciento(como, datos, db):
    _historial(db, datos, 6)
    c = como("carla@test.com")
    assert "30 % de descuento" in c.get("/client/reserve").get_data(as_text=True)

    assert reservar(c, datos, servicio="s90").status_code == 302
    r = _ultima(db, datos)
    assert r.precio_servicio == 50000 and r.descuento_fidelidad == 15000 and r.total == 35000


def test_con_cinco_no_hay_descuento(como, datos, db):
    _historial(db, datos, 5)
    reservar(como("carla@test.com"), datos, servicio="s90")
    assert _ultima(db, datos).descuento_fidelidad == 0


def test_cada_servicio_lleva_su_propio_conteo(como, datos, db):
    # 6 semipermanentes, pero la nueva cita es de otro servicio: sin descuento
    _historial(db, datos, 6, servicio="s90")
    _historial(db, datos, 3, servicio="s60", hasta=1)
    reservar(como("carla@test.com"), datos, servicio="s60")
    assert _ultima(db, datos).descuento_fidelidad == 0


def test_otros_servicios_en_medio_no_reinician_el_conteo(como, datos, db):
    _historial(db, datos, 3, servicio="s90", hasta=31)
    _historial(db, datos, 2, servicio="s60", hasta=20)
    _historial(db, datos, 3, servicio="s90", hasta=3)
    reservar(como("carla@test.com"), datos, servicio="s90")
    assert _ultima(db, datos).descuento_fidelidad == 15000


def test_solo_cuentan_las_citas_finalizadas(como, datos, db):
    _historial(db, datos, 5)
    c = como("carla@test.com")
    reservar(c, datos, servicio="s90", fecha=proximo(0))           # 6.ª, pendiente
    reservar(c, datos, servicio="s90", fecha=proximo(1))           # aún no hay 6 finalizadas
    assert _ultima(db, datos).descuento_fidelidad == 0


def test_el_descuento_se_usa_una_vez_y_el_conteo_reinicia(como, datos, db):
    _historial(db, datos, 6)
    c = como("carla@test.com")
    reservar(c, datos, servicio="s90", fecha=proximo(0))
    assert _ultima(db, datos).descuento_fidelidad == 15000
    # Una segunda cita mientras la del descuento sigue vigente: precio normal
    reservar(c, datos, servicio="s90", fecha=proximo(1))
    assert _ultima(db, datos).descuento_fidelidad == 0


def test_si_rechazan_la_cita_con_descuento_el_descuento_queda_libre(como, datos, db):
    _historial(db, datos, 6)
    c = como("carla@test.com")
    reservar(c, datos, servicio="s90", fecha=proximo(0))
    con_desc = _ultima(db, datos)
    cambiar_estado(con_desc, ReservationStatus.RECHAZADO)
    db.session.commit()
    reservar(c, datos, servicio="s90", fecha=proximo(1))
    assert _ultima(db, datos).descuento_fidelidad == 15000


def test_al_finalizar_la_sexta_la_proxima_agendada_recibe_el_descuento(como, datos, db):
    _historial(db, datos, 5)
    c = como("carla@test.com")
    reservar(c, datos, servicio="s90", fecha=proximo(0))
    sexta = _ultima(db, datos)
    reservar(c, datos, servicio="s90", fecha=proximo(1))
    septima = _ultima(db, datos)
    assert septima.descuento_fidelidad == 0

    cambiar_estado(sexta, ReservationStatus.FINALIZADO)
    db.session.commit()
    db.session.expire_all()
    assert db.session.get(Reservation, septima.id).descuento_fidelidad == 15000


def test_otra_clienta_no_hereda_el_conteo(como, datos, db):
    _historial(db, datos, 6, cliente="cliente")
    reservar(como("diana@test.com"), datos, servicio="s90")
    assert _ultima(db, datos, cliente="cliente2").descuento_fidelidad == 0


def test_el_admin_puede_apagar_o_cambiar_la_regla(como, datos, db):
    _historial(db, datos, 3)
    reglas = Ajustes.actual()
    reglas.fidelidad_cantidad, reglas.fidelidad_descuento = 3, 50
    db.session.commit()
    c = como("carla@test.com")
    reservar(c, datos, servicio="s90", fecha=proximo(0))
    assert _ultima(db, datos).descuento_fidelidad == 25000

    reglas = db.session.get(Ajustes, 1)
    reglas.fidelidad_activa = False
    db.session.commit()
    _historial(db, datos, 3, cliente="cliente2")
    reservar(como("diana@test.com"), datos, servicio="s90")
    assert _ultima(db, datos, cliente="cliente2").descuento_fidelidad == 0


def test_mis_citas_muestra_el_progreso(como, datos, db):
    _historial(db, datos, 4)
    html = como("carla@test.com").get("/client/mis-reservas").get_data(as_text=True)
    assert "Tu fidelidad" in html and "4 de 6" in html
    filas = fidelidad.resumen_clienta(datos["cliente"])
    assert filas[0]["hechas"] == 4 and filas[0]["estado"] == "progreso"


def test_los_correos_muestran_el_descuento_y_el_progreso(como, datos, db):
    from app.extensions import mail

    _historial(db, datos, 6)
    with mail.record_messages() as buzon:
        reservar(como("carla@test.com"), datos, servicio="s90")
        correo = next(m for m in buzon if m.recipients == ["carla@test.com"])
        assert "Descuento fidelidad" in correo.html and "$35.000" in correo.html

        # Finalizar la cita con descuento: el conteo vuelve a empezar (1 de 6)
        rid = _ultima(db, datos).id
        como("ana@test.com").post("/manicurist/cambiar-estado", json={"id": rid, "estado": "FINALIZADO"})
        gracias = [m for m in buzon if m.recipients == ["carla@test.com"]][-1]
        assert "Gracias" in gracias.subject
        assert "nuevo conteo" in gracias.html

        # Una cita normal finalizada muestra el progreso
        _historial(db, datos, 2, cliente="cliente2")
        assert reservar(como("diana@test.com"), datos, servicio="s90", hora="14:00").status_code == 302
        rid = _ultima(db, datos, cliente="cliente2").id
        como("ana@test.com").post("/manicurist/cambiar-estado", json={"id": rid, "estado": "FINALIZADO"})
        gracias = [m for m in buzon if m.recipients == ["diana@test.com"]][-1]
        assert "Llevas 3 de 6" in gracias.html and "Te faltan 3" in gracias.html


# ---------------------------------------------------------------- plazo de 30 días
def test_si_pasan_mas_de_30_dias_entre_citas_el_conteo_se_reinicia(como, datos, db):
    _historial(db, datos, 3, hasta=50)          # 3 citas, la última hace 50 días
    _historial(db, datos, 3, hasta=3)           # 3 más, pero 47 días después: empieza de nuevo
    reservar(como("carla@test.com"), datos, servicio="s90")
    assert _ultima(db, datos).descuento_fidelidad == 0
    assert fidelidad.progreso(datos["cliente"], datos["s90"])[0] == 3


def test_exactamente_30_dias_entre_citas_si_cuenta(como, datos, db):
    _historial(db, datos, 6, hasta=2, cada=30)
    reservar(como("carla@test.com"), datos, servicio="s90", fecha=date.today() + timedelta(days=28))
    assert _ultima(db, datos).descuento_fidelidad == 15000


def test_la_cita_con_descuento_tambien_debe_ser_dentro_del_plazo(como, datos, db):
    _historial(db, datos, 6, hasta=3)
    c = como("carla@test.com")
    # 40 días después de la 6.ª: perdió el descuento
    reservar(c, datos, servicio="s90", fecha=date.today() + timedelta(days=37))
    assert _ultima(db, datos).descuento_fidelidad == 0
    # Dentro del plazo sí lo tiene
    reservar(c, datos, servicio="s90", fecha=date.today() + timedelta(days=20))
    assert _ultima(db, datos).descuento_fidelidad == 15000


def test_si_ya_vencio_el_plazo_el_progreso_vuelve_a_cero(como, datos, db):
    _historial(db, datos, 6, hasta=45)
    assert fidelidad.progreso(datos["cliente"], datos["s90"])[0] == 0
    assert "30 % de descuento" not in como("carla@test.com").get("/client/reserve").get_data(as_text=True)


def test_reservar_muestra_la_fecha_limite_del_descuento(como, datos, db):
    _historial(db, datos, 6, hasta=3)
    html = como("carla@test.com").get("/client/reserve").get_data(as_text=True)
    limite = date.today() + timedelta(days=27)
    assert f'data-limite="{limite.isoformat()}"' in html and "30 % de descuento hasta el" in html


def test_el_plazo_es_editable(como, datos, db):
    _historial(db, datos, 6, hasta=3, cada=40)
    reglas = db.session.get(Ajustes, 1) or Ajustes.actual()
    reglas.fidelidad_dias = 45
    db.session.commit()
    reservar(como("carla@test.com"), datos, servicio="s90")
    assert _ultima(db, datos).descuento_fidelidad == 15000


def test_pagina_de_condiciones(app, datos):
    html = app.test_client().get("/fidelidad").get_data(as_text=True)
    assert "Condiciones del descuento" in html
    assert "Máximo 30 días entre una cita y la siguiente" in html
    assert "mismo tipo y valor" in html and "30 %" in html
    assert "/fidelidad" in app.test_client().get("/").get_data(as_text=True)
