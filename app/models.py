from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
import bcrypt
from app import login_manager
from firebase_admin import firestore
from datetime import datetime
from typing import Optional, Dict, Any
import firebase_admin
from firebase_admin import auth
from flask import current_app

class User(UserMixin):
    """
    Modelo de usuario compatible con los endpoints existentes
    """
    
    def __init__(self, uid: str, email: str, name: Optional[str] = None, 
                 role: str = 'patient', profile_complete: bool = False,
                 doctor_profile_complete: bool = False, first_name: str = '',
                 last_name: str = '', provider: str = 'email',
                 phone: Optional[str] = None, created_at: Optional[datetime] = None,
                 availability: Optional[Dict] = None):
        """
        Constructor actualizado con disponibilidad para doctores
        """
        self.id = uid
        self.uid = uid
        self.email = email
        self.name = name if name else email.split('@')[0]
        self.role = role
        self.profile_complete = profile_complete
        self.doctor_profile_complete = doctor_profile_complete
        self.first_name = first_name
        self.last_name = last_name
        self.provider = provider
        self.phone = phone
        self.created_at = created_at if created_at else datetime.now()
        self.availability = availability or {}
    
    def get_id(self) -> str:
        return self.id
    
    def to_dict(self) -> Dict[str, Any]:
        """Convierte el objeto a diccionario para Firestore"""
        data = {
            'user_id': self.uid,
            'email': self.email,
            'name': self.name,
            'role': self.role,
            'profile_complete': self.profile_complete,
            'doctor_profile_complete': self.doctor_profile_complete,
            'first_name': self.first_name,
            'last_name': self.last_name,
            'provider': self.provider,
            'phone': self.phone,
            'created_at': self.created_at
        }
        
        # Agregar disponibilidad si es doctor
        if self.role == 'doctor' and self.availability:
            data['availability'] = self.availability
            
        return data
    
    @staticmethod
    def verify_password(password_hash: str, password: str) -> bool:
        """
        Verifica contraseña usando bcrypt (compatible con tu endpoint)
        """
        try:
            return bcrypt.checkpw(password.encode('utf-8'), password_hash.encode('utf-8'))
        except Exception as e:
            current_app.logger.error(f"Error verifying password: {str(e)}")
            return False
    
    @staticmethod
    def create_with_firebase(email: str, password: str, role: str = 'patient', 
                           first_name: str = '', last_name: str = '',
                           phone: str = '', gender: str = '',
                           availability: Dict = None) -> Optional['User']:
        """
        Método compatible con tu endpoint register-doctor-db
        """
        try:
            fb_auth = firebase_admin.auth()
            
            # Crear usuario en Firebase Auth
            user = fb_auth.create_user(
                email=email,
                password=password,
                display_name=f"{first_name} {last_name}".strip()
            )
            
            db = firestore.client()
            user_ref = db.collection('users').document(user.uid)
            
            # Hash de contraseña compatible con tu endpoint
            password_hash = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
            
            # Datos base del usuario
            user_data = {
                'user_id': user.uid,
                'email': email,
                'first_name': first_name,
                'last_name': last_name,
                'phone': phone,
                'gender': gender,
                'role': role,
                'password': password_hash,  # Compatible con tu endpoint
                'profile_complete': False,
                'doctor_profile_complete': False,
                'provider': 'email',
                'created_at': firestore.SERVER_TIMESTAMP
            }
            
            # Campos específicos para doctores
            if role == 'doctor':
                user_data.update({
                    'doctor_profile_complete': False,
                    'status': 'pending',
                    'availability': availability or {}
                })
            
            user_ref.set(user_data)
            
            return User(
                uid=user.uid,
                email=email,
                name=f"{first_name} {last_name}".strip(),
                role=role,
                first_name=first_name,
                last_name=last_name,
                phone=phone,
                availability=availability
            )
            
        except Exception as e:
            current_app.logger.error(f"Error creating user with Firebase: {str(e)}")
            # Intentar eliminar el usuario de Auth si falla
            try:
                if 'user' in locals():
                    fb_auth.delete_user(user.uid)
            except:
                pass
            return None
    
    @staticmethod
    def get(uid: str) -> Optional['User']:
        """
        Obtiene usuario desde Firestore - versión compatible
        """
        try:
            db = firestore.client()
            doc = db.collection('users').document(uid).get()
            
            if doc.exists:
                user_data = doc.to_dict()
                return User(
                    uid=uid,
                    email=user_data.get('email'),
                    name=user_data.get('name', user_data.get('email', '').split('@')[0]),
                    role=user_data.get('role', 'patient'),
                    profile_complete=user_data.get('profile_complete', False),
                    doctor_profile_complete=user_data.get('doctor_profile_complete', False),
                    first_name=user_data.get('first_name', ''),
                    last_name=user_data.get('last_name', ''),
                    provider=user_data.get('provider', 'email'),
                    phone=user_data.get('phone'),
                    availability=user_data.get('availability', {}),
                    created_at=user_data.get('created_at', datetime.now())
                )
            return None
        except Exception as e:
            current_app.logger.error(f"Error getting user: {str(e)}")
            return None
    
    @staticmethod
    def authenticate(email: str, password: str) -> Optional['User']:
        """
        Autentica usuario - compatible con tu endpoint de login
        """
        try:
            db = firestore.client()
            docs = db.collection('users').where('email', '==', email).limit(1).get()
            
            if not docs:
                return None
                
            user_doc = docs[0]
            user_data = user_doc.to_dict()
            
            # Verificar contraseña usando bcrypt
            stored_hash = user_data.get('password')
            if not stored_hash or not User.verify_password(stored_hash, password):
                return None
            
            # Obtener usuario de Firebase Auth para información adicional
            try:
                fb_auth = firebase_admin.auth()
                fb_user = fb_auth.get_user_by_email(email)
            except:
                fb_user = None
            
            return User(
                uid=user_doc.id,
                email=user_data.get('email'),
                name=user_data.get('name', user_data.get('email', '').split('@')[0]),
                role=user_data.get('role', 'patient'),
                profile_complete=user_data.get('profile_complete', False),
                doctor_profile_complete=user_data.get('doctor_profile_complete', False),
                first_name=user_data.get('first_name', ''),
                last_name=user_data.get('last_name', ''),
                provider=user_data.get('provider', 'email'),
                phone=user_data.get('phone'),
                availability=user_data.get('availability', {}),
                created_at=user_data.get('created_at', datetime.now())
            )
            
        except Exception as e:
            current_app.logger.error(f"Error authenticating user: {str(e)}")
            return None

