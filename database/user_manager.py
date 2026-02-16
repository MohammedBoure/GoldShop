# database/user_manager.py

import logging
import hashlib
from typing import List, Dict, Tuple, Optional

class UserManager:
    """
    مسؤول عن إدارة المستخدمين: تسجيل الدخول، إنشاء الحسابات، إدارة الصلاحيات.
    """

    def __init__(self, db_instance):
        self.db = db_instance

    def _hash_password(self, password: str) -> str:
        """تشفير كلمة المرور باستخدام SHA256"""
        return hashlib.sha256(password.encode()).hexdigest()

    def authenticate(self, username, password) -> Optional[Dict]:
        """
        التحقق من صحة بيانات الدخول.
        تُرجع بيانات المستخدم (قاموس) إذا كانت صحيحة، أو None إذا كانت خاطئة.
        """
        try:
            password_hash = self._hash_password(password)
            
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT id, username, full_name, role, is_active 
                    FROM Users 
                    WHERE username = %s AND password_hash = %s
                """
                cursor.execute(query, (username, password_hash))
                user = cursor.fetchone()

                if user:
                    if not user['is_active']:
                        logging.warning(f"محاولة دخول لمستخدم معطل: {username}")
                        return None # المستخدم موجود لكنه محظور
                    
                    logging.info(f"تسجيل دخول ناجح: {username} ({user['role']})")
                    return user
                else:
                    logging.warning(f"فشل تسجيل الدخول: {username}")
                    return None

        except Exception as e:
            logging.error(f"خطأ أثناء تسجيل الدخول: {e}")
            return None

    def add_user(self, username, password, full_name, role='Sales') -> Tuple[bool, str]:
        """
        إضافة مستخدم جديد.
        """
        try:
            password_hash = self._hash_password(password)
            
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                
                # التحقق من عدم تكرار اسم المستخدم
                cursor.execute("SELECT id FROM Users WHERE username = %s", (username,))
                if cursor.fetchone():
                    return False, "اسم المستخدم موجود بالفعل."

                query = """
                    INSERT INTO Users (username, password_hash, full_name, role, is_active)
                    VALUES (%s, %s, %s, %s, 1)
                """
                cursor.execute(query, (username, password_hash, full_name, role))
                
                return True, "تم إضافة المستخدم بنجاح."

        except Exception as e:
            logging.error(f"خطأ في إضافة المستخدم: {e}")
            return False, str(e)

    def update_user(self, user_id, full_name, role, is_active) -> bool:
        """
        تحديث بيانات المستخدم (ما عدا كلمة المرور).
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    UPDATE Users 
                    SET full_name = %s, role = %s, is_active = %s
                    WHERE id = %s
                """
                # تحويل is_active إلى 1 أو 0
                active_val = 1 if is_active else 0
                cursor.execute(query, (full_name, role, active_val, user_id))
                return True
        except Exception as e:
            logging.error(f"خطأ في تحديث المستخدم {user_id}: {e}")
            return False

    def change_password(self, user_id, new_password) -> bool:
        """
        تغيير كلمة مرور مستخدم معين (من قبل الأدمن).
        """
        try:
            new_hash = self._hash_password(new_password)
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("UPDATE Users SET password_hash = %s WHERE id = %s", (new_hash, user_id))
                return True
        except Exception as e:
            logging.error(f"خطأ في تغيير كلمة السر للمستخدم {user_id}: {e}")
            return False

    def delete_user(self, user_id) -> bool:
        """
        حذف مستخدم نهائياً.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                # نمنع حذف الأدمن الرئيسي (احتياطياً)
                cursor.execute("SELECT username FROM Users WHERE id = %s", (user_id,))
                res = cursor.fetchone()
                if res and res[0] == 'admin':
                    return False # لا يمكن حذف الأدمن الافتراضي
                
                cursor.execute("DELETE FROM Users WHERE id = %s", (user_id,))
                return True
        except Exception as e:
            logging.error(f"خطأ في حذف المستخدم {user_id}: {e}")
            return False

    def get_all_users(self) -> List[Dict]:
        """
        جلب قائمة جميع المستخدمين.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute("SELECT id, username, full_name, role, is_active, created_at FROM Users ORDER BY id")
                return cursor.fetchall()
        except Exception as e:
            logging.error(f"خطأ في جلب المستخدمين: {e}")
            return []
        
    def get_user_by_id(self, user_id):
        """جلب بيانات المستخدم (الدور، الاسم) بواسطة المعرف"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute("SELECT * FROM Users WHERE id = %s", (user_id,))
                return cursor.fetchone()
        except Exception as e:
            print(f"Error fetching user: {e}")
            return None

    def verify_admin_password(self, password_text):
        """التحقق من كلمة مرور المسؤول لعمليات التدقيق"""
        import hashlib
        try:
            # تشفير الباسورد للمقارنة (تأكد من استخدام نفس التشفير المستخدم عند إنشاء المستخدم)
            pwd_hash = hashlib.sha256(password_text.encode()).hexdigest()
            
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                # البحث عن أي أدمن أو مدير نشط يملك كلمة المرور هذه
                query = """
                    SELECT id FROM Users 
                    WHERE password_hash = %s AND role IN ('Admin', 'Manager') AND is_active = 1
                """
                cursor.execute(query, (pwd_hash,))
                return cursor.fetchone() is not None
        except Exception:
            return False
    
    def get_user_by_username(self, username):
        """جلب مستخدم عن طريق اسم المستخدم (لعمليات الفحص التلقائي)"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute("SELECT * FROM Users WHERE username = %s", (username,))
                return cursor.fetchone()
        except Exception:
            return None