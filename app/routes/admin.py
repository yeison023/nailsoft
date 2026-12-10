import secrets
from datetime import datetime

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import extract, func

from app.extensions import db
from app.models.ajustes import Ajustes, HorarioAtencion
from app.models.enums import ESTADOS_INACTIVOS, ReservationStatus, RoleEnum
from app.models.reservation import Reservation
from app.models.service import Service
from app.models.user import User
from app.services import notificaciones
from app.services.reservas import (
    ReservaError,
    ahora_local,
    aplicar_reserva,
    cambiar_estado,
    parse_fecha,
    parse_hora,
    parse_int,
)
from app.utils.decorators import role_required
from app.utils.forms import limpiar, normalizar_email, validar_usuario

bp = Blueprint("admin", __name__, url_prefix="/admin")

MESES = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]


@bp.before_request
@login_required
@role_required(RoleEnum.ADMIN)
def _solo_admin():
    """Todas las rutas de este blueprint son exclusivas del administrador."""


# ===============================
# SERVICIOS
# ===============================
def _datos_servicio(form):
    nombre = limpiar(form.get("nombre"))
    try:
        precio = int(float(form.get("precio", "")))
        duracion = int(form.get("duracion", ""))
    except ValueError:
        return None, ["Precio y duración deben ser números."]
    errores = []
    if not nombre:
        errores.append("El nombre es obligatorio.")
    if precio < 0:
        errores.append("El precio no puede ser negativo.")
    if not (5 <= duracion <= 13 * 60):
        errores.append("La duración debe estar entre 5 y 780 minutos.")
    return {"nombre": nombre, "precio": precio, "duracion": duracion}, errores


def _aplicar_imagen(servicio, form, files):
    """Foto del servicio: subida, elegida de la galería o quitada. Lanza ValueError."""
    from app.utils.imagenes import leer_foto_galeria, leer_imagen_subida

    archivo = files.get("imagen")
    if archivo and archivo.filename:
        servicio.poner_imagen(*leer_imagen_subida(archivo))
    elif form.get("foto_galeria"):
        servicio.poner_imagen(*leer_foto_galeria(form.get("foto_galeria")))
    elif form.get("quitar_imagen") == "on":
        servicio.quitar_imagen()
        return
    if form.get("imagen_zoom") is not None:
        try:
            servicio.encuadrar(form.get("imagen_pos_x", 50), form.get("imagen_pos_y", 50), form.get("imagen_zoom", 100))
        except (TypeError, ValueError):
            raise ValueError("El encuadre de la foto no es válido.")


def _galeria():
    from app.routes.public import GALERIA
    return GALERIA


@bp.route("/servicios")
def servicios():
    servicios = Service.query.order_by(Service.activo.desc(), Service.nombre).all()
    return render_template("admin/servicios.html", servicios=servicios)


@bp.route("/servicios/nuevo", methods=["GET", "POST"])
def nuevo_servicio():
    if request.method == "POST":
        datos, errores = _datos_servicio(request.form)
        if errores:
            for e in errores:
                flash(e, "danger")
            return render_template("admin/nuevo_servicio.html", form=request.form, galeria=_galeria()), 400
        servicio = Service(**datos)
        try:
            _aplicar_imagen(servicio, request.form, request.files)
        except ValueError as e:
            flash(str(e), "danger")
            return render_template("admin/nuevo_servicio.html", form=request.form, galeria=_galeria()), 400
        db.session.add(servicio)
        db.session.commit()
        flash("Servicio creado.", "success")
        return redirect(url_for("admin.servicios"))
    return render_template("admin/nuevo_servicio.html", form={}, galeria=_galeria())


@bp.route("/servicios/editar/<int:id>", methods=["GET", "POST"])
def editar_servicio(id):
    servicio = db.get_or_404(Service, id)
    if request.method == "POST":
        datos, errores = _datos_servicio(request.form)
        if errores:
            for e in errores:
                flash(e, "danger")
            return render_template("admin/editar_servicio.html", servicio=servicio, galeria=_galeria()), 400
        try:
            _aplicar_imagen(servicio, request.form, request.files)
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "danger")
            return render_template("admin/editar_servicio.html", servicio=servicio, galeria=_galeria()), 400
        for campo, valor in datos.items():
            setattr(servicio, campo, valor)
        db.session.commit()
        flash("Servicio actualizado.", "success")
        return redirect(url_for("admin.servicios"))
    return render_template("admin/editar_servicio.html", servicio=servicio, galeria=_galeria())