@login_manager.user_loader
def load_user(user_id):
    """Callback para Flask-Login - versión compatible"""
    try:
        return User.get(user_id)
    except Exception as e:
        current_app.logger.error(f"Error loading user: {str(e)}")
        return None
    
@staticmethod
def get_by_email(email: str) -> Optional['User']:
    """
    Busca usuario por email - MÉTODO FALTANTE
    """
    try:
        db = firestore.client()
        docs = db.collection('users').where('email', '==', email).limit(1).get()
        
        if docs:
            doc = docs[0]
            user_data = doc.to_dict()
            return User(
                uid=doc.id,
                email=user_data.get('email'),
                name=user_data.get('name', user_data.get('email', '').split('@')[0]),
                role=user_data.get('role', 'patient'),
                profile_complete=user_data.get('profile_complete', False),
                doctor_profile_complete=user_data.get('doctor_profile_complete', False),
                first_name=user_data.get('first_name', ''),
                last_name=user_data.get('last_name', ''),
                provider=user_data.get('provider', 'email'),
                phone=user_data.get('phone'),
                availability=user_data.get('availability', {}),
                created_at=user_data.get('created_at', datetime.now())
            )
        return None
    except Exception as e:
        current_app.logger.error(f"Error getting user by email: {str(e)}")
        return None
    
@staticmethod
def create_with_google(uid: str, email: str, name: str, role: str = 'patient') -> Optional['User']:
    """Crea usuario desde autenticación con Google"""
    try:
        print(f"🔍 MODELO: Creando usuario Google - {email}, Rol: {role}")
        
        db = firestore.client()
        user_ref = db.collection('users').document(uid)
        
        user_data = {
            'user_id': uid,
            'email': email,
            'name': name,
            'role': role,
            'provider': 'google',
            'profile_complete': False,
            'doctor_profile_complete': False,
            'created_at': firestore.SERVER_TIMESTAMP
        }
        
        # Campos específicos por rol
        if role == 'doctor':
            user_data.update({
                'status': 'pending',
                'doctor_profile_complete': False
            })
        else:  # patient
            user_data.update({
                'profile_complete': False
            })
            
        print(f"🔍 MODELO: Guardando usuario Google en Firestore")
        user_ref.set(user_data)
        print(f"✅ MODELO: Usuario Google creado exitosamente")
        
        return User(
            uid=uid,
            email=email,
            name=name,
            role=role,
            provider='google'
        )
    except Exception as e:
        print(f"❌ MODELO: Error creando usuario Google: {str(e)}")
        return None

@staticmethod
def get_by_email(email: str) -> Optional['User']:
    """
    Busca usuario por email - MÉTODO FALTANTE
    """
    try:
        db = firestore.client()
        docs = db.collection('users').where('email', '==', email).limit(1).get()
        
        if docs:
            doc = docs[0]
            user_data = doc.to_dict()
            return User(
                uid=doc.id,
                email=user_data.get('email'),
                name=user_data.get('name', user_data.get('email', '').split('@')[0]),
                role=user_data.get('role', 'patient'),
                profile_complete=user_data.get('profile_complete', False),
                doctor_profile_complete=user_data.get('doctor_profile_complete', False),
                first_name=user_data.get('first_name', ''),
                last_name=user_data.get('last_name', ''),
                provider=user_data.get('provider', 'email'),
                phone=user_data.get('phone'),
                availability=user_data.get('availability', {}),
                created_at=user_data.get('created_at', datetime.now())
            )
        return None
    except Exception as e:
        current_app.logger.error(f"Error getting user by email: {str(e)}")
        return None