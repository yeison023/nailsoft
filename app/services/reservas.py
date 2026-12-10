"""Reglas de negocio de las reservas.

Toda creación, edición o reprogramación de una reserva pasa por
`aplicar_reserva`, así las reglas viven en un solo lugar:

Las reglas del spa (horario por día, recargo, antelación, domicilio,
confirmación automática) las edita el admin en /admin/ajustes:

- Solo días abiertos y dentro del horario de cada día.
- El servicio debe terminar a más tardar a la hora de cierre de ese día.
- No se permiten reservas en el pasado (hora de Colombia) y las clientas
  deben reservar con la antelación mínima configurada.
- Una manicurista no puede tener dos reservas activas que se crucen
  (las reservas RECHAZADAS no ocupan horario).
- A domicilio (si está habilitado) exige dirección y suma el recargo configurado.
"""
from datetime import date as date_cls
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from flask import current_app
from sqlalchemy import select

from app.extensions import db
from app.services import fidelidad
from app.models.ajustes import Ajustes, HorarioAtencion, fmt_hora
from app.models.enums import LocationEnum, ReservationStatus, RoleEnum
from app.models.reservation import Reservation
from app.models.service import Service
from app.models.user import User


class ReservaError(ValueError):
    """Error de validación con un mensaje apto para mostrar al usuario."""


def ahora_local():
    """Fecha y hora actuales en la zona horaria del spa (sin tzinfo)."""
    tz = ZoneInfo(current_app.config.get("TIMEZONE", "America/Bogota"))
    return datetime.now(tz).replace(tzinfo=None)


def parse_fecha(valor):
    try:
        return datetime.strptime((valor or "").strip(), "%Y-%m-%d").date()
    except ValueError:
        raise ReservaError("La fecha no es válida.")


def parse_hora(valor):
    valor = (valor or "").strip()
    for fmt in ("%H:%M", "%H:%M:%S"):
        try:
            return datetime.strptime(valor, fmt).time()
        except ValueError:
            continue
    raise ReservaError("La hora no es válida.")


def parse_int(valor, campo):
    try:
        return int(valor)
    except (TypeError, ValueError):
        raise ReservaError(f"El campo {campo} no es válido.")


def calcular_fin(fecha, inicio, duracion_min):
    inicio_dt = datetime.combine(fecha, inicio)
    fin_dt = inicio_dt + timedelta(minutes=duracion_min)
    if fin_dt.date() != fecha:
        raise ReservaError("El servicio termina fuera del horario permitido.")
    return fin_dt.time()


def hay_cruce(manicurista_id, fecha, inicio, fin, excluir_id=None):
    consulta = select(Reservation.id).where(
        Reservation.manicurista_id == manicurista_id,
        Reservation.date == fecha,
        Reservation.status != ReservationStatus.RECHAZADO,
        Reservation.time < fin,
        Reservation.end_time > inicio,
    )
    if excluir_id is not None:
        consulta = consulta.where(Reservation.id != excluir_id)
    return db.session.execute(consulta.limit(1)).first() is not None


def _bloquear_manicurista(manicurista_id):
    """Bloquea la fila de la manicurista hasta el commit (en PostgreSQL).

    Así dos clientes que reservan al mismo tiempo con la misma manicurista
    se procesan en orden y la validación de cruces no tiene condiciones de carrera.
    En SQLite el FOR UPDATE se ignora, pero SQLite ya serializa las escrituras.
    """
    return db.session.execute(
        select(User).where(User.id == manicurista_id).with_for_update()
    ).scalar_one_or_none()


