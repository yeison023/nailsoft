from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db
from app.models.enums import RoleEnum


class User(db.Model, UserMixin):
    __tablename__ = "user"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    cellphone = db.Column(db.String(20))
    password = db.Column(db.String(255), nullable=False)
    role = db.Column(db.Enum(RoleEnum), nullable=False, default=RoleEnum.CLIENTE)
    activo = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())

    # Convenio institucional (solo clientas). El descuento aplica si está "verificado".
    convenio_id = db.Column(db.Integer, db.ForeignKey("convenio.id"))
    convenio_estado = db.Column(db.String(20))
    convenio = db.relationship("Convenio")

    # Sanciones por cancelar tarde que aún no se han cobrado (en pesos).
    sancion_pendiente = db.Column(db.Integer, nullable=False, default=0, server_default="0")

    @property
    def convenio_vigente(self):
        """El convenio con descuento, si está verificado y la institución sigue activa."""
        from app.models.convenio import CONVENIO_VERIFICADO
        if self.convenio and self.convenio.activo and self.convenio_estado == CONVENIO_VERIFICADO:
            return self.convenio
        return None

    @property
    def is_active(self):
        # Flask-Login rechaza el inicio de sesión de usuarios inactivos.
        return bool(self.activo)

    def set_password(self, password):
        self.password = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password, password)
