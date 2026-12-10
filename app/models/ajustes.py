"""Reglas de negocio del spa que el administrador puede editar."""
from datetime import time

from flask import current_app, g

from app.extensions import db

DIAS_SEMANA = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]


class Ajustes(db.Model):
    """Una sola fila (id=1) con las reglas generales del spa."""

    __tablename__ = "ajustes"

    id = db.Column(db.Integer, primary_key=True)
    permite_domicilio = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())
    recargo_domicilio = db.Column(db.Integer, nullable=False, default=20000, server_default="20000")
    antelacion_minima_horas = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    confirmacion_automatica = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    # Fidelidad: tras N citas finalizadas del MISMO servicio, la siguiente de ese servicio tiene X % de descuento.
    fidelidad_activa = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())
    fidelidad_cantidad = db.Column(db.Integer, nullable=False, default=6, server_default="6")
    fidelidad_descuento = db.Column(db.Integer, nullable=False, default=30, server_default="30")  # porcentaje
    fidelidad_dias = db.Column(db.Integer, nullable=False, default=30, server_default="30")  # máx. días entre citas
    # Cancelaciones de las clientas: con menos de N horas de anticipación hay sanción,
    # que se cobra en la siguiente cita, y esa cita exige un abono del X % del servicio.
    cancelacion_horas = db.Column(db.Integer, nullable=False, default=12, server_default="12")
    sancion_valor = db.Column(db.Integer, nullable=False, default=15000, server_default="15000")
    abono_porcentaje = db.Column(db.Integer, nullable=False, default=50, server_default="50")

    @classmethod
    def actual(cls):
        """Devuelve las reglas vigentes (una vez por petición); las crea si no existen."""
        if "ajustes" in g:
            return g.ajustes
        ajustes = db.session.get(cls, 1)
        if ajustes is None:
            ajustes = cls(id=1, recargo_domicilio=current_app.config.get("RECARGO_DOMICILIO", 20000))
            db.session.add(ajustes)
            if not HorarioAtencion.query.first():
                db.session.add_all(HorarioAtencion.por_defecto())
            db.session.commit()
        g.ajustes = ajustes
        return ajustes


class HorarioAtencion(db.Model):
    """Horario de un día de la semana (0 = lunes ... 6 = domingo)."""

    __tablename__ = "horario_atencion"

    dia = db.Column(db.Integer, primary_key=True, autoincrement=False)
    abierto = db.Column(db.Boolean, nullable=False, default=True)
    apertura = db.Column(db.Time, nullable=False, default=time(7, 0))
    cierre = db.Column(db.Time, nullable=False, default=time(20, 0))

    @property
    def nombre(self):
        return DIAS_SEMANA[self.dia]

    @property
    def plural(self):
        """'lunes', 'sábados', 'domingos' (para 'Los ... no atendemos')."""
        n = self.nombre.lower()
        return n if n.endswith("s") else n + "s"

    @staticmethod
    def por_defecto():
        """Lunes a sábado de 7:00 a. m. a 8:00 p. m.; domingo cerrado."""
        return [HorarioAtencion(dia=d, abierto=d < 6, apertura=time(7, 0), cierre=time(20, 0)) for d in range(7)]

    @classmethod
    def semana(cls):
        """Los 7 días en orden; crea los que falten con el horario por defecto."""
        Ajustes.actual()
        dias = {h.dia: h for h in cls.query.all()}
        faltan = [h for h in cls.por_defecto() if h.dia not in dias]
        if faltan:
            db.session.add_all(faltan)
            db.session.commit()
            dias.update({h.dia: h for h in faltan})
        return [dias[d] for d in range(7)]

    @classmethod
    def del_dia(cls, dia):
        return next(h for h in cls.semana() if h.dia == dia)


def fmt_hora(t):
    """7:00 a. m. / 8:30 p. m."""
    h = t.hour % 12 or 12
    sufijo = "a. m." if t.hour < 12 else "p. m."
    return f"{h}:{t.minute:02d} {sufijo}"


def resumen_horario():
    """Agrupa días consecutivos con el mismo horario: ['Lunes a sábado · 7:00 a. m. – 8:00 p. m.', ...]."""
    grupos = []
    for h in HorarioAtencion.semana():
        if not h.abierto:
            continue
        clave = (h.apertura, h.cierre)
        if grupos and grupos[-1]["clave"] == clave and grupos[-1]["fin"] == h.dia - 1:
            grupos[-1]["fin"] = h.dia
        else:
            grupos.append({"clave": clave, "ini": h.dia, "fin": h.dia})
    lineas = []
    for gr in grupos:
        ini, fin = DIAS_SEMANA[gr["ini"]], DIAS_SEMANA[gr["fin"]].lower()
        if gr["ini"] == gr["fin"]:
            dias = ini
        elif gr["fin"] == gr["ini"] + 1:
            dias = f"{ini} y {fin}"
        else:
            dias = f"{ini} a {fin}"
        lineas.append(f"{dias} · {fmt_hora(gr['clave'][0])} – {fmt_hora(gr['clave'][1])}")
    return lineas or ["Agenda cerrada por ahora"]
