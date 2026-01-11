from flask import Blueprint, render_template, request, redirect, url_for, flash, make_response, current_app, jsonify, session
from functools import wraps
from firebase_admin import auth, firestore, exceptions  
import bcrypt
from firebase_admin.firestore import FieldFilter, SERVER_TIMESTAMP
from flask_login import login_user, logout_user, current_user, login_required
from app.models import User
from datetime import datetime
import json
from datetime import datetime, timezone, timedelta
from google.cloud import firestore
from urllib.parse import urlencode
import time  # Añadir al inicio del archivo con otros imports
from flask_mail import Mail, Message
from flask import current_app
from app.tasks.recordatorios import (
    programar_recordatorio_automatico,  # Función principal
    programar_recordatorio_automatico,     # Función individual
    cancelar_recordatorios_programados     # Para cancelaciones
)
import pytz

main = Blueprint('main', __name__)

FIREBASE_CONFIG = {
  "apiKey": "AIzaSyATTGUec4febFvkWel2M9HF4KPnjcz1dUk",
  "authDomain": "dentalbook-58a56.firebaseapp.com",
  "projectId": "dentalbook-58a56",
  "storageBucket": "dentalbook-58a56.firebasestorage.app",
  "messagingSenderId": "706055010447",
  "appId": "1:706055010447:web:426bf3d8e96e2870f158fa"
}

mail = Mail() 


def get_db():
    """
    Obtiene la instancia de la base de datos Firestore configurada en la aplicación Flask.
    Esta función centraliza el acceso a la base de datos para todas las rutas.
    """
    return current_app.config['FIRESTORE_DB']

def no_cache(view):
    @wraps(view)
    def decorated_view(*args, **kwargs):
        response = make_response(view(*args, **kwargs))
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
        return response
    return decorated_view

def get_mail():
    return current_app.config['MAIL_INSTANCE']

def send_email(to, subject, html_body, text_body=None):
    try:
        msg = Message(
            subject=subject,
            recipients=[to],
            html=html_body,
            body=text_body if text_body else html_body
        )
        mail.send(msg)
        current_app.logger.info(f"Correo enviado exitosamente a {to}")
        return True
    except Exception as e:
        current_app.logger.error(f"Error al enviar correo a {to}: {str(e)}")
        return False

def enviar_correos_cita(db, cita_data):
    try:
        # Obtener información del paciente y doctor
        paciente_ref = db.collection('users').document(cita_data['paciente_id']).get()
        paciente_data = paciente_ref.to_dict()
        doctor_ref = db.collection('users').document(cita_data['doctor_id']).get()
        doctor_data = doctor_ref.to_dict()

        # Formatear fecha y hora
        fecha_hora = cita_data['fecha_hora'] if 'fecha_hora' in cita_data else datetime.strptime(
            f"{cita_data['fecha']} {cita_data['hora']}", '%Y-%m-%d %H:%M'
        )
        
        # Función para formatear fecha en español
        def format_date_spanish(date_obj):
            months = [
                "enero", "febrero", "marzo", "abril", "mayo", "junio",
                "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"
            ]
            days = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
            return f"{days[date_obj.weekday()]}, {date_obj.day} de {months[date_obj.month - 1]} de {date_obj.year}"
        
        fecha_formateada = format_date_spanish(fecha_hora)
        hora_formateada = fecha_hora.strftime('%I:%M %p').lower()
        
        # Datos comunes
        common_data = {
            "fecha": fecha_formateada,
            "hora": hora_formateada,
            "motivo": cita_data['motivo'],
            "notas": cita_data.get('notas', 'Ninguna'),
            "paciente_nombre": f"{paciente_data.get('first_name', '')} {paciente_data.get('last_name', '')}".strip(),
            "doctor_nombre": f"{doctor_data.get('first_name', '')} {doctor_data.get('last_name', '')}".strip(),
            "ubicacion": doctor_data.get('ubicacion', 'Consultorio Principal'),
            "clinica_nombre": "Tu Clínica Dental"  # Cambia esto
        }

        # Generar correo para el paciente
        paciente_html = f"""
        <html>
        <body style="font-family: Arial, sans-serif; line-height: 1.6;">
            <div style="max-width: 600px; margin: 0 auto; padding: 20px; border: 1px solid #ddd;">
                <h2 style="color: #2c3e50;">Confirmación de Cita Dental</h2>
                <p>Estimado/a {common_data['paciente_nombre']},</p>
                
                <p>Tu cita con el Dr. {common_data['doctor_nombre']} ha sido agendada exitosamente:</p>
                
                <ul style="list-style-type: none; padding: 0;">
                    <li style="margin-bottom: 10px;"><strong>📅 Fecha:</strong> {common_data['fecha']}</li>
                    <li style="margin-bottom: 10px;"><strong>⏰ Hora:</strong> {common_data['hora']}</li>
                    <li style="margin-bottom: 10px;"><strong>📍 Ubicación:</strong> {common_data['ubicacion']}</li>
                    <li style="margin-bottom: 10px;"><strong>🦷 Motivo:</strong> {common_data['motivo']}</li>
                    <li style="margin-bottom: 10px;"><strong>📝 Notas:</strong> {common_data['notas']}</li>
                </ul>
                
                <p style="background-color: #f8f9fa; padding: 10px; border-radius: 5px;">
                    <strong>Importante:</strong> Por favor llega 15 minutos antes de tu cita.
                </p>
                
                <p style="margin-top: 30px;">
                    Atentamente,<br>
                    <strong>Equipo de {common_data['clinica_nombre']}</strong>
                </p>
            </div>
        </body>
        </html>
        """

        paciente_texto = f"""
        Confirmación de Cita Dental

        Estimado/a {common_data['paciente_nombre']},

        Tu cita con el Dr. {common_data['doctor_nombre']} ha sido agendada exitosamente:

        Fecha: {common_data['fecha']}
        Hora: {common_data['hora']}
        Ubicación: {common_data['ubicacion']}
        Motivo: {common_data['motivo']}
        Notas: {common_data['notas']}

        IMPORTANTE: Por favor llega 15 minutos antes de tu cita.

        Atentamente,
        Equipo de {common_data['clinica_nombre']}
        """

        # Generar correo para el doctor
        doctor_html = f"""
        <html>
        <body style="font-family: Arial, sans-serif; line-height: 1.6;">
            <div style="max-width: 600px; margin: 0 auto; padding: 20px; border: 1px solid #ddd;">
                <h2 style="color: #2c3e50;">Nueva Cita Agendada</h2>
                <p>Dr. {common_data['doctor_nombre']},</p>
                
                <p>Tienes una nueva cita agendada:</p>
                
                <ul style="list-style-type: none; padding: 0;">
                    <li style="margin-bottom: 10px;"><strong>👤 Paciente:</strong> {common_data['paciente_nombre']}</li>
                    <li style="margin-bottom: 10px;"><strong>📅 Fecha:</strong> {common_data['fecha']}</li>
                    <li style="margin-bottom: 10px;"><strong>⏰ Hora:</strong> {common_data['hora']}</li>
                    <li style="margin-bottom: 10px;"><strong>🦷 Motivo:</strong> {common_data['motivo']}</li>
                    <li style="margin-bottom: 10px;"><strong>📝 Notas:</strong> {common_data['notas']}</li>
                </ul>
                
                <p><strong>📧 Contacto del paciente:</strong> {paciente_data.get('email', 'No disponible')}</p>
                
                <p style="margin-top: 30px;">
                    Atentamente,<br>
                    <strong>Sistema de Gestión de Citas</strong>
                </p>
            </div>
        </body>
        </html>
        """

        doctor_texto = f"""
        Nueva Cita Agendada

        Dr. {common_data['doctor_nombre']},

        Tienes una nueva cita agendada:

        Paciente: {common_data['paciente_nombre']}
        Fecha: {common_data['fecha']}
        Hora: {common_data['hora']}
        Motivo: {common_data['motivo']}
        Notas: {common_data['notas']}

        Contacto del paciente: {paciente_data.get('email', 'No disponible')}

        Atentamente,
        Sistema de Gestión de Citas
        """

        # Enviar los correos
        send_email(
            to=paciente_data.get('email'),
            subject=f"Confirmación de cita - {common_data['fecha']} {common_data['hora']}",
            html_body=paciente_html,
            text_body=paciente_texto
        )

        send_email(
            to=doctor_data.get('email'),
            subject=f"Nueva cita - {common_data['paciente_nombre']} - {common_data['fecha']}",
            html_body=doctor_html,
            text_body=doctor_texto
        )
        
    except Exception as e:
        current_app.logger.error(f"Error al enviar correos de confirmación: {str(e)}", exc_info=True)

def enviar_correos_cancelacion(db, cita_data):
    """Envía correos cuando se cancela una cita"""
    try:
        paciente_ref = db.collection('users').document(cita_data['paciente_id']).get()
        paciente_data = paciente_ref.to_dict()
        doctor_ref = db.collection('users').document(cita_data['doctor_id']).get()
        doctor_data = doctor_ref.to_dict()

        fecha_hora = cita_data['fecha_hora'] if 'fecha_hora' in cita_data else datetime.strptime(
            f"{cita_data['fecha']} {cita_data['hora']}", '%Y-%m-%d %H:%M'
        )
        
        def format_date_spanish(date_obj):
            months = [
                "enero", "febrero", "marzo", "abril", "mayo", "junio",
                "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"
            ]
            days = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
            return f"{days[date_obj.weekday()]}, {date_obj.day} de {months[date_obj.month - 1]} de {date_obj.year}"
        
        fecha_formateada = format_date_spanish(fecha_hora)
        hora_formateada = fecha_hora.strftime('%I:%M %p').lower()
        
        common_data = {
            "fecha": fecha_formateada,
            "hora": hora_formateada,
            "motivo_cita": cita_data['motivo'],
            "motivo_cancelacion": cita_data.get('motivo_cancelacion', 'No especificado'),
            "paciente_nombre": f"{paciente_data.get('first_name', '')} {paciente_data.get('last_name', '')}".strip(),
            "doctor_nombre": f"{doctor_data.get('first_name', '')} {doctor_data.get('last_name', '')}".strip(),
            "clinica_nombre": cita_data.get('clinica_nombre', 'Tu Clínica Dental')
        }

        # Correo para paciente
        paciente_html = f"""
        <html>
        <body style="font-family: Arial, sans-serif;">
            <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                <h2 style="color: #e74c3c;">⚠️ Cita Cancelada</h2>
                <p>Estimado/a {common_data['paciente_nombre']},</p>
                
                <p>Su cita con el Dr. {common_data['doctor_nombre']} ha sido cancelada:</p>
                
                <div style="background: #fff3cd; padding: 15px; border-radius: 5px; margin: 15px 0;">
                    <p><strong>📅 Fecha programada:</strong> {common_data['fecha']}</p>
                    <p><strong>⏰ Hora:</strong> {common_data['hora']}</p>
                    <p><strong>🗒️ Razón:</strong> {common_data['motivo_cancelacion']}</p>
                </div>
                
                <p>Puede agendar una nueva cita cuando lo desee.</p>
                
                <p style="margin-top: 30px;">
                    Atentamente,<br>
                    <strong>{common_data['clinica_nombre']}</strong>
                </p>
            </div>
        </body>
        </html>
        """

        send_email(
            to=paciente_data.get('email'),
            subject=f"Cita cancelada - {common_data['fecha']}",
            html_body=paciente_html
        )
        
    except Exception as e:
        current_app.logger.error(f"Error enviando correo cancelación: {str(e)}")

# Añade esta función NUEVA a routes.py
def enviar_notificacion_cita(cita_id, tipo="creada"):
    """
    Envía notificaciones por email para citas
    tipos: "creada", "cancelada", "recordatorio"
    """
    try:
        db = get_db()
        
        # Obtener datos de la cita
        cita_ref = db.collection('citas').document(cita_id)
        cita_doc = cita_ref.get()
        
        if not cita_doc.exists:
            return False
            
        cita_data = cita_doc.to_dict()
        
        # Obtener información del consultorio
        doctor_id = cita_data.get('doctor_id')
        
        # Obtener configuración del consultorio para datos reales
        config_ref = db.collection('consultorios')\
            .document(doctor_id)\
            .collection('config')\
            .document('general')\
            .get()
        
        config_data = config_ref.to_dict() if config_ref.exists else {}
        
        # Usar datos reales o por defecto
        clinica_nombre = config_data.get('clinic_name', 'Tu Clínica Dental')
        ubicacion = config_data.get('clinic_address', 'Consultorio Principal')
        
        # Actualizar cita_data con información real
        cita_data['clinica_nombre'] = clinica_nombre
        cita_data['ubicacion'] = ubicacion
        
        if tipo == "creada":
            # Usar TU función existente
            enviar_correos_cita(db, cita_data)
            return True
            
        elif tipo == "cancelada":
            # Crear función para cancelación
            enviar_correos_cancelacion(db, cita_data)
            return True
            
        elif tipo == "recordatorio":
            # Crear función para recordatorio
            enviar_correo_recordatorio(db, cita_data)
            return True
            
    except Exception as e:
        current_app.logger.error(f"Error enviando notificación {tipo}: {str(e)}")
        return False

def enviar_correo_recordatorio(db, cita_data, dias_antes=1):
    """Envía correo recordatorio días antes de la cita"""
    try:
        # Obtener información del paciente
        paciente_ref = db.collection('users').document(cita_data['paciente_id']).get()
        paciente_data = paciente_ref.to_dict()
        doctor_ref = db.collection('users').document(cita_data['doctor_id']).get()
        doctor_data = doctor_ref.to_dict()

        # Formatear fecha y hora
        if 'fecha_hora' in cita_data:
            fecha_hora = cita_data['fecha_hora']
        else:
            fecha_hora = datetime.strptime(
                f"{cita_data['fecha']} {cita_data['hora']}", '%Y-%m-%d %H:%M'
            )
        
        # Función para formatear fecha en español
        def format_date_spanish(date_obj):
            months = [
                "enero", "febrero", "marzo", "abril", "mayo", "junio",
                "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"
            ]
            days = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
            return f"{days[date_obj.weekday()]}, {date_obj.day} de {months[date_obj.month - 1]} de {date_obj.year}"
        
        fecha_formateada = format_date_spanish(fecha_hora)
        hora_formateada = fecha_hora.strftime('%I:%M %p').lower()
        
        # Obtener datos del consultorio
        doctor_id = cita_data.get('doctor_id')
        config_ref = db.collection('consultorios')\
            .document(doctor_id)\
            .collection('config')\
            .document('general')\
            .get()
        
        config_data = config_ref.to_dict() if config_ref.exists else {}
        
        common_data = {
            "fecha": fecha_formateada,
            "hora": hora_formateada,
            "motivo": cita_data['motivo'],
            "notas": cita_data.get('notas', 'Ninguna'),
            "paciente_nombre": f"{paciente_data.get('first_name', '')} {paciente_data.get('last_name', '')}".strip(),
            "doctor_nombre": f"{doctor_data.get('first_name', '')} {doctor_data.get('last_name', '')}".strip(),
            "ubicacion": config_data.get('clinic_address', 'Consultorio Principal'),
            "clinica_nombre": config_data.get('clinic_name', 'Tu Clínica Dental'),
            "telefono_consultorio": config_data.get('clinic_phone', ''),
            "whatsapp_consultorio": config_data.get('clinic_whatsapp', ''),
            "dias_antes": dias_antes
        }

        # Determinar el mensaje según días de anticipación
        if dias_antes == 1:
            tiempo_recordatorio = "mañana"
            asunto_tiempo = "Mañana"
        elif dias_antes == 7:
            tiempo_recordatorio = "la próxima semana"
            asunto_tiempo = "Próxima semana"
        elif dias_antes == 2:
            tiempo_recordatorio = "pasado mañana"
            asunto_tiempo = "Pasado mañana"
        else:
            tiempo_recordatorio = f"en {dias_antes} días"
            asunto_tiempo = f"En {dias_antes} días"

        # Correo para paciente - RECORDATORIO
        paciente_html = f"""
        <html>
        <body style="font-family: Arial, sans-serif; line-height: 1.6;">
            <div style="max-width: 600px; margin: 0 auto; padding: 20px; border: 1px solid #ddd; border-left: 5px solid #3498db;">
                <h2 style="color: #3498db; margin-bottom: 20px;">🔔 Recordatorio de Cita</h2>
                
                <p>Estimado/a <strong>{common_data['paciente_nombre']}</strong>,</p>
                
                <p>Le recordamos que tiene una cita dental programada para <strong>{tiempo_recordatorio}</strong>:</p>
                
                <div style="background-color: #f8f9fa; padding: 15px; border-radius: 5px; margin: 20px 0;">
                    <table style="width: 100%;">
                        <tr>
                            <td style="padding: 5px 0;"><strong>📅 Fecha:</strong></td>
                            <td style="padding: 5px 0;">{common_data['fecha']}</td>
                        </tr>
                        <tr>
                            <td style="padding: 5px 0;"><strong>⏰ Hora:</strong></td>
                            <td style="padding: 5px 0;">{common_data['hora']}</td>
                        </tr>
                        <tr>
                            <td style="padding: 5px 0;"><strong>👨‍⚕️ Doctor:</strong></td>
                            <td style="padding: 5px 0;">Dr. {common_data['doctor_nombre']}</td>
                        </tr>
                        <tr>
                            <td style="padding: 5px 0;"><strong>📍 Ubicación:</strong></td>
                            <td style="padding: 5px 0;">{common_data['ubicacion']}</td>
                        </tr>
                        <tr>
                            <td style="padding: 5px 0;"><strong>🦷 Motivo:</strong></td>
                            <td style="padding: 5px 0;">{common_data['motivo']}</td>
                        </tr>
                    </table>
                </div>
                
                <div style="background-color: #e8f4fd; padding: 15px; border-radius: 5px; margin: 20px 0;">
                    <h4 style="color: #2980b9; margin-top: 0;">📋 Preparación para su cita:</h4>
                    <ul style="margin: 10px 0; padding-left: 20px;">
                        <li>Llegar 10-15 minutos antes de la hora programada</li>
                        <li>Traer identificación oficial</li>
                        <li>Traer tarjeta de seguro (si aplica)</li>
                        <li>Cepillarse los dientes antes de la cita</li>
                        <li>Evitar comer alimentos pesados 1 hora antes</li>
                    </ul>
                </div>
                
                <div style="background-color: #d4edda; padding: 15px; border-radius: 5px; margin: 20px 0;">
                    <h4 style="color: #155724; margin-top: 0;">❓ ¿Necesita cambiar o cancelar?</h4>
                    <p>Si no puede asistir, por favor:</p>
                    <ul style="margin: 10px 0; padding-left: 20px;">
                        <li>Cancelar con al menos 24 horas de anticipación</li>
                        <li>Contactarnos al: {common_data['telefono_consultorio']}</li>
                        <li>WhatsApp: {common_data['whatsapp_consultorio']}</li>
                        <li>O responder a este correo</li>
                    </ul>
                </div>
                
                <div style="text-align: center; margin-top: 30px;">
                    <a href="https://wa.me/{common_data['whatsapp_consultorio'].replace('+', '').replace(' ', '')}?text=Hola,%20confirmo%20mi%20cita%20para%20{common_data['fecha']}%20a%20las%20{common_data['hora']}"
                       style="background-color: #25D366; color: white; padding: 12px 25px; text-decoration: none; 
                              border-radius: 5px; display: inline-block; font-weight: bold;">
                       ✅ Confirmar asistencia por WhatsApp
                    </a>
                </div>
                
                <p style="margin-top: 30px; text-align: center; font-size: 14px; color: #666;">
                    Este es un recordatorio automático. No responda este correo directamente.
                </p>
                
                <p style="margin-top: 30px;">
                    Atentamente,<br>
                    <strong>Equipo de {common_data['clinica_nombre']}</strong>
                </p>
            </div>
        </body>
        </html>
        """

        paciente_texto = f"""
        🔔 RECORDATORIO DE CITA DENTAL

        Estimado/a {common_data['paciente_nombre']},

        Le recordamos que tiene una cita dental programada para {tiempo_recordatorio}:

        📅 FECHA: {common_data['fecha']}
        ⏰ HORA: {common_data['hora']}
        👨‍⚕️ DOCTOR: Dr. {common_data['doctor_nombre']}
        📍 UBICACIÓN: {common_data['ubicacion']}
        🦷 MOTIVO: {common_data['motivo']}

        📋 PREPARACIÓN:
        - Llegar 10-15 minutos antes
        - Traer identificación oficial
        - Traer tarjeta de seguro (si aplica)
        - Cepillarse los dientes antes
        - Evitar comer 1 hora antes

        ❓ ¿NECESITA CAMBIAR O CANCELAR?
        Si no puede asistir, por favor:
        - Cancelar con 24 horas de anticipación
        - Teléfono: {common_data['telefono_consultorio']}
        - WhatsApp: {common_data['whatsapp_consultorio']}

        ✅ Para confirmar asistencia, responda a este correo o por WhatsApp.

        Atentamente,
        Equipo de {common_data['clinica_nombre']}
        """

        # Enviar correo al paciente
        email_enviado = send_email(
            to=paciente_data.get('email'),
            subject=f"Recordatorio de cita - {asunto_tiempo} - {common_data['fecha']}",
            html_body=paciente_html,
            text_body=paciente_texto
        )
        
        # También enviar al doctor si es recordatorio de 1 día antes
        if dias_antes == 1:
            # Correo para doctor - Recordatorio diario
            doctor_html = f"""
            <html>
            <body style="font-family: Arial, sans-serif;">
                <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                    <h2 style="color: #2c3e50;">📋 Recordatorio Diario - Citas Programadas</h2>
                    <p>Dr. {common_data['doctor_nombre']},</p>
                    
                    <p>Para mañana tiene las siguientes citas programadas:</p>
                    
                    <div style="background: #f8f9fa; padding: 15px; border-radius: 5px; margin: 15px 0;">
                        <p><strong>👤 Paciente:</strong> {common_data['paciente_nombre']}</p>
                        <p><strong>🕐 Hora:</strong> {common_data['hora']}</p>
                        <p><strong>🦷 Motivo:</strong> {common_data['motivo']}</p>
                        <p><strong>📝 Notas:</strong> {common_data['notas']}</p>
                        <p><strong>📧 Contacto:</strong> {paciente_data.get('email', 'No disponible')}</p>
                        <p><strong>📞 Teléfono:</strong> {paciente_data.get('phone', 'No disponible')}</p>
                    </div>
                    
                    <p style="font-size: 14px; color: #666;">
                        Este es un recordatorio automático del sistema.
                    </p>
                </div>
            </body>
            </html>
            """
            
            send_email(
                to=doctor_data.get('email'),
                subject=f"Recordatorio diario - Citas para mañana",
                html_body=doctor_html
            )
        
        return email_enviado
        
    except Exception as e:
        current_app.logger.error(f"Error al enviar correo recordatorio: {str(e)}", exc_info=True)
        return False
    