@bp.route("/servicios/eliminar/<int:id>", methods=["POST"])
def eliminar_servicio(id):
    servicio = db.get_or_404(Service, id)
    if Reservation.query.filter_by(service_id=id).first():
        # Tiene historial: se desactiva para no romper reservas existentes.
        servicio.activo = False
        flash("El servicio tiene reservas asociadas: se desactivó en lugar de eliminarse.", "warning")
    else:
        db.session.delete(servicio)
        flash("Servicio eliminado.", "success")
    db.session.commit()
    return redirect(url_for("admin.servicios"))


@bp.route("/servicios/activar/<int:id>", methods=["POST"])
def activar_servicio(id):
    servicio = db.get_or_404(Service, id)
    servicio.activo = True
    db.session.commit()
    flash("Servicio activado.", "success")
    return redirect(url_for("admin.servicios"))


# ===============================
# DASHBOARD
# ===============================
@bp.route("/dashboard")
def dashboard():
    anio_actual = ahora_local().year
    anio = request.args.get("anio", anio_actual, type=int)

    mes = extract("month", Reservation.date)
    filtro_anio = extract("year", Reservation.date) == anio

    reservas_mes = dict(
        db.session.query(mes, func.count(Reservation.id))
        .filter(filtro_anio, Reservation.status.notin_(ESTADOS_INACTIVOS))
        .group_by(mes).all()
    )
    ingresos_mes = dict(
        db.session.query(mes, func.sum(Reservation.precio_servicio + Reservation.recargo_domicilio + Reservation.sancion
                                 - Reservation.descuento_fidelidad - Reservation.descuento_convenio))
        .filter(filtro_anio, Reservation.status == ReservationStatus.FINALIZADO)
        .group_by(mes).all()
    )

    return render_template(
        "admin/dashboard.html",
        anio=anio,
        anios=list(range(anio_actual - 3, anio_actual + 2)),
        total_users=User.query.filter_by(activo=True).count(),
        total_services=Service.query.filter_by(activo=True).count(),
        total_reservations=Reservation.query.filter(filtro_anio).count(),
        months=MESES,
        services_per_month=[int(reservas_mes.get(i, 0)) for i in range(1, 13)],
        income_per_month=[int(ingresos_mes.get(i) or 0) for i in range(1, 13)],
    )


# ===============================
# USUARIOS
# ===============================
def _rol_desde_form(valor):
    try:
        return RoleEnum[(valor or "").upper()]
    except KeyError:
        return None


@bp.route("/usuarios")
def usuarios():
    usuarios = User.query.order_by(User.activo.desc(), User.name).all()
    return render_template("admin/usuarios.html", usuarios=usuarios)


@bp.route("/usuarios/nuevo", methods=["GET", "POST"])
def nuevo_usuario():
    if request.method == "POST":
        name = limpiar(request.form.get("name"))
        email = normalizar_email(request.form.get("email"))
        password = request.form.get("password") or ""
        role = _rol_desde_form(request.form.get("role"))

        invitar = not password
        errores = validar_usuario(name, email, password, password_requerida=False)
        if role is None:
            errores.append("Rol no válido.")
        if not errores and User.query.filter_by(email=email).first():
            errores.append("Ya existe un usuario con ese correo.")
        if errores:
            for e in errores:
                flash(e, "danger")
            return render_template("admin/nuevo_usuario.html", form=request.form), 400

        user = User(name=name, email=email, role=role,
                    cellphone=limpiar(request.form.get("cellphone")))
        user.set_password(password or secrets.token_urlsafe(32))
        db.session.add(user)
        db.session.commit()
        if invitar:
            notificaciones.invitacion(user)
            flash(f"Usuario creado. Enviamos a {email} un enlace para que elija su contraseña.", "success")
        else:
            flash("Usuario creado.", "success")
        return redirect(url_for("admin.usuarios"))

    return render_template("admin/nuevo_usuario.html", form={})


