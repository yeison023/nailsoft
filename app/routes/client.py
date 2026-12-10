from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.models.enums import ReservationStatus, RoleEnum
from app.models.reservation import Reservation
from app.models.service import Service
from app.models.user import User
from app.services import fidelidad, notificaciones
from app.services.reservas import (
    ReservaError,
    aplicar_reserva,
    parse_fecha,
    parse_hora,
    parse_int,
)
from app.utils.decorators import role_required
from app.utils.forms import limpiar

bp = Blueprint("client", __name__, url_prefix="/client")


@bp.route("/reserve", methods=["GET", "POST"])
@login_required
@role_required(RoleEnum.CLIENTE)
def reserve():
    manicurists = User.query.filter_by(role=RoleEnum.MANICURISTA, activo=True).order_by(User.name).all()
    services = Service.query.filter_by(activo=True).order_by(Service.nombre).all()

    if request.method == "POST":
        try:
            reserva = Reservation(client_id=current_user.id)
            aplicar_reserva(
                reserva,
                fecha=parse_fecha(request.form.get("date")),
                hora=parse_hora(request.form.get("time")),
                manicurista_id=parse_int(request.form.get("manicurist"), "manicurista"),
                service_id=parse_int(request.form.get("service"), "servicio"),
                location=request.form.get("location"),
                address=request.form.get("address"),
                por_cliente=True,
            )
            reserva.cellphone = limpiar(request.form.get("cellphone")) or current_user.cellphone
            db.session.add(reserva)
            db.session.commit()
        except ReservaError as e:
            db.session.rollback()
            flash(str(e), "danger")
            return render_template("client/reserve.html", manicurists=manicurists, services=services,
                                   con_descuento=fidelidad.servicios_con_descuento(current_user.id),
                                   form=request.form), 400

        notificaciones.reserva_creada(reserva)
        estado = "confirmada" if reserva.status == ReservationStatus.CONFIRMADO else "registrada"
        extra = " (incluye tu descuento por fidelidad)" if reserva.descuento_fidelidad else ""
        flash(f"Tu reserva quedó {estado}. Total a pagar: ${reserva.total:,.0f}{extra}".replace(",", "."), "success")
        return redirect(url_for("client.mis_reservas"))

    return render_template("client/reserve.html", manicurists=manicurists, services=services,
                           con_descuento=fidelidad.servicios_con_descuento(current_user.id), form={})


@bp.route("/mis-reservas")
@login_required
@role_required(RoleEnum.CLIENTE)
def mis_reservas():
    reservas = (
        Reservation.query.filter_by(client_id=current_user.id)
        .order_by(Reservation.date.desc(), Reservation.time)
        .all()
    )
    return render_template("client/mis_reservas.html", reservas=reservas,
                           fidelidad=fidelidad.resumen_clienta(current_user.id))


@bp.route("/calendario")
@login_required
@role_required(RoleEnum.CLIENTE)
def calendario():
    return render_template("client/calendario.html")


@bp.route("/calendario/eventos")
@login_required
@role_required(RoleEnum.CLIENTE)
def eventos_cliente():
    reservas = Reservation.query.filter_by(client_id=current_user.id).all()
    return jsonify([
        {
            "title": f"{r.service.nombre} ({r.status.value})",
            "start": f"{r.date.isoformat()}T{r.time.strftime('%H:%M')}",
            "end": f"{r.date.isoformat()}T{r.end_time.strftime('%H:%M')}",
        }
        for r in reservas
    ])