def verificar_y_enviar_recordatorios():
    """Verifica citas próximas y envía recordatorios automáticos"""
    try:
        db = get_db()
        
        # Obtener la fecha actual
        hoy = datetime.now()
        
        # Buscar citas confirmadas/pendientes para mañana
        fecha_manana = (hoy + timedelta(days=1)).strftime('%Y-%m-%d')
        
        citas_ref = db.collection('citas')\
            .where('fecha', '==', fecha_manana)\
            .where('estado', 'in', ['confirmada', 'pendiente', 'confirmed', 'pending'])\
            .stream()
        
        citas_procesadas = 0
        errores = 0
        
        for cita in citas_ref:
            try:
                cita_data = cita.to_dict()
                cita_id = cita.id
                
                # Verificar si ya se envió recordatorio
                recordatorios_enviados = cita_data.get('recordatorios_enviados', [])
                
                # Solo enviar si no se ha enviado ya
                if 'recordatorio_24h' not in recordatorios_enviados:
                    # Enviar recordatorio de 24 horas
                    enviado = enviar_correo_recordatorio(db, cita_data, dias_antes=1)
                    
                    if enviado:
                        # Actualizar en Firestore
                        cita_ref = db.collection('citas').document(cita_id)
                        cita_ref.update({
                            'recordatorios_enviados': firestore.ArrayUnion(['recordatorio_24h']),
                            'ultimo_recordatorio': firestore.SERVER_TIMESTAMP
                        })
                        citas_procesadas += 1
                        current_app.logger.info(f"Recordatorio enviado para cita {cita_id}")
                    else:
                        errores += 1
                        
            except Exception as e:
                current_app.logger.error(f"Error procesando cita {cita.id}: {str(e)}")
                errores += 1
                continue
        
        # También verificar citas para 7 días después (recordatorio semanal)
        fecha_7_dias = (hoy + timedelta(days=7)).strftime('%Y-%m-%d')
        
        citas_semana_ref = db.collection('citas')\
            .where('fecha', '==', fecha_7_dias)\
            .where('estado', 'in', ['confirmada', 'pendiente'])\
            .stream()
        
        for cita in citas_semana_ref:
            try:
                cita_data = cita.to_dict()
                cita_id = cita.id
                
                recordatorios_enviados = cita_data.get('recordatorios_enviados', [])
                
                if 'recordatorio_7dias' not in recordatorios_enviados:
                    enviado = enviar_correo_recordatorio(db, cita_data, dias_antes=7)
                    
                    if enviado:
                        cita_ref = db.collection('citas').document(cita_id)
                        cita_ref.update({
                            'recordatorios_enviados': firestore.ArrayUnion(['recordatorio_7dias'])
                        })
                        
            except Exception as e:
                current_app.logger.error(f"Error recordatorio 7 días cita {cita.id}: {str(e)}")
                continue
        
        return {
            'procesadas': citas_procesadas,
            'errores': errores,
            'total': citas_procesadas + errores
        }
        
    except Exception as e:
        current_app.logger.error(f"Error en verificar_y_enviar_recordatorios: {str(e)}", exc_info=True)
        return {'procesadas': 0, 'errores': 1, 'total': 0}

# Función para limpiar IDs
def clean_id(text):
    """Limpia un texto para usarlo como ID"""
    if not text:
        return f"item_{int(time.time())}_{hash(text)}"
    return str(text).lower().replace(' ', '_').replace('/', '_').replace('\\', '_')[:50]

def normalize_text(text):
    """Normaliza texto para comparación (minúsculas, sin acentos)"""
    if not text:
        return ""
    
    # Convertir a minúsculas
    text = text.lower()
    
    # Reemplazar vocales con acento por vocales sin acento
    replacements = {
        'á': 'a', 'é': 'e', 'í': 'i', 'ó': 'o', 'ú': 'u',
        'à': 'a', 'è': 'e', 'ì': 'i', 'ò': 'o', 'ù': 'u',
        'ä': 'a', 'ë': 'e', 'ï': 'i', 'ö': 'o', 'ü': 'u',
        'â': 'a', 'ê': 'e', 'î': 'i', 'ô': 'o', 'û': 'u',
        'ñ': 'n', 'ç': 'c'
    }
    
    for accented, unaccented in replacements.items():
        text = text.replace(accented, unaccented)
    
    # Remover espacios extra y normalizar
    return text.strip()

@main.route('/')
def index():
    """
    Ruta raíz que determina qué mostrar según el estado del usuario
    """
    if current_user.is_authenticated:
        if current_user.role == 'doctor':
            db = get_db()
            user_ref = db.collection('users').document(current_user.id)
            user_doc = user_ref.get()
            user_data = user_doc.to_dict()
            
            if not user_data.get('consultorio_configured', False):
                return redirect(url_for('main.configurar_consultorio'))
            
            return redirect(url_for('main.doctor_dashboard'))
        else:
            return redirect(url_for('main.patient_dashboard'))
    else:
        # Si no está autenticado, mostrar la página pública del consultorio
        return redirect(url_for('main.index_publico'))

@main.route('/registro_doctor')
def registro_doctor():
    return render_template('doctor/registro_doctor.html')

# ... resto de tus rutas usando @main.route

# Ruta para registro con Google
@main.route('/registro_google')
def registro_google():
    return render_template('doctor/register_google.html')

@main.route('/register-doctor-db', methods=['GET', 'POST'])
@no_cache
def register_doctor_server():
    if request.method == 'POST':
        db = current_app.config['FIRESTORE_DB']
        
        pass1 = request.form.get('pass1')
        pass2 = request.form.get('pass2')
        email = request.form.get('email')
        
        if not all([pass1, pass2, email]):
            flash('Todos los campos son obligatorios', 'danger')
            return render_template('doctor/register.html')
            
        if pass1 != pass2:
            flash('Las contraseñas no coinciden', 'danger')
            return render_template('doctor/register.html')

        try:
            existing_user = auth.get_user_by_email(email)
            if existing_user:
                flash('El correo electrónico ya está registrado', 'danger')
                return render_template('login.html')
        except auth.UserNotFoundError:
            pass
        except Exception as e:
            current_app.logger.error(f"Error verificando usuario: {str(e)}")
            flash('Error al verificar el usuario', 'danger')
            return render_template('doctor/register.html')

        try:
            transaction = db.transaction()
            
            @firestore.transactional
            def create_user_in_transaction(transaction):
                try:
                    user = auth.create_user(
                        email=email,
                        password=pass1,
                        display_name=f"{request.form.get('first_name')} {request.form.get('last_name')}"
                    )
                except auth.EmailAlreadyExistsError:
                    flash('El correo electrónico ya está registrado', 'danger')
                    return None
                except auth.WeakPasswordError:
                    flash('La contraseña es demasiado débil. Debe tener al menos 6 caracteres', 'danger')
                    return None
                
                selected_days_english = request.form.getlist('days[]')
                
                dias_mapping_reverse = {
                    'monday': 'lunes',
                    'tuesday': 'martes',
                    'wednesday': 'miércoles',
                    'thursday': 'jueves',
                    'friday': 'viernes',
                    'saturday': 'sábado',
                    'sunday': 'domingo'
                }
                
                availability = {}
                for day_english in selected_days_english:
                    day_spanish = dias_mapping_reverse.get(day_english.lower(), day_english)
                    availability[day_spanish] = {
                        'start': request.form.get(f'{day_english}_start'),
                        'end': request.form.get(f'{day_english}_end')
                    }
                
                doctor_data = {
                    'first_name': request.form.get('first_name'),
                    'last_name': request.form.get('last_name'),
                    'email': email,
                    'password': bcrypt.hashpw(pass1.encode('utf-8'), bcrypt.gensalt()).decode('utf-8'),
                    'phone': request.form.get('phone'),
                    'gender': request.form.get('gender'),
                    'user_id': user.uid,
                    'created_at': SERVER_TIMESTAMP,
                    'role': 'doctor',
                    'availability': availability,
                    # ⭐ NUEVO: Estado de configuración
                    'consultorio_configured': False,
                    'first_login': True,
                    'config_step': 'pending'  # pending, in_progress, completed
                }
                
                user_ref = db.collection('users').document(user.uid)
                transaction.set(user_ref, doctor_data)
                return user
            
            user = create_user_in_transaction(transaction)
            
            if user:
                # ⭐ NUEVO: Crear objeto User y hacer login automático
                user_obj = User(
                    uid=user.uid,
                    email=email,
                    name=f"{request.form.get('first_name')} {request.form.get('last_name')}",
                    role='doctor'
                )
                login_user(user_obj)
                
                flash('¡Registro exitoso! Ahora configura tu consultorio para comenzar.', 'success')
                # ⭐ REDIRIGIR A CONFIGURACIÓN
                return redirect(url_for('main.configurar_consultorio'))
            
        except Exception as e:
            current_app.logger.error(f"Error registrando doctor: {str(e)}")
            try:
                if 'user' in locals() and user:
                    auth.delete_user(user.uid)
            except:
                pass
            flash('Error al registrar doctor', 'danger')

    return render_template('doctor/register.html')

# === AÑADE ESTAS RUTAS DE GOOGLE AUTH ===

@main.route('/auth/firebase-callback', methods=['GET', 'POST'])
@no_cache
def firebase_callback():
    try:
        print(f"⭐ firebase_callback llamado - Método: {request.method}")
        
        if request.method == 'POST':
            if not request.is_json:
                return jsonify({'success': False, 'error': 'Content-Type must be application/json'}), 400
            
            data = request.get_json()
            token = data.get('token')
            role = data.get('role', 'patient')
            
            print(f"⭐ firebase_callback - Rol recibido: {role}")
            
            if not token:
                return jsonify({'success': False, 'error': 'Token not provided'}), 400

            decoded_token = auth.verify_id_token(token)
            firebase_user_id = decoded_token['uid']
            email = decoded_token.get('email')
            name = decoded_token.get('name', email.split('@')[0] if email else 'Usuario')
            
            print(f"⭐ Usuario: {email}, ID: {firebase_user_id}, Rol solicitado: {role}")
            
            db = get_db()
            user_ref = db.collection('users').document(firebase_user_id)
            user_doc = user_ref.get()
            
            # ============================================
            # 1. USUARIO EXISTENTE
            # ============================================
            if user_doc.exists:
                user_data = user_doc.to_dict()
                existing_role = user_data.get('role')
                
                print(f"⭐ Usuario EXISTE. Rol actual: {existing_role}")
                
                # ✅ PERMITIR ACCESO SIN IMPORTAR EL ROL SOLICITADO
                # El usuario accede con su rol registrado, independientemente de lo que haya solicitado
                user_obj = User(
                    uid=firebase_user_id,
                    email=email,
                    name=name,
                    role=existing_role  # Siempre usar el rol registrado
                )
                
                login_user(user_obj)
                
                # Redirigir según el rol REAL del usuario
                if existing_role == 'doctor':
                    # Verificar si necesita completar perfil
                    if not user_data.get('doctor_profile_complete', False) and user_data.get('provider') == 'google':
                        redirect_url = url_for('main.complete_doctor_profile')
                    # Verificar si necesita configurar consultorio
                    elif not user_data.get('consultorio_configured', False):
                        redirect_url = url_for('main.configurar_consultorio')
                    else:
                        redirect_url = url_for('main.doctor_dashboard')
                else:  # patient
                    # Verificar si necesita completar perfil
                    if not user_data.get('profile_complete', False) and user_data.get('provider') == 'google':
                        redirect_url = url_for('main.complete_patient_profile')
                    else:
                        redirect_url = url_for('main.patient_dashboard')
                
                return jsonify({
                    'success': True,
                    'redirectUrl': redirect_url,
                    'existingUser': True,
                    'role': existing_role,
                    'message': f'Bienvenido de nuevo como {existing_role}'
                })
            
            # ============================================
            # 2. NUEVO USUARIO - CREAR SEGÚN EL ROL SOLICITADO
            # ============================================
            print(f"⭐ Creando NUEVO usuario como: {role}")
            
            # Validar que el rol sea válido
            if role not in ['doctor', 'patient']:
                print(f"⚠️ Rol inválido: {role}. Usando 'patient' por defecto")
                role = 'patient'
            
            # Datos básicos del usuario
            user_data = {
                'user_id': firebase_user_id,
                'email': email,
                'first_name': name.split()[0] if name else '',
                'last_name': ' '.join(name.split()[1:]) if name and len(name.split()) > 1 else '',
                'created_at': firestore.SERVER_TIMESTAMP,
                'role': role,
                'provider': 'google',
                'updated_at': firestore.SERVER_TIMESTAMP
            }
            
            # Configuración específica por rol
            if role == 'doctor':
                user_data.update({
                    'doctor_profile_complete': False,
                    'consultorio_configured': False,
                    'profile_complete': None,
                    'availability': {},
                    'registered_as_doctor': True,
                    'status': 'pending'
                })
                redirect_url = url_for('main.complete_doctor_profile')
            else:  # patient
                user_data.update({
                    'profile_complete': False,
                    'doctor_profile_complete': None,
                    'consultorio_configured': None,
                    'registered_as_doctor': False,
                    'phone': '',
                    'birthdate': '',
                    'gender': '',
                    'allergies': [],
                    'medical_notes': ''
                })
                redirect_url = url_for('main.complete_patient_profile')
            
            print(f"⭐ Guardando usuario como: {role}")
            user_ref.set(user_data)
            
            user_obj = User(
                uid=firebase_user_id,
                email=email,
                name=name,
                role=role
            )
            
            login_user(user_obj)
            
            print(f"⭐ Login exitoso. Redirigiendo a: {redirect_url}")
            
            return jsonify({
                'success': True,
                'redirectUrl': redirect_url,
                'existingUser': False,
                'role': role,
                'message': 'Registro exitoso'
            })

    except Exception as e:
        print(f"❌ ERROR en firebase_callback: {str(e)}")
        import traceback
        print(f"❌ Traceback: {traceback.format_exc()}")
        
        # Mensaje de error más específico
        error_message = str(e)
        if 'already registered' in str(e).lower():
            error_message = 'Esta cuenta ya está registrada. Por favor, inicia sesión con tu email y contraseña.'
        elif 'invalid token' in str(e).lower():
            error_message = 'Token inválido o expirado. Por favor, intenta de nuevo.'
        
        return jsonify({
            'success': False, 
            'error': error_message,
            'debug': str(e) if current_app.debug else None
        }), 400
    
@main.route('/auth/google')
@no_cache
def google_login():
    """
    Redirige al usuario a la página de autenticación de Google.
    """
    # ✅ AJUSTAR: Usar TU configuración de Firebase
    params = {
        'client_id': FIREBASE_CONFIG['apiKey'],  # Tu apiKey
        'redirect_uri': url_for('main.firebase_callback', _external=True),
        'response_type': 'token',
        'scope': 'email profile',
        'state': 'random_state_string'  # Para protección CSRF
    }
    
    auth_url = f"https://accounts.google.com/o/oauth2/auth?{urlencode(params)}"
    return redirect(auth_url)

# === AÑADE ESTAS RUTAS PARA COMPLETAR PERFIL ===

@main.route('/complete-patient-profile', methods=['GET', 'POST'])
@no_cache
@login_required
def complete_patient_profile():
    """Ruta para completar perfil de paciente después de registro con Google"""
    if current_user.role != 'patient':
        flash('Acceso no autorizado', 'danger')
        return redirect(url_for('main.patient_dashboard'))
    
    db = get_db()
    user_ref = db.collection('users').document(current_user.uid)
    user_doc = user_ref.get()
    
    if not user_doc.exists:
        logout_user()
        flash('Error en tu registro. Por favor intenta de nuevo.', 'danger')
        return redirect(url_for('main.login'))
    
    user_data = user_doc.to_dict()
    
    if user_data.get('profile_complete', False):
        return redirect(url_for('main.patient_dashboard'))
    
    errors = {}
    
    if request.method == 'POST':
        required_fields = ['first_name', 'last_name', 'birthdate', 'gender', 'phone']
        for field in required_fields:
            if not request.form.get(field):
                errors[field] = 'Este campo es requerido'
        
        phone = request.form.get('phone', '').strip()
        if phone and not phone.isdigit() or len(phone) < 10:
            errors['phone'] = 'Teléfono debe tener al menos 10 dígitos'
        
        birthdate = request.form.get('birthdate')
        if birthdate:
            try:
                birthdate_obj = datetime.strptime(birthdate, '%Y-%m-%d')
                if birthdate_obj > datetime.now():
                    errors['birthdate'] = 'Fecha de nacimiento no puede ser futura'
            except ValueError:
                errors['birthdate'] = 'Fecha inválida'
        
        if not errors:
            try:
                updates = {
                    'first_name': request.form['first_name'].strip(),
                    'last_name': request.form['last_name'].strip(),
                    'birthdate': birthdate,
                    'gender': request.form['gender'],
                    'phone': phone,
                    'allergies': request.form.get('allergies', '').strip(),
                    'medical_notes': request.form.get('medical_notes', '').strip(),
                    'profile_complete': True,
                    'updated_at': firestore.SERVER_TIMESTAMP
                }
                
                user_ref.update(updates)
                
                current_user.first_name = updates['first_name']
                current_user.last_name = updates['last_name']
                current_user.profile_complete = True
                
                flash('¡Perfil completado exitosamente!', 'success')
                return redirect(url_for('main.patient_dashboard'))
            
            except Exception as e:
                current_app.logger.error(f"Error al actualizar perfil: {str(e)}", exc_info=True)
                flash('Error al guardar tu perfil. Por favor intenta de nuevo.', 'danger')
    
    form_data = {
        'first_name': user_data.get('first_name', ''),
        'last_name': user_data.get('last_name', ''),
        'birthdate': user_data.get('birthdate', ''),
        'gender': user_data.get('gender', ''),
        'phone': user_data.get('phone', ''),
        'allergies': user_data.get('allergies', ''),
        'medical_notes': user_data.get('medical_notes', '')
    }
    
    if request.method == 'POST':
        for field in form_data.keys():
            if field in request.form:
                form_data[field] = request.form[field]
    
    return render_template(
        'patient/register_google.html',
        errors=errors,
        current_user=current_user,
        **form_data
    )