@bp.route("/usuarios/editar/<int:id>", methods=["GET", "POST"])
def editar_usuario(id):
    user = db.get_or_404(User, id)
    if request.method == "POST":
        name = limpiar(request.form.get("name"))
        email = normalizar_email(request.form.get("email"))
        password = request.form.get("password") or ""
        role = _rol_desde_form(request.form.get("role"))

        errores = validar_usuario(name, email, password, password_requerida=False)
        if role is None:
            errores.append("Rol no válido.")
        otro = User.query.filter_by(email=email).first()
        if otro and otro.id != user.id:
            errores.append("Ya existe otro usuario con ese correo.")
        if user.id == current_user.id and role != RoleEnum.ADMIN:
            errores.append("No puedes quitarte a ti mismo el rol de administrador.")
        if errores:
            for e in errores:
                flash(e, "danger")
            return render_template("admin/editar_usuario.html", user=user), 400

        user.name = name
        user.email = email
        user.role = role
        user.cellphone = limpiar(request.form.get("cellphone"))
        if password:
            user.set_password(password)
        db.session.commit()
        flash("Usuario actualizado.", "success")
        return redirect(url_for("admin.usuarios"))

    return render_template("admin/editar_usuario.html", user=user)


@bp.route("/usuarios/eliminar/<int:id>", methods=["POST"])
def eliminar_usuario(id):
    user = db.get_or_404(User, id)
    if user.id == current_user.id:
        flash("No puedes eliminar tu propia cuenta.", "danger")
        return redirect(url_for("admin.usuarios"))

    tiene_reservas = Reservation.query.filter(
        (Reservation.client_id == id) | (Reservation.manicurista_id == id)
    ).first()
    if tiene_reservas:
        user.activo = False
        flash("El usuario tiene reservas asociadas: se desactivó en lugar de eliminarse.", "warning")
    else:
        db.session.delete(user)
        flash("Usuario eliminado.", "success")
    db.session.commit()
    return redirect(url_for("admin.usuarios"))


@bp.route("/usuarios/activar/<int:id>", methods=["POST"])
def activar_usuario(id):
    user = db.get_or_404(User, id)
    user.activo = True
    db.session.commit()
    flash("Usuario activado.", "success")
    return redirect(url_for("admin.usuarios"))


# ===============================
# RESERVAS
# ===============================
@bp.route("/reservas")
def reservas():
    reservas = Reservation.query.order_by(Reservation.date.desc(), Reservation.time).all()
    total = sum(r.total for r in reservas if r.status not in ESTADOS_INACTIVOS)
    return render_template("admin/reservas.html", reservas=reservas, total=total)


@bp.route("/reservas/eliminar/<int:id>", methods=["POST"])
def eliminar_reserva(id):
    reserva = db.get_or_404(Reservation, id)
    datos = notificaciones.datos_para_cancelacion(reserva)
    from app.services.reservas import devolver_sancion
    devolver_sancion(reserva)   # si cobraba una sanción, vuelve a quedar pendiente
    db.session.delete(reserva)
    db.session.commit()
    # Solo se avisa si la cita seguía vigente y no había pasado.
    from app.services.reservas import ahora_local
    if datos["activa"] and datetime.combine(datos["fecha"], datos["hora"]) > ahora_local():
        notificaciones.reserva_cancelada(datos)
    flash("Reserva eliminada.", "success")
    return redirect(url_for("admin.reservas"))


@bp.route("/reservas/editar/<int:id>", methods=["GET", "POST"])
def editar_reserva(id):
    reserva = db.get_or_404(Reservation, id)
    services = Service.query.filter(
        (Service.activo.is_(True)) | (Service.id == reserva.service_id)
    ).order_by(Service.nombre).all()
    manicurists = User.query.filter_by(role=RoleEnum.MANICURISTA, activo=True).order_by(User.name).all()

    if request.method == "POST":
        antes = notificaciones.Foto.de(reserva)
        try:
            nuevo_estado = request.form.get("status")
            abono = request.form.get("abono_recibido") == "on"
            if reserva.abono_requerido and abono:
                reserva.abono_recibido = True
            if nuevo_estado and nuevo_estado != reserva.status.name:
                cambiar_estado(reserva, nuevo_estado, abono_recibido=abono)
            aplicar_reserva(
                reserva,
                fecha=parse_fecha(request.form.get("date")),
                hora=parse_hora(request.form.get("start_time")),
                manicurista_id=parse_int(request.form.get("manicurist"), "manicurista"),
                service_id=parse_int(request.form.get("service"), "servicio"),
                location=request.form.get("location"),
                address=request.form.get("address"),
            )
            db.session.commit()
        except ReservaError as e:
            db.session.rollback()
            flash(str(e), "danger")
            reserva = db.get_or_404(Reservation, id)
            return render_template("admin/editar_reserva.html", reserva=reserva,
                                   services=services, manicurists=manicurists), 400

        notificaciones.reserva_actualizada(reserva, antes, por_admin=True)
        flash("Reserva actualizada.", "success")
        return redirect(url_for("admin.reservas"))

    return render_template("admin/editar_reserva.html", reserva=reserva,
                           services=services, manicurists=manicurists)


