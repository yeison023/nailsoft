from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.models.enums import ReservationStatus, RoleEnum
from app.models.reservation import Reservation
from app.models.service import Service
from app.models.user import User
from app.models.convenio import Convenio
from app.services import convenios, fidelidad, notificaciones
from app.services.reservas import (
    ReservaError,
    aplicar_reserva,
    cancelacion_seria_tardia,
    cancelar_por_clienta,
    puede_cancelar_clienta,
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
        if reserva.abono_requerido:
            flash(f"Tu cita quedó reservada y pendiente. Para confirmarla envía por WhatsApp el abono de "
                  f"${reserva.abono_requerido:,.0f}; la confirmaremos cuando lo recibamos.".replace(",", "."), "warning")
        else:
            extra = (" (incluye tu descuento por convenio)" if reserva.descuento_convenio
                     else " (incluye tu descuento por fidelidad)" if reserva.descuento_fidelidad else "")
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
                           fidelidad=fidelidad.resumen_clienta(current_user.id),
                           convenios_disponibles=Convenio.activos(),
                           puede_cancelar=puede_cancelar_clienta)


@bp.route("/convenio", methods=["POST"])
@login_required
@role_required(RoleEnum.CLIENTE)
def solicitar_convenio():
    try:
        convenio = convenios.convenio_desde_form(request.form.get("convenio"))
        if not convenio:
            raise convenios.ConvenioError("Elige tu institución.")
    except convenios.ConvenioError as e:
        flash(str(e), "danger")
        return redirect(url_for("client.mis_reservas"))
    if convenios.solicitar(current_user, convenio):
        db.session.commit()
        notificaciones.convenio_solicitado(current_user)
        flash(f"Recibimos tu solicitud de convenio con {convenio.sigla}. Te avisaremos por correo cuando la verifiquemos; "
              "ten a mano tu carné.", "success")
    return redirect(url_for("client.mis_reservas"))


@bp.route("/reservas/<int:id>/cancelar", methods=["GET", "POST"])
@login_required
@role_required(RoleEnum.CLIENTE)
def cancelar(id):
    reserva = db.get_or_404(Reservation, id)
    if reserva.client_id != current_user.id:
        abort(404)
    if not puede_cancelar_clienta(reserva):
        flash("Esta cita ya no se puede cancelar en línea. Escríbenos por WhatsApp.", "warning")
        return redirect(url_for("client.mis_reservas"))

    if request.method == "POST":
        datos = notificaciones.datos_para_cancelacion(reserva)
        try:
            tardia = cancelar_por_clienta(reserva)
            db.session.commit()
        except ReservaError as e:
            db.session.rollback()
            flash(str(e), "danger")
            return redirect(url_for("client.mis_reservas"))
        notificaciones.cancelada_por_clienta(reserva, datos, tardia)
        if tardia:
            flash("Cancelamos tu cita. Como faltaban menos horas de las permitidas, en tu próxima cita se cobrará "
                  "la sanción y deberás reservarla con abono.", "warning")
        else:
            flash("Cancelamos tu cita sin ningún cargo.", "success")
        return redirect(url_for("client.mis_reservas"))

    return render_template("client/cancelar.html", r=reserva, tardia=cancelacion_seria_tardia(reserva))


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
