from flask import url_for

from app.extensions import db


class Service(db.Model):
    __tablename__ = "service"

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(100), nullable=False)
    precio = db.Column(db.Integer, nullable=False)  # COP, sin decimales
    duracion = db.Column(db.Integer, nullable=False)  # minutos
    activo = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())

    # Foto de muestra. Se guarda en la base (no en disco) porque en Vercel los archivos
    # subidos no persisten. Es una miniatura comprimida (< 1,5 MB) y se carga solo
    # cuando se pide la imagen (deferred), no en cada consulta de servicios.
    imagen = db.deferred(db.Column(db.LargeBinary))
    imagen_tipo = db.Column(db.String(20))  # "image/jpeg", "image/png", "image/webp"
    imagen_version = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    # Encuadre elegido por la administradora: punto de la foto que queda al centro
    # del recuadro (0–100 %) y acercamiento (100 = sin zoom, hasta 300).
    imagen_pos_x = db.Column(db.Integer, nullable=False, default=50, server_default="50")
    imagen_pos_y = db.Column(db.Integer, nullable=False, default=50, server_default="50")
    imagen_zoom = db.Column(db.Integer, nullable=False, default=100, server_default="100")

    @property
    def tiene_imagen(self):
        return bool(self.imagen_tipo)

    @property
    def imagen_url(self):
        """URL versionada: al cambiar la foto cambia la URL y el navegador no usa la vieja."""
        if not self.tiene_imagen:
            return None
        return url_for("public.imagen_servicio", id=self.id, v=self.imagen_version)

    @property
    def imagen_estilo(self):
        """CSS para el <img> dentro de un recuadro con overflow oculto (ver macro foto_servicio)."""
        x, y = self.imagen_pos_x if self.imagen_pos_x is not None else 50, self.imagen_pos_y if self.imagen_pos_y is not None else 50
        zoom = (self.imagen_zoom or 100) / 100
        estilo = f"object-position:{x}% {y}%;"
        if zoom != 1:
            estilo += f"transform:scale({zoom:g});transform-origin:{x}% {y}%;"
        return estilo

    def encuadrar(self, x=50, y=50, zoom=100):
        self.imagen_pos_x = min(max(int(x), 0), 100)
        self.imagen_pos_y = min(max(int(y), 0), 100)
        self.imagen_zoom = min(max(int(zoom), 100), 300)

    def poner_imagen(self, datos, tipo):
        self.imagen, self.imagen_tipo = datos, tipo
        self.imagen_version = (self.imagen_version or 0) + 1

    def quitar_imagen(self):
        self.imagen, self.imagen_tipo = None, None
        self.encuadrar()
        self.imagen_version = (self.imagen_version or 0) + 1