# ===============================
# REGLAS DEL SPA
# ===============================
def _hora_form(valor, etiqueta):
    try:
        return datetime.strptime((valor or "").strip()[:5], "%H:%M").time()
    except ValueError:
        raise ValueError(f"La hora de {etiqueta} no es válida.")


def _entero_form(valor, etiqueta, minimo, maximo):
    try:
        n = int(str(valor or "").replace(".", "").replace(",", "").replace("$", "").strip())
    except ValueError:
        raise ValueError(f"{etiqueta} debe ser un número.")
    if not (minimo <= n <= maximo):
        raise ValueError(f"{etiqueta} debe estar entre {minimo:,} y {maximo:,}.".replace(",", "."))
    return n


@bp.route("/ajustes", methods=["GET", "POST"])
def ajustes():
    reglas = Ajustes.actual()
    semana = HorarioAtencion.semana()

    if request.method == "POST":
        try:
            nuevos = []
            for h in semana:
                abierto = request.form.get(f"abierto_{h.dia}") == "on"
                apertura, cierre = h.apertura, h.cierre
                if abierto:
                    apertura = _hora_form(request.form.get(f"apertura_{h.dia}"), f"apertura del {h.nombre.lower()}")
                    cierre = _hora_form(request.form.get(f"cierre_{h.dia}"), f"cierre del {h.nombre.lower()}")
                    if cierre <= apertura:
                        raise ValueError(f"El {h.nombre.lower()} la hora de cierre debe ser posterior a la de apertura.")
                nuevos.append((h, abierto, apertura, cierre))
            if not any(abierto for _, abierto, _, _ in nuevos):
                raise ValueError("Debe quedar al menos un día abierto.")
            recargo = _entero_form(request.form.get("recargo_domicilio"), "El recargo a domicilio", 0, 1_000_000)
            antelacion = _entero_form(request.form.get("antelacion_minima_horas"), "La antelación mínima", 0, 168)
            fid_cantidad = _entero_form(request.form.get("fidelidad_cantidad"), "La cantidad de citas para el descuento", 1, 50)
            fid_descuento = _entero_form(request.form.get("fidelidad_descuento"), "El descuento por fidelidad", 1, 100)
            fid_dias = _entero_form(request.form.get("fidelidad_dias"), "El plazo entre citas", 1, 365)
            canc_horas = _entero_form(request.form.get("cancelacion_horas"), "Las horas para cancelar sin sanción", 0, 168)
            sancion = _entero_form(request.form.get("sancion_valor"), "La sanción", 0, 1_000_000)
            abono_pct = _entero_form(request.form.get("abono_porcentaje"), "El abono", 0, 100)
        except ValueError as e:
            flash(str(e), "danger")
            return render_template("admin/ajustes.html", reglas=reglas, semana=semana, form=request.form), 400

        for h, abierto, apertura, cierre in nuevos:
            h.abierto, h.apertura, h.cierre = abierto, apertura, cierre
        reglas.permite_domicilio = request.form.get("permite_domicilio") == "on"
        reglas.recargo_domicilio = recargo
        reglas.antelacion_minima_horas = antelacion
        reglas.confirmacion_automatica = request.form.get("confirmacion_automatica") == "on"
        reglas.fidelidad_activa = request.form.get("fidelidad_activa") == "on"
        reglas.fidelidad_cantidad = fid_cantidad
        reglas.fidelidad_descuento = fid_descuento
        reglas.fidelidad_dias = fid_dias
        reglas.cancelacion_horas = canc_horas
        reglas.sancion_valor = sancion
        reglas.abono_porcentaje = abono_pct
        db.session.commit()
        flash("Reglas del spa actualizadas. Las reservas que ya existen conservan su precio y horario.", "success")
        return redirect(url_for("admin.ajustes"))

    return render_template("admin/ajustes.html", reglas=reglas, semana=semana, form=None)
