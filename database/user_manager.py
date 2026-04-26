# database/user_manager.py

import logging
import hashlib
import json
from typing import List, Dict, Tuple, Optional
from .system_logger import log_methods 

@log_methods("UserManager")
class UserManager:
    """
    مسؤول عن إدارة المستخدمين: تسجيل الدخول، إنشاء الحسابات، وإدارة الصلاحيات الدقيقة.
    """

    def __init__(self, db_instance):
        self.db = db_instance

    def _hash_password(self, password: str) -> str:
        """تشفير كلمة المرور باستخدام SHA256"""
        return hashlib.sha256(password.encode()).hexdigest()

    def authenticate(self, username, password) -> Optional[Dict]:
        """
        التحقق من صحة بيانات الدخول.
        تُرجع بيانات المستخدم شاملة الصلاحيات (permissions).
        """
        try:
            password_hash = self._hash_password(password)
            
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                # [تعديل] جلب permissions أيضاً
                query = """
                    SELECT id, username, full_name, role, is_active, permissions 
                    FROM Users 
                    WHERE username = %s AND password_hash = %s
                """
                cursor.execute(query, (username, password_hash))
                user = cursor.fetchone()

                if user:
                    if not user['is_active']:
                        logging.warning(f"محاولة دخول لمستخدم معطل: {username}")
                        return None
                    logging.info(f"تسجيل دخول ناجح: {username}")
                    
                    # ضمان أن الصلاحيات نص JSON صحيح أو قائمة فارغة
                    if not user.get('permissions'):
                        user['permissions'] = '[]'
                        
                    return user
                else:
                    logging.warning(f"فشل تسجيل الدخول: {username}")
                    return None
        except Exception as e:
            logging.error(f"Error during authentication: {e}")
            return None

    def add_user(self, username, password, full_name, role, permissions=None) -> Optional[int]:
        """
        [تعديل] إضافة مستخدم جديد مع الصلاحيات.
        permissions: يجب أن يكون نص JSON (مثلاً: '["sales_view", "pos_open"]')
        """
        try:
            password_hash = self._hash_password(password)
            
            # إذا لم يتم تمرير صلاحيات، نضع قائمة فارغة
            if permissions is None:
                permissions = '[]'

            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    INSERT INTO Users (username, password_hash, full_name, role, is_active, permissions)
                    VALUES (%s, %s, %s, %s, TRUE, %s)
                """
                cursor.execute(query, (username, password_hash, full_name, role, permissions))
                conn.commit()
                
                new_id = cursor.lastrowid
                logging.info(f"User {username} created with ID {new_id}")
                return new_id
        except Exception as e:
            logging.error(f"Error adding user: {e}")
            return None

    def update_user(self, user_id, full_name, role, is_active: bool) -> bool:
        """تحديث البيانات الأساسية للمستخدم"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    UPDATE Users 
                    SET full_name = %s, role = %s, is_active = %s
                    WHERE id = %s
                """
                cursor.execute(query, (full_name, role, int(is_active), user_id))
                conn.commit()
                return True
        except Exception as e:
            logging.error(f"Error updating user {user_id}: {e}")
            return False

    def update_permissions(self, user_id, permissions_json: str) -> bool:
        """
        [جديد] تحديث صلاحيات المستخدم فقط.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = "UPDATE Users SET permissions = %s WHERE id = %s"
                cursor.execute(query, (permissions_json, user_id))
                conn.commit()
                return True
        except Exception as e:
            logging.error(f"Error updating permissions for user {user_id}: {e}")
            return False

    def change_password(self, user_id, new_password) -> bool:
        """تغيير كلمة المرور"""
        try:
            new_hash = self._hash_password(new_password)
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("UPDATE Users SET password_hash = %s WHERE id = %s", (new_hash, user_id))
                conn.commit()
                return True
        except Exception as e:
            logging.error(f"Error changing password for user {user_id}: {e}")
            return False

    def delete_user(self, user_id) -> bool:
        """حذف مستخدم"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("DELETE FROM Users WHERE id = %s", (user_id,))
                conn.commit()
                return True
        except Exception as e:
            logging.error(f"Error deleting user {user_id}: {e}")
            return False

    def get_all_users(self) -> List[Dict]:
        """جلب كل المستخدمين مع صلاحياتهم"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute("SELECT id, username, full_name, role, is_active, permissions FROM Users ORDER BY id")
                users = cursor.fetchall()
                # التأكد من أن حقل الصلاحيات ليس فارغاً
                for u in users:
                    if not u.get('permissions'):
                        u['permissions'] = '[]'
                return users
        except Exception as e:
            logging.error(f"Error fetching users: {e}")
            return []

    def get_user_by_id(self, user_id) -> Optional[Dict]:
        """جلب مستخدم محدد"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute("SELECT * FROM Users WHERE id = %s", (user_id,))
                user = cursor.fetchone()
                if user and not user.get('permissions'):
                     user['permissions'] = '[]'
                return user
        except Exception as e:
            print(f"Error fetching user: {e}")
            return None

    def verify_admin_password(self, password_text):
        """التحقق من كلمة مرور المسؤول (للعمليات الحساسة)"""
        try:
            pwd_hash = self._hash_password(password_text)
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                # نبحث عن أي أدمن نشط يملك هذه الكلمة
                query = """
                    SELECT id FROM Users 
                    WHERE password_hash = %s AND role = 'Admin' AND is_active = 1
                """
                cursor.execute(query, (pwd_hash,))
                return cursor.fetchone() is not None
        except Exception:
            return False
    
    def get_user_by_username(self, username):
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute("SELECT * FROM Users WHERE username = %s", (username,))
                return cursor.fetchone()
        except Exception:
            return None
    def get_user_permissions(self, user_dict) -> list:
        """
        تأخذ قاموس بيانات المستخدم وترجع قائمة الصلاحيات كـ list.
        يمكن استخدامها في أي واجهة للتحقق من الصلاحيات.
        """
        if not user_dict:
            return []
            
        perms = user_dict.get('permissions', '[]')
        
        try:
            # إذا كانت البيانات قادمة من قاعدة البيانات كنص JSON
            if isinstance(perms, str):
                return json.loads(perms)
            # إذا كانت قائمة بالفعل
            if isinstance(perms, list):
                return perms
        except Exception as e:
            logging.error(f"Error parsing user permissions: {e}")
            
        return []