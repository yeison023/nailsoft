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


class LocationEnum(str, enum.Enum):
    SPA = "SPA"
    DOMICILIO = "DOMICILIO"
