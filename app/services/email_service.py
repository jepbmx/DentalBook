# app/services/email_service.py
"""
Servicio de envío de emails - Aquí pones TODAS tus funciones de email
"""
from flask import current_app
from flask_mail import Message
from datetime import datetime
import logging

# Si usas Flask-Mail
from flask_mail import Mail
mail = Mail()

def send_email(to, subject, html_body, text_body=None):
    """
    Tu función original de enviar email
    """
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


def enviar_correo_recordatorio(db, cita_data, dias_antes=1):
    """
    Versión organizada de tu función de recordatorio
    """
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
        
        # ... (tu HTML y texto aquí - igual que antes) ...
        
        # Determinar el mensaje según días de anticipación
        if dias_antes == 1:
            tiempo_recordatorio = "mañana"
            asunto_tiempo = "Mañana"
        elif dias_antes == 7:
            tiempo_recordatorio = "la próxima semana"
            asunto_tiempo = "Próxima semana"
        else:
            tiempo_recordatorio = f"en {dias_antes} días"
            asunto_tiempo = f"En {dias_antes} días"

        # Usar tu HTML aquí...
        paciente_html = f"""
        <html>...tu HTML...</html>
        """
        
        paciente_texto = f"""
        ...tu texto plano...
        """
        
        # Enviar correo al paciente
        email_enviado = send_email(
            to=paciente_data.get('email'),
            subject=f"Recordatorio de cita - {asunto_tiempo} - {fecha_formateada}",
            html_body=paciente_html,
            text_body=paciente_texto
        )
        
        return email_enviado
        
    except Exception as e:
        current_app.logger.error(f"Error al enviar correo recordatorio: {str(e)}", exc_info=True)
        return False


def enviar_correos_cita(db, cita_data):
    """
    Tu función original de confirmación de cita
    """
    # ... tu código original aquí ...
    pass


def enviar_correos_cancelacion(db, cita_data):
    """
    Tu función para cancelaciones
    """
    # ... tu código aquí ...
    pass