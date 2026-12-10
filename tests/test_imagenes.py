"""Galería de trabajos y fotos de muestra de los servicios."""
import io

from app.models.service import Service
from app.routes.public import GALERIA

JPEG = b"\xff\xd8\xff\xe0" + b"0" * 200
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 200


def _url(app, s):
    with app.test_request_context():
        return s.imagen_url


def _form(servicio="Manicura spa", **extra):
    datos = {"nombre": servicio, "precio": "40000", "duracion": "60"}
    datos.update(extra)
    return datos


def test_galeria_y_fotos_existen(app):
    c = app.test_client()
    html = c.get("/").get_data(as_text=True)
    assert html.count('class="arch foto-btn"') == 8
    assert f"Ver los {len(GALERIA)} trabajos" in html
    html = c.get("/trabajos").get_data(as_text=True)
    assert html.count('class="arch foto-btn"') == len(GALERIA)
    for archivo, _, _ in GALERIA:
        assert c.get(f"/static/img/trabajo-{archivo}.jpg").status_code == 200


def test_subir_foto_y_verla(como, datos, db, app):
    admin = como("admin@test.com")
    r = admin.post(f"/admin/servicios/editar/{datos['s60']}", content_type="multipart/form-data",
                   data=_form(imagen=(io.BytesIO(JPEG), "foto.jpg")))
    assert r.status_code == 302
    s = db.session.get(Service, datos["s60"])
    assert s.imagen_tipo == "image/jpeg" and s.imagen_version == 1

    url = _url(app, s)
    r = admin.get(url)
    assert r.status_code == 200 and r.data == JPEG and r.mimetype == "image/jpeg"
    assert "immutable" in r.headers["Cache-Control"]
    # Se muestra en la carta, en la reserva y en el panel
    assert url in admin.get("/").get_data(as_text=True)
    assert url in admin.get("/admin/servicios").get_data(as_text=True)
    assert url in como("carla@test.com").get("/client/reserve").get_data(as_text=True)


def test_nuevo_servicio_con_foto_de_la_galeria(como, datos, db):
    r = como("admin@test.com").post("/admin/servicios/nuevo", data=_form("Nail art", foto_galeria=GALERIA[0][0]))
    assert r.status_code == 302
    s = Service.query.filter_by(nombre="Nail art").one()
    assert s.imagen_tipo == "image/jpeg" and len(s.imagen) > 10_000


def test_rechaza_archivos_que_no_son_imagen_o_pesados(como, datos, db):
    admin = como("admin@test.com")
    url = f"/admin/servicios/editar/{datos['s60']}"
    r = admin.post(url, content_type="multipart/form-data",
                   data=_form(imagen=(io.BytesIO(b"<script>alert(1)</script>"), "x.jpg")))
    assert r.status_code == 400 and "JPG, PNG o WebP" in r.get_data(as_text=True)
    r = admin.post(url, content_type="multipart/form-data",
                   data=_form(imagen=(io.BytesIO(PNG + b"0" * 1_600_000), "grande.png")))
    assert r.status_code == 400 and "1,5 MB" in r.get_data(as_text=True)
    assert admin.post(url, data=_form(foto_galeria="../../config")).status_code == 400
    assert not db.session.get(Service, datos["s60"]).tiene_imagen


def test_quitar_foto(como, datos, db, app):
    admin = como("admin@test.com")
    url = f"/admin/servicios/editar/{datos['s60']}"
    admin.post(url, content_type="multipart/form-data", data=_form(imagen=(io.BytesIO(PNG), "a.png")))
    viejo = _url(app, db.session.get(Service, datos["s60"]))
    admin.post(url, data=_form(quitar_imagen="on"))
    db.session.expire_all()
    s = db.session.get(Service, datos["s60"])
    assert not s.tiene_imagen and _url(app, s) is None
    assert admin.get(viejo).status_code == 404


def test_solo_el_admin_cambia_fotos(como, datos):
    r = como("carla@test.com").post(f"/admin/servicios/editar/{datos['s60']}", data=_form(foto_galeria=GALERIA[0][0]))
    assert r.status_code == 403


def test_encuadre_de_la_foto(como, datos, db, app):
    from app.models.service import Service

    admin = como("admin@test.com")
    s = db.session.get(Service, datos["s60"])
    form = {"nombre": s.nombre, "precio": "40000", "duracion": "60", "foto_galeria": "rojo",
            "imagen_pos_x": "20", "imagen_pos_y": "80", "imagen_zoom": "150"}
    assert admin.post(f"/admin/servicios/editar/{s.id}", data=form).status_code == 302
    db.session.expire_all()
    s = db.session.get(Service, datos["s60"])
    assert (s.imagen_pos_x, s.imagen_pos_y, s.imagen_zoom) == (20, 80, 150)
    assert "object-position:20% 80%" in s.imagen_estilo and "scale(1.5)" in s.imagen_estilo

    # El encuadre se aplica en la portada, al reservar y en el panel
    assert "object-position:20% 80%" in app.test_client().get("/").get_data(as_text=True)
    assert "object-position:20% 80%" in como("carla@test.com").get("/client/reserve").get_data(as_text=True)
    assert "object-position:20% 80%" in admin.get("/admin/servicios").get_data(as_text=True)

    # Solo reencuadrar (sin foto nueva) también se guarda; valores fuera de rango se ajustan
    form = {"nombre": s.nombre, "precio": "40000", "duracion": "60",
            "imagen_pos_x": "-5", "imagen_pos_y": "500", "imagen_zoom": "900"}
    admin.post(f"/admin/servicios/editar/{s.id}", data=form)
    db.session.expire_all()
    s = db.session.get(Service, datos["s60"])
    assert (s.imagen_pos_x, s.imagen_pos_y, s.imagen_zoom) == (0, 100, 300)

    # Datos no numéricos: error, sin romper nada
    form["imagen_zoom"] = "abc"
    assert admin.post(f"/admin/servicios/editar/{s.id}", data=form).status_code == 400
