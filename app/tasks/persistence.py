"""
Funciones para persistencia y restauración de recordatorios
"""
from datetime import datetime, timedelta, timezone
from app import scheduler
from app.tasks.recordatorios import programar_recordatorio_automatico
import logging

logger = logging.getLogger(__name__)

# app/tasks/persistence.py

def restaurar_recordatorios_perdidos():
    """
    Restaura recordatorios perdidos después de un reinicio del servidor
    """
    try:
        from flask import current_app
        from app.routes import get_db
        from firebase_admin.firestore import FieldFilter
        
        db = get_db()
        
        # Obtener citas futuras que necesitan recordatorios
        ahora = datetime.now(timezone.utc)
        fecha_limite = ahora + timedelta(days=30)  # Solo próximos 30 días
        
        # ⭐⭐ MODIFICACIÓN: Consulta simplificada para evitar índice compuesto
        # Primero obtenemos todas las citas futuras, luego filtramos en Python
        citas_ref = db.collection('citas')\
            .where(filter=FieldFilter('fecha_hora', '>', ahora))\
            .where(filter=FieldFilter('fecha_hora', '<=', fecha_limite))\
            .stream()
        
        restored_count = 0
        
        for cita in citas_ref:
            try:
                cita_data = cita.to_dict()
                cita_id = cita.id
                
                # Filtrar por estado en Python (evita índice compuesto)
                estado = cita_data.get('estado', '').lower()
                if estado not in ['confirmada', 'pending', 'confirmed']:
                    continue
                
                # Verificar si ya tiene recordatorio enviado
                if cita_data.get('recordatorio_1d_enviado', False):
                    continue  # Ya tiene recordatorio enviado
                
                fecha_hora = cita_data.get('fecha_hora')
                if not fecha_hora:
                    continue
                
                # Si es datetime de Firestore, convertirlo
                if hasattr(fecha_hora, 'timestamp'):
                    fecha_hora_utc = fecha_hora
                else:
                    # Intentar parsear como string
                    if isinstance(fecha_hora, str):
                        fecha_hora_utc = datetime.fromisoformat(fecha_hora.replace('Z', '+00:00'))
                    else:
                        continue
                
                # Asegurar que sea timezone aware
                if fecha_hora_utc.tzinfo is None:
                    fecha_hora_utc = fecha_hora_utc.replace(tzinfo=timezone.utc)
                
                # Calcular cuándo debería enviarse el recordatorio
                fecha_recordatorio = fecha_hora_utc - timedelta(days=1)
                
                # Si el recordatorio debería haberse enviado en el futuro
                if fecha_recordatorio > ahora:
                    # Programar recordatorio
                    from app.tasks.recordatorios import programar_recordatorio_automatico
                    programar_recordatorio_automatico(cita_id, fecha_hora_utc)
                    restored_count += 1
                    current_app.logger.info(f"✅ Restaurado recordatorio para cita {cita_id}")
                
                # También programar recordatorio de 7 días si aplica
                fecha_recordatorio_7d = fecha_hora_utc - timedelta(days=7)
                if fecha_recordatorio_7d > ahora:
                    programar_recordatorio_automatico(cita_id, fecha_hora_utc, dias_antes=7)
                    
            except Exception as e:
                current_app.logger.error(f"❌ Error restaurando cita {cita.id}: {str(e)}")
                continue
        
        current_app.logger.info(f"✅ Total recordatorios restaurados: {restored_count}")
        return {'restaurados': restored_count}
            
    except Exception as e:
        current_app.logger.error(f"❌ Error restaurando recordatorios: {str(e)}")
        return {'restaurados': 0, 'error': str(e)}