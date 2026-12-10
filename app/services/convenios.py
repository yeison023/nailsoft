"""Convenios institucionales: la clienta indica su institución y el equipo lo verifica.

Con el convenio verificado tiene un descuento permanente (por defecto 15 %) en
todos los servicios, que reemplaza al de fidelidad (no se acumulan).
"""
from datetime import date

from app.extensions import db
from app.models.convenio import (
    CONVENIO_PENDIENTE,
    CONVENIO_RECHAZADO,
    CONVENIO_VERIFICADO,
    Convenio,
)
from app.models.enums import ESTADOS_ACTIVOS, RoleEnum
from app.models.reservation import Reservation
from app.models.user import User


class ConvenioError(ValueError):
    pass


def convenio_desde_form(valor):
    """None si no eligió institución; lanza ConvenioError si el valor no es válido."""
    if not valor:
        return None
    try:
        convenio = db.session.get(Convenio, int(valor))
    except (TypeError, ValueError):
        convenio = None
    if not convenio or not convenio.activo:
        raise ConvenioError("La institución seleccionada no es válida.")
    return convenio


def solicitar(user, convenio):
    """La clienta indica a qué institución pertenece: queda pendiente de verificación."""
    if user.convenio_id == convenio.id and user.convenio_estado == CONVENIO_VERIFICADO:
        return False
    user.convenio_id = convenio.id
    user.convenio_estado = CONVENIO_PENDIENTE
    return True


def _recalcular_citas_futuras(user):
    """Aplica el descuento vigente a las citas que la clienta ya tiene agendadas."""
    from app.services.reservas import aplicar_descuentos

    citas = Reservation.query.filter(
        Reservation.client_id == user.id,
        Reservation.status.in_(ESTADOS_ACTIVOS),
        Reservation.date >= date.today(),
    ).all()
    for r in citas:
        aplicar_descuentos(r)
    return citas


def verificar(user):
    if not user.convenio_id:
        raise ConvenioError("Esta clienta no indicó ninguna institución.")
    user.convenio_estado = CONVENIO_VERIFICADO
    db.session.flush()
    return _recalcular_citas_futuras(user)


def rechazar(user):
    if not user.convenio_id:
        raise ConvenioError("Esta clienta no indicó ninguna institución.")
    user.convenio_estado = CONVENIO_RECHAZADO


def quitar(user):
    """Retira el convenio. Las citas ya agendadas conservan el precio acordado."""
    user.convenio_id = None
    user.convenio_estado = None


def solicitudes():
    return (User.query.filter(User.role == RoleEnum.CLIENTE, User.convenio_estado == CONVENIO_PENDIENTE)
            .order_by(User.name).all())


def verificadas():
    return (User.query.filter(User.role == RoleEnum.CLIENTE, User.convenio_estado == CONVENIO_VERIFICADO)
            .order_by(User.name).all())
