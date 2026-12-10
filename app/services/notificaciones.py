"""Correos que envía la plataforma, uno por cada evento del negocio.

Se llaman DESPUÉS del commit (si la base falla no se avisa nada) y nunca
lanzan excepciones: un problema con el correo no debe impedir la operación.
"""
from dataclasses import dataclass

from flask import url_for

from app.models.enums import ReservationStatus, RoleEnum
from app.models.user import User
from app.services import fidelidad
from app.utils.email import enviar_correo
from app.utils.tokens import generar_token


def _admins():
    return [u.email for u in User.query.filter_by(role=RoleEnum.ADMIN, activo=True)]


def _url(endpoint, **kw):
    return url_for(endpoint, _external=True, **kw)


# ---------------------------------------------------------------- cuentas
def bienvenida(user):
    enviar_correo(user.email, "Te damos la bienvenida a Yury Quevedo Nails", "bienvenida",
                  user=user, url=_url("client.reserve"))


def invitacion(user):
    """Cuenta creada por el admin: enlace para que la persona elija su contraseña."""
    enviar_correo(user.email, "Activa tu cuenta en Yury Quevedo Nails", "invitacion",
                  user=user, url=_url("auth.restablecer", token=generar_token(user, "invitacion")))


def recuperar_contrasena(user):
    enviar_correo(user.email, "Restablece tu contraseña", "recuperar",
                  user=user, url=_url("auth.restablecer", token=generar_token(user, "recuperar")))


def contrasena_cambiada(user):
    enviar_correo(user.email, "Tu contraseña fue actualizada", "contrasena_cambiada",
                  user=user, url=_url("auth.recuperar"))


# ---------------------------------------------------------------- reservas
def reserva_creada(reserva):
    confirmada = reserva.status == ReservationStatus.CONFIRMADO
    enviar_correo(
        reserva.client.email,
        "Tu cita está confirmada" if confirmada else "Recibimos tu solicitud de cita",
        "reserva_cliente", r=reserva, confirmada=confirmada, url=_url("client.mis_reservas"))
    enviar_correo(reserva.manicurista.email, f"Nueva cita: {reserva.client.name}", "reserva_equipo",
                  r=reserva, para="manicurista", url=_url("manicurist.agenda"))
    enviar_correo([a for a in _admins() if a != reserva.manicurista.email],
                  f"Nueva cita: {reserva.client.name}", "reserva_equipo",
                  r=reserva, para="admin", url=_url("admin.reservas"))


@dataclass(frozen=True)
class Foto:
    """Estado de una reserva antes de modificarla, para saber qué cambió."""
    status: ReservationStatus
    date: object
    time: object
    manicurista_id: int

    @classmethod
    def de(cls, r):
        return cls(r.status, r.date, r.time, r.manicurista_id)


ASUNTOS_ESTADO = {
    ReservationStatus.CONFIRMADO: "Tu cita está confirmada",
    ReservationStatus.RECHAZADO: "No pudimos confirmar tu cita",
    ReservationStatus.FINALIZADO: "Gracias por visitarnos",
}


def reserva_actualizada(reserva, antes, *, por_admin=False):
    """Avisa a quien corresponda según lo que cambió en la reserva."""
    cambio_estado = reserva.status != antes.status
    cambio_momento = (reserva.date, reserva.time) != (antes.date, antes.time)
    cambio_mani = reserva.manicurista_id != antes.manicurista_id

    if cambio_estado and reserva.status in ASUNTOS_ESTADO:
        fid = (fidelidad.estado_servicio(reserva.client_id, reserva.service)
               if reserva.status == ReservationStatus.FINALIZADO else None)
        enviar_correo(reserva.client.email, ASUNTOS_ESTADO[reserva.status], "estado",
                      r=reserva, fid=fid, e=reserva.status.name, url=_url("client.reserve") if reserva.status == ReservationStatus.RECHAZADO
                      else _url("client.mis_reservas"))

    activa = reserva.status in (ReservationStatus.PENDIENTE, ReservationStatus.CONFIRMADO)
    if activa and (cambio_momento or cambio_mani):
        enviar_correo(reserva.client.email, "Tu cita cambió de horario" if cambio_momento else "Tu cita fue actualizada",
                      "reprogramada", r=reserva, antes=antes, para="cliente", url=_url("client.mis_reservas"))
        if por_admin or cambio_mani:
            enviar_correo(reserva.manicurista.email,
                          f"Cita {'asignada' if cambio_mani else 'reprogramada'}: {reserva.client.name}",
                          "reprogramada", r=reserva, antes=antes, para="manicurista", url=_url("manicurist.agenda"))


def reserva_cancelada(datos):
    """`datos`: dict con la información de una reserva ya eliminada."""
    enviar_correo(datos["cliente_email"], "Tu cita fue cancelada", "cancelada",
                  d=datos, url=_url("client.reserve"))
    enviar_correo(datos["manicurista_email"], f"Cita cancelada: {datos['cliente']}", "cancelada_equipo",
                  d=datos, url=_url("manicurist.agenda"))


def datos_para_cancelacion(r):
    return {
        "cliente": r.client.name, "cliente_email": r.client.email,
        "manicurista": r.manicurista.name, "manicurista_email": r.manicurista.email,
        "servicio": r.service.nombre, "fecha": r.date, "hora": r.time,
        "activa": r.status in (ReservationStatus.PENDIENTE, ReservationStatus.CONFIRMADO),
    }


# ---------------------------------------------------------------- convenios
def _equipo():
    return [u.email for u in User.query.filter(User.role.in_([RoleEnum.ADMIN, RoleEnum.MANICURISTA]),
                                                User.activo.is_(True))]


def convenio_solicitado(user):
    """Avisa al equipo que una clienta pidió el descuento por convenio."""
    enviar_correo(_equipo(), f"Convenio por verificar: {user.name} ({user.convenio.sigla})", "convenio_equipo",
                  user=user, url=_url("convenios.lista"))


def convenio_verificado(user):
    enviar_correo(user.email, f"Tu convenio {user.convenio.sigla} está activo", "convenio_verificado",
                  user=user, url=_url("client.reserve"))


# ---------------------------------------------------------------- cancelación por la clienta
def cancelada_por_clienta(reserva, datos, tardia):
    """La clienta canceló: se le confirma (con la sanción si fue tardía) y se avisa al equipo."""
    from app.models.ajustes import Ajustes
    reglas = Ajustes.actual()
    enviar_correo(datos["cliente_email"], "Cancelaste tu cita", "cancelada_clienta",
                  d=datos, tardia=tardia, reglas=reglas, url=_url("client.reserve"))
    destinos = [datos["manicurista_email"]] + [a for a in _admins() if a != datos["manicurista_email"]]
    enviar_correo(destinos, f"{datos['cliente']} canceló su cita", "cancelada_equipo",
                  d=datos, por_clienta=True, tardia=tardia, reglas=reglas, url=_url("manicurist.agenda"))
