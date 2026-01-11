from flask import Flask
from flask_login import LoginManager
from flask_mail import Mail
import firebase_admin
from firebase_admin import credentials, firestore, auth
import os
from pathlib import Path
from apscheduler.schedulers.background import BackgroundScheduler
import atexit
import threading
import time

# Ruta exacta a tu archivo de credenciales
CREDENTIALS_PATH = Path(__file__).parent.parent / "keys" / "service-account.json"

# Crear scheduler global para recordatorios
scheduler = BackgroundScheduler()

# Apagar scheduler al cerrar la app
atexit.register(lambda: scheduler.shutdown())

def iniciar_restauracion(app):
    """Función para restaurar recordatorios con contexto de aplicación"""
    time.sleep(3)  # Esperar a que la app esté lista
    
    with app.app_context():  # ⭐⭐ CRÍTICO: Crear contexto de aplicación
        try:
            from app.tasks.persistence import restaurar_recordatorios_perdidos
            resultado = restaurar_recordatorios_perdidos()
            app.logger.info(f"✅ Recordatorios restaurados: {resultado}")
        except Exception as e:
            app.logger.error(f"❌ Error restaurando recordatorios: {str(e)}")

# Inicializar Firebase
try:
    if os.path.exists(CREDENTIALS_PATH):
        cred = credentials.Certificate(str(CREDENTIALS_PATH))
        firebase_admin.initialize_app(cred)
        print(f"✅ Firebase inicializado con: {CREDENTIALS_PATH}")
    else:
        print(f"❌ Archivo no encontrado: {CREDENTIALS_PATH}")
        print("💡 Por favor, verifica que el archivo esté en la carpeta 'keys'")
        raise FileNotFoundError(f"No se encuentra {CREDENTIALS_PATH}")
        
except Exception as e:
    print(f"❌ Error inicializando Firebase: {e}")
    firebase_app = None

login_manager = LoginManager()
login_manager.login_view = 'main.login'
login_manager.login_message_category = 'info'

def create_app():
    app = Flask(__name__)
    app.config['SECRET_KEY'] = 'dentalbook-secret-key-2024'
    
    # 🔥 CONFIGURACIÓN DE CORREO
    app.config['MAIL_SERVER'] = 'smtp.gmail.com'
    app.config['MAIL_PORT'] = 587 # Puerto TLS
    app.config['MAIL_USE_TLS'] = True  # Activado para TLS
    app.config['MAIL_USERNAME'] = 'dentalprueba649@gmail.com'
    app.config['MAIL_PASSWORD'] = 'etop gryf xwuu krao'  # ¡Usa la de 16 caracteres!
    app.config['MAIL_DEFAULT_SENDER'] = 'dentalprueba649@gmail.com'
    
    # Inicializar Flask-Mail
    mail = Mail(app)
    app.config['MAIL_INSTANCE'] = mail
    
    # Configurar Firebase
    if firebase_admin._DEFAULT_APP_NAME in firebase_admin._apps:
        app.config['FIRESTORE_DB'] = firestore.client()
        app.config['FIREBASE_AUTH'] = auth
    else:
        app.config['FIRESTORE_DB'] = None
        app.config['FIREBASE_AUTH'] = None
    
    # Inicializar extensiones
    login_manager.init_app(app)
    
    # Iniciar scheduler de recordatorios
    if not scheduler.running:
        scheduler.start()
        app.logger.info("✅ Scheduler de recordatorios iniciado")
    
    # Ejecutar en un thread separado - PASA LA APP COMO ARGUMENTO
    threading.Thread(target=iniciar_restauracion, args=(app,), daemon=True).start()
    
    # Registrar blueprints
    from app.routes import main
    app.register_blueprint(main)
    
    return app