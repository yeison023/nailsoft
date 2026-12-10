"""Comandos de consola: `flask --app run crear-admin`, `invitar`, `probar-correo`, `datos-demo`."""
import secrets

import click
from flask import current_app

from app.extensions import db
from app.models.enums import RoleEnum
from app.models.service import Service
from app.models.user import User
from app.utils.forms import normalizar_email, validar_usuario


def register_cli(app):
    @app.cli.command("crear-admin")
    @click.option("--nombre", prompt="Nombre")
    @click.option("--email", prompt="Correo")
    @click.option("--password", prompt="Contraseña", hide_input=True, confirmation_prompt=True)
    def crear_admin(nombre, email, password):
        """Crea un usuario administrador (o promueve uno existente)."""
        email = normalizar_email(email)
        errores = validar_usuario(nombre.strip(), email, password)
        if errores:
            raise click.ClickException(" ".join(errores))

        user = User.query.filter_by(email=email).first()
        if user:
            user.role = RoleEnum.ADMIN
            user.activo = True
        else:
            user = User(name=nombre.strip(), email=email, role=RoleEnum.ADMIN)
            db.session.add(user)
        user.set_password(password)
        db.session.commit()
        click.echo(f"Administrador listo: {email}")

    @app.cli.command("invitar")
    @click.option("--nombre", prompt="Nombre")
    @click.option("--email", prompt="Correo")
    @click.option("--rol", type=click.Choice(["admin", "manicurista", "cliente"]), prompt="Rol")
    @click.option("--celular", default="")
    def invitar(nombre, email, rol, celular):
        """Crea (o actualiza) una cuenta y le envía por correo el enlace para elegir su contraseña."""
        from app.services import notificaciones

        email = normalizar_email(email)
        errores = validar_usuario(nombre.strip(), email, password_requerida=False)
        if errores:
            raise click.ClickException(" ".join(errores))
        user = User.query.filter_by(email=email).first()
        if not user:
            user = User(name=nombre.strip(), email=email)
            user.set_password(secrets.token_urlsafe(32))
            db.session.add(user)
        user.name = nombre.strip()
        user.role = RoleEnum[rol.upper()]
        user.activo = True
        if celular:
            user.cellphone = celular
        db.session.commit()

        if not (current_app.config.get("MAIL_USERNAME") and current_app.config.get("MAIL_PASSWORD")):
            click.echo(f"Cuenta lista: {email} ({rol}). El correo aún NO está configurado: cuando lo esté, "
                       "vuelve a correr este comando o usa «¿Olvidaste tu contraseña?».")
            return
        with current_app.test_request_context(base_url=current_app.config["APP_URL"]):
            notificaciones.invitacion(user)
        click.echo(f"Cuenta lista: {email} ({rol}). Invitación enviada a su correo.")

    @app.cli.command("probar-correo")
    @click.argument("destino")
    def probar_correo(destino):
        """Envía un correo de prueba para verificar la configuración de Gmail."""
        from app.utils.email import enviar_correo

        with current_app.test_request_context(base_url=current_app.config["APP_URL"]):
            n = enviar_correo(destino, "Prueba de correo · Yury Quevedo Nails", "simple",
                              texto="Si lees esto, el envío de correos de la plataforma funciona.")
        click.echo("Correo enviado." if n else "No se envió: revisa MAIL_USERNAME, MAIL_PASSWORD y el log.")

    @app.cli.command("datos-demo")
    def datos_demo():
        """Carga servicios de ejemplo si no hay ninguno."""
        if Service.query.first():
            click.echo("Ya existen servicios; no se cargó nada.")
            return
        db.session.add_all([
            Service(nombre="Manicura clásica", precio=25000, duracion=45),
            Service(nombre="Manicura spa", precio=40000, duracion=60),
            Service(nombre="Semipermanente", precio=50000, duracion=90),
            Service(nombre="Decoración de uñas", precio=15000, duracion=30),
        ])
        db.session.commit()
        click.echo("Servicios de ejemplo creados.")
