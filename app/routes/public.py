from flask import Blueprint, redirect, render_template, url_for

from app.models.service import Service

bp = Blueprint('public', __name__)

# Fotos reales de trabajos del spa (app/static/img/trabajo-*.jpg, 750x1000).
# (archivo, título, texto alternativo). Las primeras 8 salen en la página de inicio.
GALERIA = [
    ("azul-dorado", "Filigrana dorada", "Uñas almendradas azul rey y nude con filigrana dorada"),
    ("frances-cristales", "Francesa con cristales", "Uñas almendradas rosa con francesa blanca y cristales"),
    ("blanco-rosa-dorado", "Blanco, rosa y oro", "Uñas cuadradas rosa y blanco con perlas y relieves dorados"),
    ("glitter-rosa", "Ojo de gato rosado", "Uñas almendradas nude con brillo holográfico"),
    ("azul-cristales", "Azul con pedrería", "Uñas azul oscuro con cristales y hojas pintadas a mano"),
    ("degradado-coral", "Degradado coral", "Uñas cortas cuadradas con degradado coral"),
    ("morado-lazos", "Lazos y ojo de gato", "Uñas moradas efecto ojo de gato con lazos pintados en rosa"),
    ("frances-azul-dorado", "Francesa azul y oro", "Uñas almendradas con francesa azul y línea dorada"),
    ("corazones", "Corazones y foil", "Uñas nude y blancas con corazones y foil dorado"),
    ("rosa-mariposas", "Mariposas doradas", "Uñas rosa con mariposas delineadas en dorado"),
    ("chocolate-dorado", "Chocolate y champaña", "Uñas almendradas chocolate, blanco y brillo champaña"),
    ("blanco-foil", "Blanco lechoso con oro", "Uñas cuadradas blanco lechoso con lámina de oro"),
    ("frances-rosa", "Francesa clásica corta", "Uñas cortas cuadradas con francesa blanca"),
    ("chocolate-glitter", "Chocolate y brillo rosa", "Uñas almendradas chocolate y rosa con brillo"),
    ("vinotinto", "Vinotinto", "Uñas cortas cuadradas color vinotinto"),
    ("rojo", "Rojo clásico", "Uñas largas almendradas rojo intenso"),
    ("azul-rey", "Azul rey", "Uñas cuadradas azul rey brillante"),
    ("lineas-plata", "Líneas cromadas", "Uñas cortas nude con líneas cromadas en plata"),
    ("frances-cuadrado", "Francesa con destellos", "Uñas cuadradas con francesa blanca y destellos"),
]


@bp.route('/')
def index():
    servicios = Service.query.filter_by(activo=True).order_by(Service.precio).all()
    return render_template('sitio/index.html', servicios=servicios, galeria=GALERIA[:8], total_fotos=len(GALERIA))


@bp.route('/trabajos')
def trabajos():
    return render_template('sitio/trabajos.html', galeria=GALERIA)


@bp.route('/fidelidad')
def fidelidad():
    """Condiciones del descuento por fidelidad, explicadas para las clientas."""
    ejemplo = (Service.query.filter_by(activo=True).filter(Service.nombre.ilike('%semipermanente%'))
               .order_by(Service.precio).first()
               or Service.query.filter_by(activo=True).order_by(Service.precio.desc()).first())
    from app.models.convenio import Convenio
    return render_template('sitio/fidelidad.html', ejemplo=ejemplo, convenios=Convenio.activos())


@bp.route('/condiciones')
def condiciones():
    return redirect(url_for('public.fidelidad'))


@bp.route('/servicios/<int:id>/imagen')
def imagen_servicio(id):
    from flask import Response, abort

    from app.extensions import db

    servicio = db.get_or_404(Service, id)
    if not servicio.tiene_imagen or not servicio.imagen:
        abort(404)
    resp = Response(servicio.imagen, mimetype=servicio.imagen_tipo)
    # La URL lleva ?v=<versión>: se puede guardar en caché mucho tiempo.
    resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    return resp
