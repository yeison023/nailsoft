from datetime import datetime, timezone

from app.extensions import db
from app.models.enums import LocationEnum, ReservationStatus


class Reservation(db.Model):
    __tablename__ = "reservation"
    __table_args__ = (
        db.Index("ix_reservation_manicurista_fecha", "manicurista_id", "date"),
    )

    id = db.Column(db.Integer, primary_key=True)

    date = db.Column(db.Date, nullable=False)
    time = db.Column(db.Time, nullable=False)       # hora de inicio
    end_time = db.Column(db.Time, nullable=False)   # hora de fin (inicio + duración del servicio)

    client_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    manicurista_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    service_id = db.Column(db.Integer, db.ForeignKey("service.id"), nullable=False)

    status = db.Column(db.Enum(ReservationStatus), default=ReservationStatus.PENDIENTE, nullable=False)
    cellphone = db.Column(db.String(20))
    location = db.Column(
        db.Enum(LocationEnum, name="reservation_location"),
        nullable=False,
        default=LocationEnum.SPA,
    )
    address = db.Column(db.String(255))  # solo si location es DOMICILIO

    # Precios congelados al momento de reservar (si cambia el precio del servicio,
    # las reservas existentes conservan el valor acordado).
    precio_servicio = db.Column(db.Integer, nullable=False, default=0)
    recargo_domicilio = db.Column(db.Integer, nullable=False, default=0)
    # Descuento por fidelidad (en pesos, sobre el precio del servicio). Ver app/services/fidelidad.py.
    descuento_fidelidad = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    # Descuento por convenio institucional (no se acumula con el de fidelidad).
    descuento_convenio = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    # Sanción por una cancelación tardía anterior, cobrada en esta cita.
    sancion = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    # Abono que la clienta debe enviar antes de que se confirme la cita (por tener sanción).
    abono_requerido = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    abono_recibido = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    # Cancelación por parte de la clienta
    cancelada_en = db.Column(db.DateTime)
    cancelacion_tardia = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())

    created_at = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))

    client = db.relationship("User", foreign_keys=[client_id])
    manicurista = db.relationship("User", foreign_keys=[manicurista_id])
    service = db.relationship("Service")

    @property
    def start_time(self):
        return self.time

    @property
    def total(self):
        return ((self.precio_servicio or 0) + (self.recargo_domicilio or 0) + (self.sancion or 0)
                - (self.descuento_fidelidad or 0) - (self.descuento_convenio or 0))

    @property
    def descuentos(self):
        return (self.descuento_fidelidad or 0) + (self.descuento_convenio or 0)

    @property
    def espera_abono(self):
        return bool(self.abono_requerido) and not self.abono_recibido

    @property
    def es_domicilio(self):
        return self.location == LocationEnum.DOMICILIO
