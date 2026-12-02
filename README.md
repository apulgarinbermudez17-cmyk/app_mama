# Control de Clases y Pagos

Aplicación web responsiva (optimizada para celular) construida con **Python, Streamlit, PostgreSQL y Supabase** para administrar clases particulares, tarifas históricas, pagos completos, abonos parciales y saldos pendientes en pesos colombianos (COP, zona horaria `America/Bogota`).

No utiliza inteligencia artificial: todas las operaciones, validaciones y cálculos financieros son 100% deterministas con `NUMERIC` en PostgreSQL y `Decimal` en Python.

## Cómo se conecta la app con tu proyecto de Supabase

1. La app lee `SUPABASE_URL` y `SUPABASE_ANON_KEY` desde tu archivo `.env` (en tu computador) o desde **Secrets** (en Streamlit Community Cloud).
2. Cuando tú o tu mamá ingresan su correo y contraseña en `app.py`, `database/auth.py` autentica la sesión contra **Supabase Auth** y verifica que el correo esté activo en `public.usuarios_autorizados`.
3. Todas las consultas (`estudiantes`, `clases`, `pagos`, `v_clases_resumen`) y funciones transaccionales (`registrar_clase_con_pago`, `registrar_pago`) viajan con el token de esa sesión, de modo que **Row Level Security (RLS)** en Supabase solo autoriza el acceso a sus dos cuentas.

## 1. Ejecución local (computador)

```bash
cd control_clases
python -m venv .venv
# En Windows: .venv\Scripts\activate
# En Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

Crea el archivo `.env` a partir de `.env.example`:

```env
SUPABASE_URL=https://tu-proyecto.supabase.co
SUPABASE_ANON_KEY=tu-anon-key-publica-de-supabase
APP_TIMEZONE=America/Bogota
```

Obtén `SUPABASE_URL` y `SUPABASE_ANON_KEY` en tu panel de Supabase: **Project Settings → API** (usa la llave `anon` / `publishable`, nunca la `service_role`).

Inicia la aplicación:

```bash
streamlit run app.py
```

Para correr las pruebas unitarias:

```bash
pytest -v
# o sin pytest:
python -m unittest discover -s tests -p "test_*.py" -v
```

## 2. Subir a GitHub

```bash
git init
git add .
git commit -m "Versión inicial: Control de Clases y Pagos"
git branch -M main
git remote add origin https://github.com/TU_USUARIO/control-clases.git
git push -u origin main
```

Verifica con `git status` antes de hacer `push` que **NO** aparezcan `.env` ni `.streamlit/secrets.toml` (ya están excluidos en `.gitignore`).

## 3. Publicar en Streamlit Community Cloud

1. Entra a [share.streamlit.io](https://share.streamlit.io/) e inicia sesión con tu cuenta de GitHub.
2. Haz clic en **Create app → Deploy a public app from GitHub** (o privada si tienes plan privado; recuerda que los datos están protegidos por inicio de sesión + RLS).
3. Selecciona tu repositorio, rama `main` y archivo principal `app.py`.
4. Antes de desplegar (o luego en **Settings → Secrets**), pega tus credenciales en formato TOML:

```toml
SUPABASE_URL = "https://tu-proyecto.supabase.co"
SUPABASE_ANON_KEY = "tu-anon-key-publica-de-supabase"
APP_TIMEZONE = "America/Bogota"
```

5. Haz clic en **Deploy**. En pocos minutos tendrás tu URL fija (ej. `https://tu-app.streamlit.app`).

## 4. Acceso directo en el celular (como una app)

* **Android (Google Chrome):** abre la URL de la app → toca el menú de tres puntos (`⋮`) arriba a la derecha → **Agregar a la pantalla principal** → ponle el nombre **Clases y Pagos** y confirma.
* **iPhone (Safari):** abre la URL en Safari → toca el botón **Compartir** (cuadro con flecha hacia arriba) → **Agregar a inicio** → confirma el nombre **Clases y Pagos**.

## 5. Checklist de seguridad

- [x] Registros públicos desactivados en Supabase (**Authentication → Sign In / Providers → Allow new users to sign up = OFF**).
- [x] Inicios de sesión anónimos desactivados (**Allow anonymous sign-ins = OFF**).
- [x] RLS habilitado en `estudiantes`, `clases`, `pagos` y `usuarios_autorizados`.
- [x] Solo los correos en `public.usuarios_autorizados` con `activo = TRUE` pueden leer o escribir datos.
- [x] Ninguna clave privada ni archivo `.env` guardado en GitHub.

## 6. Mantenimiento y copias de seguridad

* **Respaldo mensual rápido desde la app:** entra al módulo **Historial** y descarga **Historial completo de clases** e **Historial de pagos** en Excel (`.xlsx`) para guardarlos en Google Drive o en tu computador.
* **Respaldo técnico desde Supabase:** en **Database → Backups** (o mediante `pg_dump` usando la cadena de conexión de PostgreSQL en **Connect**) puedes generar copias completas de la base de datos.
* **Administrar usuarios:** para dar de baja temporalmente un acceso sin borrar registros, ejecuta en Supabase SQL Editor:
  ```sql
  UPDATE public.usuarios_autorizados SET activo = FALSE WHERE email = 'correo@ejemplo.com';
  ```