@main.route('/complete-doctor-profile', methods=['GET', 'POST'])
@no_cache
@login_required
def complete_doctor_profile():
    """Ruta para completar perfil de doctor después de registro con Google"""
    if current_user.role != 'doctor':
        flash('Acceso no autorizado', 'danger')
        return redirect(url_for('main.doctor_dashboard'))
    
    db = get_db()
    user_ref = db.collection('users').document(current_user.uid)
    user_doc = user_ref.get()
    
    if not user_doc.exists:
        logout_user()
        flash('Error en tu registro. Por favor intenta de nuevo.', 'danger')
        return redirect(url_for('main.login'))
    
    user_data = user_doc.to_dict()
    
    # ⭐ VERIFICAR SI YA COMPLETÓ EL PERFIL
    if user_data.get('doctor_profile_complete', False):
        # Si ya completó el perfil, verificar si necesita configurar consultorio
        if not user_data.get('consultorio_configured', False):
            return redirect(url_for('main.configurar_consultorio'))
        return redirect(url_for('main.doctor_dashboard'))
    
    errors = {}
    
    if request.method == 'POST':
        required_fields = ['phone']
        for field in required_fields:
            if not request.form.get(field):
                errors[field] = 'Este campo es requerido'
        
        # Validar disponibilidad
        days = request.form.getlist('days[]')
        availability = {}
        for day in ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado']:
            if day in days:
                start = request.form.get(f"{day}_start")
                end = request.form.get(f"{day}_end")
                if start and end:
                    availability[day] = {'start': start, 'end': end}
        
        if not availability:
            errors['availability'] = 'Debe seleccionar al menos un día de disponibilidad'
        
        if not errors:
            try:
                updates = {
                    'phone': request.form['phone'].strip(),
                    'availability': availability,
                    'doctor_profile_complete': True,
                    'updated_at': firestore.SERVER_TIMESTAMP
                }
                
                user_ref.update(updates)
                
                # ⭐ ACTUALIZAR EL OBJETO USER ACTUAL
                current_user.first_name = user_data.get('first_name', '')
                current_user.last_name = user_data.get('last_name', '')
                current_user.doctor_profile_complete = True
                
                flash('¡Perfil completado exitosamente! Ahora configura tu consultorio.', 'success')
                
                # ⭐ REDIRIGIR A CONFIGURACIÓN DE CONSULTORIO
                return redirect(url_for('main.configurar_consultorio'))
            
            except Exception as e:
                current_app.logger.error(f"Error al actualizar perfil: {str(e)}", exc_info=True)
                flash('Error al guardar tu perfil. Por favor intenta de nuevo.', 'danger')
    
    form_data = {
        'phone': user_data.get('phone', ''),
        'availability': user_data.get('availability', {})
    }
    
    # ⭐ RENDERIZAR EL TEMPLATE CORRECTO PARA DOCTOR GOOGLE
    return render_template(
        'doctor/register_google.html',  # Asegúrate de que existe este template
        errors=errors,
        current_user=current_user,
        **form_data
    )

@main.route('/login', methods=['GET', 'POST'])
@no_cache
def login():
    if request.method == 'POST':
        
        if current_user.is_authenticated:
            logout_user()

        db = current_app.config['FIRESTORE_DB']
        
        email = request.form.get('email')
        password = request.form.get('password')
        
        if not all([email, password]):
            flash('Por favor ingrese email y contraseña', 'danger')
            return redirect(url_for('main.login'))
        
        try:
            usuarios_ref = db.collection('users')
            query = usuarios_ref.where(filter=FieldFilter('email', '==', email)).limit(1).stream()
            user_found = None
            
            for user_doc in query:
                user_data = user_doc.to_dict()
                hash_guardado = user_data.get('password')
                
                if hash_guardado and bcrypt.checkpw(password.encode('utf-8'), hash_guardado.encode('utf-8')):
                    user_found = user_doc
                    break
            
            if not user_found:
                flash('Usuario o contraseña incorrectos', 'danger')
                return redirect(url_for('main.login'))

            user_data = user_found.to_dict()
            
            try:
                fb_user = auth.get_user_by_email(email)
            except Exception as e:
                current_app.logger.error(f"Error al obtener usuario de Firebase Auth: {str(e)}")
                flash('Error al obtener datos del usuario', 'danger')
                return redirect(url_for('main.login'))
            
            user_obj = User(
                uid=fb_user.uid,
                email=fb_user.email,
                name=fb_user.display_name or email.split('@')[0],
                role=user_data.get('role')
            )
            
            login_user(user_obj)
            
            # ⭐ ACTUALIZAR LÓGICA SEGÚN EL NUEVO FLUJO
            if user_data.get('role') == 'doctor':
                # 1. Verificar si necesita completar perfil (para doctores Google)
                if not user_data.get('doctor_profile_complete', False) and user_data.get('provider') == 'google':
                    flash('Por favor completa tu perfil médico para continuar.', 'info')
                    return redirect(url_for('main.complete_doctor_profile'))
                
                # 2. Verificar si necesita configurar consultorio
                consultorio_configured = user_data.get('consultorio_configured', False)
                
                if not consultorio_configured:
                    flash('Por favor completa la configuración de tu consultorio para comenzar.', 'info')
                    return redirect(url_for('main.configurar_consultorio'))
                
                flash('Inicio de sesión exitoso. Bienvenido Doctor.', 'success')
                return redirect(url_for('main.doctor_dashboard'))
            else:
                # Para pacientes
                if not user_data.get('profile_complete', False) and user_data.get('provider') == 'google':
                    flash('Por favor completa tu perfil para continuar.', 'info')
                    return redirect(url_for('main.complete_patient_profile'))
                
                flash('Inicio de sesión exitoso.', 'success')
                return redirect(url_for('main.patient_dashboard'))
            
        except Exception as e:
            current_app.logger.error(f"Error en login: {str(e)}")
            flash('Error al iniciar sesión. Por favor intente de nuevo.', 'danger')
            return redirect(url_for('main.login'))

    return render_template("login.html")


@main.route('/register-patient', methods=['GET', 'POST'])
@no_cache
def register_patient():
    if request.method == 'POST':
        db = current_app.config['FIRESTORE_DB']
        fb_auth = current_app.config['FIRESTORE_DB']  # Esto debería ser el auth de Firebase Admin
        
        # Obtener datos del formulario (COMPATIBLE con tu HTML)
        fullname = request.form.get('fullname')
        email = request.form.get('email')
        phone = request.form.get('phone')
        password = request.form.get('password')
        confirm_password = request.form.get('confirm-password')
        terms = request.form.get('terms')
        
        # NUEVOS CAMPOS
        birthdate = request.form.get('birthdate')
        gender = request.form.get('gender')
        allergies = request.form.get('allergies', '')
        medical_notes = request.form.get('medical_notes', '')
        
        # Validar campos obligatorios según tu HTML
        required_fields = {
            'fullname': 'Nombre completo',
            'email': 'Correo electrónico', 
            'phone': 'Teléfono',
            'password': 'Contraseña',
            'confirm_password': 'Confirmar contraseña',
            'birthdate': 'Fecha de nacimiento',
            'gender': 'Género'
        }

        missing_fields = []
        for field, name in required_fields.items():
            if not locals().get(field):
                missing_fields.append(name)

        if missing_fields:
            flash(f'Los siguientes campos son obligatorios: {", ".join(missing_fields)}', 'danger')
            return render_template('patient/registrar_paciente.html')
        
        # Validar términos y condiciones
        if not terms:
            flash('Debe aceptar los términos y condiciones', 'danger')
            return render_template('patient/registrar_paciente.html')
            
        # Verificar que las contraseñas coincidan
        if password != confirm_password:
            flash('Las contraseñas no coinciden', 'danger')
            return render_template('patient/registrar_paciente.html')
        
        # Validar fortaleza de contraseña
        if len(password) < 6:
            flash('La contraseña debe tener al menos 6 caracteres', 'danger')
            return render_template('patient/registrar_paciente.html')
        
        # Verificar si el usuario ya existe
        try:
            # Usar firebase_admin.auth() directamente
            from firebase_admin import auth as firebase_auth
            existing_user = firebase_auth.get_user_by_email(email)
            if existing_user:
                flash('El correo electrónico ya está registrado', 'danger')
                return render_template('login.html')
        except firebase_auth.UserNotFoundError:
            # El usuario no existe, podemos continuar
            pass
        except Exception as e:
            current_app.logger.error(f"Error verificando usuario: {str(e)}")
            flash('Error al verificar el usuario', 'danger')
            return render_template('patient/registrar_paciente.html')
        
        try:
            # Separar nombre completo en first_name y last_name
            name_parts = fullname.split(' ', 1)
            first_name = name_parts[0]
            last_name = name_parts[1] if len(name_parts) > 1 else ""
            
            # Crear usuario en Firebase Auth usando firebase_admin
            from firebase_admin import auth as firebase_auth
            
            user = firebase_auth.create_user(
                email=email,
                password=password,
                display_name=fullname
            )
            
            # Hash de contraseña para Firestore
            password_hash = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
            
            # Preparar datos del paciente para Firestore (ACTUALIZADO)
            patient_data = {
                'first_name': first_name,
                'last_name': last_name,
                'email': email,
                'phone': phone,
                'birthdate': birthdate,
                'gender': gender,
                'allergies': [allergy.strip() for allergy in allergies.split(',') if allergy.strip()],
                'medical_notes': medical_notes,
                'user_id': user.uid,
                'password': password_hash,
                'created_at': firestore.SERVER_TIMESTAMP,
                'role': 'patient',
                'profile_complete': True,  # Ahora tenemos todos los datos
                'provider': 'email',
                'name': fullname
            }
            
            # Guardar en Firestore
            user_ref = db.collection('users').document(user.uid)
            user_ref.set(patient_data)
            
            flash('Registro exitoso. Por favor inicia sesión.', 'success')
            return redirect(url_for('main.login'))
            
        except firebase_auth.EmailAlreadyExistsError:
            flash('El correo electrónico ya está registrado', 'danger')
        except firebase_auth.WeakPasswordError:
            flash('La contraseña es demasiado débil. Debe tener al menos 6 caracteres', 'danger')
        except Exception as e:
            current_app.logger.error(f"Error registrando paciente: {str(e)}")
            
            # Intentar eliminar el usuario de Auth si ya fue creado
            try:
                if 'user' in locals() and user and hasattr(user, 'uid'):
                    from firebase_admin import auth as firebase_auth
                    firebase_auth.delete_user(user.uid)
            except Exception as delete_error:
                current_app.logger.error(f"Error limpiando usuario fallido: {str(delete_error)}")
                
            flash('Error al registrar paciente', 'danger')
    
    return render_template('patient/registrar_paciente.html')

@main.route('/dashboard')
@no_cache
@login_required
def dashboard():
    """Ruta genérica que redirige según el rol"""
    if current_user.role == 'doctor':
        return redirect(url_for('main.doctor_dashboard'))
    else:
        return redirect(url_for('main.patient_dashboard'))

@main.route('/patient/dashboard')
@no_cache
@login_required
def patient_dashboard():
    """Dashboard específico para pacientes"""
    if current_user.role != 'patient':
        return redirect(url_for('main.doctor_dashboard'))
    
    user_obj = current_user
    db = get_db()
    
    try:
        # Obtener la fecha y hora actual
        ahora = datetime.now()
        current_app.logger.info(f"🕐 Fecha/hora actual: {ahora}")
        
        # Obtener TODAS las citas del usuario
        citas_ref = db.collection('users')\
            .document(user_obj.id)\
            .collection('citas')\
            .order_by('fecha', direction=firestore.Query.ASCENDING)\
            .get()
        
        citas_proximas = []
        citas_canceladas = []
        
        for cita in citas_ref:
            cita_data = cita.to_dict()
            cita_id = cita.id
            
            # Obtener información del doctor
            try:
                doctor_ref = db.collection('users').document(cita_data['doctor_id']).get()
                doctor_data = doctor_ref.to_dict()
                doctor_nombre = f"{doctor_data['first_name']} {doctor_data['last_name']}"
            except Exception as e:
                current_app.logger.error(f"Error obteniendo datos del doctor: {str(e)}")
                doctor_nombre = "Doctor no encontrado"
            
            # Crear objeto de cita
            cita_obj = {
                'id': cita_id,
                'fecha': cita_data.get('fecha', ''),
                'hora': cita_data.get('hora', ''),
                'doctor_nombre': doctor_nombre,
                'motivo': cita_data.get('motivo', 'No especificado'),
                'estado': cita_data.get('estado', 'pendiente'),
                'notas': cita_data.get('notas', ''),
                'creada_por_paciente': cita_data.get('creada_por_paciente', False),
                'fecha_cancelacion': cita_data.get('fecha_cancelacion', None),
                'motivo_cancelacion': cita_data.get('motivo_cancelacion', '')
            }
            
            estado = cita_data.get('estado', '').lower().strip()
            
            if any(cancel_word in estado for cancel_word in ['cancelada', 'canceled', 'cancelled']):
                citas_canceladas.append(cita_obj)
            else:
                try:
                    cita_fecha = datetime.strptime(cita_data['fecha'], '%Y-%m-%d').date()
                    cita_hora = datetime.strptime(cita_data['hora'], '%H:%M').time()
                    cita_datetime = datetime.combine(cita_fecha, cita_hora)
                    
                    if cita_datetime >= ahora:
                        citas_proximas.append(cita_obj)
                    
                except Exception as e:
                    citas_proximas.append(cita_obj)

        # Ordenar citas
        def get_cita_datetime(cita):
            try:
                fecha = datetime.strptime(cita['fecha'], '%Y-%m-%d').date() if cita['fecha'] else datetime.max.date()
                hora = datetime.strptime(cita['hora'], '%H:%M').time() if cita['hora'] else datetime.max.time()
                return datetime.combine(fecha, hora)
            except:
                return datetime.max
        
        citas_proximas.sort(key=get_cita_datetime)
        citas_canceladas.sort(key=get_cita_datetime)

        # Calcular estadísticas
        citas_pendientes = len([c for c in citas_proximas if c['estado'].lower() in ['pendiente', 'pending']])
        citas_confirmadas = len([c for c in citas_proximas if c['estado'].lower() in ['confirmada', 'confirmed']])
        total_citas = len(citas_proximas)
        proxima_cita = citas_proximas[0] if citas_proximas else None

        # Obtener información del usuario
        user_ref = db.collection('users').document(user_obj.id).get()
        info_user = user_ref.to_dict()
        
        info_userData = {
            'first_name': info_user.get('first_name', ''),
            'last_name': info_user.get('last_name', ''),
            'email': info_user.get('email', ''),
            'phone': info_user.get('phone', ''),
            'allergies': info_user.get('allergies', []),
            'medical_notes': info_user.get('medical_notes', ''),
            'birthdate': info_user.get('birthdate', ''),
            'gender': info_user.get('gender', '')
        }

        return render_template('patient/inicio_paciente.html', 
                            user=user_obj, 
                            citas=citas_proximas,
                            citas_proximas=citas_proximas,
                            citas_canceladas=citas_canceladas,
                            proxima_cita=proxima_cita,
                            citas_pendientes=citas_pendientes,
                            citas_confirmadas=citas_confirmadas,
                            total_citas=total_citas,
                            info_user=info_userData)

    except Exception as e:
        current_app.logger.error(f"❌ Error obteniendo citas: {str(e)}")
        import traceback
        current_app.logger.error(traceback.format_exc())
        flash('Error al cargar las citas', 'danger')
        
        return render_template('patient/inicio_paciente.html', 
                            user=user_obj, 
                            citas=[],
                            citas_proximas=[],
                            citas_canceladas=[],
                            proxima_cita=None,
                            citas_pendientes=0,
                            citas_confirmadas=0,
                            total_citas=0,
                            info_user={})

@main.route('/doctor/dashboard')
@no_cache
@login_required
def doctor_dashboard():
    """Dashboard específico para doctores"""
    if current_user.role != 'doctor':
        return redirect(url_for('main.patient_dashboard'))
    
    user_obj = current_user
    db = get_db()
    
    try:
        # Obtener información del doctor
        doctor_ref = db.collection('users').document(user_obj.id).get()
        doctor_data = doctor_ref.to_dict()
        
        # Fechas importantes
        hoy = datetime.now().strftime('%Y-%m-%d')
        ahora = datetime.now()
        
        fecha_futura_obj = ahora + timedelta(days=7)
        fecha_futura = fecha_futura_obj.strftime('%Y-%m-%d')
        
        # CONSULTA
        todas_citas_ref = db.collection('citas') \
            .where('doctor_id', '==', user_obj.id) \
            .get()
        
        # Procesar TODAS las citas en Python
        citas_hoy = []
        citas_proximas = []
        
        # Contadores INICIALIZADOS
        total_citas = 0
        citas_pendientes = 0
        citas_confirmadas = 0
        citas_canceladas = 0
        citas_completadas = 0  # Agregar este contador si lo necesitas
        
        for cita in todas_citas_ref:
            cita_data = cita.to_dict()
            fecha_cita = cita_data.get('fecha', '')
            estado = cita_data.get('estado', '').lower()
            
            # Normalizar el estado para comparaciones precisas
            estado_normalizado = estado.strip()
            
            # Obtener información del paciente
            paciente_id = cita_data.get('paciente_id')
            paciente_nombre = "Paciente no encontrado"
            
            if paciente_id:
                try:
                    paciente_ref = db.collection('users').document(paciente_id).get()
                    if paciente_ref.exists:
                        p_data = paciente_ref.to_dict()
                        paciente_nombre = f"{p_data.get('first_name', '')} {p_data.get('last_name', '')}".strip()
                except Exception:
                    pass
            
            # Crear objeto de cita
            cita_obj = {
                'id': cita.id,
                'fecha': fecha_cita,
                'hora': cita_data.get('hora', ''),
                'paciente': paciente_nombre,
                'motivo': cita_data.get('motivo', 'No especificado'),
                'estado': estado,
                'notas': cita_data.get('notas', '')
            }
            
            # Contar estadísticas - USAR COMPARACIONES EXACTAS O MÁS PRECISAS
            total_citas += 1
            
            # Verificar qué estados existen realmente en tu base de datos
            # Depuración temporal:
            print(f"Cita ID: {cita.id}, Estado: '{estado}'")
            
            if estado_normalizado == 'pendiente':
                citas_pendientes += 1
            elif estado_normalizado == 'confirmada':
                citas_confirmadas += 1
            elif estado_normalizado == 'cancelada':
                citas_canceladas += 1
            elif estado_normalizado == 'completada':
                citas_completadas += 1
            elif 'pendiente' in estado_normalizado:
                citas_pendientes += 1
            elif 'confirmada' in estado_normalizado:
                citas_confirmadas += 1
            elif 'cancelada' in estado_normalizado:
                citas_canceladas += 1
            elif 'completada' in estado_normalizado:
                citas_completadas += 1
            
            # Citas de hoy
            if fecha_cita == hoy:
                citas_hoy.append(cita_obj)
            
            # Citas próximas (próximos 7 días)
            if hoy <= fecha_cita <= fecha_futura:
                citas_proximas.append(cita_obj)
        
        print(f"RESUMEN - Pendientes: {citas_pendientes}, Confirmadas: {citas_confirmadas}, Canceladas: {citas_canceladas}, Completadas: {citas_completadas}")
        
        # Ordenar en Python (no en Firestore)
        citas_hoy.sort(key=lambda x: x['hora'])
        citas_proximas.sort(key=lambda x: (x['fecha'], x['hora']))
        citas_proximas = citas_proximas[:10]  # Limitar a 10
        
        # Información del doctor
        doctor_info = {
            'first_name': doctor_data.get('first_name', ''),
            'last_name': doctor_data.get('last_name', ''),
            'email': doctor_data.get('email', ''),
            'phone': doctor_data.get('phone', ''),
            'availability': doctor_data.get('availability', {})
        }
        
        # Calcular estadísticas para las tarjetas
        citas_programadas_total = citas_pendientes + citas_confirmadas
        
        return render_template('doctor/inicio_doctor.html',
                            user=user_obj,
                            doctor_info=doctor_info,
                            citas_hoy=citas_hoy,
                            citas_proximas=citas_proximas,
                            total_citas=total_citas,
                            citas_pendientes=citas_pendientes,
                            citas_confirmadas=citas_confirmadas,
                            citas_canceladas=citas_canceladas,
                            citas_completadas=citas_completadas,  # Si la necesitas
                            estadisticas={
                                'citas_hoy': len(citas_hoy),
                                'citas_programadas_total': citas_programadas_total,
                                'citas_atendidas_semana': citas_completadas,  # O ajusta según tu lógica
                                'citas_canceladas_total': citas_canceladas,  # Total de canceladas
                                'ingresos_semana': 0,  # Calcula esto si tienes precios
                                'promedio_por_cita': 0  # Calcula esto si tienes precios
                            })
    
    except Exception as e:
        current_app.logger.error(f"Error en doctor dashboard: {str(e)}")
        flash('Error al cargar el dashboard', 'danger')
        return render_template('doctor/inicio_doctor.html',
                            user=user_obj,
                            doctor_info={},
                            citas_hoy=[],
                            citas_proximas=[],
                            total_citas=0,
                            citas_pendientes=0,
                            citas_confirmadas=0,
                            citas_canceladas=0,
                            citas_completadas=0,
                            estadisticas={
                                'citas_hoy': 0,
                                'citas_programadas_total': 0,
                                'citas_atendidas_semana': 0,
                                'citas_canceladas_total': 0,
                                'ingresos_semana': 0,
                                'promedio_por_cita': 0
                            })

