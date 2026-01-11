# app/tasks/email_tasks.py
from flask import current_app
from datetime import datetime
from firebase_admin import firestore

def enviar_recordatorio_24h(cita_id):
    """
    Función que se ejecuta AUTOMÁTICAMENTE 24h antes de la cita
    """
    try:
        current_app.logger.info(f"🎯 Ejecutando recordatorio automático para cita {cita_id}")
        
        # Importar aquí para evitar circular imports
        from app.routes import get_db
        from app.services.email_service import enviar_correo_recordatorio
        
        db = get_db()
        
        # Obtener datos de la cita
        cita_ref = db.collection('citas').document(cita_id)
        cita_doc = cita_ref.get()
        
        if not cita_doc.exists:
            current_app.logger.error(f"Cita {cita_id} no encontrada para recordatorio")
            return False
            
        cita_data = cita_doc.to_dict()
        
        # Verificar que la cita aún esté activa
        estado = cita_data.get('estado', '').lower()
        if estado in ['cancelada', 'canceled', 'completada', 'completed']:
            current_app.logger.info(f"Cita {cita_id} está {estado}, no se envía recordatorio")
            return False
        
        # Enviar recordatorio
        enviado = enviar_correo_recordatorio(db, cita_data, dias_antes=1)
        
        if enviado:
            # Registrar envío
            cita_ref.update({
                'recordatorio_24h_enviado': True,
                'fecha_envio_recordatorio_24h': datetime.now().isoformat(),
                'recordatorios_automaticos': firestore.ArrayUnion(['24h_exacto']),
                'updated_at': firestore.SERVER_TIMESTAMP
            })
            current_app.logger.info(f"✅ Recordatorio 24h enviado para cita {cita_id}")
            return True
        else:
            current_app.logger.error(f"❌ Error enviando recordatorio para cita {cita_id}")
            return False
            
    except Exception as e:
        current_app.logger.error(f"💥 Error en enviar_recordatorio_24h: {str(e)}", exc_info=True)
        return False


def enviar_recordatorio_7dias(cita_id):
    """
    Recordatorio 7 días antes (opcional)
    """
    try:
        from app.routes import get_db
        from app.services.email_service import enviar_correo_recordatorio
        
        db = get_db()
        cita_ref = db.collection('citas').document(cita_id)
        cita_doc = cita_ref.get()
        
        if not cita_doc.exists:
            return False
            
        cita_data = cita_doc.to_dict()
        
        # Solo enviar si la cita está activa
        estado = cita_data.get('estado', '').lower()
        if estado in ['cancelada', 'canceled']:
            return False
        
        # Enviar recordatorio de 7 días
        enviado = enviar_correo_recordatorio(db, cita_data, dias_antes=7)
        
        if enviado:
            cita_ref.update({
                'recordatorio_7d_enviado': True,
                'recordatorios_automaticos': firestore.ArrayUnion(['7d_antes']),
                'updated_at': firestore.SERVER_TIMESTAMP
            })
            
        return enviado
        
    except Exception as e:
        current_app.logger.error(f"Error en enviar_recordatorio_7dias: {str(e)}")
        return False