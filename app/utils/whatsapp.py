"""Mensajes de WhatsApp listos para enviar desde el panel (enlaces wa.me).

No envía nada por sí solo: arma un enlace que abre WhatsApp (en el celular o en
WhatsApp Web) con el chat de la clienta y el mensaje ya escrito; la manicurista
o la administradora solo pulsan «Enviar». No requiere cuenta de Meta ni tiene costo.
"""
import re
from datetime import timedelta
from urllib.parse import quote

from app.models.ajustes import Ajustes, fmt_hora
from app.models.enums import ReservationStatus

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]
FIRMA = "Yury Quevedo Nails"


def numero(celular):
    """Celular en formato internacional para wa.me (solo dígitos), o None si no es válido.

    Acepta "300 123 4567", "+57 300-123-4567", "573001234567"... Los números
    colombianos de 10 dígitos (que empiezan por 3) reciben el prefijo 57.
    """
    digitos = re.sub(r"\D", "", celular or "")
    if digitos.startswith("00"):
        digitos = digitos[2:]
    if len(digitos) == 10 and digitos.startswith("3"):
        return "57" + digitos
    if len(digitos) == 12 and digitos.startswith("573"):
        return digitos
    if 11 <= len(digitos) <= 15 and not digitos.startswith("57"):
        return digitos          # número de otro país, ya con su indicativo
    return None


def enlace(celular, texto=""):
    n = numero(celular)
    if not n:
        return None
    return f"https://wa.me/{n}" + (f"?text={quote(texto)}" if texto else "")


def _pesos(valor):
    return f"${(valor or 0):,.0f}".replace(",", ".")


def _cuando(r, hoy=None):
    if hoy is None:
        from app.services.fidelidad import hoy as hoy_local   # fecha de Colombia, no la del servidor
        hoy = hoy_local()
    fecha = f"{DIAS[r.date.weekday()]} {r.date.day} de {MESES[r.date.month - 1]}"
    if r.date == hoy:
        fecha = f"hoy {fecha}"
    elif r.date == hoy + timedelta(days=1):
        fecha = f"mañana {fecha}"
    if not fecha.startswith(("hoy", "mañana")):
        fecha = f"el {fecha}"
    return f"{fecha} a las {fmt_hora(r.time)}"


def _punto(texto):
    """Cierra la frase sin duplicar el punto de «a. m.»/«p. m.»."""
    return texto if texto.endswith(".") else texto + "."


def _lugar(r):
    return f"a domicilio en {r.address}" if r.es_domicilio else "en el spa"


def mensajes_cita(r, hoy=None):
    """Mensajes sugeridos para una cita según su estado.

    Lista de dicts {clave, etiqueta, icono, url}. Vacía si la clienta no tiene un celular válido.
    """
    celular = r.cellphone or r.client.cellphone
    if not numero(celular):
        return []
    nombre = r.client.name.split()[0]
    servicio = r.service.nombre
    cuando = _cuando(r, hoy)
    cuando_fin = _punto(cuando)
    reglas = Ajustes.actual()
    activa = r.status in (ReservationStatus.PENDIENTE, ReservationStatus.CONFIRMADO)
    total = f"Total: {_pesos(r.total)}"
    if r.descuentos:
        total += " (con tu descuento incluido)"

    opciones = []

    def agregar(clave, etiqueta, icono, texto):
        opciones.append({"clave": clave, "etiqueta": etiqueta, "icono": icono, "url": enlace(celular, texto)})

    if activa and r.espera_abono:
        agregar("abono", "Pedir el abono", "wallet2",
                f"Hola, {nombre}. Te escribimos de {FIRMA} por tu cita de {servicio} {cuando_fin} "
                f"Para confirmarla necesitamos el abono de {_pesos(r.abono_requerido)} "
                f"({reglas.abono_porcentaje} % del servicio), por la cancelación tardía anterior. "
                "Cuando lo envíes, compártenos el comprobante por aquí. ¡Gracias!")
    if activa:
        agregar("confirmar", "Confirmar la cita", "check2-circle",
                f"Hola, {nombre}. Te confirmamos tu cita de {servicio} {cuando}, {_lugar(r)}. "
                f"{total}. ¡Te esperamos! — {FIRMA}")
        agregar("recordar", "Recordar la cita", "bell",
                f"Hola, {nombre}. Te recordamos tu cita de {servicio} {cuando}, {_lugar(r)}. "
                f"Si necesitas cancelarla, por favor hazlo con al menos {reglas.cancelacion_horas} horas "
                f"de anticipación para evitar la sanción. ¡Te esperamos! — {FIRMA}")
    if r.status == ReservationStatus.RECHAZADO:
        agregar("rechazo", "Avisar que no se puede", "calendar2-x",
                f"Hola, {nombre}. Lo sentimos: no podremos atenderte en tu cita de {servicio} {cuando_fin} "
                f"¿Te sirve otro día u hora? Con gusto te ayudamos a reagendar. — {FIRMA}")
    if r.status == ReservationStatus.CANCELADO:
        texto = (f"Hola, {nombre}. Recibimos la cancelación de tu cita de {servicio} {cuando_fin}")
        if r.cancelacion_tardia:
            texto += (f" Como fue con menos de {reglas.cancelacion_horas} horas de anticipación, en tu próxima "
                      f"cita se suma la sanción de {_pesos(reglas.sancion_valor)} y se confirma con un abono del "
                      f"{reglas.abono_porcentaje} % del servicio.")
        texto += f" Cuando quieras, reagendamos. — {FIRMA}"
        agregar("cancelacion", "Responder la cancelación", "calendar2-x", texto)
    if r.status == ReservationStatus.FINALIZADO:
        agregar("gracias", "Agradecer la visita", "heart",
                f"Hola, {nombre}. ¡Gracias por visitarnos! Esperamos que disfrutes tus uñas. "
                f"Si quieres, comparte una foto y etiquétanos en Instagram @yuryquevedonails. — {FIRMA}")
    agregar("escribir", "Escribirle", "chat-dots", f"Hola, {nombre}. Te escribimos de {FIRMA}. ")
    return opciones


def mensaje_convenio(user):
    """Aviso de convenio verificado, para enviar desde la página de Convenios."""
    if not user.convenio:
        return None
    return enlace(user.cellphone,
                  f"Hola, {user.name.split()[0]}. Verificamos tu convenio {user.convenio.sigla}: desde ahora "
                  f"tienes {user.convenio.descuento} % de descuento en todos nuestros servicios. — {FIRMA}")