@main.route('/doctor/citas-semana', methods=['GET'])
@no_cache
@login_required
def citas_semana():
    """Obtener citas para una semana específica"""
    if current_user.role != 'doctor':
        return jsonify({'error': 'Acceso no autorizado'}), 403
    
    try:
        start_date = request.args.get('start')
        end_date = request.args.get('end')
        
        if not start_date or not end_date:
            return jsonify({'error': 'Fechas requeridas'}), 400
        
        db = get_db()
        
        # 🔥 CONSULTA SIMPLIFICADA: Solo 1 where, sin order_by
        todas_citas_ref = db.collection('citas') \
            .where('doctor_id', '==', current_user.id) \
            .get()
        
        citas_por_dia = {}
        
        for cita in todas_citas_ref:
            cita_data = cita.to_dict()
            fecha_cita = cita_data.get('fecha', '')
            
            # Filtrar por rango de fechas EN PYTHON (no en Firestore)
            if start_date <= fecha_cita <= end_date:
                # Obtener nombre del paciente
                paciente_id = cita_data.get('paciente_id')
                paciente_nombre = "Paciente no encontrado"
                
                if paciente_id:
                    try:
                        paciente_ref = db.collection('users').document(paciente_id).get()
                        if paciente_ref.exists:
                            p_data = paciente_ref.to_dict()
                            paciente_nombre = f"{p_data.get('first_name', '')} {p_data.get('last_name', '')}".strip()
                    except Exception:
                        pass
                
                if fecha_cita not in citas_por_dia:
                    citas_por_dia[fecha_cita] = []
                
                citas_por_dia[fecha_cita].append({
                    'id': cita.id,
                    'fecha': fecha_cita,
                    'hora': cita_data.get('hora', ''),
                    'paciente_nombre': paciente_nombre,
                    'paciente': paciente_nombre,  # Para compatibilidad
                    'motivo': cita_data.get('motivo', 'No especificado'),
                    'estado': cita_data.get('estado', 'pendiente'),
                    'notas': cita_data.get('notas', '')
                })
        
        # 🔥 ORDENAR EN PYTHON, no en Firestore
        for fecha in citas_por_dia:
            citas_por_dia[fecha].sort(key=lambda x: x['hora'])
        
        return jsonify({
            'success': True,
            'appointments': citas_por_dia
        })
        
    except Exception as e:
        current_app.logger.error(f"Error obteniendo citas semana: {str(e)}", exc_info=True)
        return jsonify({'error': 'Error interno del servidor'}), 500


@main.route('/doctor/citas-dia', methods=['GET'])
@no_cache
@login_required
def citas_dia():
    """Obtener citas para un día específico"""
    if current_user.role != 'doctor':
        return jsonify({'error': 'Acceso no autorizado'}), 403
    
    try:
        date = request.args.get('date')
        
        if not date:
            return jsonify({'error': 'Fecha requerida'}), 400
        
        db = get_db()
        
        # 🔥 CONSULTA SIMPLIFICADA: Solo 1 where, sin order_by
        todas_citas_ref = db.collection('citas') \
            .where('doctor_id', '==', current_user.id) \
            .get()
        
        citas_lista = []
        
        for cita in todas_citas_ref:
            cita_data = cita.to_dict()
            fecha_cita = cita_data.get('fecha', '')
            
            # Filtrar por fecha EN PYTHON (no en Firestore)
            if fecha_cita == date:
                # Obtener nombre del paciente
                paciente_id = cita_data.get('paciente_id')
                paciente_nombre = "Paciente no encontrado"
                
                if paciente_id:
                    try:
                        paciente_ref = db.collection('users').document(paciente_id).get()
                        if paciente_ref.exists:
                            p_data = paciente_ref.to_dict()
                            paciente_nombre = f"{p_data.get('first_name', '')} {p_data.get('last_name', '')}".strip()
                    except Exception:
                        pass
                
                citas_lista.append({
                    'id': cita.id,
                    'fecha': fecha_cita,
                    'hora': cita_data.get('hora', ''),
                    'paciente_nombre': paciente_nombre,
                    'paciente': paciente_nombre,  # Para compatibilidad
                    'motivo': cita_data.get('motivo', 'No especificado'),
                    'estado': cita_data.get('estado', 'pendiente'),
                    'notas': cita_data.get('notas', '')
                })
        
        # 🔥 ORDENAR EN PYTHON, no en Firestore
        citas_lista.sort(key=lambda x: x['hora'])
        
        return jsonify({
            'success': True,
            'appointments': citas_lista
        })
        
    except Exception as e:
        current_app.logger.error(f"Error obteniendo citas día: {str(e)}", exc_info=True)
        return jsonify({'error': 'Error interno del servidor'}), 500

@main.route('/doctor/pacientes')
@no_cache
@login_required
def listado_pacientes():
    """Endpoint para mostrar el listado de pacientes del doctor"""
    if current_user.role != 'doctor':
        flash('Acceso no autorizado', 'danger')
        return redirect(url_for('main.patient_dashboard'))
    
    db = get_db()
    
    try:
        # Obtener todas las citas del doctor
        citas_ref = db.collection('citas') \
            .where('doctor_id', '==', current_user.id) \
            .stream()
        
        # Usar un diccionario para evitar pacientes duplicados
        pacientes_dict = {}
        
        for cita in citas_ref:
            cita_data = cita.to_dict()
            paciente_id = cita_data.get('paciente_id')
            
            # Solo procesar si hay un paciente_id válido
            if paciente_id and paciente_id not in pacientes_dict:
                try:
                    # Obtener información del paciente
                    paciente_ref = db.collection('users').document(paciente_id).get()
                    
                    if paciente_ref.exists:
                        paciente_data = paciente_ref.to_dict()
                        
                        # Obtener todas las citas de este paciente con este doctor
                        citas_paciente_ref = db.collection('citas') \
                            .where('doctor_id', '==', current_user.id) \
                            .where('paciente_id', '==', paciente_id) \
                            .stream()
                        
                        citas_paciente = []
                        for cita_paciente in citas_paciente_ref:
                            cita_paciente_data = cita_paciente.to_dict()
                            citas_paciente.append({
                                'id': cita_paciente.id,
                                'fecha': cita_paciente_data.get('fecha', ''),
                                'hora': cita_paciente_data.get('hora', ''),
                                'motivo': cita_paciente_data.get('motivo', 'No especificado'),
                                'estado': cita_paciente_data.get('estado', 'pendiente'),
                                'notas': cita_paciente_data.get('notas', ''),
                                'created_at': cita_paciente_data.get('creado_en', ''),
                                'fecha_cancelacion': cita_paciente_data.get('fecha_cancelacion', '')
                            })
                        
                        # Calcular edad si tenemos la fecha de nacimiento
                        edad = None
                        birthdate = paciente_data.get('birthdate')
                        if birthdate:
                            try:
                                # Asegurarse de que birthdate es un string en formato fecha
                                if isinstance(birthdate, str):
                                    fecha_nac = datetime.strptime(birthdate, '%Y-%m-%d')
                                elif hasattr(birthdate, 'year'):  # Si es un objeto datetime
                                    fecha_nac = birthdate
                                else:
                                    fecha_nac = None
                                
                                if fecha_nac:
                                    hoy = datetime.now()
                                    edad = hoy.year - fecha_nac.year
                                    if (hoy.month, hoy.day) < (fecha_nac.month, fecha_nac.day):
                                        edad -= 1
                            except Exception as e:
                                current_app.logger.error(f"Error calculando edad: {str(e)}")
                                edad = None
                        
                        # Agregar paciente al diccionario
                        pacientes_dict[paciente_id] = {
                            'id': paciente_id,
                            'first_name': paciente_data.get('first_name', ''),
                            'last_name': paciente_data.get('last_name', ''),
                            'phone': paciente_data.get('phone', ''),
                            'email': paciente_data.get('email', ''),
                            'birthdate': birthdate,
                            'age': edad,
                            'gender': paciente_data.get('gender', ''),
                            'allergies': paciente_data.get('allergies', []),
                            'medical_notes': paciente_data.get('medical_notes', ''),
                            'total_appointments': len(citas_paciente),
                            'appointments': sorted(citas_paciente, 
                                                  key=lambda x: (x.get('fecha', ''), x.get('hora', '')),
                                                  reverse=True)
                        }
                        
                except Exception as e:
                    current_app.logger.error(f"Error obteniendo datos del paciente {paciente_id}: {str(e)}")
                    continue
        
        # Convertir diccionario a lista
        pacientes_lista = list(pacientes_dict.values())
        
        # Ordenar por nombre por defecto
        pacientes_lista.sort(key=lambda x: f"{x.get('first_name', '')} {x.get('last_name', '')}".lower())
        
        # Obtener información del doctor
        doctor_ref = db.collection('users').document(current_user.id).get()
        doctor_data = doctor_ref.to_dict() if doctor_ref.exists else {}
        
        return render_template('doctor/listado_pacientes.html',
                            pacientes=pacientes_lista,
                            doctor_name=f"{doctor_data.get('first_name', '')} {doctor_data.get('last_name', '')}",
                            total_pacientes=len(pacientes_lista))
        
    except Exception as e:
        current_app.logger.error(f"Error obteniendo listado de pacientes: {str(e)}", exc_info=True)
        flash('Error al cargar el listado de pacientes', 'danger')
        return render_template('doctor/listado_pacientes.html',
                            pacientes=[],
                            doctor_name="Doctor",
                            total_pacientes=0)

@main.route('/agendar_cita', methods=['GET', 'POST'])
@no_cache
@login_required
def agendar_cita():
    db = get_db()
    print(f"Usuario actual: {current_user.id}, Rol: {current_user.role}")
        
    if request.method == 'GET':
        # ============================================
        # ⭐ NUEVO: Obtener tratamientos del consultorio
        # ============================================
        tratamientos_disponibles = []
        
        try:
            # Para pacientes: obtener tratamientos del doctor seleccionado (si hay)
            if current_user.role == 'patient':
                # Intentar obtener doctor de la URL o session
                doctor_id = request.args.get('doctor_id')
                
                # Cargar lista de doctores
                doctores_ref = db.collection('users').where(filter=FieldFilter('role', '==', 'doctor'))
                doctores = []
                
                for doc in doctores_ref.stream():
                    doctor_data = doc.to_dict()
                    
                    first_name = doctor_data.get('first_name', '')
                    last_name = doctor_data.get('last_name', '')
                    
                    doctores.append({
                        'id': doc.id,
                        'first_name': first_name,
                        'last_name': last_name,
                        'availability': doctor_data.get('availability', {})
                    })
                
                print(f"✅ Total doctores encontrados: {len(doctores)}")
                
                # Obtener tratamientos del primer doctor (o del doctor seleccionado)
                if doctores:
                    target_doctor_id = doctor_id or doctores[0]['id'] if doctores else None
                    
                    if target_doctor_id:
                        tratamientos_ref = db.collection('consultorios')\
                            .document(target_doctor_id)\
                            .collection('tratamientos')\
                            .where('activo', '==', True)\
                            .get()
                        
                        for tratamiento in tratamientos_ref:
                            tratamiento_data = tratamiento.to_dict()
                            tratamientos_disponibles.append({
                                'id': tratamiento.id,
                                'nombre': tratamiento_data.get('nombre', ''),
                                'precio': tratamiento_data.get('precio', ''),
                                'descripcion': tratamiento_data.get('descripcion', ''),
                                'duracion': tratamiento_data.get('duracion', '')
                            })
                
                current_date = datetime.now()
                return render_template('patient/agendar_cita.html', 
                                     doctores=doctores,
                                     tratamientos=tratamientos_disponibles,  # ⭐ NUEVO
                                     current_user=current_user,
                                     current_month=current_date.strftime('%B'),
                                     current_year=current_date.year)
                
            # Para doctores: obtener tratamientos de SU consultorio
            elif current_user.role == 'doctor':
                # Cargar lista de pacientes
                pacientes_ref = db.collection('users').where(filter=FieldFilter('role', '==', 'patient'))
                pacientes = []
                for doc in pacientes_ref.stream():
                    paciente_data = doc.to_dict()
                    first_name = paciente_data.get('first_name', '')
                    last_name = paciente_data.get('last_name', '')
                    
                    pacientes.append({
                        'id': doc.id,
                        'first_name': first_name,
                        'last_name': last_name,
                        'email': paciente_data.get('email', '')
                    })
                
                # Obtener tratamientos del consultorio del doctor actual
                tratamientos_ref = db.collection('consultorios')\
                    .document(current_user.id)\
                    .collection('tratamientos')\
                    .where('activo', '==', True)\
                    .get()
                
                for tratamiento in tratamientos_ref:
                    tratamiento_data = tratamiento.to_dict()
                    tratamientos_disponibles.append({
                        'id': tratamiento.id,
                        'nombre': tratamiento_data.get('nombre', ''),
                        'precio': tratamiento_data.get('precio', ''),
                        'descripcion': tratamiento_data.get('descripcion', ''),
                        'duracion': tratamiento_data.get('duracion', '')
                    })
                
                current_date = datetime.now()
                return render_template('doctor/agendar_cita.html', 
                                    pacientes=pacientes,
                                    tratamientos=tratamientos_disponibles,  # ⭐ NUEVO
                                    current_user=current_user,
                                    current_month=current_date.strftime('%B'),
                                    current_year=current_date.year)
                
        except Exception as e:
            current_app.logger.error(f"Error en agendar_cita: {str(e)}", exc_info=True)
            flash('Error al cargar la información', 'danger')
            return redirect(url_for('main.dashboard'))
    
    if request.method == 'POST':
        # POST: Procesar el formulario de cita para ambos roles
        try:
            data = request.get_json() if request.is_json else request.form

            print("Datos recibidos:", data)
            
            # Lógica para determinar IDs según el rol
            if current_user.role == 'doctor':
                # Doctor agendando: SIEMPRE para sí mismo como doctor
                doctor_id = current_user.id  # Siempre el doctor actual
                paciente_id = data.get('paciente_id')
                
                # Validar que se proporcione un paciente
                if not paciente_id:
                    msg = 'Debe seleccionar un paciente'
                    if request.is_json:
                        return jsonify({'success': False, 'error': msg}), 400
                    flash(msg, 'danger')
                    return redirect(url_for('main.agendar_cita'))
                    
            else:  # patient
                # Paciente agendando: siempre para un doctor específico
                doctor_id = data.get('doctor_id')
                paciente_id = current_user.id

            fecha_str = data.get('fecha')
            hora_str = data.get('hora')
            motivo = data.get('motivo')
            notas = data.get('notas', '')

            # Validación básica
            if not all([doctor_id, paciente_id, fecha_str, hora_str, motivo]):
                msg = 'Todos los campos requeridos deben estar completos'
                if request.is_json:
                    return jsonify({'success': False, 'error': msg}), 400
                flash(msg, 'danger')
                return redirect(url_for('main.agendar_cita'))

            # Procesamiento fecha/hora
            try:
                fecha = datetime.strptime(fecha_str, '%Y-%m-%d').date()
                hora = datetime.strptime(hora_str, '%H:%M').time()
                fecha_hora = datetime.combine(fecha, hora)
                
                # Convertir a UTC aware
                if fecha_hora.tzinfo is None:
                    fecha_hora_utc = fecha_hora.replace(tzinfo=timezone.utc)
                else:
                    fecha_hora_utc = fecha_hora.astimezone(timezone.utc)
                    
            except ValueError as e:
                msg = f'Formato de fecha/hora inválido: {str(e)}'
                if request.is_json:
                    return jsonify({'success': False, 'error': msg}), 400
                flash(msg, 'danger')
                return redirect(url_for('main.agendar_cita'))

            # Verificar que la cita no sea en el pasado
            if fecha_hora_utc < datetime.now(timezone.utc):
                msg = 'No se pueden agendar citas en fechas/horas pasadas'
                if request.is_json:
                    return jsonify({'success': False, 'error': msg}), 400
                flash(msg, 'danger')
                return redirect(url_for('main.agendar_cita'))

            # Verificar disponibilidad
            if not verificar_disponibilidad(db, doctor_id, fecha_hora_utc):
                msg = 'El doctor no está disponible en ese horario'
                if request.is_json:
                    return jsonify({'success': False, 'error': msg}), 400
                flash(msg, 'danger')
                return redirect(url_for('main.agendar_cita'))

            # Crear documento de cita con campos para recordatorios
            cita_data = {
                'doctor_id': doctor_id,
                'paciente_id': paciente_id,
                'fecha_hora': fecha_hora_utc,
                'fecha': fecha_hora_utc.strftime('%Y-%m-%d'),
                'hora': fecha_hora_utc.strftime('%H:%M'),
                'motivo': motivo,
                'notas': notas,
                'estado': 'confirmada',
                'creado_en': firestore.SERVER_TIMESTAMP,
                'creado_por': current_user.id,
                'rol_creador': current_user.role,
                # ⭐⭐ NUEVO: Campos para recordatorios automáticos
                'recordatorios_enviados': [],  # Lista de recordatorios enviados
                'recordatorio_1d_enviado': False,
                'recordatorio_7d_enviado': False,
                'fecha_envio_recordatorio_1d': None,
                'fecha_envio_recordatorio_7d': None,
                'recordatorios_cancelados': False,
                'recordatorios_programados': True
            }

            # Crear transacción
            transaction = db.transaction()

            @firestore.transactional
            def crear_cita_en_transaccion(transaction, cita_data):
                # Crear la cita en la colección principal
                nueva_cita_ref = db.collection('citas').document()
                transaction.set(nueva_cita_ref, cita_data)
                
                # Agregar a subcolección del paciente
                paciente_cita_ref = db.collection('users').document(paciente_id).collection('citas').document(nueva_cita_ref.id)
                transaction.set(paciente_cita_ref, cita_data)
                
                # Agregar a subcolección del doctor
                doctor_cita_ref = db.collection('users').document(doctor_id).collection('citas').document(nueva_cita_ref.id)
                transaction.set(doctor_cita_ref, cita_data)
                
                return nueva_cita_ref.id

            # Ejecutar transacción
            try:
                cita_id = crear_cita_en_transaccion(transaction, cita_data)
                
                # ⭐⭐⭐ MODIFICACIÓN CRÍTICA: PROGRAMAR RECORDATORIOS AUTOMÁTICOS
                try:
                    # 1. ENVIAR CONFIRMACIÓN INMEDIATA AL PACIENTE Y DOCTOR
                    print(f"🔧 [AGENDAR_CITA] Paso 1: Enviando correo de confirmación...")
                    enviar_correos_cita(db, cita_data)
                    print(f"✅ [AGENDAR_CITA] Correo de confirmación enviado")
                    
                    # 2. OBTENER DATOS DEL PACIENTE PARA LOS RECORDATORIOS
                    paciente_id = cita_data.get('paciente_id')
                    paciente_email = ''
                    paciente_nombre = ''
                    
                    if paciente_id:
                        try:
                            paciente_ref = db.collection('users').document(paciente_id).get()
                            if paciente_ref.exists:
                                paciente_data = paciente_ref.to_dict()
                                paciente_email = paciente_data.get('email', '')
                                paciente_nombre = f"{paciente_data.get('first_name', '')} {paciente_data.get('last_name', '')}".strip()
                        except Exception as e:
                            print(f"⚠️ Error obteniendo datos paciente: {e}")
                    
                    # 3. PROGRAMAR RECORDATORIOS AUTOMÁTICOS
                    print(f"🔧 [AGENDAR_CITA] Paso 2: Programando recordatorios automáticos...")
                    print(f"   • Cita ID: {cita_id}")
                    print(f"   • Paciente: {paciente_nombre}")
                    print(f"   • Email: {paciente_email}")
                    print(f"   • Fecha UTC: {fecha_hora_utc}")
                    
                    # Usar la nueva función que programa AMBOS recordatorios
                    resultado_recordatorios = programar_recordatorio_automatico(
                        cita_id=cita_id,
                        paciente_email=paciente_email,
                        paciente_nombre=paciente_nombre,
                        fecha_hora_utc=fecha_hora_utc
                    )
                    
                    print(f"✅ [AGENDAR_CITA] Resultado recordatorios: {resultado_recordatorios}")
                    
                    # 4. VERIFICAR QUE SE CREARON LOS JOBS
                    print(f"🔧 [AGENDAR_CITA] Paso 3: Verificando jobs en scheduler...")
                    from app import scheduler
                    jobs = scheduler.get_jobs()
                    print(f"   • Total jobs en scheduler: {len(jobs)}")
                    
                    cita_short = cita_id[:8] if len(cita_id) > 8 else cita_id
                    jobs_cita = [j for j in jobs if cita_short in j.id]

                    print(f"   • Cita ID completo: {cita_id}")
                    print(f"   • Cita ID corto (para búsqueda): {cita_short}")
                    print(f"   • Jobs para esta cita: {len(jobs_cita)}")
                    
                    for job in jobs_cita:
                        print(f"   • Job creado: {job.id}")
                        print(f"     Next run: {job.next_run_time}")
                    
                    if len(jobs_cita) > 0:
                        msg = '✅ Cita agendada exitosamente. Se enviarán recordatorios automáticos 7 días y 24 horas antes.'
                        print(f"✅ [AGENDAR_CITA] Cita {cita_id} agendada con {len(jobs_cita)} recordatorios programados")
                    else:
                        msg = '✅ Cita agendada exitosamente (pero NO se programaron recordatorios).'
                        print(f"⚠️ [AGENDAR_CITA] CITA AGENDADA PERO SIN RECORDATORIOS PROGRAMADOS")
                    
                except Exception as e:
                    print(f"❌ [AGENDAR_CITA] ERROR en notificaciones: {str(e)}")
                    import traceback
                    print(f"❌ [AGENDAR_CITA] Traceback completo:")
                    print(traceback.format_exc())
                    
                    msg = '✅ Cita agendada exitosamente (error en notificaciones de recordatorios).'
                    # No fallar la cita si hay error en notificaciones
                
                if request.is_json:
                    return jsonify({
                        'success': True,
                        'message': msg,
                        'cita_id': cita_id,
                        'recordatorios_programados': True
                    })
                
                flash(msg, 'success')
                
                # Redirigir según rol
                if current_user.role == 'patient':
                    return redirect(url_for('main.dashboard'))
                else:
                    return redirect(url_for('main.doctor_dashboard'))
                    
            except Exception as e:
                msg = f'❌ Error al crear la cita: {str(e)}'
                current_app.logger.error(f"❌ Error creando cita: {str(e)}", exc_info=True)
                
                # ⭐ INTENTAR CANCELAR RECORDATORIOS SI SE CREÓ PERO FALLÓ
                try:
                    if 'cita_id' in locals():
                        cancelar_recordatorios_programados(cita_id)
                except:
                    pass
                    
                if request.is_json:
                    return jsonify({'success': False, 'error': msg}), 500
                flash(msg, 'danger')
                return redirect(url_for('main.agendar_cita'))

        except Exception as e:
            current_app.logger.error(f"❌ Error al procesar cita: {str(e)}", exc_info=True)
            msg = '❌ Error interno al agendar cita'
            if request.is_json:
                return jsonify({'success': False, 'error': msg}), 500
            flash(msg, 'danger')
            return redirect(url_for('main.agendar_cita'))

