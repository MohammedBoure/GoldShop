# database/sale_item_manager.py

import mysql.connector
import logging
from typing import List, Dict, Optional, Tuple

class SaleItemManager:
    """
    Gère les opérations sur les lignes de vente (SaleItems).
    Utile pour récupérer les détails d'une vente ou gérer les retours partiels (une seule pièce).
    """

    def __init__(self, db_instance):
        self.db = db_instance

    def get_items_by_sale_id(self, sale_id: int) -> List[Dict]:
        """
        Récupère tous les articles liés à une vente spécifique.
        Jointure avec Inventory, MetalTypes et Categories pour un affichage complet.
        """
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT 
                        si.id as sale_item_id,
                        si.sale_id,
                        si.sold_price,
                        si.sold_weight,
                        
                        i.id as inventory_id,
                        i.barcode,
                        i.name as product_name,
                        
                        mt.name as metal_type,
                        c.name as category_name
                        
                    FROM SaleItems si
                    JOIN Inventory i ON si.inventory_id = i.id
                    JOIN MetalTypes mt ON i.metal_type_id = mt.id
                    LEFT JOIN Categories c ON i.category_id = c.id
                    
                    WHERE si.sale_id = %s
                    ORDER BY i.name ASC
                """
                cursor.execute(query, (sale_id,))
                items = cursor.fetchall()
                logging.info(f"{len(items)} articles trouvés pour la vente #{sale_id}.")
                return items
        except Exception as e:
            logging.error(f"Erreur récupération articles vente {sale_id}: {e}")
            return []

    def return_single_item(self, sale_item_id: int) -> Tuple[bool, str]:
        """
        Gère le retour d'un SEUL article (Retour partiel) :
        1. Récupère les infos de l'article.
        2. Remet l'article en stock (Status -> 'Available').
        3. Met à jour les totaux de la vente parente (Poids et Prix).
        4. Supprime la ligne SaleItems.
        """
        conn = None
        try:
            conn = self.db.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor(dictionary=True)

            # 1. Récupérer les infos de la ligne
            cursor.execute("SELECT * FROM SaleItems WHERE id = %s FOR UPDATE", (sale_item_id,))
            item = cursor.fetchone()
            
            if not item:
                conn.rollback()
                return False, "Article introuvable."

            sale_id = item['sale_id']
            inv_id = item['inventory_id']
            price = float(item['sold_price'])
            weight = float(item['sold_weight'])

            # 2. Remettre en stock
            cursor.execute("UPDATE Inventory SET status = 'Available' WHERE id = %s", (inv_id,))

            # 3. Mettre à jour l'entête de la vente (Sales)
            # On réduit le total_price, total_weight et final_price
            # NOTE : Si la vente avait une remise (discount), elle reste fixe ici, 
            # ou vous pouvez implémenter une logique pour réduire la remise proportionnellement.
            update_sale_query = """
                UPDATE Sales 
                SET total_price = total_price - %s,
                    total_weight = total_weight - %s,
                    final_price = final_price - %s,
                    remaining_amount = GREATEST(0, (final_price - %s) - paid_amount) -- Recalcul simple
                WHERE id = %s
            """
            cursor.execute(update_sale_query, (price, weight, price, price, sale_id))

            # 4. Supprimer la ligne
            cursor.execute("DELETE FROM SaleItems WHERE id = %s", (sale_item_id,))

            conn.commit()
            logging.info(f"Article {sale_item_id} retourné avec succès. Stock restauré.")
            return True, "Article retourné et stock restauré."

        except Exception as e:
            if conn: conn.rollback()
            logging.error(f"Erreur retour article {sale_item_id}: {e}")
            return False, str(e)
        finally:
            if conn: conn.close()