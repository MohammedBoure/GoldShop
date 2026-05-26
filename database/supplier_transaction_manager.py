# database/supplier_transaction_manager.py

import logging
from typing import Dict, List, Tuple

from .supplier_manager import SupplierManager
from .system_logger import active_user_id, log_methods


@log_methods("SupplierTransactionManager")
class SupplierTransactionManager:
    """
    Compatibility facade for supplier ledger operations.

    SupplierManager is the canonical implementation. This class remains because
    older screens and helpers import `manager.supplier_transactions` directly.
    """

    def __init__(self, db_instance):
        self.db = db_instance
        self.suppliers = SupplierManager(db_instance)
        self._ensure_columns_exist()

    def _ensure_columns_exist(self) -> None:
        columns_to_add = [
            ("amount_debit", "DECIMAL(15, 2) DEFAULT 0"),
            ("amount_credit", "DECIMAL(15, 2) DEFAULT 0"),
            ("accounted_weight_debit", "DECIMAL(15, 3) DEFAULT 0"),
            ("accounted_weight_credit", "DECIMAL(15, 3) DEFAULT 0"),
            ("labor_price_per_gram", "DECIMAL(10, 2) DEFAULT 0"),
            ("fixing_price_per_gram", "DECIMAL(15, 2) DEFAULT 0"),
            ("input_metal_type_id", "INT NULL"),
            ("raw_weight", "DECIMAL(15, 3) DEFAULT 0"),
            ("supplier_account_id", "INT NULL"),
            ("operation_id", "INT NULL"),
        ]
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                try:
                    cursor.execute("ALTER TABLE SupplierTransactions MODIFY amount DECIMAL(15, 3) NOT NULL DEFAULT 0")
                except Exception:
                    pass
                for col_name, col_def in columns_to_add:
                    try:
                        cursor.execute(f"ALTER TABLE SupplierTransactions ADD COLUMN {col_name} {col_def}")
                    except Exception:
                        pass
                conn.commit()
        except Exception as exc:
            logging.error(f"Error ensuring supplier transaction columns: {exc}")

    def add_transaction(
        self,
        supplier_id,
        trans_type,
        amount_money,
        weight_gold,
        metal_id,
        labor_price,
        notes,
    ):
        """Compatibility entry point; refuses unauthenticated financial writes."""
        try:
            operator_id = active_user_id.get()
            if not operator_id:
                logging.error("Supplier transaction rejected without an authenticated user.")
                return False
            is_purchase = str(trans_type or "").upper().startswith("PURCHASE")
            is_return = str(trans_type or "").upper().startswith("RETURN")
            increases_supplier_debt = is_purchase and not is_return

            amount_money = float(amount_money or 0)
            weight_gold = float(weight_gold or 0)
            labor_price = float(labor_price or 0)
            total_labor = weight_gold * labor_price

            items = []
            if amount_money or total_labor:
                items.append(
                    {
                        "mode": "MONEY",
                        "source_id": 1,
                        "source_name": "DZD",
                        "value": amount_money + total_labor,
                        "paid_value": amount_money + total_labor,
                        "note": notes,
                    }
                )
            if weight_gold:
                source_name = "ARG" if metal_id in (6, 7, 8, 9) else "OR"
                items.append(
                    {
                        "mode": "METAL",
                        "source_id": 5 if source_name == "ARG" else 4,
                        "source_name": source_name,
                        "value": weight_gold,
                        "paid_value": weight_gold,
                        "note": notes,
                    }
                )

            if not items:
                return False

            logging.error(
                "Legacy direct supplier ledger write rejected; use supplier_operations "
                "with matching treasury evidence (supplier=%s purchase=%s user=%s).",
                supplier_id,
                increases_supplier_debt,
                operator_id,
            )
            return False
        except Exception as exc:
            logging.error(f"Supplier transaction error: {exc}", exc_info=True)
            return False

    def get_supplier_current_balance(self, supplier_id):
        balances = self.suppliers.get_supplier_current_balances(supplier_id)
        return {
            "supplier_id": supplier_id,
            "money_balance_dzd": next((b["balance"] for b in balances if b.get("code") == "DZD"), 0),
            "gold_balance_grams": next((b["balance"] for b in balances if b.get("code") == "OR"), 0),
            "silver_balance_grams": next((b["balance"] for b in balances if b.get("code") == "ARG"), 0),
        }

    def get_supplier_balance(self, supplier_id) -> Tuple[float, float]:
        return self.suppliers.get_supplier_balance(supplier_id)

    def record_purchase(self, supplier_id: int, total_cost: float, weight: float, metal_type_id: int, description: str):
        return self.add_transaction(supplier_id, "PURCHASE", total_cost, weight, metal_type_id, 0.0, description)

    def record_payment_cash(self, supplier_id: int, amount: float, description: str):
        return self.add_transaction(supplier_id, "PAYMENT", amount, 0.0, None, 0.0, description)

    def record_payment_gold(self, supplier_id: int, weight: float, metal_type_id: int, description: str):
        return self.add_transaction(supplier_id, "PAYMENT", 0.0, weight, metal_type_id, 0.0, description)

    def record_labor_cost(self, supplier_id: int, amount: float, description: str):
        return self.add_transaction(supplier_id, "PURCHASE", amount, 0.0, None, 0.0, description)

    def get_supplier_history(self, supplier_id, start_date=None, end_date=None) -> List[Dict]:
        return self.suppliers.get_supplier_history(supplier_id, start_date, end_date)

    def update_transaction(self, trans_id, new_weight=None, new_money=None, new_notes=None):
        return self.suppliers.update_transaction(
            trans_id,
            new_weight=new_weight,
            new_money=new_money,
            new_notes=new_notes,
        )

    def delete_transaction(self, trans_id: int) -> bool:
        return self.suppliers.delete_transaction(trans_id)