def verificar_disponibilidad(db, doctor_id, fecha_hora_recibida):
    """
    Verifica si un doctor está disponible para una cita en una fecha/hora específica,
    trabajando todo en UTC y sin considerar zonas horarias del doctor.

    Args:
        db: Instancia de la base de datos Firestore.
        doctor_id (str): ID del doctor.
        fecha_hora_recibida: Objeto datetime (o string ISO parseable) que se asume es UTC.

    Returns:
        bool: True si está disponible, False en caso contrario.
    """
    try:
        # --- 1. Asegurar que fecha_hora_utc sea un datetime aware en UTC ---
        if isinstance(fecha_hora_recibida, str):
            try:
                # fromisoformat() maneja el 'Z' correctamente para crear un datetime aware en UTC
                fecha_hora_utc = datetime.fromisoformat(fecha_hora_recibida.replace('Z', '+00:00'))
                # Si por alguna razón el parseo resulta en un datetime ingenuo, lo convertimos a UTC
                if fecha_hora_utc.tzinfo is None:
                   current_app.logger.warning("fecha_hora_recibida era string y resultó en datetime ingenuo. Asumiendo UTC.")
                   fecha_hora_utc = fecha_hora_utc.replace(tzinfo=timezone.utc)
            except ValueError:
                current_app.logger.error(f"Formato de fecha_hora inválido: {fecha_hora_recibida}")
                return False
        elif isinstance(fecha_hora_recibida, datetime):
            # Si ya es un datetime, asegurar que sea aware y en UTC
            if fecha_hora_recibida.tzinfo is None:
                current_app.logger.warning("fecha_hora_recibida es datetime ingenuo. Asumiendo UTC.")
                fecha_hora_utc = fecha_hora_recibida.replace(tzinfo=timezone.utc)
            else:
                # Si ya es aware, lo convertimos a UTC para consistencia
                fecha_hora_utc = fecha_hora_recibida.astimezone(timezone.utc)
        else:
            current_app.logger.error(f"Tipo de fecha_hora_recibida no soportado: {type(fecha_hora_recibida)}")
            return False
            
        # --- 2. Obtener datos del doctor ---
        doctor_ref = db.collection('users').document(doctor_id)
        doctor_doc = doctor_ref.get()
        if not doctor_doc.exists:
            current_app.logger.debug(f"Doctor no encontrado: {doctor_id}")
            return False

        doctor_data = doctor_doc.to_dict()
        availability = doctor_data.get('availability', {})
        
        # --- 3. Determinar el día de la semana EN UTC ---
        # strftime('%A') devolverá el nombre del día según el locale del servidor.
        # Para consistencia y evitar dependencias de locale, mapearemos los días en inglés.
        dia_semana_detectado_ingles = fecha_hora_utc.strftime('%A').lower() 

        # Mapeo de días (ASUME QUE LAS CLAVES EN FIREBASE SON LOS DÍAS EN ESPAÑOL)
        dias_mapping = {
            'monday': 'lunes', 'tuesday': 'martes', 'wednesday': 'miércoles',
            'thursday': 'jueves', 'friday': 'viernes', 'saturday': 'sábado',
            'sunday': 'domingo'
        }
        # Convertimos el día detectado (en inglés) a la representación esperada en Firestore (español)
        dia_semana_espanol_esperado = dias_mapping.get(dia_semana_detectado_ingles, '') 

        clave_a_buscar_en_fs = None
        
        if dia_semana_espanol_esperado: # Solo procedemos si obtuvimos un día válido
            try:
                # Buscamos en las claves de Firestore si alguna coincide con el día español esperado, normalizando ambas.
                for k_fs in availability.keys():
                    if normalize_text(k_fs) == normalize_text(dia_semana_espanol_esperado):
                        clave_a_buscar_en_fs = k_fs # Guardamos la CLAVE EXACTA de Firestore
                        current_app.logger.debug(f"Conexión de días encontrada (Modo UTC): Clave FS '{k_fs}' (norm: '{normalize_text(k_fs)}') vs Día ES ESPERADO '{dia_semana_espanol_esperado}' (norm: '{normalize_text(dia_semana_espanol_esperado)}')")
                        break
            except Exception as e:
                current_app.logger.warning(f"Error al buscar disponibilidad para el día '{dia_semana_espanol_esperado}' en modo UTC: {e}")

        # Si no encontramos una clave de disponibilidad que coincida con el día actual en UTC
        if not clave_a_buscar_en_fs:
            current_app.logger.debug(f"Doctor {doctor_id} no tiene disponibilidad configurada para el día '{dia_semana_espanol_esperado}' (normalizado: '{normalize_text(dia_semana_espanol_esperado)}'). Claves actuales: {list(availability.keys())}")
            return False

        # Obtenemos la información de disponibilidad para el día encontrado
        disponibilidad_dia = availability[clave_a_buscar_en_fs] 

        # --- 4. Verificar el rango de horas (interpretado como UTC) ---
        # Usamos la hora de la fecha_hora_utc
        hora_cita_utc = fecha_hora_utc.time()
        
        # Las horas 'start' y 'end' en Firestore se interpretan como UTC
        hora_inicio_utc = datetime.strptime(disponibilidad_dia['start'], '%H:%M').time()
        hora_fin_utc = datetime.strptime(disponibilidad_dia['end'], '%H:%M').time()
        
        # Comprobación: la hora de la cita_utc debe estar DENTRO del rango [inicio_utc, fin_utc)
        if not (hora_inicio_utc <= hora_cita_utc < hora_fin_utc):
            current_app.logger.debug(f"La hora de la cita UTC {hora_cita_utc} está fuera del rango de disponibilidad UTC del doctor ({hora_inicio_utc} - {hora_fin_utc}) para el día '{dia_semana_espanol_esperado}'.")
            return False

        # --- 5. Verificar solapamiento con citas existentes (todas en UTC) ---
        citas_ref = db.collection('citas')
        # Para filtrar citas existentes, usamos la FECHA de fecha_hora_utc
        fecha_str_utc = fecha_hora_utc.strftime('%Y-%m-%d') 
        
        # OPTIMIZACIÓN: Filtramos las citas por doctor Y por la FECHA UTC
        citas_query_stream = citas_ref \
            .where(filter=FieldFilter('doctor_id', '==', doctor_id)) \
            .where(filter=FieldFilter('fecha', '==', fecha_str_utc)) \
            .stream() 

        # Convertir el stream a lista para poder iterar múltiples veces
        citas_existentes = list(citas_query_stream)

        # Calculamos el rango de la NUEVA cita usando la fecha_hora_utc
        nueva_inicio_utc = fecha_hora_utc
        nueva_fin_utc = fecha_hora_utc + timedelta(hours=1) # Asume slot fijo de 1 hora

        for cita_doc in citas_existentes:
            cita_data = cita_doc.to_dict()
            
            # ✅ CORRECCIÓN: Solo saltar citas canceladas, no retornar False
            if cita_data.get('estado', '').lower() == 'cancelada':
                continue  # Saltar esta cita y continuar con la siguiente
                
            cita_inicio_obj = cita_data.get('fecha_hora')
            
            if not isinstance(cita_inicio_obj, datetime):
                continue  # Ignora citas sin fecha_hora válida

            # Asegurarse de que las citas existentes también sean aware en UTC
            if cita_inicio_obj.tzinfo is None:
                current_app.logger.warning(f"Cita existente con fecha_hora ingenua para doctor {doctor_id}. Asumiendo UTC para comparación.")
                cita_inicio_obj_utc = cita_inicio_obj.replace(tzinfo=timezone.utc)
            else:
                cita_inicio_obj_utc = cita_inicio_obj.astimezone(timezone.utc)
            
            cita_fin_obj_utc = cita_inicio_obj_utc + timedelta(hours=1)

            # Lógica de solapamiento: [nueva_inicio_utc, nueva_fin_utc) vs [cita_inicio_obj_utc, cita_fin_obj_utc)
            if nueva_inicio_utc < cita_fin_obj_utc and nueva_fin_utc > cita_inicio_obj_utc:
                current_app.logger.debug(f"Solapamiento detectado con cita existente (UTC) para el doctor {doctor_id}. Cita existente: {cita_inicio_obj_utc} para {cita_fin_obj_utc}. Nueva cita: {nueva_inicio_utc} para {nueva_fin_utc}.")
                return False  # Hay solapamiento

        # --- 6. Si superó todas las validaciones ---
        return True  # Todo OK, doctor disponible

    except Exception as e:
        current_app.logger.error(f"Error general en verificar_disponibilidad (Modo UTC): {str(e)}", exc_info=True)
        return False

@main.route('/confirmar-cita/<cita_id>', methods=['POST'])
@login_required
def confirmar_cita(cita_id):
    """Confirmar una cita"""
    user_obj = current_user
    db = get_db()
    
    try:
        # Referencia a la cita
        cita_ref = db.collection('users')\
            .document(user_obj.id)\
            .collection('citas')\
            .document(cita_id)
        
        # Verificar que la cita existe
        cita = cita_ref.get()
        if not cita.exists:
            return jsonify({
                'success': False,
                'message': 'La cita no existe'
            }), 404
        
        # Actualizar el estado a confirmado
        cita_ref.update({
            'estado': 'confirmed',
            'fecha_confirmacion': datetime.now().isoformat()
        })
        
        current_app.logger.info(f"Cita {cita_id} confirmada por usuario {user_obj.id}")
        
        return jsonify({
            'success': True,
            'message': 'Cita confirmada correctamente'
        }), 200
        
    except Exception as e:
        current_app.logger.error(f"Error al confirmar cita: {str(e)}")
        return jsonify({
            'success': False,
            'message': 'Error al confirmar la cita'
        }), 500


@main.route('/cancelar-cita/<cita_id>', methods=['POST'])
@login_required
def cancelar_cita(cita_id):
    db = get_db()
    
    try:
        # Obtener el motivo de cancelación
        data = request.get_json()
        motivo_cancelacion = data.get('motivo', '') if data else ''
        
        print(f"🔍 Cancelando cita {cita_id} para usuario {current_user.id}")
        
        # Buscar la cita en la colección principal
        cita_ref = db.collection('citas').document(cita_id)
        cita = cita_ref.get()
        
        if not cita.exists:
            print(f"❌ Cita {cita_id} no encontrada")
            return jsonify({
                'success': False,
                'message': 'La cita no existe'
            }), 404
        
        cita_data = cita.to_dict()
        
        # Determinar si es paciente o doctor
        es_paciente = str(current_user.id) == str(cita_data.get('paciente_id'))
        es_doctor = str(current_user.id) == str(cita_data.get('doctor_id'))
        
        if not (es_paciente or es_doctor):
            print(f"⚠️ Usuario {current_user.id} no autorizado para cancelar cita {cita_id}")
            return jsonify({
                'success': False,
                'message': 'No tienes permiso para cancelar esta cita'
            }), 403
        
        # Verificar que la cita no esté ya cancelada
        if cita_data.get('estado') in ['cancelada', 'canceled']:
            print(f"ℹ️ Cita {cita_id} ya está cancelada")
            return jsonify({
                'success': False,
                'message': 'La cita ya está cancelada'
            }), 400
        
        # ⭐ NUEVO: CANCELAR RECORDATORIOS PROGRAMADOS ANTES DE ACTUALIZAR
        try:
            cancelados = cancelar_recordatorios_programados(cita_id)
            print(f"✅ {cancelados} recordatorios cancelados para cita {cita_id}")
        except Exception as e:
            print(f"⚠️ Error cancelando recordatorios: {str(e)}")
        
        # ⭐ NUEVO: ENVIAR NOTIFICACIÓN DE CANCELACIÓN
        try:
            enviar_correos_cancelacion(db, cita_data)
            print(f"✅ Notificación de cancelación enviada para cita {cita_id}")
        except Exception as e:
            print(f"⚠️ Error enviando notificación de cancelación: {str(e)}")
        
        # Datos de actualización
        update_data = {
            'estado': 'cancelada',
            'fecha_cancelacion': datetime.now().isoformat(),
            'motivo_cancelacion': motivo_cancelacion,
            'cancelada_por': 'paciente' if es_paciente else 'doctor',
            # ⭐ NUEVO: Actualizar recordatorios
            'recordatorios_cancelados': True,
            'recordatorios_cancelados_fecha': datetime.now(timezone.utc)
        }
        
        # Actualizar en la colección principal
        cita_ref.update(update_data)
        print(f"✅ Cita {cita_id} cancelada por {'paciente' if es_paciente else 'doctor'} {current_user.id}")
        
        # También actualizar en la subcolección del paciente si existe
        paciente_id = cita_data.get('paciente_id')
        if paciente_id:
            try:
                paciente_cita_ref = db.collection('users').document(paciente_id).collection('citas').document(cita_id)
                paciente_cita = paciente_cita_ref.get()
                
                if paciente_cita.exists:
                    paciente_cita_ref.update(update_data)
                    print(f"✅ Actualizada en subcolección del paciente {paciente_id}")
            except Exception as e:
                print(f"⚠️ Error al actualizar en subcolección del paciente: {str(e)}")
        
        # Si es doctor, también actualizar en la subcolección del doctor si existe
        if es_doctor:
            doctor_id = cita_data.get('doctor_id')
            if doctor_id:
                try:
                    doctor_cita_ref = db.collection('users').document(doctor_id).collection('citas').document(cita_id)
                    doctor_cita = doctor_cita_ref.get()
                    
                    if doctor_cita.exists:
                        doctor_cita_ref.update(update_data)
                        print(f"✅ Actualizada en subcolección del doctor {doctor_id}")
                except Exception as e:
                    print(f"⚠️ Error al actualizar en subcolección del doctor: {str(e)}")
        
        return jsonify({
            'success': True,
            'message': 'Cita cancelada correctamente',
            'cita_id': cita_id,
            'cancelada_por': 'paciente' if es_paciente else 'doctor'
        }), 200
        
    except Exception as e:
        print(f"💥 Error: {str(e)}")
        import traceback
        print(f"📝 Traceback: {traceback.format_exc()}")
        return jsonify({
            'success': False,
            'message': f'Error al cancelar la cita: {str(e)}'
        }), 500


@main.route('/logout')
@login_required
def logout():
    """Cerrar sesión del usuario"""
    logout_user()
    flash('Has cerrado sesión correctamente', 'success')
    return redirect(url_for('main.login'))

@main.route("/edit-profile", methods=["POST"])
@no_cache
@login_required
def edit_profile():
    """
    Ruta para actualizar el perfil del usuario (doctor o paciente).
    Solo acepta solicitudes POST para procesar el formulario de edición.
    Actualiza la información en Firebase Authentication y Firestore.
    """
    db = get_db()
    
    try:
        # 1. Obtener los datos enviados desde el formulario (POST request)
        email = request.form.get("email")
        telefono = request.form.get("telefono")
        password = request.form.get("password")
        confirm_password = request.form.get("confirm_password")

        # 2. Validar campos obligatorios
        if not email or not telefono:
            # Si falta email o teléfono, devuelve un error 400 (Bad Request)
            return jsonify({
                "success": False,
                "message": "Email y teléfono son campos obligatorios"
            }), 400
        
        # 3. Validar contraseña si el usuario intentó cambiarla
        if password: # Solo valida si se proporcionó una nueva contraseña
            if password != confirm_password:
                # Las contraseñas no coinciden, devuelve un error
                return jsonify({
                    "success": False,
                    "message": "Las contraseñas no coinciden"
                }), 400
            
            if len(password) < 8:
                # La contraseña es demasiado corta, devuelve un error
                return jsonify({
                    "success": False,
                    "message": "La contraseña debe tener al menos 8 caracteres"
                }), 400
        
        # 4. Preparar los datos para actualizar en Firestore
        # 'phone' es el nombre del campo en Firestore para el teléfono
        update_data = {
            "email": email,
            "phone": telefono 
        }
        
        # 5. Preparar los datos para actualizar en Firebase Authentication
        # Firebase Auth maneja el email y la contraseña de autenticación
        auth_update_params = {"email": email}
        if password:
            auth_update_params["password"] = password # Si hay nueva contraseña, la incluye
        
        # Realizar la actualización en Firebase Authentication
        auth.update_user(current_user.id, **auth_update_params)
        
        # 6. Actualizar los datos del usuario en Firestore
        # Se obtiene la referencia al documento del usuario actual y se actualiza
        user_ref = db.collection("users").document(current_user.id)
        user_ref.update(update_data)
        
        # 7. Si todo fue exitoso, devuelve una respuesta JSON de éxito
        return jsonify({
            "success": True,
            "message": "Perfil actualizado exitosamente"
        })
    
    except Exception as e:
        # 8. Manejo de errores: Si ocurre alguna excepción, registra el error
        # y devuelve una respuesta JSON de fallo con un código 500 (Internal Server Error)
        current_app.logger.error(f"Error actualizando perfil: {str(e)}")
        return jsonify({
            "success": False,
            "message": "Error al actualizar el perfil"
        }), 500