def aplicar_reserva(reserva, *, fecha, hora, manicurista_id, service_id,
                    location=LocationEnum.SPA, address=None, por_cliente=False):
    """Valida los datos y los aplica a `reserva` (nueva o existente).

    `por_cliente=True` aplica además las reglas que solo limitan a las clientas
    (antelación mínima, domicilio deshabilitado, confirmación automática); el
    admin y la manicurista pueden saltarlas al editar o reprogramar.

    Lanza ReservaError si alguna regla de negocio no se cumple.
    No hace commit: el llamador decide cuándo confirmar la transacción.
    """
    ajustes = Ajustes.actual()

    # Lugar y dirección
    try:
        location = LocationEnum(location or LocationEnum.SPA)
    except ValueError:
        raise ReservaError("El lugar del servicio no es válido.")
    address = (address or "").strip() or None
    if location == LocationEnum.DOMICILIO and not address:
        raise ReservaError("Para el servicio a domicilio debes indicar la dirección.")
    if location == LocationEnum.SPA:
        address = None
    if location == LocationEnum.DOMICILIO and por_cliente and not ajustes.permite_domicilio:
        raise ReservaError("Por ahora no estamos atendiendo a domicilio.")

    # Manicurista
    manicurista = _bloquear_manicurista(manicurista_id)
    if not manicurista or manicurista.role != RoleEnum.MANICURISTA or not manicurista.activo:
        raise ReservaError("La manicurista seleccionada no está disponible.")

    # Servicio (se permite conservar un servicio ya desactivado en una reserva existente)
    service = db.session.get(Service, service_id)
    if not service or (not service.activo and service.id != reserva.service_id):
        raise ReservaError("El servicio seleccionado no está disponible.")

    # Día y horario
    if not isinstance(fecha, date_cls):
        raise ReservaError("La fecha no es válida.")
    dia = HorarioAtencion.del_dia(fecha.weekday())
    if not dia.abierto:
        raise ReservaError(f"Los {dia.plural} no atendemos. Elige otro día.")
    if not (dia.apertura <= hora < dia.cierre):
        raise ReservaError(
            f"Los {dia.plural} atendemos de {fmt_hora(dia.apertura)} a {fmt_hora(dia.cierre)}.")
    fin = calcular_fin(fecha, hora, service.duracion)
    if fin > dia.cierre:
        raise ReservaError(
            f"El servicio termina después de las {fmt_hora(dia.cierre)}. Elige una hora más temprana.")

    # Sin fechas pasadas (ni muy próximas, para clientas) cuando cambia el momento de la cita
    cambia_momento = reserva.id is None or reserva.date != fecha or reserva.time != hora
    inicio = datetime.combine(fecha, hora)
    if cambia_momento and inicio <= ahora_local():
        raise ReservaError("No puedes reservar en una fecha u hora que ya pasó.")
    horas = ajustes.antelacion_minima_horas
    if cambia_momento and por_cliente and horas and inicio < ahora_local() + timedelta(hours=horas):
        raise ReservaError(f"Las citas se reservan con al menos {horas} "
                           f"{'hora' if horas == 1 else 'horas'} de anticipación.")

    # Cruces (solo si la reserva ocupa horario)
    if reserva.status != ReservationStatus.RECHAZADO and hay_cruce(
        manicurista.id, fecha, hora, fin, excluir_id=reserva.id
    ):
        raise ReservaError("La manicurista ya tiene una reserva en ese horario.")

    # El precio (y el descuento por fidelidad) se congelan al crear la reserva
    # y solo se recalculan si cambia el servicio.
    recalcular_precio = reserva.id is None or reserva.service_id != service.id
    if recalcular_precio:
        reserva.precio_servicio = service.precio

    reserva.date = fecha
    reserva.time = hora
    reserva.end_time = fin
    reserva.manicurista_id = manicurista.id
    reserva.service_id = service.id
    # El recargo también se congela: solo se recalcula en reservas nuevas o si cambia el lugar.
    if reserva.id is None or reserva.location != location:
        reserva.recargo_domicilio = ajustes.recargo_domicilio if location == LocationEnum.DOMICILIO else 0
    reserva.location = location
    reserva.address = address
    if recalcular_precio:
        fidelidad.aplicar(reserva)
    if por_cliente and reserva.id is None and ajustes.confirmacion_automatica:
        reserva.status = ReservationStatus.CONFIRMADO
    return reserva


def cambiar_estado(reserva, nuevo_estado):
    """Cambia el estado validando que una reserva reactivada no se cruce con otra."""
    if isinstance(nuevo_estado, str):
        try:
            nuevo_estado = ReservationStatus[nuevo_estado.strip().upper()]
        except KeyError:
            raise ReservaError("Estado no válido.")

    if reserva.status == ReservationStatus.RECHAZADO and nuevo_estado != ReservationStatus.RECHAZADO:
        _bloquear_manicurista(reserva.manicurista_id)
        if hay_cruce(reserva.manicurista_id, reserva.date, reserva.time, reserva.end_time,
                     excluir_id=reserva.id):
            raise ReservaError("No se puede reactivar: ya hay otra reserva en ese horario.")

    anterior, reserva.status = reserva.status, nuevo_estado
    if nuevo_estado == ReservationStatus.FINALIZADO and anterior != nuevo_estado:
        fidelidad.otorgar_a_proxima(reserva)
    return reserva
