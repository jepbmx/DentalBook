"""
Sistema de programación de recordatorios automáticos para citas
VERSIÓN CORREGIDA - Sin conflictos de IDs
"""
from apscheduler.triggers.date import DateTrigger
from datetime import datetime, timedelta, timezone
from app import scheduler
import logging
import time  # ⭐⭐ NUEVO: Para timestamps únicos
from firebase_admin import firestore

logger = logging.getLogger(__name__)

def generar_id_unico(prefix, cita_id, dias_antes=None):
    """Genera ID único con timestamp para evitar conflictos"""
    timestamp = int(time.time() % 1000000)  # Últimos 6 dígitos
    if dias_antes is not None:
        return f"{prefix}_{cita_id[:10]}_{dias_antes}d_{timestamp}"
    return f"{prefix}_{cita_id[:10]}_{timestamp}"

def limpiar_jobs_existentes(cita_id):
    """Elimina jobs existentes para esta cita antes de crear nuevos"""
    try:
        jobs = scheduler.get_jobs()
        eliminados = 0
        
        for job in jobs:
            # Si el job es para esta cita, eliminarlo
            if cita_id in job.id:
                try:
                    scheduler.remove_job(job.id)
                    eliminados += 1
                    logger.info(f"🧹 Job existente eliminado: {job.id}")
                except Exception:
                    pass  # El job podría no existir
        
        if eliminados > 0:
            logger.info(f"✅ {eliminados} jobs antiguos eliminados para cita {cita_id}")
            
    except Exception as e:
        logger.error(f"❌ Error limpiando jobs: {str(e)}")

def programar_recordatorio_automatico(cita_id, fecha_hora_utc, dias_antes=1, paciente_email=None, paciente_nombre=None):
    """
    Programa un recordatorio automático para una cita
    VERSIÓN CORREGIDA Y VERIFICADA
    """
    try:
        print(f"🎯 [RECORDATORIOS] Iniciando programación...")
        print(f"   • Cita ID: {cita_id}")
        print(f"   • Días antes: {dias_antes}")
        print(f"   • Fecha cita (UTC): {fecha_hora_utc}")
        print(f"   • Paciente (parámetro recibido): {paciente_nombre}")
        print(f"   • Email (parámetro recibido): {paciente_email}")
        
        # 1. Verificar que scheduler esté accesible
        print(f"   • Scheduler accesible: {'SÍ' if scheduler else 'NO'}")
        print(f"   • Scheduler running: {scheduler.running if scheduler else 'N/A'}")
        
        # 2. Calcular fecha del recordatorio
        ahora = datetime.now(timezone.utc)
        print(f"   • Hora actual (UTC): {ahora}")
        
        fecha_recordatorio = fecha_hora_utc - timedelta(days=dias_antes)
        print(f"   • Recordatorio calculado: {fecha_recordatorio}")
        
        # 3. Si el recordatorio sería en el pasado, ajustar
        if fecha_recordatorio < ahora:
            print(f"   ⚠️  Recordatorio en pasado, ajustando a 2 minutos")
            fecha_recordatorio = ahora + timedelta(minutes=2)
            print(f"   • Nuevo recordatorio: {fecha_recordatorio}")
        
        # 4. Generar IDs únicos
        import time
        timestamp = int(time.time() % 10000)
        cita_short = cita_id[:8] if len(cita_id) > 8 else cita_id
        job_id = f"rem_{cita_short}_{dias_antes}d_{timestamp}"
        fallback_id = f"fb_{cita_short}_{dias_antes}d_{timestamp}"
        
        print(f"   • Job ID: {job_id}")
        print(f"   • Fallback ID: {fallback_id}")
        
        # 5. Verificar jobs existentes para esta cita
        jobs_antes = scheduler.get_jobs()
        print(f"   • Jobs antes de programar: {len(jobs_antes)}")
        
        # 6. PROGRAMAR RECORDATORIO PRINCIPAL
        print(f"   • Programando job principal...")
        try:
            scheduler.add_job(
                id=job_id,
                func=enviar_recordatorio_programado,
                trigger='date',
                run_date=fecha_recordatorio,
                args=[cita_id, dias_antes],
                replace_existing=True,
                name=f"Recordatorio {dias_antes}d - {cita_short}"
            )
            print(f"   ✅ Job principal programado")
        except Exception as job_error:
            print(f"   ❌ Error programando job principal: {job_error}")
            return False
        
        # 7. PROGRAMAR FALLBACK (1 hora después)
        fecha_fallback = fecha_recordatorio + timedelta(hours=1)
        print(f"   • Programando fallback para: {fecha_fallback}")
        
        try:
            scheduler.add_job(
                id=fallback_id,
                func=enviar_recordatorio_fallback,
                trigger='date',
                run_date=fecha_fallback,
                args=[cita_id, dias_antes],
                replace_existing=True,
                name=f"Fallback {dias_antes}d - {cita_short}"
            )
            print(f"   ✅ Fallback programado")
        except Exception as fb_error:
            print(f"   ❌ Error programando fallback: {fb_error}")
            # Intentar eliminar el job principal si fallback falla
            try:
                scheduler.remove_job(job_id)
            except:
                pass
            return False
        
        # 8. VERIFICACIÓN FINAL
        jobs_despues = scheduler.get_jobs()
        jobs_creados = [j for j in jobs_despues if j.id in [job_id, fallback_id]]
        
        print(f"   • Jobs después de programar: {len(jobs_despues)}")
        print(f"   • Jobs creados para esta cita: {len(jobs_creados)}")
        
        for job in jobs_creados:
            print(f"   • Job verificado: {job.id}")
            print(f"     -> Next run: {job.next_run_time}")
        
        if len(jobs_creados) >= 1:  # Al menos 1 job creado
            print(f"✅ [RECORDATORIOS] ÉXITO: Jobs creados correctamente")
            return True
        else:
            print(f"❌ [RECORDATORIOS] FALLO: No se crearon jobs")
            return False
        
    except Exception as e:
        print(f"❌ [RECORDATORIOS] ERROR CRÍTICO: {str(e)}")
        import traceback
        print(traceback.format_exc())
        return False

