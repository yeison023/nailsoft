# Guía para poner en línea Yury Quevedo Nails (Vercel + Supabase)

Resultado final: la página pública en una dirección como `https://yuryquevedonails.vercel.app`
(o tu propio dominio), con la base de datos en Supabase y los correos saliendo desde el Gmail del spa.

Tiempo estimado: 45–60 minutos la primera vez.

---

## 0. Antes de empezar

Necesitas:

- La cuenta de **GitHub** donde está el repositorio (`yeison023/nailsoft`).
- Una cuenta en **Supabase** (https://supabase.com) y otra en **Vercel** (https://vercel.com).
  Lo más fácil es crear ambas con "Continue with GitHub".
- La **contraseña de aplicación de Gmail** que ya tienes en tu `.env` (`MAIL_PASSWORD`).
- Este proyecto funcionando en tu computador (ya lo está).

> **Sobre los planes gratuitos**
> - **Supabase Free**: suficiente para el spa. Ojo: si el proyecto pasa **7 días sin ninguna visita**
>   Supabase lo pausa; se reactiva con un clic desde su panel.
> - **Vercel Hobby (gratis)**: según las condiciones de Vercel es para uso **personal y no comercial**.
>   Para la página de un negocio lo correcto es el plan **Pro** (cerca de US$20/mes). Puedes
>   empezar en Hobby para probar y pasar a Pro antes de anunciarla a las clientas.

---

## 1. Subir el código a GitHub

Vercel publica lo que está en GitHub, así que primero hay que guardar (commit) y subir (push)
todos los cambios. En la carpeta del proyecto:

```powershell
git status
```

Verifica que **no** aparezca `.env` ni la carpeta `instance/` (están en `.gitignore`: nunca deben subirse).

```powershell
git add -A
git commit -m "Yury Quevedo Nails: rediseño, reglas editables, correos y galería"
git push origin main
```

---

## 2. Crear la base de datos en Supabase

1. En https://supabase.com/dashboard pulsa **New project**.
   - **Name**: `yury-quevedo-nails`
   - **Database Password**: pulsa *Generate a password* y **guárdala** en un lugar seguro.
     (Si la escribes tú, usa solo letras y números: los símbolos como `@ # / ?` rompen la dirección
     de conexión si no se codifican.)
   - **Region**: **East US (North Virginia)** — es la más cercana a Colombia entre las que
     coinciden con la región por defecto de Vercel, y así la página responde más rápido.
   - Plan: Free.
2. Espera 1–2 minutos a que el proyecto termine de crearse.
3. Pulsa el botón **Connect** (arriba). En la pestaña de cadenas de conexión copia **dos** direcciones:
   - **Session pooler** (puerto **5432**) → la usarás desde tu PC para crear las tablas.
   - **Transaction pooler** (puerto **6543**) → la usará Vercel.

   Se ven así (reemplaza `[YOUR-PASSWORD]` por la contraseña del paso 1):
   ```
   postgresql://postgres.abcdefghijkl:[YOUR-PASSWORD]@aws-0-us-east-1.pooler.supabase.com:5432/postgres
   postgresql://postgres.abcdefghijkl:[YOUR-PASSWORD]@aws-0-us-east-1.pooler.supabase.com:6543/postgres
   ```
   Al final de cada una agrega `?sslmode=require`.

> No uses la "Direct connection" (`db.xxxx.supabase.co`): solo funciona con IPv6 y muchas redes de
> Colombia no lo tienen.

---

## 3. Crear las tablas en Supabase (desde tu PC)

Abre una terminal **nueva** de PowerShell en la carpeta del proyecto. La variable que defines aquí
solo vive en esa ventana, así que tu entorno local (SQLite) no se toca.

```powershell
$env:DATABASE_URL = "postgresql://postgres.abcdefghijkl:TU_CONTRASEÑA@aws-0-us-east-1.pooler.supabase.com:5432/postgres?sslmode=require"
venv\Scripts\python -m flask --app run db upgrade
venv\Scripts\python -m flask --app run db current
```

El último comando debe mostrar `0004_imagen (head)`. Esto creó:

- Las tablas de usuarios, servicios (con fotos), reservas, reglas del spa y horario.
- El horario inicial (lunes a sábado, 7:00 a. m. – 8:00 p. m.) y el recargo de $20.000.
- **Row Level Security** activado en todas las tablas, para que la API pública de Supabase
  no exponga datos (la app no se ve afectada).

Deja esta ventana abierta: la usarás otra vez en el paso 6.

---

## 4. Crear el proyecto en Vercel

1. En https://vercel.com/new elige **Import Git Repository** y selecciona `yeison023/nailsoft`.
2. **Framework Preset**: `Other`. No cambies *Build Command* ni *Output Directory*.
   (Vercel usa `api/index.py`, `vercel.json` y `requirements.txt`, que ya están listos.)
3. Abre **Environment Variables** y agrega:

   | Nombre | Valor |
   |---|---|
   | `SECRET_KEY` | Una clave **nueva** (no la del `.env` local). Genérala con el comando de abajo. |
   | `DATABASE_URL` | La del **Transaction pooler** (puerto **6543**) con `?sslmode=require` |
   | `APP_TIMEZONE` | `America/Bogota` |
   | `MAIL_USERNAME` | `quevedomarleidy8@gmail.com` |
   | `MAIL_PASSWORD` | La contraseña de aplicación de Gmail (la misma de tu `.env`) |
   | `MAIL_DEFAULT_SENDER` | `Yury Quevedo Nails Spa <quevedomarleidy8@gmail.com>` (opcional) |
   | `APP_URL` | Déjala para el paso 5 |

   Para generar la `SECRET_KEY`:
   ```powershell
   venv\Scripts\python -c "import secrets; print(secrets.token_hex(32))"
   ```

4. Pulsa **Deploy** y espera a que termine (1–2 minutos).
5. Ve a **Settings → Functions → Function Region** y confirma que sea **Washington, D.C. (iad1)**,
   la misma zona que Supabase.

---

## 5. Dirección pública y `APP_URL`

1. Al terminar el despliegue Vercel muestra la dirección, por ejemplo
   `https://nailsoft-xxxx.vercel.app`. Puedes cambiarla por una más bonita en
   **Settings → Domains** (por ejemplo `yuryquevedonails.vercel.app`, si está libre).
2. En **Settings → Environment Variables** agrega `APP_URL` con esa dirección, **sin** `/` al final:
   `https://yuryquevedonails.vercel.app`
3. Ve a **Deployments**, abre el menú `⋯` del último despliegue y pulsa **Redeploy**
   (las variables nuevas solo se aplican al volver a desplegar).
4. Abre la dirección: debe cargar la página de inicio con el logo y las fotos.

---

## 6. Crear las cuentas de la administradora y de Yury

En la **misma ventana de PowerShell del paso 3** (la que tiene `DATABASE_URL` apuntando a Supabase),
indica la dirección pública para que los enlaces del correo lleven a la página real:

```powershell
$env:APP_URL = "https://yuryquevedonails.vercel.app"
venv\Scripts\python -m flask --app run invitar --nombre "Marleidy Quevedo" --email quevedomarleidy8@gmail.com --rol admin
venv\Scripts\python -m flask --app run invitar --nombre "Yury Quevedo" --email quevedoyury6@gmail.com --rol manicurista
```

Cada una recibe el correo **"Activa tu cuenta en Yury Quevedo Nails"** con un botón para crear su
contraseña (válido 7 días). Si no llega, revisar Spam; si venció, usar *¿Olvidaste tu contraseña?*.

Cierra esa ventana de PowerShell al terminar.

---

## 7. Cargar la información del spa

La base de Supabase empieza vacía (lo que tienes en tu computador no se copia solo). Con la cuenta
de administradora en la página publicada:

0. **Copiar los servicios de tu PC** (opcional, en la ventana del paso 3, con `DATABASE_URL` de Supabase):
   `venv\Scripts\python -m flask --app run importar-servicios` — copia nombre, precio, duración y foto,
   sin duplicar los que ya existan.
1. **Servicios** → crea cada servicio con su precio, duración y **foto de muestra**
   (subida desde el celular o elegida de la galería de trabajos).
2. **Reglas** → revisa horario por día, recargo a domicilio, antelación mínima y confirmación automática.
3. **Usuarios** → si hay más manicuristas, créalas dejando la contraseña vacía: les llega la invitación.

---

## 8. Prueba final (con un correo personal tuyo)

1. Abre la página en el celular y regístrate como clienta con un correo personal
   → debe llegar el correo de **bienvenida**.
2. Reserva una cita → deben llegar tres correos: a la clienta (**solicitud recibida**),
   a Yury (**Nueva cita**) y a la administradora.
3. Con la cuenta de Yury, en **Mi agenda**, confirma la cita → la clienta recibe **"Tu cita está confirmada"**.
4. Arrastra la cita a otra hora en el calendario → la clienta recibe **"Tu cita cambió de horario"**.
5. Revisa que en los correos se vea el logo y que los botones abran la página publicada.
6. Prueba **¿Olvidaste tu contraseña?** en la pantalla de ingreso.
7. Al terminar, elimina la cita de prueba desde **Reservas** (la clienta de prueba recibe el aviso de cancelación).

---

## 9. Cómo publicar cambios en el futuro

- Cada `git push` a `main` vuelve a desplegar la página automáticamente en Vercel.
- Si el cambio incluye una **migración nueva** (carpeta `migrations/versions`), aplícala en Supabase
  **antes** de hacer push (paso 3: `$env:DATABASE_URL=...` con el puerto 5432 y `flask db upgrade`).

---

## 10. Dominio propio (opcional)

1. Compra el dominio (por ejemplo `yuryquevedonails.com`) en cualquier registrador.
2. En Vercel: **Settings → Domains → Add** y sigue las instrucciones de DNS que te muestra.
3. Cambia `APP_URL` a `https://yuryquevedonails.com` y haz **Redeploy**.

---

## 11. Si algo falla

| Síntoma | Qué revisar |
|---|---|
| Error 500 al abrir la página | Vercel → **Deployments → (último) → Logs**. El mensaje dice qué falta. |
| "Falta la variable de entorno SECRET_KEY" | Agregar `SECRET_KEY` en Vercel y hacer Redeploy. |
| Error de conexión a la base | Contraseña mal escrita o con símbolos sin codificar en `DATABASE_URL`; que termine en `?sslmode=require`. |
| Error "prepared statement … already exists" | En Vercel se puso la dirección del puerto **5432**; debe ser la del **6543**. |
| No llegan correos | En los Logs buscar "No se pudo enviar el correo"; revisar `MAIL_USERNAME`/`MAIL_PASSWORD` en Vercel y la carpeta Spam. |
| Los botones de los correos abren `localhost` | Falta `APP_URL` en Vercel (o en la terminal al usar `invitar`). |
| La página tarda o dice que la base está pausada | Supabase pausó el proyecto por inactividad: reactívalo en su panel. |

## 12. Seguridad

- `.env` **nunca** se sube a GitHub. Los secretos de producción viven solo en Vercel.
- La `SECRET_KEY` de producción es distinta a la local; si se filtra, cámbiala (cierra todas las sesiones).
- Si sospechas que la contraseña de aplicación de Gmail se filtró, revócala en
  https://myaccount.google.com/apppasswords, crea otra y actualízala en Vercel y en `.env`.
- Guarda la contraseña de la base de Supabase en un gestor de contraseñas.