@main.route('/api/available-times', methods=['GET'])
@no_cache
@login_required
def get_available_times():
    """
    Endpoint para obtener horarios disponibles basados en la disponibilidad del doctor y citas existentes
    """
    
    try:
        db = get_db()
        selected_date = request.args.get('selected_date')
        doctor_id = request.args.get('doctor_id')

        if not all([selected_date, doctor_id]):
            return jsonify({
                'success': False,
                'error': 'Fecha y doctor son requeridos'
            }), 400

        # Convertir fecha seleccionada a datetime
        selected_date = datetime.strptime(selected_date, '%Y-%m-%d')
        dia_semana = selected_date.strftime('%A').lower()
        
        # Mapear días en inglés a español
        dias_mapping = {
            'monday': 'lunes',
            'tuesday': 'martes',
            'wednesday': 'miércoles',
            'thursday': 'jueves',
            'friday': 'viernes',
            'saturday': 'sábado'
        }
        
        if dia_semana not in dias_mapping:
            # Si el día es domingo, no se considera en la disponibilidad
            if dia_semana == 'sunday':
                dia_semana = 'domingo'
                return jsonify({
                    'success': False,
                    'error': f'El doctor no atiende este día ({dia_semana})'
                }), 400
        
        dia_semana = dias_mapping[dia_semana]

        # 1. Obtener información del doctor y su disponibilidad
        doctor_ref = db.collection('users').document(doctor_id)
        doctor_doc = doctor_ref.get()
        
        if not doctor_doc.exists:
            return jsonify({
                'success': False,
                'error': 'Doctor no encontrado'
            }), 404

        doctor_data = doctor_doc.to_dict()
        #print("Datos completos del doctor:", doctor_data)
        #print("Día de la semana actual:", dia_semana)
        #print("Disponibilidad completa:", doctor_data.get('availability', {}))
        
        # Obtener la disponibilidad normalizada (convertir días con tilde a sin tilde)
        availability = doctor_data.get('availability', {})
        dias_normalizados = {
            'lunes': 'lunes',
            'martes': 'martes',
            'miercoles': 'miercoles',
            'jueves': 'jueves',
            'viernes': 'viernes',
            'sabado': 'sabado',
            'domingo': 'domingo'
        }
        
        # Intentar obtener la disponibilidad con diferentes variantes del día
        disponibilidad_dia = None
        dia_normalizado = dias_normalizados.get(dia_semana, dia_semana)
        
        for key in availability.keys():
            if key.lower().replace('á','a').replace('é','e').replace('í','i').replace('ó','o').replace('ú','u') == \
                dia_normalizado.lower().replace('á','a').replace('é','e').replace('í','i').replace('ó','o').replace('ú','u'):
                disponibilidad_dia = availability[key]
                break
        
        if not disponibilidad_dia:
            return jsonify({
                'success': False,
                'error': f'El doctor no atiende este día ({dia_semana})'
            }), 400

        # Validando la disponibilidad del día
        
            # Obtener citas existentes para esa fecha
        citas_ref = db.collection('citas')
        query = citas_ref.where(filter=FieldFilter('doctor_id', '==', doctor_id)) \
                       .where(filter=FieldFilter('fecha', '==', selected_date.strftime('%Y-%m-%d'))) \
                       .stream()

        # Lista para horas ocupadas normales
        horas_ocupadas = []
        # Lista para horas de citas canceladas
        horas_canceladas = []
        
        for cita in query:
            cita_data = cita.to_dict()
            if cita_data.get('estado', '').lower() == 'cancelada':
                horas_canceladas.append(cita_data.get('hora'))
            else:
                horas_ocupadas.append(cita_data.get('hora'))
        
        # Generar slots disponibles (incluyendo canceladas)
        hora_inicio = datetime.strptime(disponibilidad_dia['start'], '%H:%M')
        hora_fin = datetime.strptime(disponibilidad_dia['end'], '%H:%M')

        slots_disponibles = []
        slot_actual = hora_inicio
        
        while slot_actual < hora_fin:
            hora_str = slot_actual.strftime("%H:%M")
            
            # Incluir tanto horas disponibles como canceladas
            if hora_str not in horas_ocupadas:
                slots_disponibles.append(hora_str)
            
            slot_actual += timedelta(hours=1)
        
        # Devolver el mismo formato original (array de strings)
        return jsonify({
            'success': True,
            'available_times': slots_disponibles,
            'canceled_times': horas_canceladas,  # Nuevo campo
            'doctor_name': f"Dr. {doctor_data.get('first_name')} {doctor_data.get('last_name')}"
        })

    except Exception as e:
        current_app.logger.error(f"Error obteniendo horarios disponibles: {str(e)}")
        return jsonify({
            'success': False,
            'error': 'Error interno del servidor'
        }), 500

@main.route('/doctor/get_appointments', methods=['POST'])
@no_cache
@login_required
def get_doctor_appointments():
    """
    Obtiene citas del doctor desde ambas fuentes (colección principal y subcolecciones)
    eliminando duplicados basados en el ID de la cita.
    """
    try:
        db = get_db()
        
        if current_user.role != 'doctor':
            return jsonify({'error': 'Acceso no autorizado'}), 403

        data = request.get_json()
        if not data or 'date' not in data:
            return jsonify({'error': 'Fecha requerida'}), 400

        date_str = data['date']
        citas_unicas = {}  # Diccionario para evitar duplicados (id: cita)
        pacientes_cache = {}
        local_timezone = pytz.timezone('America/Mexico_City')

        # 1. Consultar colección principal 'citas'
        citas_doctor_query = db.collection('citas') \
            .where(filter=FieldFilter('doctor_id', '==', current_user.id)) \
            .where(filter=FieldFilter('fecha', '==', date_str)) \
            .stream()
        
        for cita_doc in citas_doctor_query:
            cita_data = cita_doc.to_dict()
            
            # Procesar datos del paciente
            paciente_id = cita_data.get('paciente_id')
            paciente_nombre = "Paciente no encontrado"
            
            if paciente_id and paciente_id not in pacientes_cache:
                try:
                    paciente_ref = db.collection('users').document(paciente_id).get()
                    if paciente_ref.exists:
                        p_data = paciente_ref.to_dict()
                        paciente_nombre = f"{p_data.get('first_name', '')} {p_data.get('last_name', '')}".strip()
                        pacientes_cache[paciente_id] = paciente_nombre
                except Exception as e:
                    current_app.logger.error(f"Error obteniendo paciente {paciente_id}: {str(e)}")
                    paciente_nombre = pacientes_cache.get(paciente_id, "Paciente no encontrado")

            # Agregar a diccionario de citas únicas
            citas_unicas[cita_doc.id] = {
                'id': cita_doc.id,
                'fecha': f"{cita_data.get('fecha')}T{cita_data.get('hora', '00:00')}",
                'hora': cita_data.get('hora', '00:00'),
                'paciente': pacientes_cache.get(paciente_id, paciente_nombre),
                'motivo': cita_data.get('motivo', 'No especificado'),
                'estado': cita_data.get('estado', 'pendiente'),
                'notas': cita_data.get('notas', ''),
                'origen': 'coleccion_principal'
            }

        # 2. Consultar subcolecciones de pacientes (solo si no existe en citas_unicas)
        patients_ref = db.collection('users') \
            .where(filter=FieldFilter('role', '==', 'patient')) \
            .stream()
        
        for patient_doc in patients_ref:
            patient_id = patient_doc.id
            patient_data = patient_doc.to_dict()
            patient_name = f"{patient_data.get('first_name', '')} {patient_data.get('last_name', '')}".strip()
            
            citas_paciente_query = db.collection('users').document(patient_id) \
                .collection('citas') \
                .where(filter=FieldFilter('doctor_id', '==', current_user.id)) \
                .where(filter=FieldFilter('fecha', '==', date_str)) \
                .stream()
            
            for cita_doc in citas_paciente_query:
                # Si ya existe en citas_unicas, omitir
                if cita_doc.id in citas_unicas:
                    continue
                
                cita_data = cita_doc.to_dict()
                
                citas_unicas[cita_doc.id] = {
                    'id': cita_doc.id,
                    'fecha': f"{cita_data.get('fecha')}T{cita_data.get('hora', '00:00')}",
                    'hora': cita_data.get('hora', '00:00'),
                    'paciente': patient_name,
                    'motivo': cita_data.get('motivo', 'No especificado'),
                    'estado': cita_data.get('estado', 'pendiente'),
                    'notas': cita_data.get('notas', ''),
                    'origen': 'subcoleccion_paciente'
                }

        # Convertir a lista y ordenar por hora
        lista_citas = sorted(citas_unicas.values(), key=lambda x: x['hora'])
        
        # Estadísticas
        total = len(lista_citas)
        canceladas = sum(1 for c in lista_citas if c['estado'] == 'cancelada')
        
        return jsonify({
            'success': True,
            'appointments': lista_citas,
            'metadata': {
                'total': total,
                'canceladas': canceladas,
                'pendientes': total - canceladas
            }
        })

    except Exception as e:
        current_app.logger.error(f"Error en get_doctor_appointments: {str(e)}", exc_info=True)
        return jsonify({
            'error': 'Error interno del servidor',
            'detalle': str(e)
        }), 500
      
@main.route('/api/doctor-availability/<doctor_id>', methods=['GET'])
@no_cache
def get_doctor_availability(doctor_id):
    """
    Endpoint para obtener la disponibilidad de un doctor específico
    """
    try:
        db = get_db()
        doctor_ref = db.collection('users').document(doctor_id)
        doctor_doc = doctor_ref.get()

        if not doctor_doc.exists:
            return jsonify({'success': False, 'error': 'Doctor no encontrado'}), 404

        doctor_data = doctor_doc.to_dict()
        availability = doctor_data.get('availability', {})

        return jsonify({
            'success': True,
            'availability': availability,
            'doctor_name': f"{doctor_data.get('first_name', '')} {doctor_data.get('last_name', '')}"
        })

    except Exception as e:
        current_app.logger.error(f"Error obteniendo disponibilidad: {str(e)}")
        return jsonify({'success': False, 'error': 'Error interno del servidor'}), 500
    

# ============================================
# ENDPOINTS PARA CONFIGURACIÓN DEL CONSULTORIO
# ============================================

# ============================================
# ENDPOINT PRINCIPAL DE CONFIGURACIÓN
# ============================================

@main.route('/doctor/consultorio/config', methods=['GET', ' POST'])
@no_cache
@login_required
def configurar_consultorio():
    """Endpoint principal para configurar toda la información del consultorio"""
    if current_user.role != 'doctor':
        flash('Acceso no autorizado', 'danger')
        return redirect(url_for('main.dashboard'))
    
    db = get_db()
    doctor_id = current_user.id
    
    if request.method == 'GET':
        try:
            # Verificar si ya tiene configuración
            user_ref = db.collection('users').document(doctor_id)
            user_doc = user_ref.get()
            user_data = user_doc.to_dict()
            
            is_first_config = not user_data.get('consultorio_configured', False)
            
            # Obtener toda la configuración existente
            config_data = {
                'general': obtener_config_general(db, doctor_id),
                'doctores': obtener_doctores_config(db, doctor_id),
                'tratamientos': obtener_tratamientos_config(db, doctor_id),
                'promociones': obtener_promociones_config(db, doctor_id),
                'horarios_consultorio': obtener_horarios_consultorio_config(db, doctor_id),
                'doctor_horarios': obtener_horarios_doctores(db, doctor_id),
                'is_first_config': is_first_config
            }
            
            print(f"⭐ Configuración cargada para GET:")
            print(f"⭐ - Tratamientos: {len(config_data['tratamientos'])}")
            print(f"⭐ - Promociones: {len(config_data['promociones'])}")
            
            return render_template('doctor/config_index.html',
                                 config=config_data,
                                 current_user=current_user,
                                 is_first_config=is_first_config)
            
        except Exception as e:
            current_app.logger.error(f"Error cargando configuración: {str(e)}", exc_info=True)
            flash('Error al cargar la configuración', 'danger')
            
            default_config = get_default_config()
            default_config['is_first_config'] = True
            return render_template('doctor/config_index.html',
                                 config=default_config,
                                 current_user=current_user,
                                 is_first_config=True)
    
    elif request.method == 'POST':
        try:
            print(f"⭐ POST recibido en /doctor/consultorio/config")
            print(f"⭐ Headers: {request.headers}")
            print(f"⭐ Content-Type: {request.content_type}")
            
            if request.is_json:
                data = request.get_json()
                print(f"⭐ Datos JSON recibidos")
                print(f"⭐ Keys: {data.keys() if data else 'No data'}")
            else:
                data = request.form.to_dict()
                print(f"⭐ Datos FORM recibidos: {data}")
            
            # Verificar estructura de datos
            if not data:
                return jsonify({
                    'success': False,
                    'message': 'No se recibieron datos'
                }), 400
            
            # ============== GUARDAR CONFIGURACIÓN GENERAL ==============
            if 'general' in data:
                guardar_config_general(db, doctor_id, data['general'])
                print(f"✅ Configuración general guardada")
            else:
                print(f"⚠️ 'general' no encontrado en datos, intentando con datos directos")
                # Intentar procesar si los datos vienen en el nivel raíz
                guardar_config_general(db, doctor_id, data)
            
            # ============== GUARDAR DOCTORES ==============
            if 'doctores' in data and isinstance(data['doctores'], list):
                guardar_doctores_config(db, doctor_id, data['doctores'])
                print(f"✅ {len(data['doctores'])} doctores guardados")
            
            # ============== GUARDAR TRATAMIENTOS ==============
            if 'tratamientos' in data and isinstance(data['tratamientos'], list):
                guardar_tratamientos_config(db, doctor_id, data['tratamientos'])
                print(f"✅ {len(data['tratamientos'])} tratamientos guardados")
            else:
                print(f"⚠️ 'tratamientos' no encontrado o no es lista")
            
            # ============== GUARDAR PROMOCIONES ==============
            if 'promociones' in data and isinstance(data['promociones'], list):
                guardar_promociones_config(db, doctor_id, data['promociones'])
                print(f"✅ {len(data['promociones'])} promociones guardados")
            else:
                print(f"⚠️ 'promociones' no encontrado o no es lista")
            
            # ============== GUARDAR HORARIOS CONSULTORIO ==============
            if 'horarios_consultorio' in data:
                guardar_horarios_consultorio_config(db, doctor_id, data['horarios_consultorio'])
                print(f"✅ Horarios consultorio guardados")
            
            # ============== GUARDAR HORARIOS DOCTORES ==============
            if 'doctor_horarios' in data:
                guardar_horarios_doctores(db, doctor_id, data['doctor_horarios'])
                print(f"✅ Horarios doctores guardados")
            
            # ============== MARCAR COMO CONFIGURADO ==============
            user_ref = db.collection('users').document(doctor_id)
            user_ref.update({
                'consultorio_configured': True,
                'first_login': False,
                'config_step': 'completed',
                'config_completed_at': SERVER_TIMESTAMP,
                'last_config_update': SERVER_TIMESTAMP
            })
            
            print(f"✅ Consultorio marcado como configurado")
            
            response_data = {
                'success': True,
                'message': '¡Configuración guardada exitosamente! Redirigiendo a tu dashboard...',
                'redirect': url_for('main.doctor_dashboard')
            }
            
            print(f"✅ Respuesta: {response_data}")
            return jsonify(response_data)
            
        except Exception as e:
            print(f"❌ Error en POST /doctor/consultorio/config: {str(e)}")
            import traceback
            print(f"❌ Traceback: {traceback.format_exc()}")
            
            return jsonify({
                'success': False,
                'message': f'Error al guardar la configuración: {str(e)}'
            }), 500



# ============================================
# FUNCIONES AUXILIARES PARA LA CONFIGURACIÓN
# ============================================

def get_default_config():
    """Obtener configuración por defecto"""
    return {
        'general': {
            'clinic_name': 'Sonrisa Perfecta',
            'clinic_slogan': 'Tu salud dental es nuestra prioridad',
            'clinic_description': 'Somos un consultorio dental comprometido con ofrecerte la mejor atención y los tratamientos más avanzados para cuidar de tu sonrisa.',
            'clinic_address': 'Av. Principal #123, Col. Centro',
            'clinic_city': 'Ciudad de México',
            'clinic_phone': '(55) 1234-5678',
            'clinic_email': 'info@sonrisaperfecta.com',
            'clinic_whatsapp': '(55) 1234-5678',
            'clinic_facebook': '/sonrisaperfecta',
            'clinic_instagram': '@sonrisaperfecta',
            'enabled': True
        },
        'horarios_consultorio': {
            'weekday_hours': 'Lunes a Viernes: 8:00 AM - 7:00 PM',
            'weekend_hours': 'Sábados: 9:00 AM - 2:00 PM',
            'enabled': True
        },
        'doctores': [],
        'tratamientos': [],
        'promociones': [],
        'doctor_horarios': {}
    }


def obtener_config_general(db, doctor_id):
    """Obtener configuración general del consultorio"""
    try:
        config_ref = db.collection('consultorios')\
            .document(doctor_id)\
            .collection('config')\
            .document('general')
        
        config_doc = config_ref.get()
        
        if config_doc.exists:
            return config_doc.to_dict()
        
        # Crear configuración por defecto
        default_config = get_default_config()['general']
        config_ref.set(default_config)
        return default_config
        
    except Exception as e:
        current_app.logger.error(f"Error obteniendo config general: {str(e)}")
        return get_default_config()['general']


def guardar_config_general(db, doctor_id, data):
    """Guardar configuración general del consultorio - CON DEBUGGING"""
    try:
        print(f"⭐ guardar_config_general llamado")
        print(f"⭐ Doctor ID: {doctor_id}")
        print(f"⭐ Datos recibidos: {data}")
        
        # Validar que data es un diccionario
        if not isinstance(data, dict):
            print(f"❌ Data no es un diccionario, es: {type(data)}")
            data = {}
        
        # Mapeo de nombres de campos
        config_data = {
            'clinic_name': data.get('clinic_name', data.get('clinic-name', '')).strip(),
            'clinic_slogan': data.get('clinic_slogan', data.get('clinic-slogan', '')).strip(),
            'clinic_description': data.get('clinic_description', data.get('clinic-description', '')).strip(),
            'clinic_address': data.get('clinic_address', data.get('clinic-address', '')).strip(),
            'clinic_city': data.get('clinic_city', data.get('clinic-city', '')).strip(),
            'clinic_phone': data.get('clinic_phone', data.get('clinic-phone', '')).strip(),
            'clinic_email': data.get('clinic_email', data.get('clinic-email', '')).strip(),
            'clinic_whatsapp': data.get('clinic_whatsapp', data.get('clinic-whatsapp', '')).strip(),
            'clinic_facebook': data.get('clinic_facebook', data.get('clinic-facebook', '')).strip(),
            'clinic_instagram': data.get('clinic_instagram', data.get('clinic-instagram', '')).strip(),
            'enabled': data.get('enabled', data.get('general_enabled', True)),
            'updated_at': firestore.SERVER_TIMESTAMP,
            'doctor_id': doctor_id
        }
        
        print(f"⭐ Config data preparado:")
        for key, value in config_data.items():
            print(f"⭐   {key}: {value}")
        
        # Verificar que no todos los campos estén vacíos
        empty_fields = [k for k, v in config_data.items() if isinstance(v, str) and not v.strip() and k not in ['enabled', 'doctor_id']]
        if len(empty_fields) > 5:  # Si más de 5 campos están vacíos
            print(f"⚠️ Muchos campos vacíos: {empty_fields}")
        
        config_ref = db.collection('consultorios')\
            .document(doctor_id)\
            .collection('config')\
            .document('general')
        
        # Guardar con merge=True para no sobrescribir otros campos
        config_ref.set(config_data, merge=True)
        
        print(f"✅ Config general guardada exitosamente en: consultorios/{doctor_id}/config/general")
        
        # Verificar que se guardó
        saved_doc = config_ref.get()
        if saved_doc.exists:
            saved_data = saved_doc.to_dict()
            print(f"✅ Documento guardado verificado: {saved_data}")
        else:
            print(f"❌ Documento no se guardó correctamente")
        
    except Exception as e:
        print(f"❌ Error guardando config general: {str(e)}")
        import traceback
        print(f"❌ Traceback: {traceback.format_exc()}")
        current_app.logger.error(f"Error guardando config general: {str(e)}")
        raise


