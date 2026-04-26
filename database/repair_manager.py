# database/repair_manager.py

import mysql.connector
import logging
from typing import List, Dict, Optional
from datetime import datetime
from .system_logger import log_methods 

@log_methods("RepairManager")
class RepairManager:
    """
    Gère le cycle de vie des réparations (Atelier).
    Suit l'objet du client à l'artisan et retour.
    """

    def __init__(self, db_instance):
        self.db = db_instance

    def add_repair(self, client_name: str, item_description: str,
                   client_phone: str = None, task_type: str = 'Reparation', 
                   task_description: str = "", weight_in: float = 0.0,
                   client_price: float = 0.0, expected_delivery: datetime = None) -> Optional[int]:
        """
        Crée une nouvelle fiche de réparation (Status: Received, Location: IN_STORE).
        Inclut le type de tâche et sa description détaillée.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    INSERT INTO Repairs 
                    (client_name, client_phone, item_description, task_type, task_description,
                     weight_in, client_price, delivery_date, status, current_location)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'Received', 'IN_STORE')
                """
                params = (client_name, client_phone, item_description, task_type, task_description,
                          weight_in, client_price, expected_delivery)
                
                cursor.execute(query, params)
                conn.commit()
                
                new_id = cursor.lastrowid
                logging.info(f"Réparation ajoutée pour {client_name} (ID: {new_id}).")
                return new_id

        except mysql.connector.Error as e:
            logging.error(f"Erreur ajout réparation : {e}")
            return None

    def update_repair(self, repair_id: int, client_name: str, client_phone: str, 
                      item_description: str, task_type: str, task_description: str,
                      weight_in: float, weight_out: float, 
                      labor_cost: float, client_price: float) -> bool:
        """
        Mise à jour complète d'une fiche réparation (Correction d'erreurs).
        Permet de modifier les infos client, description, type de tâche, poids et prix.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    UPDATE Repairs 
                    SET client_name = %s,
                        client_phone = %s,
                        item_description = %s,
                        task_type = %s,
                        task_description = %s,
                        weight_in = %s,
                        weight_out = %s,
                        labor_cost = %s,
                        client_price = %s
                    WHERE id = %s
                """
                params = (client_name, client_phone, item_description, task_type, task_description,
                          weight_in, weight_out, labor_cost, client_price, repair_id)
                
                cursor.execute(query, params)
                conn.commit()
                logging.info(f"Réparation {repair_id} mise à jour manuellement.")
                return True
        except Exception as e:
            logging.error(f"Erreur update réparation {repair_id}: {e}")
            return False

    def send_to_artisan(self, repair_id: int, artisan_id: int) -> bool:
        """
        Marque la réparation comme envoyée à l'artisan.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    UPDATE Repairs 
                    SET status = 'SentToArtisan', 
                        current_location = 'WITH_ARTISAN',
                        artisan_id = %s
                    WHERE id = %s
                """
                cursor.execute(query, (artisan_id, repair_id))
                conn.commit()
                logging.info(f"Réparation {repair_id} envoyée à l'artisan {artisan_id}.")
                return True
        except Exception as e:
            logging.error(f"Erreur envoi artisan réparation {repair_id}: {e}")
            return False

    def receive_from_artisan(self, repair_id: int, weight_out: float, cost_price: float) -> bool:
        """
        Marque la réparation comme revenue de l'artisan (Prête).
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    UPDATE Repairs 
                    SET status = 'Ready', 
                        current_location = 'IN_STORE',
                        weight_out = %s,
                        labor_cost = %s
                    WHERE id = %s
                """
                cursor.execute(query, (weight_out, cost_price, repair_id))
                conn.commit()
                logging.info(f"Réparation {repair_id} reçue de l'artisan (Prête).")
                return True
        except Exception as e:
            logging.error(f"Erreur réception artisan réparation {repair_id}: {e}")
            return False

    def deliver_to_client(self, repair_id: int) -> bool:
        """
        Marque la réparation comme livrée au client (Terminée).
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                query = """
                    UPDATE Repairs 
                    SET status = 'Delivered',
                        current_location = 'DELIVERED'
                    WHERE id = %s
                """
                cursor.execute(query, (repair_id,))
                conn.commit()
                return True
        except Exception as e:
            logging.error(f"Erreur livraison réparation {repair_id}: {e}")
            return False

    def delete_repair(self, repair_id: int) -> bool:
        """Supprime une fiche de réparation."""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("DELETE FROM Repairs WHERE id = %s", (repair_id,))
                conn.commit()
                logging.info(f"Réparation {repair_id} supprimée.")
                return True
        except Exception as e:
            logging.error(f"Erreur suppression réparation {repair_id}: {e}")
            return False

    def get_repairs_count(self, status_filter: str = None, start_date=None, end_date=None) -> int:
        """
        [NEW] حساب العدد الإجمالي للسجلات المطابقة للفلتر.
        مهم جداً لدعم الـ Pagination أو Lazy Loading في الواجهة.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                
                query = "SELECT COUNT(id) FROM Repairs r WHERE 1=1"
                params = []
                
                if status_filter == 'Active':
                    query += " AND r.status NOT IN ('Delivered', 'Cancelled')"
                elif status_filter:
                    query += " AND r.status = %s"
                    params.append(status_filter)

                if start_date and end_date:
                    query += " AND DATE(r.received_date) BETWEEN %s AND %s"
                    params.extend([start_date, end_date])
                
                cursor.execute(query, tuple(params))
                return cursor.fetchone()[0]
        except Exception as e:
            logging.error(f"Erreur comptage réparations : {e}")
            return 0

    def get_all_repairs(self, status_filter: str = None, start_date=None, end_date=None, limit: int = None, offset: int = 0) -> List[Dict]:
        """
        [MODIFIED] جلب قائمة الإصلاحات مع دعم الـ Lazy Loading عبر limit و offset.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                query = """
                    SELECT r.*, s.name as artisan_name
                    FROM Repairs r
                    LEFT JOIN Suppliers s ON r.artisan_id = s.id
                    WHERE 1=1
                """
                params = []
                
                # 1. فلترة الحالة
                if status_filter == 'Active':
                    query += " AND r.status NOT IN ('Delivered', 'Cancelled')"
                elif status_filter:
                    query += " AND r.status = %s"
                    params.append(status_filter)

                # 2. فلترة التاريخ
                if start_date and end_date:
                    query += " AND DATE(r.received_date) BETWEEN %s AND %s"
                    params.extend([start_date, end_date])
                
                query += " ORDER BY r.received_date DESC"
                
                # 3. دعم التحميل التدريجي (Pagination / Lazy Loading)
                if limit is not None:
                    query += " LIMIT %s OFFSET %s"
                    params.extend([limit, offset])
                
                cursor.execute(query, tuple(params))
                return cursor.fetchall()
        except Exception as e:
            logging.error(f"Erreur liste réparations : {e}")
            return []
            
    def get_repair_by_id(self, repair_id: int) -> Optional[Dict]:
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT r.*, s.name as artisan_name
                    FROM Repairs r
                    LEFT JOIN Suppliers s ON r.artisan_id = s.id
                    WHERE r.id = %s
                """
                cursor.execute(query, (repair_id,))
                return cursor.fetchone()
        except Exception as e:
            logging.error(f"Erreur get réparation {repair_id}: {e}")
            return None
    
    def get_repair_statistics(self, start_date=None, end_date=None) -> Dict:
        """
        حساب إحصائيات الإصلاحات (مداخيل، مصاريف الحرفيين، والفوائد).
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                params = []
                date_filter = ""
                if start_date and end_date:
                    date_filter = " AND DATE(r.received_date) BETWEEN %s AND %s "
                    params.extend([start_date, end_date])
                
                # 1. الإحصائيات العامة
                query_stats = f"""
                    SELECT 
                        COALESCE(SUM(client_price), 0) as total_revenue,
                        COALESCE(SUM(labor_cost), 0) as total_cost
                    FROM Repairs r
                    WHERE r.status = 'Delivered' {date_filter}
                """
                cursor.execute(query_stats, tuple(params))
                stats = cursor.fetchone()
                
                total_revenue = float(stats['total_revenue'])
                total_cost = float(stats['total_cost'])
                net_profit = total_revenue - total_cost
                
                # 2. تفصيل المصلحين (الحرفيين)
                query_artisans = f"""
                    SELECT 
                        COALESCE(s.name, 'Artisan Inconnu') as artisan_name,
                        COUNT(r.id) as repairs_count,
                        COALESCE(SUM(r.labor_cost), 0) as total_paid
                    FROM Repairs r
                    LEFT JOIN Suppliers s ON r.artisan_id = s.id
                    WHERE r.status = 'Delivered' AND r.labor_cost > 0 {date_filter}
                    GROUP BY r.artisan_id, s.name
                    ORDER BY total_paid DESC
                """
                cursor.execute(query_artisans, tuple(params))
                artisan_breakdown = cursor.fetchall()
                
                return {
                    'total_revenue': total_revenue,
                    'total_cost': total_cost,
                    'net_profit': net_profit,
                    'artisan_breakdown': artisan_breakdown
                }
        except Exception as e:
            logging.error(f"Erreur get_repair_statistics : {e}")
            return {'total_revenue': 0, 'total_cost': 0, 'net_profit': 0, 'artisan_breakdown': []}