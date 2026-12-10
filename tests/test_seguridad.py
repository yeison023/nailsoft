from app import create_app
from app.config import TestConfig
from app.extensions import db
from app.models.enums import RoleEnum
from app.models.service import Service
from app.models.user import User
from tests.conftest import PASSWORD, login


def test_roles_protegen_las_rutas(como, datos):
    cliente = como("carla@test.com")
    assert cliente.get("/admin/dashboard").status_code == 403
    assert cliente.get("/manicurist/agenda").status_code == 403
    mani = como("ana@test.com")
    assert mani.get("/client/reserve").status_code == 403   # antes cualquier rol podía reservar
    assert mani.get("/admin/usuarios").status_code == 403


def test_anonimo_va_al_login(app):
    r = app.test_client().get("/admin/dashboard")
    assert r.status_code == 302 and "/auth/login" in r.headers["Location"]


def test_admin_editar_usuario_hashea_password_y_conserva_rol(como, datos, app):
    """Errores originales: guardaba la contraseña en texto plano y el formulario
    preseleccionaba ADMIN para todos."""
    admin = como("admin@test.com")
    form = admin.get(f"/admin/usuarios/editar/{datos['cliente']}").get_data(as_text=True)
    assert 'value="CLIENTE" selected' in form

    admin.post(f"/admin/usuarios/editar/{datos['cliente']}", data={
        "name": "Carla", "email": "carla@test.com", "cellphone": "", "password": "nueva-clave-456", "role": "CLIENTE",
    })
    u = db.session.get(User, datos["cliente"])
    assert u.password != "nueva-clave-456" and u.check_password("nueva-clave-456")
    assert u.role == RoleEnum.CLIENTE
    assert login(app.test_client(), "carla@test.com", "nueva-clave-456").status_code == 302


def test_borrar_por_get_no_esta_permitido(como, datos):
    assert como("admin@test.com").get(f"/admin/servicios/eliminar/{datos['s60']}").status_code == 405


def test_borrar_servicio_con_reservas_lo_desactiva(como, datos):
    from tests.test_reservas import reservar
    reservar(como("carla@test.com"), datos)
    r = como("admin@test.com").post(f"/admin/servicios/eliminar/{datos['s60']}")
    assert r.status_code == 302
    assert db.session.get(Service, datos["s60"]).activo is False


def test_usuario_desactivado_no_puede_entrar(como, datos, app):
    from tests.test_reservas import reservar
    reservar(como("carla@test.com"), datos)
    como("admin@test.com").post(f"/admin/usuarios/eliminar/{datos['cliente']}")
    assert db.session.get(User, datos["cliente"]).activo is False
    assert login(app.test_client(), "carla@test.com").status_code == 200  # se queda en el login


def test_registro_correo_duplicado_no_rompe(app, datos):
    r = app.test_client().post("/auth/register", data={
        "name": "Otra", "email": "CARLA@test.com", "phone": "1", "password": PASSWORD, "confirm_password": PASSWORD,
    })
    assert r.status_code == 400 and "Ya existe" in r.get_data(as_text=True)


def test_login_no_redirige_a_sitios_externos(app, datos):
    r = app.test_client().post("/auth/login?next=https://malicioso.com",
                               data={"email": "carla@test.com", "password": PASSWORD})
    assert "malicioso" not in r.headers["Location"]


def test_csrf_activo_fuera_de_pruebas():
    class ConCSRF(TestConfig):
        WTF_CSRF_ENABLED = True

    app = create_app(ConCSRF)
    with app.app_context():
        db.create_all()
        r = app.test_client().post("/auth/login", data={"email": "x@x.com", "password": "x"})
        assert r.status_code == 400
        db.drop_all()


def test_dashboard_carga(como, datos):
    from tests.test_reservas import reservar
    reservar(como("carla@test.com"), datos)
    assert como("admin@test.com").get("/admin/dashboard").status_code == 200


def test_paginas_principales_renderizan(como, datos):
    from tests.test_reservas import reservar
    reservar(como("carla@test.com"), datos, location="DOMICILIO", address="Calle 1")
    admin = como("admin@test.com")
    for url in ["/admin/servicios", "/admin/usuarios", "/admin/reservas", "/admin/reservas/editar/1",
                "/admin/servicios/nuevo", "/admin/usuarios/nuevo", f"/admin/servicios/editar/{datos['s60']}"]:
        assert admin.get(url).status_code == 200, url
    cliente = como("carla@test.com")
    for url in ["/client/reserve", "/client/mis-reservas", "/client/calendario", "/client/calendario/eventos", "/"]:
        assert cliente.get(url).status_code == 200, url
    assert como("ana@test.com").get("/manicurist/agenda").status_code == 200
    assert como("ana@test.com").get("/no-existe").status_code == 404