def obtener_doctores_config(db, doctor_id):
    """Obtener lista de doctores configurados - INCLUYE AL DOCTOR PRINCIPAL"""
    try:
        # Primero obtenemos los doctores ya configurados en la colección consultorios
        doctores_ref = db.collection('consultorios')\
            .document(doctor_id)\
            .collection('doctores')\
            .order_by('orden')\
            .stream()
        
        doctores = []
        
        # Si hay doctores ya configurados, los cargamos
        for doctor in doctores_ref:
            doctor_data = doctor.to_dict()
            doctor_data['id'] = doctor.id
            doctores.append(doctor_data)
        
        # ⭐ NUEVO: Si no hay doctores configurados, agregamos al doctor principal automáticamente
        if not doctores:
            # Obtener información del doctor principal desde users
            user_ref = db.collection('users').document(doctor_id)
            user_doc = user_ref.get()
            
            if user_doc.exists:
                user_data = user_doc.to_dict()
                
                # Extraer nombre completo
                first_name = user_data.get('first_name', '')
                last_name = user_data.get('last_name', '')
                full_name = f"{first_name} {last_name}".strip()
                
                if not full_name:
                    full_name = current_user.name if current_user.is_authenticated else "Dr. Principal"
                
                # Extraer especialidad
                specialty = user_data.get('specialty', 'Odontología General')
                
                # Obtener teléfono
                phone = user_data.get('phone', '')
                
                # ⭐ CORRECCIÓN CRÍTICA: Obtener disponibilidad EXACTAMENTE como está en Firebase
                # SIN valores por defecto
                availability = user_data.get('availability', {})
                
                # Convertir el formato de disponibilidad para el template
                disponibilidad_formateada = {}
                if availability:
                    for dia, horario in availability.items():
                        if isinstance(horario, dict):
                            # ⭐ Solo extraer lo que existe, sin valores por defecto
                            start = horario.get('start', '')
                            end = horario.get('end', '')
                            
                            # Determinar si es día libre (si no hay horario o está vacío)
                            isDayOff = not start or not end or start == '00:00' or end == '00:00'
                            
                            disponibilidad_formateada[dia] = {
                                'isDayOff': isDayOff,
                                'start': start if not isDayOff else '',
                                'end': end if not isDayOff else ''
                            }
                        else:
                            # Si el horario no es un dict, asumir día libre
                            disponibilidad_formateada[dia] = {
                                'isDayOff': True,
                                'start': '',
                                'end': ''
                            }
                
                # ⭐ NO ESTABLECER VALORES POR DEFECTO
                # Si no hay disponibilidad en Firebase, dejarlo vacío
                # El template manejará los valores vacíos
                
                # Crear objeto de doctor principal
                doctor_principal = {
                    'id': 'doctor_principal',
                    'nombre': full_name,
                    'especialidad': specialty,
                    'descripcion': f'Especialista en {specialty} con amplia experiencia en el área.',
                    'especialidades': specialty,
                    'telefono': phone,
                    'disponibilidad': disponibilidad_formateada,  # ⭐ Puede estar vacío si no hay en Firebase
                    'es_principal': True,
                    'orden': 0,
                    'activo': True
                }
                
                doctores.append(doctor_principal)
        
        return doctores
        
    except Exception as e:
        current_app.logger.error(f"Error obteniendo doctores: {str(e)}")
        # En caso de error, retornar doctor principal básico SIN disponibilidad
        return [{
            'id': 'doctor_principal',
            'nombre': current_user.name if current_user.is_authenticated else 'Dr. Principal',
            'especialidad': 'Odontología General',
            'descripcion': 'Especialista en odontología general con amplia experiencia.',
            'especialidades': 'Odontología General',
            'telefono': '',
            'disponibilidad': {},  # ⭐ Vacío, no valores por defecto
            'es_principal': True,
            'orden': 0,
            'activo': True
        }]


def guardar_doctores_config(db, doctor_id, doctores_data):
    """Guardar configuración de doctores"""
    try:
        doctores_ref = db.collection('consultorios')\
            .document(doctor_id)\
            .collection('doctores')
        
        # Verificar si hay un doctor principal en los datos recibidos
        doctor_principal_data = None
        otros_doctores = []
        
        for doctor_data in doctores_data:
            if doctor_data.get('es_principal', False):
                doctor_principal_data = doctor_data
            else:
                otros_doctores.append(doctor_data)
        
        # ⭐ NUEVO: Si hay doctor principal, actualizar información en users
        if doctor_principal_data:
            try:
                user_ref = db.collection('users').document(doctor_id)
                
                # Actualizar disponibilidad si existe en los datos
                if 'disponibilidad' in doctor_principal_data:
                    # Convertir disponibilidad del formato del formulario
                    disponibilidad_formateada = {}
                    disponibilidad_raw = doctor_principal_data.get('disponibilidad', {})
                    
                    # La disponibilidad viene como diccionario o string JSON
                    if isinstance(disponibilidad_raw, str):
                        try:
                            disponibilidad_raw = json.loads(disponibilidad_raw)
                        except:
                            disponibilidad_raw = {}
                    
                    # Formatear disponibilidad
                    for dia, horario in disponibilidad_raw.items():
                        if isinstance(horario, dict) and 'start' in horario and 'end' in horario:
                            disponibilidad_formateada[dia] = {
                                'start': horario['start'],
                                'end': horario['end']
                            }
                    
                    if disponibilidad_formateada:
                        user_ref.update({
                            'availability': disponibilidad_formateada,
                            'updated_at': firestore.SERVER_TIMESTAMP
                        })
                
                # Actualizar teléfono si existe
                telefono = doctor_principal_data.get('telefono')
                if telefono:
                    user_ref.update({
                        'phone': telefono,
                        'updated_at': firestore.SERVER_TIMESTAMP
                    })
                    
            except Exception as e:
                current_app.logger.error(f"Error actualizando doctor principal: {str(e)}")
                # No fallar si hay error al actualizar
        
        # Eliminar doctores existentes (excepto si queremos preservar algunos)
        existing_doctores = doctores_ref.stream()
        for doctor in existing_doctores:
            doctor.reference.delete()
        
        # Guardar todos los doctores (incluido el principal en la colección consultorios)
        for i, doctor_data in enumerate(doctores_data):
            doctor_data['orden'] = i
            doctor_data['activo'] = True
            doctor_data['updated_at'] = firestore.SERVER_TIMESTAMP
            
            # Para el doctor principal, usar ID específico
            if doctor_data.get('es_principal', False):
                doctor_doc = doctores_ref.document('principal')
            else:
                # Agregar ID si no existe para otros doctores
                if 'id' not in doctor_data or not doctor_data['id'] or doctor_data['id'] == 'doctor_principal':
                    doctor_doc = doctores_ref.document()
                    doctor_data['id'] = doctor_doc.id
                else:
                    doctor_doc = doctores_ref.document(doctor_data['id'])
            
            # Remover ID del diccionario antes de guardar
            save_data = doctor_data.copy()
            if 'id' in save_data:
                del save_data['id']
            
            doctor_doc.set(save_data)
        
    except Exception as e:
        current_app.logger.error(f"Error guardando doctores: {str(e)}")
        raise


def obtener_tratamientos_config(db, doctor_id):
    """Obtener lista de tratamientos configurados - SIN USAR CONSULTAS COMPUESTAS"""
    try:
        tratamientos_ref = db.collection('consultorios')\
            .document(doctor_id)\
            .collection('tratamientos')\
            .get()  # Obtener TODOS sin filtrar
        
        tratamientos = []
        for tratamiento in tratamientos_ref:
            tratamiento_data = tratamiento.to_dict()
            
            # Filtrar solo los activos MANUALMENTE en Python
            if tratamiento_data.get('activo', True):
                tratamiento_data['id'] = tratamiento.id
                tratamientos.append(tratamiento_data)
        
        # Ordenar MANUALMENTE en Python
        tratamientos.sort(key=lambda x: x.get('orden', 999))
        
        # Si no hay tratamientos, devolver algunos por defecto
        if not tratamientos:
            tratamientos = [
                {
                    'id': 'default_1',
                    'nombre': 'Limpieza Dental',
                    'precio': '$500 MXN',
                    'descripcion': 'Limpieza profesional y eliminación de sarro para mantener tu salud bucal.',
                    'duracion': '30-45 min',
                    'orden': 0,
                    'activo': True
                },
                {
                    'id': 'default_2',
                    'nombre': 'Resina Dental',
                    'precio': '$800 MXN',
                    'descripcion': 'Restauración estética para caries que se mimetiza con el color natural de tus dientes.',
                    'duracion': '45-60 min',
                    'orden': 1,
                    'activo': True
                }
            ]
        
        return tratamientos
        
    except Exception as e:
        current_app.logger.error(f"Error obteniendo tratamientos: {str(e)}")
        # Devolver tratamientos por defecto en caso de error
        return [
            {
                'id': 'error_1',
                'nombre': 'Limpieza Dental',
                'precio': '$500 MXN',
                'descripcion': 'Limpieza profesional.',
                'duracion': '30-45 min',
                'orden': 0,
                'activo': True
            }
        ]


def guardar_tratamientos_config(db, doctor_id, tratamientos_data):
    """Guardar configuración de tratamientos - SIGUIENDO EL MISMO PATRÓN QUE PROMOCIONES"""
    try:
        print(f"⭐ GUARDANDO TRATAMIENTOS - Doctor: {doctor_id}")
        print(f"⭐ Número de tratamientos recibidos: {len(tratamientos_data)}")
        print(f"⭐ Datos tratamientos: {tratamientos_data}")
        
        # Referencia a la colección de tratamientos
        tratamientos_ref = db.collection('consultorios')\
            .document(doctor_id)\
            .collection('tratamientos')
        
        # 🔥 PRIMERO: Verificar que la colección existe
        print(f"⭐ Ruta de tratamientos: consultorios/{doctor_id}/tratamientos")
        
        # Obtener tratamientos existentes (para debug)
        existing_tratamientos = list(tratamientos_ref.get())
        print(f"⭐ Tratamientos existentes: {len(existing_tratamientos)}")
        
        # Guardar cada tratamiento
        for i, tratamiento_data in enumerate(tratamientos_data):
            # Validar datos mínimos
            if not tratamiento_data.get('nombre'):
                print(f"⚠️ Tratamiento {i} sin nombre, saltando...")
                continue
            
            print(f"⭐ Procesando tratamiento {i}: {tratamiento_data.get('nombre', 'Sin nombre')}")
            
            # Preparar datos para guardar
            tratamiento_guardar = {
                'nombre': tratamiento_data.get('nombre', '').strip(),
                'precio': tratamiento_data.get('precio', '').strip(),
                'descripcion': tratamiento_data.get('descripcion', '').strip(),
                'duracion': tratamiento_data.get('duracion', '').strip(),
                'orden': i,
                'activo': True,
                'updated_at': firestore.SERVER_TIMESTAMP,
                'doctor_id': doctor_id,
                'timestamp': int(time.time())  # Para ordenamiento
            }
            
            print(f"⭐ Datos a guardar: {tratamiento_guardar}")
            
            # Generar ID único para el tratamiento
            if 'id' in tratamiento_data and tratamiento_data['id'] and tratamiento_data['id'].startswith('tratamiento_'):
                # Usar ID existente si ya tiene uno
                tratamiento_id = tratamiento_data['id']
            else:
                # Crear nuevo ID basado en el nombre
                nombre_limpio = tratamiento_guardar['nombre'].lower().replace(' ', '_').replace('/', '_').replace('\\', '_')[:30]
                tratamiento_id = f"tratamiento_{nombre_limpio}_{int(time.time())}_{hash(tratamiento_guardar['nombre'])}"
            
            # Asegurar que el ID no tenga caracteres inválidos
            tratamiento_id = clean_id(tratamiento_id)
            
            print(f"⭐ ID del tratamiento: {tratamiento_id}")
            
            try:
                # Guardar en Firebase
                tratamientos_ref.document(tratamiento_id).set(tratamiento_guardar, merge=True)
                print(f"✅ Tratamiento guardado: {tratamiento_guardar['nombre']} (ID: {tratamiento_id})")
                
                # Verificar que se guardó
                doc_ref = tratamientos_ref.document(tratamiento_id).get()
                if doc_ref.exists:
                    print(f"✅ Verificado en Firebase: {doc_ref.id}")
                else:
                    print(f"❌ ERROR: No se pudo verificar el guardado")
                    
            except Exception as e:
                print(f"❌ Error al guardar tratamiento {tratamiento_guardar['nombre']}: {str(e)}")
                continue
        
        # 🔥 VERIFICAR FINAL: Contar tratamientos guardados
        tratamientos_guardados = list(tratamientos_ref.get())
        print(f"✅ TOTAL TRATAMIENTOS GUARDADOS: {len(tratamientos_guardados)}")
        
        # Listar todos los tratamientos guardados
        for doc in tratamientos_guardados:
            doc_data = doc.to_dict()
            print(f"   - {doc.id}: {doc_data.get('nombre', 'Sin nombre')}")
        
    except Exception as e:
        print(f"❌ ERROR CRÍTICO en guardar_tratamientos_config: {str(e)}")
        import traceback
        print(f"❌ Traceback: {traceback.format_exc()}")
        raise


def obtener_promociones_config(db, doctor_id):
    """Obtener lista de promociones configuradas - SIN USAR CONSULTAS COMPUESTAS"""
    try:
        promociones_ref = db.collection('consultorios')\
            .document(doctor_id)\
            .collection('promociones')\
            .get()  # Obtener TODOS sin filtrar
        
        promociones = []
        for promocion in promociones_ref:
            promocion_data = promocion.to_dict()
            
            # Filtrar solo los activos MANUALMENTE en Python
            if promocion_data.get('activo', True):
                promocion_data['id'] = promocion.id
                promociones.append(promocion_data)
        
        # Ordenar MANUALMENTE en Python
        promociones.sort(key=lambda x: x.get('orden', 999))
        
        # Si no hay promociones, devolver una por defecto
        if not promociones:
            promociones = [
                {
                    'id': 'default_1',
                    'titulo': 'Paquete de Blanqueamiento',
                    'precio_regular': '$1,500 MXN',
                    'precio_promocional': '$1,200 MXN',
                    'valido_hasta': '',
                    'descripcion': 'Incluye limpieza dental y blanqueamiento profesional. ¡Obtén una sonrisa más brillante!',
                    'orden': 0,
                    'activo': True
                }
            ]
        
        return promociones
        
    except Exception as e:
        current_app.logger.error(f"Error obteniendo promociones: {str(e)}")
        # Devolver promoción por defecto en caso de error
        return [
            {
                'id': 'error_1',
                'titulo': 'Paquete de Blanqueamiento',
                'precio_regular': '$1,500 MXN',
                'precio_promocional': '$1,200 MXN',
                'descripcion': 'Promoción especial.',
                'orden': 0,
                'activo': True
            }
        ]


def guardar_promociones_config(db, doctor_id, promociones_data):
    """Guardar configuración de promociones - MANEJO SIMPLIFICADO"""
    try:
        print(f"⭐ Guardando promociones para doctor {doctor_id}")
        print(f"⭐ Datos promociones: {promociones_data}")
        
        promociones_ref = db.collection('consultorios')\
            .document(doctor_id)\
            .collection('promociones')
        
        # Obtener promociones existentes para verificar
        existing_promociones = promociones_ref.get()
        existing_ids = [doc.id for doc in existing_promociones]
        
        # Guardar cada promoción
        for i, promocion_data in enumerate(promociones_data):
            if not promocion_data.get('titulo'):
                continue  # Saltar si no tiene título
                
            # Preparar datos
            promocion_guardar = {
                'titulo': promocion_data.get('titulo', '').strip(),
                'precio_regular': promocion_data.get('precio_regular', '').strip(),
                'precio_promocional': promocion_data.get('precio_promocional', '').strip(),
                'valido_hasta': promocion_data.get('valido_hasta', ''),
                'descripcion': promocion_data.get('descripcion', '').strip(),
                'orden': i,
                'activo': True,
                'updated_at': firestore.SERVER_TIMESTAMP,
                'doctor_id': doctor_id
            }
            
            # Usar ID específico o generar uno nuevo
            if 'id' in promocion_data and promocion_data['id']:
                promocion_id = promocion_data['id']
            else:
                # Generar ID basado en el título y timestamp
                titulo_simplificado = promocion_guardar['titulo'].lower().replace(' ', '_')[:20]
                promocion_id = f"{titulo_simplificado}_{int(time.time())}"
            
            # Guardar documento
            promociones_ref.document(promocion_id).set(promocion_guardar, merge=True)
            print(f"✅ Promoción guardada: {promocion_guardar['titulo']}")
        
        print(f"✅ {len(promociones_data)} promociones guardadas")
        
    except Exception as e:
        print(f"❌ Error guardando promociones: {str(e)}")
        current_app.logger.error(f"Error guardando promociones: {str(e)}")
        raise

def guardar_horarios_consultorio_config(db, doctor_id, horarios_data):
    """Guardar horarios del consultorio con la estructura que recibimos del formulario"""
    try:
        print(f"⭐ Guardando horarios para doctor {doctor_id}")
        print(f"⭐ Datos recibidos: {horarios_data}")
        
        # Asegurar que tenemos todos los campos necesarios
        if not isinstance(horarios_data, dict):
            horarios_data = {}
        
        # Agregar campos de auditoría
        horarios_data['updated_at'] = firestore.SERVER_TIMESTAMP
        
        # Asegurar que 'enabled' esté presente
        if 'enabled' not in horarios_data:
            horarios_data['enabled'] = True
        
        # Guardar en Firestore
        horarios_ref = db.collection('consultorios')\
            .document(doctor_id)\
            .collection('config')\
            .document('horarios')
        
        # Usar merge=True para no sobrescribir otros campos
        horarios_ref.set(horarios_data, merge=True)
        
        print(f"✅ Horarios guardados exitosamente")
        
    except Exception as e:
        print(f"❌ Error guardando horarios: {str(e)}")
        import traceback
        print(f"❌ Traceback: {traceback.format_exc()}")
        raise

def obtener_horarios_consultorio_config(db, doctor_id):
    """Obtener horarios del consultorio sin valores por defecto"""
    try:
        horarios_ref = db.collection('consultorios')\
            .document(doctor_id)\
            .collection('config')\
            .document('horarios')
        
        horarios_doc = horarios_ref.get()
        
        if horarios_doc.exists:
            horarios_data = horarios_doc.to_dict()
            
            # Si ya tiene los campos de días, devolverlos tal cual
            if 'lunes' in horarios_data:
                return horarios_data
            
        # Si no existe, crear estructura vacía
        empty_horarios = {
            'lunes': {
                'activo': False,
                'inicio': '',
                'fin': ''
            },
            'martes': {
                'activo': False,
                'inicio': '',
                'fin': ''
            },
            'miercoles': {
                'activo': False,
                'inicio': '',
                'fin': ''
            },
            'jueves': {
                'activo': False,
                'inicio': '',
                'fin': ''
            },
            'viernes': {
                'activo': False,
                'inicio': '',
                'fin': ''
            },
            'sabado': {
                'activo': False,
                'inicio': '',
                'fin': ''
            },
            'domingo': {
                'activo': False,
                'inicio': '',
                'fin': ''
            },
            'notas': '',
            'enabled': True,
            'updated_at': firestore.SERVER_TIMESTAMP
        }
        
        # Guardar estructura vacía
        horarios_ref.set(empty_horarios, merge=True)
        return empty_horarios
        
    except Exception as e:
        current_app.logger.error(f"Error obteniendo horarios consultorio: {str(e)}")
        # Retornar estructura vacía
        return {
            'lunes': {'activo': False, 'inicio': '', 'fin': ''},
            'martes': {'activo': False, 'inicio': '', 'fin': ''},
            'miercoles': {'activo': False, 'inicio': '', 'fin': ''},
            'jueves': {'activo': False, 'inicio': '', 'fin': ''},
            'viernes': {'activo': False, 'inicio': '', 'fin': ''},
            'sabado': {'activo': False, 'inicio': '', 'fin': ''},
            'domingo': {'activo': False, 'inicio': '', 'fin': ''},
            'notas': '',
            'enabled': True
        }

