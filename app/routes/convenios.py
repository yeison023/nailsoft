"""Convenios institucionales: verificación de clientas (admin y manicurista) e instituciones (admin)."""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.models.convenio import Convenio
from app.models.enums import RoleEnum
from app.models.user import User
from app.services import convenios, notificaciones
from app.utils.decorators import role_required
from app.utils.forms import limpiar

bp = Blueprint("convenios", __name__, url_prefix="/convenios")


@bp.before_request
@login_required
@role_required(RoleEnum.ADMIN, RoleEnum.MANICURISTA)
def _solo_equipo():
    """La administradora y las manicuristas verifican convenios."""


def _clienta(id):
    user = db.get_or_404(User, id)
    if user.role != RoleEnum.CLIENTE:
        abort(404)
    return user


@bp.route("/")
def lista():
    return render_template("convenios/lista.html",
                           solicitudes=convenios.solicitudes(),
                           verificadas=convenios.verificadas(),
                           instituciones=Convenio.query.order_by(Convenio.sigla).all())


@bp.route("/<int:id>/<string:accion>", methods=["POST"])
def decidir(id, accion):
    user = _clienta(id)
    try:
        if accion == "verificar":
            convenios.verificar(user)
            db.session.commit()
            notificaciones.convenio_verificado(user)
            flash(f"Convenio de {user.name} verificado: desde ahora tiene {user.convenio.descuento} % de descuento.", "success")
        elif accion == "rechazar":
            convenios.rechazar(user)
            db.session.commit()
            flash(f"Se marcó el convenio de {user.name} como no verificado.", "success")
        elif accion == "quitar":
            convenios.quitar(user)
            db.session.commit()
            flash(f"Se retiró el convenio de {user.name}.", "success")
        else:
            abort(404)
    except convenios.ConvenioError as e:
        db.session.rollback()
        flash(str(e), "danger")
    return redirect(url_for("convenios.lista"))


@bp.route("/instituciones", methods=["POST"])
@role_required(RoleEnum.ADMIN)
def instituciones():
    """La administradora edita las instituciones (nombre, sigla, descuento, activa) y agrega nuevas."""
    errores = []

    def _porcentaje(valor, etiqueta):
        try:
            n = int(str(valor).strip())
        except (TypeError, ValueError):
            n = -1
        if not 1 <= n <= 100:
            errores.append(f"El descuento de {etiqueta} debe estar entre 1 y 100 %.")
        return n

    for c in Convenio.query.all():
        nombre = limpiar(request.form.get(f"nombre_{c.id}"))
        sigla = limpiar(request.form.get(f"sigla_{c.id}"))
        if not nombre or not sigla:
            errores.append(f"{c.sigla}: el nombre y la sigla son obligatorios.")
            continue
        c.nombre, c.sigla = nombre, sigla
        c.descuento = _porcentaje(request.form.get(f"descuento_{c.id}"), sigla)
        c.activo = request.form.get(f"activo_{c.id}") == "on"

    nuevo_nombre = limpiar(request.form.get("nombre_nuevo"))
    nueva_sigla = limpiar(request.form.get("sigla_nuevo"))
    if nuevo_nombre or nueva_sigla:
        if not (nuevo_nombre and nueva_sigla):
            errores.append("Para agregar una institución escribe el nombre y la sigla.")
        else:
            db.session.add(Convenio(nombre=nuevo_nombre, sigla=nueva_sigla,
                                    descuento=_porcentaje(request.form.get("descuento_nuevo") or 15, nueva_sigla)))

    if errores:
        db.session.rollback()
        for e in errores:
            flash(e, "danger")
    else:
        db.session.commit()
        flash("Instituciones actualizadas. Las citas ya agendadas conservan su precio.", "success")
    return redirect(url_for("convenios.lista") + "#instituciones")
