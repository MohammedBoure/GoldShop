# database/sales_manager.py

import mysql.connector
import logging
from typing import List, Dict, Optional, Tuple
from decimal import Decimal

class SalesManager:
    """
    Gère les opérations de vente (Sales, SaleItems, Paiements).
    C'est le module transactionnel qui transforme le stock en argent.
    """

    def __init__(self, db_instance):
        self.db = db_instance

    def create_sale_transaction(self, client_id: int, items: List[Dict], 
                                discount: float = 0.0, paid_amount: float = 0.0, 
                                payment_method: str = "Cash") -> Tuple[bool, str]:
        """
        Crée une vente complète en une seule transaction atomique.
        
        Args:
            client_id: ID du client.
            items: Liste de dicts [{'inventory_id': 1, 'sold_price': 10000, 'weight': 5.2}, ...]
            discount: Remise globale.
            paid_amount: Montant payé immédiatement (Acompte ou Total).
            payment_method: Méthode de paiement (pour info, non stocké dans Sales mais utile pour le CashBox plus tard).
        
        Returns:
            (Success (bool), Message ou ID (str))
        """
        conn = None
        try:
            # 1. Démarrer la transaction manuelle
            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor()

            # Calculs préliminaires
            total_price = sum(item['sold_price'] for item in items)
            total_weight = sum(item['weight'] for item in items)
            final_price = total_price - discount
            
            # Validation de base
            if paid_amount > final_price:
                conn.rollback()
                return False, "Erreur: Le montant payé est supérieur au prix final."

            payment_status = 'Unpaid'
            if paid_amount >= final_price:
                payment_status = 'Paid'
            elif paid_amount > 0:
                payment_status = 'Partial'

            # 2. Créer l'entête de la vente (Sales Header)
            query_sale = """
                INSERT INTO Sales 
                (client_id, sale_date, total_weight, total_price, discount, final_price, paid_amount, payment_status)
                VALUES (%s, NOW(), %s, %s, %s, %s, %s, %s)
            """
            cursor.execute(query_sale, (client_id, total_weight, total_price, discount, final_price, paid_amount, payment_status))
            sale_id = cursor.lastrowid

            # 3. Traiter chaque article (Items)
            for item in items:
                inv_id = item['inventory_id']
                
                # Vérifier si l'article est toujours disponible (Locking)
                cursor.execute("SELECT status FROM Inventory WHERE id = %s FOR UPDATE", (inv_id,))
                status_row = cursor.fetchone()
                
                if not status_row or status_row[0] != 'Available':
                    conn.rollback()
                    return False, f"Erreur: L'article ID {inv_id} n'est plus disponible (Déjà vendu ?)."

                # Ajouter dans SaleItems
                query_item = """
                    INSERT INTO SaleItems (sale_id, inventory_id, sold_price, sold_weight)
                    VALUES (%s, %s, %s, %s)
                """
                cursor.execute(query_item, (sale_id, inv_id, item['sold_price'], item['weight']))

                # Mettre à jour le statut de l'inventaire -> 'Sold'
                cursor.execute("UPDATE Inventory SET status = 'Sold' WHERE id = %s", (inv_id,))

            # 4. Enregistrer le paiement initial dans l'historique (ClientPayments)
            if paid_amount > 0:
                query_payment = """
                    INSERT INTO ClientPayments (client_id, payment_date, amount, notes)
                    VALUES (%s, NOW(), %s, %s)
                """
                note = f"Paiement initial pour Vente #{sale_id}"
                cursor.execute(query_payment, (client_id, paid_amount, note))
                
                # Optionnel: Si vous gérez le CashBox ici, insérez aussi dans CashBox
                # cursor.execute("INSERT INTO CashBox ...")

            conn.commit()
            logging.info(f"Vente #{sale_id} créée avec succès. Total: {final_price}")
            return True, str(sale_id)

        except Exception as e:
            if conn: conn.rollback()
            logging.error(f"Erreur transaction vente : {e}")
            return False, str(e)
        finally:
            if conn: conn.close()

    def add_payment(self, sale_id: int, amount: float, notes: str = "") -> bool:
        """
        Ajoute un paiement ultérieur pour une vente (Dette).
        Met à jour Sales.paid_amount et ajoute une ligne dans ClientPayments.
        """
        conn = None
        try:
            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor(dictionary=True)

            # 1. Récupérer la vente
            cursor.execute("SELECT id, client_id, final_price, paid_amount FROM Sales WHERE id = %s FOR UPDATE", (sale_id,))
            sale = cursor.fetchone()
            
            if not sale:
                conn.rollback()
                return False

            new_paid_amount = float(sale['paid_amount']) + amount
            final_price = float(sale['final_price'])

            if new_paid_amount > final_price:
                logging.warning(f"Le montant total payé ({new_paid_amount}) dépasse le prix final ({final_price}).")
                # On pourrait bloquer, mais ici on autorise (pourboire ?) ou on ajuste.
                # Pour l'instant, on laisse passer ou on retourne False.
                pass

            new_status = 'Paid' if new_paid_amount >= final_price else 'Partial'

            # 2. Mettre à jour Sales
            cursor.execute("""
                UPDATE Sales 
                SET paid_amount = %s, payment_status = %s 
                WHERE id = %s
            """, (new_paid_amount, new_status, sale_id))

            # 3. Enregistrer dans ClientPayments
            cursor.execute("""
                INSERT INTO ClientPayments (client_id, payment_date, amount, notes)
                VALUES (%s, NOW(), %s, %s)
            """, (sale['client_id'], amount, f"Paiement pour Vente #{sale_id}. {notes}"))

            conn.commit()
            logging.info(f"Paiement de {amount} ajouté pour la vente #{sale_id}.")
            return True

        except Exception as e:
            if conn: conn.rollback()
            logging.error(f"Erreur ajout paiement : {e}")
            return False
        finally:
            if conn: conn.close()

    def get_sale_details(self, sale_id: int) -> Dict:
        """
        Récupère les détails complets d'une vente (Header + Items).
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                # Header
                query_header = """
                    SELECT s.*, c.name as client_name 
                    FROM Sales s
                    LEFT JOIN Clients c ON s.client_id = c.id
                    WHERE s.id = %s
                """
                cursor.execute(query_header, (sale_id,))
                sale = cursor.fetchone()
                
                if not sale: return None

                # Items
                query_items = """
                    SELECT si.*, i.name as item_name, i.barcode
                    FROM SaleItems si
                    JOIN Inventory i ON si.inventory_id = i.id
                    WHERE si.sale_id = %s
                """
                cursor.execute(query_items, (sale_id,))
                items = cursor.fetchall()
                
                sale['items'] = items
                return sale
        except Exception as e:
            logging.error(f"Erreur récupération détails vente {sale_id}: {e}")
            return None

    def get_sales_history(self, start_date=None, end_date=None, client_id=None) -> List[Dict]:
        """
        Récupère l'historique des ventes avec filtres.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                query = """
                    SELECT s.*, c.name as client_name
                    FROM Sales s
                    LEFT JOIN Clients c ON s.client_id = c.id
                    WHERE 1=1
                """
                params = []
                
                if client_id:
                    query += " AND s.client_id = %s"
                    params.append(client_id)
                
                if start_date and end_date:
                    query += " AND s.sale_date BETWEEN %s AND %s"
                    params.append(start_date)
                    params.append(end_date)
                
                query += " ORDER BY s.sale_date DESC"
                
                cursor.execute(query, tuple(params))
                return cursor.fetchall()
        except Exception as e:
            logging.error(f"Erreur historique ventes : {e}")
            return []
            
    def cancel_sale(self, sale_id: int) -> bool:
        """
        Annule une vente :
        1. Remet les articles en stock ('Available').
        2. Supprime (ou marque comme annulée) la vente.
        Note: Pour une vraie comptabilité, on fait plutôt un Avoir, mais ici on annule simplement.
        """
        conn = None
        try:
            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor()

            # 1. Récupérer les articles vendus
            cursor.execute("SELECT inventory_id FROM SaleItems WHERE sale_id = %s", (sale_id,))
            items = cursor.fetchall()

            # 2. Remettre en stock
            for (inv_id,) in items:
                cursor.execute("UPDATE Inventory SET status = 'Available' WHERE id = %s", (inv_id,))

            # 3. Supprimer les lignes de vente
            cursor.execute("DELETE FROM SaleItems WHERE sale_id = %s", (sale_id,))
            
            # 4. Supprimer l'entête
            cursor.execute("DELETE FROM Sales WHERE id = %s", (sale_id,))

            conn.commit()
            logging.info(f"Vente #{sale_id} annulée et stock restauré.")
            return True

        except Exception as e:
            if conn: conn.rollback()
            logging.error(f"Erreur annulation vente {sale_id}: {e}")
            return False
        finally:
            if conn: conn.close()