def obtener_horarios_doctores(db, doctor_id):
    """Obtener horarios de todos los doctores"""
    try:
        horarios_ref = db.collection('consultorios')\
            .document(doctor_id)\
            .collection('doctores_horarios')
        
        horarios_docs = horarios_ref.stream()
        
        horarios_dict = {}
        for doc in horarios_docs:
            horarios_dict[doc.id] = doc.to_dict()
        
        return horarios_dict
        
    except Exception as e:
        current_app.logger.error(f"Error obteniendo horarios doctores: {str(e)}")
        return {}


def guardar_horarios_doctores(db, doctor_id, horarios_data):
    """Guardar horarios de doctores"""
    try:
        horarios_ref = db.collection('consultorios')\
            .document(doctor_id)\
            .collection('doctores_horarios')
        
        # Eliminar horarios existentes
        existing_horarios = horarios_ref.stream()
        for horario in existing_horarios:
            horario.reference.delete()
        
        # Guardar nuevos horarios
        for doctor_horario_id, horario_data in horarios_data.items():
            horario_data['updated_at'] = firestore.SERVER_TIMESTAMP
            horarios_ref.document(doctor_horario_id).set(horario_data)
        
    except Exception as e:
        current_app.logger.error(f"Error guardando horarios doctores: {str(e)}")
        raise


# ============================================
# ENDPOINT PARA VISTA PÚBLICA DEL CONSULTORIO
# ============================================

@main.route('/consultorio/<doctor_id>')
@main.route('/inicio')
@no_cache
def index_publico(doctor_id=None):
    """
    Página principal pública que muestra el consultorio configurado
    """
    db = get_db()
    
    try:
        # Si no se proporciona doctor_id, obtener el primer doctor configurado
        if not doctor_id:
            doctores_ref = db.collection('users')\
                .where('role', '==', 'doctor')\
                .where('consultorio_configured', '==', True)\
                .limit(1)\
                .stream()
            
            doctor_doc = None
            for doc in doctores_ref:
                doctor_doc = doc
                break
            
            if not doctor_doc:
                return render_template('inicio_app.html', 
                                     consultorio=None,
                                     show_welcome=True)
            
            doctor_id = doctor_doc.id
        
        # Verificar que el doctor existe
        doctor_ref = db.collection('users').document(doctor_id)
        doctor_doc = doctor_ref.get()
        
        if not doctor_doc.exists:
            return render_template('inicio_app.html',
                                 consultorio=None,
                                 show_welcome=True)
        
        doctor_data = doctor_doc.to_dict()
        
        # Verificar que el consultorio esté configurado
        if not doctor_data.get('consultorio_configured', False):
            return render_template('inicio_app.html',
                                 consultorio=None,
                                 show_welcome=True)
        
        # Obtener TODA la configuración del consultorio
        consultorio_config = {
            # Información general
            'nombre_consultorio': obtener_config_general(db, doctor_id).get('clinic_name', 'Consultorio Dental'),
            'slogan': obtener_config_general(db, doctor_id).get('clinic_slogan', 'Tu salud dental es nuestra prioridad'),
            'descripcion': obtener_config_general(db, doctor_id).get('clinic_description', ''),
            
            # Información de contacto
            'direccion': obtener_config_general(db, doctor_id).get('clinic_address', ''),
            'ciudad': obtener_config_general(db, doctor_id).get('clinic_city', ''),
            'telefono': obtener_config_general(db, doctor_id).get('clinic_phone', ''),
            'email': obtener_config_general(db, doctor_id).get('clinic_email', ''),
            'whatsapp': obtener_config_general(db, doctor_id).get('clinic_whatsapp', ''),
            'facebook': obtener_config_general(db, doctor_id).get('clinic_facebook', ''),
            'instagram': obtener_config_general(db, doctor_id).get('clinic_instagram', ''),
            
            # Horarios
            'horarios': obtener_horarios_consultorio_config(db, doctor_id),
            
            # Doctores
            'doctores': obtener_doctores_config(db, doctor_id),
            
            # Tratamientos
            'tratamientos': obtener_tratamientos_config(db, doctor_id),
            
            # Promociones
            'promociones': obtener_promociones_config(db, doctor_id),
            
            # Información del doctor principal
            'doctor_principal': {
                'nombre': f"{doctor_data.get('first_name', '')} {doctor_data.get('last_name', '')}",
                'especialidad': doctor_data.get('specialty', 'Odontología General')
            }
        }
        
        # Preparar datos para el template
        template_data = {
            'consultorio': consultorio_config,
            'doctor_id': doctor_id,
            'show_welcome': False
        }
        
        return render_template('index.html', **template_data)
        
    except Exception as e:
        current_app.logger.error(f"Error cargando página principal: {str(e)}", exc_info=True)
        return render_template('inicio_app.html',
                             consultorio=None,
                             show_welcome=True)


# ============================================
# ENDPOINT PARA PREVIEW (solo para doctor)
# ============================================

@main.route('/doctor/consultorio/preview', methods=['GET'])
@no_cache
@login_required
def preview_consultorio():
    """Vista previa del consultorio para el doctor"""
    if current_user.role != 'doctor':
        flash('Acceso no autorizado', 'danger')
        return redirect(url_for('main.dashboard'))
    
    db = get_db()
    doctor_id = current_user.id
    
    try:
        # Obtener toda la configuración del consultorio
        consultorio_info = {
            'doctor': {
                'nombre': f"{current_user.name}",
                'especialidad': 'Odontología General'
            },
            'general': obtener_config_general(db, doctor_id),
            'horarios_consultorio': obtener_horarios_consultorio_config(db, doctor_id),
            'doctores': obtener_doctores_config(db, doctor_id),
            'tratamientos': obtener_tratamientos_config(db, doctor_id),
            'promociones': obtener_promociones_config(db, doctor_id),
            'doctor_id': doctor_id
        }
        
        return render_template('consultorio_publico.html',
                             consultorio=consultorio_info,
                             doctor_id=doctor_id,
                             is_preview=True)
        
    except Exception as e:
        current_app.logger.error(f"Error cargando preview: {str(e)}", exc_info=True)
        flash('Error al cargar la vista previa', 'danger')
        return redirect(url_for('main.configurar_consultorio'))
    


@main.route('/doctor/debug/tratamientos', methods=['GET'])
@no_cache
@login_required
def debug_tratamientos():
    """Endpoint de diagnóstico para tratamientos"""
    if current_user.role != 'doctor':
        return jsonify({'error': 'Acceso no autorizado'}), 403
    
    db = get_db()
    doctor_id = current_user.id
    
    try:
        resultado = {
            'doctor_id': doctor_id,
            'ruta': f'consultorios/{doctor_id}/tratamientos',
            'colecciones': [],
            'tratamientos': []
        }
        
        # Listar colecciones en consultorios/{doctor_id}
        consultorio_ref = db.collection('consultorios').document(doctor_id)
        colecciones_ref = consultorio_ref.collections()
        
        for coleccion in colecciones_ref:
            resultado['colecciones'].append(coleccion.id)
            
            # Si es la colección de tratamientos, obtener documentos
            if coleccion.id == 'tratamientos':
                docs = list(coleccion.get())
                for doc in docs:
                    doc_data = doc.to_dict()
                    resultado['tratamientos'].append({
                        'id': doc.id,
                        'data': doc_data
                    })
        
        return jsonify({
            'success': True,
            'result': resultado
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@main.route('/api/get-my-id')
@login_required
def get_my_id():
    """Obtener el ID del usuario actual"""
    return jsonify({
        'doctor_id': current_user.id,
        'name': current_user.name,
        'role': current_user.role
    })


@main.route('/ver-mi-consultorio')
@login_required
def ver_mi_consultorio():
    """Ver mi consultorio público"""
    return redirect(url_for('main.index_publico', doctor_id=current_user.id))

@main.route('/debug/auth', methods=['GET'])
@no_cache
def debug_auth():
    """Ruta para debug del sistema de autenticación"""
    import json
    from firebase_admin import auth as firebase_auth
    
    debug_info = {
        'current_user': {
            'is_authenticated': current_user.is_authenticated,
            'id': current_user.id if current_user.is_authenticated else None,
            'role': current_user.role if current_user.is_authenticated else None
        },
        'session': dict(session) if session else {}
    }
    
    return jsonify(debug_info)

@main.route('/api/consultorio-treatments', methods=['GET'])
@no_cache
def get_consultorio_treatments():
    """Endpoint para obtener tratamientos del consultorio"""
    try:
        db = get_db()
        doctor_id = request.args.get('doctor_id')
        
        if not doctor_id:
            return jsonify({
                'success': False,
                'error': 'Doctor ID es requerido'
            }), 400
        
        # Verificar que el doctor existe y está configurado
        doctor_ref = db.collection('users').document(doctor_id).get()
        if not doctor_ref.exists:
            return jsonify({
                'success': False,
                'error': 'Doctor no encontrado'
            }), 404
        
        doctor_data = doctor_ref.to_dict()
        
        # Obtener tratamientos del consultorio
        tratamientos_ref = db.collection('consultorios')\
            .document(doctor_id)\
            .collection('tratamientos')\
            .where('activo', '==', True)\
            .get()
        
        tratamientos = []
        for tratamiento in tratamientos_ref:
            tratamiento_data = tratamiento.to_dict()
            tratamientos.append({
                'id': tratamiento.id,
                'nombre': tratamiento_data.get('nombre', ''),
                'precio': tratamiento_data.get('precio', ''),
                'descripcion': tratamiento_data.get('descripcion', ''),
                'duracion': tratamiento_data.get('duracion', '')
            })
        
        # Obtener nombre del consultorio para el mensaje
        config_ref = db.collection('consultorios')\
            .document(doctor_id)\
            .collection('config')\
            .document('general')\
            .get()
        
        consultorio_nombre = "este consultorio"
        if config_ref.exists:
            config_data = config_ref.to_dict()
            consultorio_nombre = config_data.get('clinic_name', consultorio_nombre)
        
        return jsonify({
            'success': True,
            'treatments': tratamientos,
            'count': len(tratamientos),
            'consultorio_nombre': consultorio_nombre
        })
        
    except Exception as e:
        current_app.logger.error(f"Error obteniendo tratamientos del consultorio: {str(e)}", exc_info=True)
        return jsonify({
            'success': False,
            'error': 'Error al cargar los tratamientos'
        }), 500
    
@main.route('/api/ejecutar-recordatorios', methods=['POST'])
@login_required
def ejecutar_recordatorios():
    """Endpoint protegido para ejecutar recordatorios manualmente"""
    if current_user.role != 'doctor':
        return jsonify({'success': False, 'error': 'Acceso no autorizado'}), 403
    
    try:
        resultado = verificar_y_enviar_recordatorios()
        
        return jsonify({
            'success': True,
            'message': f'Recordatorios enviados: {resultado["procesadas"]}, Errores: {resultado["errores"]}',
            'resultado': resultado
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@main.route('/api/recordatorio-manual/<cita_id>', methods=['POST'])
@login_required
def enviar_recordatorio_manual(cita_id):
    """Envía recordatorio manual para una cita específica"""
    try:
        db = get_db()
        
        # Obtener cita
        cita_ref = db.collection('citas').document(cita_id)
        cita_doc = cita_ref.get()
        
        if not cita_doc.exists:
            return jsonify({'success': False, 'error': 'Cita no encontrada'}), 404
            
        cita_data = cita_doc.to_dict()
        
        # Verificar que la cita no sea en el pasado
        fecha_cita = datetime.strptime(cita_data['fecha'], '%Y-%m-%d')
        hoy = datetime.now()
        
        if fecha_cita.date() < hoy.date():
            return jsonify({'success': False, 'error': 'No se pueden enviar recordatorios para citas pasadas'}), 400
        
        # Calcular días restantes
        dias_restantes = (fecha_cita.date() - hoy.date()).days
        
        if dias_restantes == 0:
            dias_antes = 1  # Hoy
        elif dias_restantes == 1:
            dias_antes = 1  # Mañana
        elif dias_restantes <= 7:
            dias_antes = dias_restantes
        else:
            dias_antes = 7  # Recordatorio semanal
        
        # Enviar recordatorio
        enviado = enviar_correo_recordatorio(db, cita_data, dias_antes=dias_antes)
        
        if enviado:
            # Registrar envío manual
            cita_ref.update({
                'recordatorios_enviados': firestore.ArrayUnion([f'manual_{datetime.now().strftime("%Y%m%d")}']),
                'recordatorio_manual_enviado': firestore.SERVER_TIMESTAMP,
                'enviado_por': current_user.id
            })
            
            return jsonify({
                'success': True,
                'message': f'Recordatorio enviado exitosamente ({dias_antes} días antes)'
            })
        else:
            return jsonify({
                'success': False,
                'error': 'Error al enviar el recordatorio'
            })
            
    except Exception as e:
        current_app.logger.error(f"Error enviando recordatorio manual: {str(e)}", exc_info=True)
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500
    
# ============================================
# ENDPOINTS PARA MONITOREO DE RECORDATORIOS
# ============================================

@main.route('/api/recordatorios/estado', methods=['GET'])
@login_required
def estado_recordatorios():
    """Muestra todos los recordatorios programados"""
    if current_user.role != 'doctor':
        return jsonify({'success': False, 'error': 'No autorizado'}), 403
    
    try:
        from app import scheduler
        jobs = scheduler.get_jobs()
        
        recordatorios = []
        for job in jobs:
            recordatorios.append({
                'id': job.id,
                'nombre': job.name,
                'proxima_ejecucion': str(job.next_run_time) if job.next_run_time else None,
                'cita_id': job.id.replace('recordatorio_', '').replace('_7d', '').replace('_fallback', '')
            })
        
        return jsonify({
            'success': True,
            'total': len(recordatorios),
            'recordatorios': recordatorios
        })
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@main.route('/api/recordatorios/estadisticas', methods=['GET'])
@login_required
def estadisticas_recordatorios():
    """Estadísticas de recordatorios automáticos"""
    if current_user.role != 'doctor':
        return jsonify({'success': False, 'error': 'No autorizado'}), 403
    
    try:
        from app import scheduler
        db = get_db()
        ahora = datetime.now()
        hoy_str = ahora.strftime('%Y-%m-%d')
        
        # Recordatorios activos en el scheduler
        jobs = scheduler.get_jobs()
        activos = len(jobs)
        
        # Enviados hoy
        citas_ref = db.collection('citas')\
            .where('doctor_id', '==', current_user.id)\
            .where('recordatorio_1d_enviado', '==', True)\
            .where('fecha_envio_recordatorio_1d', '>=', hoy_str + 'T00:00:00')\
            .where('fecha_envio_recordatorio_1d', '<=', hoy_str + 'T23:59:59')\
            .stream()
        
        enviados_hoy = sum(1 for _ in citas_ref)
        
        # Próximas 24h
        manana = (ahora + timedelta(days=1)).strftime('%Y-%m-%d')
        citas_24h_ref = db.collection('citas')\
            .where('doctor_id', '==', current_user.id)\
            .where('fecha', '==', manana)\
            .where('estado', 'in', ['confirmada', 'pendiente'])\
            .stream()
        
        proximos_24h = sum(1 for _ in citas_24h_ref)
        
        return jsonify({
            'success': True,
            'activos': activos,
            'enviados_hoy': enviados_hoy,
            'proximos_24h': proximos_24h,
            'timestamp': ahora.isoformat()
        })
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@main.route('/api/recordatorios/programar-manual', methods=['POST'])
@login_required
def programar_recordatorio_manual():
    """Programa un recordatorio manualmente para una cita específica"""
    if current_user.role != 'doctor':
        return jsonify({'success': False, 'error': 'No autorizado'}), 403
    
    try:
        data = request.get_json()
        cita_id = data.get('cita_id')
        dias_antes = data.get('dias_antes', 1)
        
        if not cita_id:
            return jsonify({'success': False, 'error': 'ID de cita requerido'}), 400
        
        db = get_db()
        cita_ref = db.collection('citas').document(cita_id)
        cita_doc = cita_ref.get()
        
        if not cita_doc.exists:
            return jsonify({'success': False, 'error': 'Cita no encontrada'}), 404
        
        cita_data = cita_doc.to_dict()
        fecha_hora = cita_data.get('fecha_hora')
        
        if not fecha_hora:
            return jsonify({'success': False, 'error': 'Fecha de cita no disponible'}), 400
        
        # Asegurar que sea datetime aware
        if isinstance(fecha_hora, str):
            fecha_hora_utc = datetime.fromisoformat(fecha_hora.replace('Z', '+00:00'))
        elif hasattr(fecha_hora, 'timestamp'):
            fecha_hora_utc = fecha_hora
        else:
            return jsonify({'success': False, 'error': 'Formato de fecha inválido'}), 400
        
        if fecha_hora_utc.tzinfo is None:
            fecha_hora_utc = fecha_hora_utc.replace(tzinfo=timezone.utc)
        
        # Programar recordatorio
        success = programar_recordatorio_automatico(cita_id, fecha_hora_utc, dias_antes)
        
        if success:
            return jsonify({
                'success': True,
                'message': f'Recordatorio programado exitosamente {dias_antes} días antes de la cita'
            })
        else:
            return jsonify({
                'success': False,
                'error': 'Error al programar el recordatorio'
            })
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500
    

# @login_required  # Mantén comentada temporalmente
@main.route('/admin/limpiar-jobs-pasados', methods=['POST', 'GET'])  # Añade GET también
def limpiar_jobs_pasados():
    """Elimina todos los jobs del pasado"""
    try:
        from app import scheduler
        from datetime import datetime, timezone
        import json
        
        jobs = scheduler.get_jobs()
        ahora = datetime.now(timezone.utc)
        eliminados = 0
        mantenidos = []
        
        print(f"🔍 DEBUG: Jobs encontrados: {len(jobs)}")
        
        for job in jobs:
            print(f"  • {job.id}")
            if job.next_run_time:
                print(f"    📅 Programado: {job.next_run_time}")
                if job.next_run_time < ahora:
                    try:
                        scheduler.remove_job(job.id)
                        eliminados += 1
                        print(f"    🗑️ ELIMINADO (pasado)")
                    except Exception as e:
                        print(f"    ❌ Error eliminando: {e}")
                else:
                    mantenidos.append({
                        'id': job.id,
                        'next_run': job.next_run_time.isoformat(),
                        'en_segundos': (job.next_run_time - ahora).total_seconds()
                    })
                    print(f"    ✅ MANTENIDO (futuro)")
            else:
                print(f"    ⚠️ Sin fecha programada")
        
        resultado = {
            'success': True,
            'eliminados': eliminados,
            'mantenidos': len(mantenidos),
            'jobs_activos': mantenidos,
            'total_inicial': len(jobs),
            'server_time': ahora.isoformat(),
            'message': f'Limpieza completada: {eliminados} jobs eliminados'
        }
        
        print(f"✅ DEBUG: Resultado a enviar: {json.dumps(resultado, indent=2)}")
        
        return jsonify(resultado)
        
    except Exception as e:
        print(f"❌ DEBUG: Error en limpiar_jobs_pasados: {str(e)}")
        import traceback
        print(traceback.format_exc())
        
        return jsonify({
            'success': False,
            'error': str(e),
            'traceback': traceback.format_exc()
        }), 500


# ============================================
# ENDPOINTS DE DIAGNÓSTICO
# ============================================

@main.route('/debug/jobs-activos', methods=['GET'])
def debug_jobs_activos():
    """Muestra todos los jobs activos en el scheduler"""
    try:
        from app import scheduler
        from datetime import datetime, timezone
        
        jobs = scheduler.get_jobs()
        
        return jsonify({
            'success': True,
            'total_jobs': len(jobs),
            'scheduler_running': scheduler.running,
            'jobs': [{
                'id': job.id,
                'name': job.name,
                'next_run': job.next_run_time.isoformat() if job.next_run_time else None,
                'trigger': str(job.trigger),
                'cita_id_in_job': 'Sí' if 'recordatorio' in job.id.lower() else 'No'
            } for job in jobs],
            'server_time': datetime.now(timezone.utc).isoformat()
        })
        
    except Exception as e:
        return jsonify({
            'success': False, 
            'error': str(e)
        }), 500

@main.route('/debug/scheduler-status', methods=['GET'])
def debug_scheduler_status():
    """Estado básico del scheduler"""
    try:
        from app import scheduler
        
        return jsonify({
            'success': True,
            'scheduler_running': scheduler.running,
            'scheduler_state': scheduler.state,
            'total_jobs': len(scheduler.get_jobs()),
            'endpoint_available': True
        })
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500