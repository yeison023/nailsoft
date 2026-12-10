"""Convenios con instituciones: descuento permanente para sus clientas verificadas."""
from app.extensions import db

# Estado del convenio de una clienta (User.convenio_estado)
CONVENIO_PENDIENTE = "pendiente"      # lo pidió y falta verificarlo
CONVENIO_VERIFICADO = "verificado"    # tiene el descuento
CONVENIO_RECHAZADO = "rechazado"      # no se pudo verificar


class Convenio(db.Model):
    __tablename__ = "convenio"

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(150), nullable=False)
    sigla = db.Column(db.String(40), nullable=False)
    descuento = db.Column(db.Integer, nullable=False, default=15)  # porcentaje sobre el servicio
    activo = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())

    @classmethod
    def activos(cls):
        return cls.query.filter_by(activo=True).order_by(cls.sigla).all()
