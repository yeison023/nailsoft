# Yury Quevedo Nails

Plataforma web (Flask) de reservas del spa de uñas Yury Quevedo Nails: roles (admin, manicurista,
clienta), servicios, reservas sin cruces de horario, agenda con calendario, panel de ingresos,
reglas del spa editables y notificaciones por correo.

## Reglas de negocio

- El **horario por día**, el recargo y si hay servicio a domicilio, la antelación mínima y la confirmación
  automática los edita la administradora en **Reglas** (`/admin/ajustes`). Por defecto: lunes a sábado,
  7:00 a. m. – 8:00 p. m. El servicio debe terminar antes del cierre de ese día.
- La hora de fin se calcula con la duración del servicio.
- Una manicurista **no puede tener dos citas que se crucen** (las rechazadas no ocupan horario).
- No se reserva en fechas u horas pasadas (hora de Colombia, `America/Bogota`).
- **A domicilio**: exige dirección y suma el recargo configurado (por defecto $20.000).
- El precio queda congelado en la reserva aunque luego cambie el precio del servicio.
- Estados: Pendiente → Confirmado / Rechazado → Finalizado. Cada manicurista solo gestiona sus citas.
- Servicios y usuarios con historial no se borran: se desactivan.

Toda la lógica vive en [`app/services/reservas.py`](app/services/reservas.py).

## Correos

La plataforma escribe desde el Gmail del spa ([`app/services/notificaciones.py`](app/services/notificaciones.py),
plantillas en `app/templates/emails/`):

| Evento | Quién recibe |
|---|---|
| Registro de una clienta | la clienta (bienvenida) |
| Nueva cita | la clienta (recibida o confirmada), la manicurista y la administración |
| Cita confirmada, rechazada o finalizada | la clienta |
| Cita reprogramada o reasignada | la clienta y la manicurista |
| Cita cancelada por la administración | la clienta y la manicurista |
| Cuenta creada por la administración | la persona (enlace para crear su contraseña, 7 días) |
| ¿Olvidaste tu contraseña? | la persona (enlace de 1 hora, un solo uso) y aviso cuando cambia |

**Configurar Gmail** (una sola vez, con la cuenta del spa):

1. Activa la verificación en dos pasos en la cuenta de Google.
2. Crea una contraseña de aplicación en <https://myaccount.google.com/apppasswords>.
3. En `.env` (y en Vercel) pon `MAIL_USERNAME` = el Gmail y `MAIL_PASSWORD` = esa contraseña de 16 letras.
4. Prueba: `venv\Scripts\python -m flask --app run probar-correo tu-correo@gmail.com`

Sin esas credenciales la plataforma funciona igual pero no envía correos (en modo debug los
muestra en la consola). Las cuentas `@….test` de prueba nunca reciben correo.

Para crear una cuenta y enviarle su invitación desde la consola:
`venv\Scripts\python -m flask --app run invitar --nombre "Yury Quevedo" --email quevedoyury6@gmail.com --rol manicurista`

## Desarrollo local

Requisitos: Python 3.12 o superior.

```powershell
py -m venv venv
venv\Scripts\python -m pip install -r requirements-dev.txt
copy .env.example .env      # y completa SECRET_KEY
venv\Scripts\python -m flask --app run db upgrade
venv\Scripts\python -m flask --app run crear-admin
venv\Scripts\python -m flask --app run datos-demo   # servicios de ejemplo (opcional)
venv\Scripts\python -m flask --app run run --debug
```

Con `DATABASE_URL` vacío se usa SQLite en `instance/nailsoft.db`.

> **Windows con Smart App Control**: si al importar SQLAlchemy aparece
> "Una directiva de Control de aplicaciones bloqueó este archivo", instálalo sin extensiones compiladas:
> `$env:DISABLE_SQLALCHEMY_CEXT=1; venv\Scripts\python -m pip install --force-reinstall --no-binary sqlalchemy SQLAlchemy==2.0.59`.
> Usa también `python -m flask` en lugar de `flask.exe`.

### Pruebas

```powershell
venv\Scripts\python -m pytest
```

## Despliegue: Supabase + Vercel

> Guía completa paso a paso (cuentas, variables, correos, prueba final y solución de problemas):
> [DESPLIEGUE.md](DESPLIEGUE.md).

### 1. Base de datos en Supabase

1. Crea un proyecto en Supabase y copia en *Connect* las cadenas de conexión:
   - **Session pooler** (puerto 5432): para correr migraciones desde tu PC.
   - **Transaction pooler** (puerto 6543): para Vercel.
2. Desde tu PC, apunta a Supabase y crea las tablas:

   ```powershell
   $env:DATABASE_URL="postgresql://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require"
   venv\Scripts\python -m flask --app run db upgrade
   venv\Scripts\python -m flask --app run invitar --nombre "Marleidy Quevedo" --email quevedomarleidy8@gmail.com --rol admin
   venv\Scripts\python -m flask --app run invitar --nombre "Yury Quevedo" --email quevedoyury6@gmail.com --rol manicurista
   ```

   (Antes define también `MAIL_USERNAME`, `MAIL_PASSWORD` y `APP_URL` con la dirección de Vercel,
   para que la invitación llegue con el enlace correcto.)

   La migración `0002` activa **Row Level Security** en todas las tablas para que la API pública
   de Supabase no exponga datos (la app se conecta como dueño de las tablas y no se ve afectada).

### 2. Proyecto en Vercel

1. Importa el repositorio de GitHub en Vercel (framework: *Other*). Vercel usa
   [`api/index.py`](api/index.py), [`vercel.json`](vercel.json) y `requirements.txt`.
2. En *Settings → Environment Variables* define:

   | Variable | Valor |
   |---|---|
   | `SECRET_KEY` | una clave larga y aleatoria (distinta a la local) |
   | `DATABASE_URL` | la del **Transaction pooler** (puerto 6543) |
   | `APP_TIMEZONE` | `America/Bogota` |
   | `MAIL_USERNAME` | `quevedomarleidy8@gmail.com` |
   | `MAIL_PASSWORD` | la contraseña de aplicación de Gmail |
   | `APP_URL` | la dirección pública del sitio (p. ej. `https://….vercel.app`) |

3. Despliega. Cada cambio de modelos requiere una migración nueva
   (`flask db migrate -m "..."`) aplicada contra Supabase con `flask db upgrade` antes de desplegar.
