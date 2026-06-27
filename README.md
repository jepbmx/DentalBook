# 🦷 DentalBook

Aplicación web para la gestión de citas en consultorios dentales, construida con **Flask** y **Firebase**. Permite a los pacientes agendar citas en línea y a los doctores administrar su agenda, pacientes y disponibilidad, con recordatorios automáticos por correo electrónico.

![Python](https://img.shields.io/badge/Python-3.11.x-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3.1-000000?logo=flask&logoColor=white)
![Firebase](https://img.shields.io/badge/Firebase-Auth%20%26%20Firestore-FFCA28?logo=firebase&logoColor=black)
![License](https://img.shields.io/badge/license-MIT-informational)

---

## 📋 Descripción

DentalBook conecta a pacientes y doctores en una sola plataforma: los pacientes pueden registrarse, completar su perfil y agendar citas según la disponibilidad real del doctor, mientras que los doctores configuran su consultorio, gestionan a sus pacientes y reciben recordatorios automáticos para no perder ninguna cita.

## ✨ Características principales

**Para pacientes**
- Registro e inicio de sesión con correo/contraseña o con Google
- Panel personal con sus próximas citas
- Agendado de citas según horarios disponibles del doctor (`/api/available-times`)
- Confirmación y cancelación de citas

**Para doctores**
- Registro y completado de perfil profesional
- Panel con vista de citas por día y por semana
- Listado de pacientes
- Configuración del consultorio (horarios, tratamientos, datos del consultorio)
- Página pública del consultorio para que los pacientes agenden directamente (`/consultorio/<doctor_id>`)

**Recordatorios automáticos**
- Sistema de tareas programadas con `APScheduler` que envía recordatorios por correo antes de cada cita
- Persistencia de recordatorios: si el servidor se reinicia, los recordatorios pendientes se restauran automáticamente
- Endpoints de administración para ver el estado del scheduler, estadísticas y limpieza de tareas vencidas

## 🛠️ Tecnologías utilizadas

| Categoría | Tecnología |
|---|---|
| Backend | Python, Flask |
| Autenticación | Flask-Login, Firebase Authentication (email/password y Google), bcrypt |
| Base de datos | Firebase Firestore |
| Tareas programadas | APScheduler |
| Correo | Flask-Mail |
| Frontend | HTML, Jinja2, Flask-Bootstrap |
| Otros | Flask-WTF, Flask-CORS, Gunicorn (despliegue) |

## 📁 Estructura del proyecto

```
DentalBook/
├── app/
│   ├── __init__.py          # Configuración de la app, Firebase y scheduler
│   ├── models.py            # Modelo de usuario (paciente/doctor)
│   ├── routes.py            # Todas las rutas y endpoints de la API
│   ├── services/
│   │   └── email_service.py # Envío de correos (recordatorios, notificaciones)
│   ├── tasks/
│   │   ├── recordatorios.py # Lógica de programación de recordatorios
│   │   ├── persistence.py   # Restauración de recordatorios tras reinicios
│   │   └── email_tasks.py
│   └── templates/
│       ├── doctor/          # Vistas del panel de doctor
│       └── patient/         # Vistas del panel de paciente
├── requirements.txt
└── run.py                   # Punto de entrada de la aplicación
```

## 🚀 Instalación

> ⚠️ **Requiere Python 3.11.x específicamente.** El proyecto fue desarrollado con esa versión y algunas dependencias (`grpcio`, `cryptography`, etc., usadas por Firebase) pueden fallar al instalarse en versiones más nuevas de Python por falta de wheels precompilados. Si ya tienes una versión distinta instalada, puedes tener ambas sin problema:
> - [Descarga Python 3.11.9](https://www.python.org/downloads/release/python-3119/) (última versión 3.11 con instalador; las posteriores son solo parches de seguridad sin instalador) → botón **"Instalador de Windows (64 bits)"**
> - Al instalar, no es necesario marcar "Add to PATH" si ya tienes otra versión; solo asegúrate de dejar marcado "Install launcher for all users"
> - Verifica que ambas versiones coexisten con `py -0`

1. Clona el repositorio (con GitHub Desktop o por terminal):
   ```bash
   git clone https://github.com/jepbmx/DentalBook.git
   cd DentalBook
   ```

2. Crea y activa el entorno virtual usando Python 3.11 específicamente:
   ```bash
   py -3.11 -m venv venv          # Windows, si tienes varias versiones instaladas
   # python -m venv venv          # alternativa si solo tienes 3.11
   venv\Scripts\activate          # Windows
   source venv/bin/activate       # Linux/Mac
   ```
   Confirma con `python --version` que diga `Python 3.11.x`.

3. Instala las dependencias:
   ```bash
   pip install -r requirements.txt
   ```

4. Configura las credenciales de Firebase:
   - En [Firebase Console](https://console.firebase.google.com) → ⚙️ Configuración del proyecto → **Cuentas de servicio** → "Generar nueva clave privada" (descarga un `.json`)
   - Crea una carpeta `keys/` en la raíz del proyecto y coloca ahí ese archivo **renombrado exactamente a** `service-account.json` (la carpeta ya está excluida en `.gitignore`, así que nunca se sube a GitHub)

5. Genera una contraseña de aplicación de Gmail:
   - En tu cuenta de Google (con verificación en 2 pasos activada) → **myaccount.google.com/security** → "Contraseñas de aplicaciones" → genera una nueva (16 caracteres)

6. Crea un archivo `.env` en la raíz del proyecto (nunca se sube al repositorio):
   ```env
   SECRET_KEY=tu_clave_secreta_aleatoria
   MAIL_USERNAME=tu_correo@gmail.com
   MAIL_PASSWORD=tu_contraseña_de_aplicacion_de_16_caracteres
   MAIL_DEFAULT_SENDER=tu_correo@gmail.com
   ```
   Para generar la `SECRET_KEY`:
   ```bash
   python -c "import secrets; print(secrets.token_hex(32))"
   ```

7. Ejecuta la aplicación:
   ```bash
   python run.py
   ```
   Si todo quedó bien configurado, debe aparecer `✅ Firebase inicializado con: ...` en la consola, y la app queda disponible en `http://127.0.0.1:5000`.

## 🔒 Seguridad y manejo de credenciales

Las credenciales de correo, la `SECRET_KEY` y el archivo de Firebase **nunca** se guardan en el código ni se suben al repositorio. La app las carga en tiempo de ejecución mediante `python-dotenv` desde un archivo `.env` local (variables `SECRET_KEY`, `MAIL_USERNAME`, `MAIL_PASSWORD`, `MAIL_DEFAULT_SENDER`) y desde `keys/service-account.json`, ambos excluidos vía `.gitignore`. Cualquier persona que clone este repositorio debe generar sus propias credenciales siguiendo el paso 4-6 de arriba; no existen credenciales por defecto funcionales en el código.

## 🗺️ Próximas mejoras

- [x] Mover configuración sensible a variables de entorno
- [ ] Panel de estadísticas para doctores
- [ ] Notificaciones push además de correo
- [ ] Tests automatizados

## 👤 Autor

**jepbmx**
[GitHub](https://github.com/jepbmx)
