import enum


class RoleEnum(str, enum.Enum):
    ADMIN = "admin"
    MANICURISTA = "manicurista"
    CLIENTE = "cliente"


class ReservationStatus(enum.Enum):
    PENDIENTE = "pendiente"
    CONFIRMADO = "confirmado"
    RECHAZADO = "rechazado"
    FINALIZADO = "finalizado"
    CANCELADO = "cancelado"      # cancelada por la clienta


# Estados que ya no ocupan horario ni cuentan como cita vigente.
ESTADOS_INACTIVOS = (ReservationStatus.RECHAZADO, ReservationStatus.CANCELADO)
ESTADOS_ACTIVOS = (ReservationStatus.PENDIENTE, ReservationStatus.CONFIRMADO)


class LocationEnum(str, enum.Enum):
    SPA = "SPA"
    DOMICILIO = "DOMICILIO"
