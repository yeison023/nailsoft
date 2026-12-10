from datetime import datetime

from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.models.enums import ReservationStatus, RoleEnum
from app.models.reservation import Reservation
from app.services import notificaciones
from app.services.reservas import ReservaError, aplicar_reserva, cambiar_estado
from app.utils.decorators import role_required
from app.utils.whatsapp import mensajes_cita

bp = Blueprint("manicurist", __name__, url_prefix="/manicurist")

COLORES_ESTADO = {
    ReservationStatus.PENDIENTE: "#8a6420",
    ReservationStatus.CONFIRMADO: "#4a5590",
    ReservationStatus.RECHAZADO: "#8f7d80",
    ReservationStatus.FINALIZADO: "#2f6b4a",
    ReservationStatus.CANCELADO: "#b3a3a6",
}


@bp.before_request
@login_required
@role_required(RoleEnum.MANICURISTA)
def _solo_manicurista():
    """Todas las rutas de este blueprint son exclusivas de la manicurista."""


def _reserva_propia(id):
    reserva = db.get_or_404(Reservation, id)
    if reserva.manicurista_id != current_user.id:
        abort(403)
    return reserva


# ===============================
# AGENDA
# ===============================
@bp.route("/agenda")
def agenda():
    reservations = (
        Reservation.query.filter_by(manicurista_id=current_user.id)
        .order_by(Reservation.date, Reservation.time)
        .all()
    )
    return render_template("manicurist/agenda.html", reservations=reservations)


@bp.route("/agenda/eventos")
def eventos():
    reservas = Reservation.query.filter_by(manicurista_id=current_user.id).all()
    return jsonify([
        {
            "id": r.id,
            "title": r.client.name,
            "start": datetime.combine(r.date, r.time).isoformat(),
            "end": datetime.combine(r.date, r.end_time).isoformat(),
            "backgroundColor": COLORES_ESTADO[r.status],
            "editable": r.status in (ReservationStatus.PENDIENTE, ReservationStatus.CONFIRMADO),
            "extendedProps": {
                "telefono": r.cellphone or r.client.cellphone or "",
                "servicio": r.service.nombre,
                "precio": r.total,
                "hora_inicio": r.time.strftime("%H:%M"),
                "hora_fin": r.end_time.strftime("%H:%M"),
                "lugar": "Domicilio" if r.es_domicilio else "Spa",
                "direccion": r.address or "",
                "estado": r.status.name,
                "abono": r.abono_requerido if r.espera_abono else 0,
                "convenio": r.client.convenio_vigente.sigla if r.client.convenio_vigente else "",
                "whatsapp": [{k: o[k] for k in ("etiqueta", "icono", "url")} for o in mensajes_cita(r)],
            },
        }
        for r in reservas
    ])


# ===============================
# CAMBIAR ESTADO
# ===============================
@bp.route("/reserva/<int:id>/estado/<string:estado>", methods=["POST"])
def cambiar_estado_form(id, estado):
    reserva = _reserva_propia(id)
    antes = notificaciones.Foto.de(reserva)
    try:
        cambiar_estado(reserva, estado, abono_recibido=request.form.get("abono_recibido") == "1")
        db.session.commit()
        notificaciones.reserva_actualizada(reserva, antes)
        flash("Estado actualizado.", "success")
    except ReservaError as e:
        db.session.rollback()
        flash(str(e), "danger")
    return redirect(url_for("manicurist.agenda"))


@bp.route("/cambiar-estado", methods=["POST"])
def cambiar_estado_ajax():
    data = request.get_json(silent=True) or {}
    try:
        reserva = _reserva_propia(int(data.get("id")))
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "Reserva no válida."}), 400
    antes = notificaciones.Foto.de(reserva)
    try:
        cambiar_estado(reserva, str(data.get("estado", "")), abono_recibido=bool(data.get("abono_recibido")))
        db.session.commit()
    except ReservaError as e:
        db.session.rollback()
        return jsonify({"ok": False, "error": str(e)}), 400
    notificaciones.reserva_actualizada(reserva, antes)
    return jsonify({"ok": True})


# ===============================
# REPROGRAMAR (DRAG & DROP)
# ===============================
@bp.route("/reprogramar/<int:id>", methods=["POST"])
def reprogramar(id):
    reserva = _reserva_propia(id)
    data = request.get_json(silent=True) or {}
    try:
        nueva = datetime.fromisoformat(str(data.get("start", ""))[:19])
    except ValueError:
        return jsonify({"ok": False, "error": "Fecha no válida."}), 400

    antes = notificaciones.Foto.de(reserva)
    try:
        aplicar_reserva(
            reserva,
            fecha=nueva.date(),
            hora=nueva.time().replace(second=0, microsecond=0),
            manicurista_id=reserva.manicurista_id,
            service_id=reserva.service_id,
            location=reserva.location,
            address=reserva.address,
        )
        db.session.commit()
    except ReservaError as e:
        db.session.rollback()
        return jsonify({"ok": False, "error": str(e)}), 400
    notificaciones.reserva_actualizada(reserva, antes)
    return jsonify({"ok": True})
