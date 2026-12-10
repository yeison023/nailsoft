from urllib.parse import urlparse

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from app.extensions import db
from app.models.enums import RoleEnum
from app.models.convenio import Convenio
from app.models.user import User
from app.services import convenios, notificaciones
from app.utils.forms import limpiar, normalizar_email, validar_usuario
from app.utils.tokens import leer_token

auth_bp = Blueprint("auth", __name__)

INICIO_POR_ROL = {
    RoleEnum.ADMIN: "admin.dashboard",
    RoleEnum.MANICURISTA: "manicurist.agenda",
    RoleEnum.CLIENTE: "client.reserve",
}


def _destino_seguro(url):
    """Solo acepta redirecciones internas (evita redirecciones abiertas)."""
    if not url:
        return None
    partes = urlparse(url)
    if partes.scheme or partes.netloc or not url.startswith("/"):
        return None
    return url


@auth_bp.route("/auth/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for(INICIO_POR_ROL[current_user.role]))

    if request.method == "POST":
        email = normalizar_email(request.form.get("email"))
        password = request.form.get("password") or ""
        user = User.query.filter_by(email=email).first()

        if user and user.check_password(password) and user.activo:
            login_user(user)
            destino = _destino_seguro(request.args.get("next"))
            return redirect(destino or url_for(INICIO_POR_ROL[user.role]))

        flash("Credenciales incorrectas.", "danger")

    return render_template("auth/login.html")


@auth_bp.route("/auth/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("Sesión cerrada correctamente.", "info")
    return redirect(url_for("auth.login"))


@auth_bp.route("/auth/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = limpiar(request.form.get("name"))
        email = normalizar_email(request.form.get("email"))
        phone = limpiar(request.form.get("phone"))
        password = request.form.get("password") or ""

        errores = validar_usuario(name, email, password)
        if password != (request.form.get("confirm_password") or ""):
            errores.append("Las contraseñas no coinciden.")
        if not errores and User.query.filter_by(email=email).first():
            errores.append("Ya existe una cuenta con ese correo.")
        convenio = None
        try:
            convenio = convenios.convenio_desde_form(request.form.get("convenio"))
        except convenios.ConvenioError as e:
            errores.append(str(e))

        if errores:
            for e in errores:
                flash(e, "danger")
            return render_template("auth/register.html", form=request.form, convenios=Convenio.activos()), 400

        user = User(name=name, email=email, cellphone=phone, role=RoleEnum.CLIENTE)
        user.set_password(password)
        if convenio:
            convenios.solicitar(user, convenio)
        db.session.add(user)
        db.session.commit()

        notificaciones.bienvenida(user)
        if convenio:
            notificaciones.convenio_solicitado(user)
        flash("Tu cuenta está lista. Ya puedes ingresar.", "success")
        return redirect(url_for("auth.login"))

    return render_template("auth/register.html", form={}, convenios=Convenio.activos())


# ===============================
# RECUPERAR / CREAR CONTRASEÑA
# ===============================
@auth_bp.route("/auth/recuperar", methods=["GET", "POST"])
def recuperar():
    if request.method == "POST":
        email = normalizar_email(request.form.get("email"))
        user = User.query.filter_by(email=email).first()
        if user and user.activo:
            notificaciones.recuperar_contrasena(user)
        # Mismo mensaje exista o no la cuenta, para no revelar qué correos están registrados.
        flash("Si el correo está registrado, te enviamos un enlace para restablecer tu contraseña. "
              "Revisa también la carpeta de spam.", "info")
        return redirect(url_for("auth.login"))
    return render_template("auth/recuperar.html")


@auth_bp.route("/auth/restablecer/<token>", methods=["GET", "POST"])
def restablecer(token):
    user, tipo = leer_token(token)
    if user is None:
        mensajes = {
            "vencido": "El enlace venció. Pide uno nuevo.",
            "usado": "Este enlace ya se usó. Si lo necesitas, pide uno nuevo.",
        }
        flash(mensajes.get(tipo, "El enlace no es válido. Pide uno nuevo."), "danger")
        return redirect(url_for("auth.recuperar"))

    if request.method == "POST":
        password = request.form.get("password") or ""
        errores = validar_usuario(user.name, user.email, password)
        if password != (request.form.get("confirm_password") or ""):
            errores.append("Las contraseñas no coinciden.")
        if errores:
            for e in errores:
                flash(e, "danger")
            return render_template("auth/restablecer.html", user=user, tipo=tipo), 400

        user.set_password(password)
        db.session.commit()
        if tipo == "recuperar":
            notificaciones.contrasena_cambiada(user)
        if current_user.is_authenticated:
            logout_user()
        flash("Listo, tu contraseña quedó guardada. Ya puedes ingresar.", "success")
        return redirect(url_for("auth.login"))

    return render_template("auth/restablecer.html", user=user, tipo=tipo)
