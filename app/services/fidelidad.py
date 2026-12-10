"""Programa de fidelidad de las clientas.

Regla (editable por la administradora en /admin/ajustes; las condiciones
para las clientas se publican en /fidelidad):

después de N citas FINALIZADAS del mismo servicio (por defecto 6), seguidas y
sin pasar más de D días entre una y otra (por defecto 30), la siguiente cita de
ESE servicio tiene un X % de descuento (por defecto 30 %) sobre el precio del
servicio (el recargo a domicilio no se descuenta).

- Cada servicio lleva su propio conteo: hacerse otros servicios en medio no lo
  reinicia ni lo suma.
- Solo cuentan las citas finalizadas; las pendientes, confirmadas o rechazadas no.
- Si entre dos citas finalizadas del mismo servicio pasan más de D días, el
  conteo vuelve a empezar desde esa cita. La cita con descuento también debe ser
  como máximo D días después de la última finalizada.
- El conteo vuelve a cero cada vez que se usa un descuento: la cita con descuento
  no suma para el siguiente ciclo (6 con precio normal → 1 con descuento → ...).
- Mientras una cita con descuento esté vigente (pendiente o confirmada) no se
  otorga otro: si la rechazan o la eliminan, el descuento queda libre otra vez
  (siempre que se reserve dentro del plazo).
- Un descuento ya otorgado no se quita (salvo que cambie el servicio de la cita).
"""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from flask import current_app
from sqlalchemy import select

from app.extensions import db
from app.models.ajustes import Ajustes
from app.models.enums import ESTADOS_INACTIVOS, ReservationStatus
from app.models.reservation import Reservation

ACTIVAS = (ReservationStatus.PENDIENTE, ReservationStatus.CONFIRMADO)


def _tiene_convenio(client_id):
    """Las clientas con convenio tienen su descuento permanente y no acumulan fidelidad."""
    from app.models.user import User
    cliente = db.session.get(User, client_id)
    return bool(cliente and cliente.convenio_vigente)


def hoy():
    return datetime.now(ZoneInfo(current_app.config.get("TIMEZONE", "America/Bogota"))).date()


def _citas(client_id, service_id, excluir_id=None):
    consulta = (
        select(Reservation)
        .where(Reservation.client_id == client_id,
               Reservation.service_id == service_id,
               Reservation.status.notin_(ESTADOS_INACTIVOS))
        .order_by(Reservation.date, Reservation.time, Reservation.id)
    )
    if excluir_id is not None:
        consulta = consulta.where(Reservation.id != excluir_id)
    return db.session.execute(consulta).scalars().all()


def progreso(client_id, service_id, excluir_id=None, fecha=None):
    """Estado del ciclo actual de este servicio, visto en la fecha `fecha` (por defecto hoy).

    Devuelve None si hay un descuento de este servicio todavía sin usar (una cita
    pendiente o confirmada que ya lo tiene). Si no, devuelve (hechas, ultima):
    citas finalizadas seguidas dentro del plazo y la fecha de la última de ellas.
    """
    dias = Ajustes.actual().fidelidad_dias
    citas = _citas(client_id, service_id, excluir_id)
    ultimo = max((i for i, r in enumerate(citas) if r.descuento_fidelidad), default=-1)
    if ultimo >= 0 and citas[ultimo].status in ACTIVAS:
        return None

    hechas, ultima = 0, None
    for r in citas[ultimo + 1:]:
        if r.status != ReservationStatus.FINALIZADO:
            continue
        if ultima is not None and (r.date - ultima).days > dias:
            hechas = 0                      # pasaron más de D días: el conteo empieza de nuevo
        hechas, ultima = hechas + 1, r.date
    if ultima is not None and ((fecha or hoy()) - ultima).days > dias:
        hechas = 0                          # ya venció el plazo para la siguiente cita
    return hechas, ultima


