import os

from flask import Flask, render_template

from .config import Config
from .extensions import csrf, db, login_manager, mail, migrate


@login_manager.user_loader
def load_user(user_id):
    from app.models.user import User

    return db.session.get(User, int(user_id))


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    if not app.config.get("SECRET_KEY"):
        raise RuntimeError(
            "Falta la variable de entorno SECRET_KEY. Copia .env.example a .env y complétala."
        )

    if app.config["SQLALCHEMY_DATABASE_URI"].startswith("sqlite:///"):
        os.makedirs(app.instance_path, exist_ok=True)

    db.init_app(app)
    migrate.init_app(app, db, render_as_batch=True)
    csrf.init_app(app)
    login_manager.init_app(app)
    mail.init_app(app)

    # Importa los modelos para que Alembic los detecte.
    from app import models  # noqa: F401

    from .routes import admin, auth, client, convenios, manicurist, public

    app.register_blueprint(auth.auth_bp)
    app.register_blueprint(public.bp)
    app.register_blueprint(admin.bp)
    app.register_blueprint(client.bp)
    app.register_blueprint(manicurist.bp)
    app.register_blueprint(convenios.bp)

    from .models.enums import ReservationStatus, RoleEnum

    @app.context_processor
    def inject_enums():
        from datetime import date

        from app.models.ajustes import Ajustes, HorarioAtencion, resumen_horario
        from app.models.convenio import Convenio

        # Funciones (no valores) para consultar la base solo en las plantillas que las usan.
        return dict(RoleEnum=RoleEnum, ReservationStatus=ReservationStatus, anio_actual=date.today().year,
                    reglas_spa=Ajustes.actual, horario_spa=resumen_horario, semana_spa=HorarioAtencion.semana,
                    convenios_activos=Convenio.activos)

    @app.template_filter("fecha_larga")
    def fecha_larga(d):
        """lunes 14 de diciembre de 2026"""
        dias = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
        meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
                 "septiembre", "octubre", "noviembre", "diciembre"]
        return f"{dias[d.weekday()]} {d.day} de {meses[d.month - 1]} de {d.year}"

    # Globales (no context_processor) para que también las vean las macros importadas.
    from app.utils.whatsapp import mensaje_convenio, mensajes_cita
    app.add_template_global(mensajes_cita, "mensajes_whatsapp")
    app.add_template_global(mensaje_convenio, "whatsapp_convenio")

    @app.template_global()
    def whatsapp_url(texto=""):
        """Enlace a WhatsApp del spa con un mensaje ya escrito."""
        from urllib.parse import quote
        return "https://wa.me/573028587134" + (f"?text={quote(texto)}" if texto else "")

    @app.template_filter("fecha_corta")
    def fecha_corta(d):
        """14 de diciembre"""
        meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
                 "septiembre", "octubre", "noviembre", "diciembre"]
        return f"{d.day} de {meses[d.month - 1]}"

    @app.template_filter("hora")
    def hora(t):
        from app.models.ajustes import fmt_hora
        return fmt_hora(t)

    @app.template_filter("currency")
    def currency(value):
        return f"${(value or 0):,.0f}".replace(",", ".")

    @app.errorhandler(403)
    def forbidden(_e):
        return render_template("errors/error.html", code=403,
                               message="No tienes permiso para ver esta página."), 403

    @app.errorhandler(404)
    def not_found(_e):
        return render_template("errors/error.html", code=404,
                               message="La página que buscas no existe."), 404

    @app.errorhandler(413)
    def too_large(_e):
        return render_template("errors/error.html", code=413,
                               message="El archivo es demasiado pesado. Vuelve atrás y usa una foto más liviana."), 413

    @app.errorhandler(500)
    def server_error(_e):
        db.session.rollback()
        return render_template("errors/error.html", code=500,
                               message="Ocurrió un error inesperado. Intenta de nuevo."), 500

    from .cli import register_cli

    register_cli(app)

    return app