def programar_recordatorio_7dias(cita_id, fecha_hora_utc):
    """
    Programa recordatorio 7 días antes de la cita
    """
    return programar_recordatorio_automatico(
        cita_id=cita_id,
        fecha_hora_utc=fecha_hora_utc,
        dias_antes=7
    )

def cancelar_recordatorios_programados(cita_id):
    """
    Cancela todos los recordatorios programados para una cita
    """
    try:
        limpiar_jobs_existentes(cita_id)
        logger.info(f"✅ Todos los recordatorios cancelados para cita {cita_id}")
        return True
        
    except Exception as e:
        logger.error(f"❌ Error cancelando recordatorios para cita {cita_id}: {str(e)}")
        return False

def enviar_recordatorio_programado(cita_id, dias_antes):
    """
    Función que se ejecuta cuando se activa un recordatorio programado
    """
    try:
        logger.info(f"🎯 EJECUTANDO: Recordatorio para cita {cita_id} ({dias_antes}d antes)")
        
        # 🚨 CRÍTICO: Crear contexto de aplicación Flask
        from app import create_app
        app = create_app()
        
        with app.app_context():
            from app.routes import enviar_correo_recordatorio, get_db
            
            db = get_db()
            
            # Obtener datos de la cita
            cita_ref = db.collection('citas').document(cita_id)
            cita_doc = cita_ref.get()
            
            if not cita_doc.exists:
                logger.error(f"❌ Cita {cita_id} no encontrada para recordatorio")
                return
            
            cita_data = cita_doc.to_dict()
            
            # Verificar que la cita no esté cancelada
            estado = cita_data.get('estado', '').lower()
            if 'cancelada' in estado or 'canceled' in estado:
                logger.info(f"⏹️ Cita {cita_id} cancelada, omitiendo recordatorio")
                return
            
            # Verificar si ya se envió este recordatorio
            recordatorios_enviados = cita_data.get('recordatorios_enviados', [])
            recordatorio_key = f'recordatorio_{dias_antes}d'
            
            if recordatorio_key in recordatorios_enviados:
                logger.info(f"📭 Recordatorio ya enviado para cita {cita_id}")
                return
            
            # Enviar el recordatorio
            logger.info(f"✉️ Enviando correo de recordatorio para cita {cita_id}...")
            enviado = enviar_correo_recordatorio(db, cita_data, dias_antes=dias_antes)
            
            if enviado:
                # Actualizar registro en Firestore
                cita_ref.update({
                    'recordatorios_enviados': firestore.ArrayUnion([recordatorio_key]),
                    f'fecha_envio_recordatorio_{dias_antes}d': datetime.now(timezone.utc),
                    f'recordatorio_{dias_antes}d_enviado': True
                })
                logger.info(f"✅ ✅ ✅ RECORDATORIO {dias_antes}d ENVIADO para cita {cita_id}")
            else:
                logger.error(f"❌ Falló envío de recordatorio para cita {cita_id}")
                
    except Exception as e:
        logger.error(f"❌ Error en enviar_recordatorio_programado: {str(e)}", exc_info=True)

def enviar_recordatorio_fallback(cita_id, dias_antes):
    """
    Función fallback que se ejecuta si el recordatorio principal falla
    """
    try:
        logger.info(f"🔄 EJECUTANDO FALLBACK para cita {cita_id}")
        
        # 🚨 CRÍTICO: Crear contexto de aplicación Flask
        from app import create_app
        app = create_app()
        
        with app.app_context():
            from app.routes import get_db
            
            db = get_db()
            
            # Verificar si el recordatorio principal ya se envió
            cita_ref = db.collection('citas').document(cita_id)
            cita_doc = cita_ref.get()
            
            if not cita_doc.exists:
                return
            
            cita_data = cita_doc.to_dict()
            
            # Si ya se envió el recordatorio, no hacer nada
            if cita_data.get(f'recordatorio_{dias_antes}d_enviado', False):
                logger.info(f"✅ Recordatorio principal ya enviado para cita {cita_id}")
                return
            
            # Si no se envió, intentar enviar ahora
            logger.warning(f"⚠️ Recordatorio principal FALLÓ, ejecutando fallback para cita {cita_id}")
            
            # Llamar a la función principal
            enviar_recordatorio_programado(cita_id, dias_antes)
            
    except Exception as e:
        logger.error(f"❌ Error en fallback para cita {cita_id}: {str(e)}")