def limite(ultima):
    """Última fecha en la que se puede tener la siguiente cita sin perder el conteo."""
    return ultima + timedelta(days=Ajustes.actual().fidelidad_dias) if ultima else None


def tiene_descuento(client_id, service_id, excluir_id=None, fecha=None):
    """¿Una cita de este servicio en la fecha `fecha` lleva descuento?"""
    ajustes = Ajustes.actual()
    if not ajustes.fidelidad_activa or not client_id or _tiene_convenio(client_id):
        return False
    estado = progreso(client_id, service_id, excluir_id, fecha)
    return estado is not None and estado[0] >= ajustes.fidelidad_cantidad


def monto(precio):
    return round((precio or 0) * Ajustes.actual().fidelidad_descuento / 100)


def aplicar(reserva):
    """Calcula el descuento de una reserva nueva (o a la que le cambiaron el servicio)."""
    if tiene_descuento(reserva.client_id, reserva.service_id, excluir_id=reserva.id, fecha=reserva.date):
        reserva.descuento_fidelidad = monto(reserva.precio_servicio)
    else:
        reserva.descuento_fidelidad = 0


def otorgar_a_proxima(reserva_finalizada):
    """Al finalizar una cita, si con ella se completa el ciclo y la clienta ya tiene
    agendada la siguiente de ese servicio dentro del plazo, esa siguiente recibe el descuento."""
    r = reserva_finalizada
    proxima = next((c for c in _citas(r.client_id, r.service_id)
                    if c.status in ACTIVAS and not c.descuento_fidelidad
                    and (c.date, c.time) > (r.date, r.time)), None)
    if proxima and tiene_descuento(r.client_id, r.service_id, excluir_id=proxima.id, fecha=proxima.date):
        proxima.descuento_fidelidad = monto(proxima.precio_servicio)
        return proxima
    return None


def estado_servicio(client_id, servicio):
    """Progreso de la clienta en un servicio. None si el programa está apagado.

    Dict con: servicio, hechas (en el ciclo actual), meta, faltan, porcentaje, dias,
    limite (fecha máxima para la siguiente cita, o None) y estado:
    "progreso", "lista" (la próxima cita de ese servicio tendrá descuento) o
    "agendada" (ya hay una cita pendiente/confirmada con el descuento).
    """
    ajustes = Ajustes.actual()
    if not ajustes.fidelidad_activa or _tiene_convenio(client_id):
        return None
    meta = ajustes.fidelidad_cantidad
    p = progreso(client_id, servicio.id)
    if p is None:
        hechas, fecha_limite, estado = meta, None, "agendada"
    else:
        hechas = min(p[0], meta)
        fecha_limite = limite(p[1]) if hechas else None
        estado = "lista" if hechas >= meta else "progreso"
    return {
        "servicio": servicio, "hechas": hechas, "meta": meta, "faltan": meta - hechas,
        "porcentaje": ajustes.fidelidad_descuento, "dias": ajustes.fidelidad_dias,
        "limite": fecha_limite, "estado": estado,
    }


def resumen_clienta(client_id):
    """Progreso de la clienta en cada servicio que se ha hecho (para «Mis citas»)."""
    if not Ajustes.actual().fidelidad_activa or _tiene_convenio(client_id):
        return []
    servicios = {}
    for r in db.session.execute(
        select(Reservation).where(Reservation.client_id == client_id,
                                  Reservation.status == ReservationStatus.FINALIZADO)
    ).scalars():
        servicios.setdefault(r.service_id, r.service)
    filas = [estado_servicio(client_id, servicio) for servicio in servicios.values()]
    filas.sort(key=lambda f: (-f["hechas"], f["servicio"].nombre))
    return filas


def servicios_con_descuento(client_id):
    """{service_id: fecha límite} de los servicios cuya próxima cita tendría descuento
    (si se reserva a más tardar en esa fecha). Para la pantalla de reservar."""
    return {f["servicio"].id: f["limite"] for f in resumen_clienta(client_id) if f["estado"] == "lista"}
