# database/__init__.py

from .base import Database

from .metal_type_manager import MetalTypeManager
from .category_manager import CategoryManager
from .storage_location_manager import StorageLocationManager

from .supplier_manager import SupplierManager
from .client_manager import ClientManager
from .supplier_transaction_manager import SupplierTransactionManager
from .client_payment_manager import ClientPaymentManager

from .inventory_manager import InventoryManager
from .sales_manager import SalesManager
from .sale_item_manager import SaleItemManager

from .repair_manager import RepairManager
from .expense_manager import ExpenseManager
from .cash_box_manager import CashBoxManager

class LabDataManager:

    def __init__(self, db_instance: Database):
        self.db = db_instance
        
        # --- 1. Master Data ---
        self.metal_types = MetalTypeManager(db_instance)
        self.categories = CategoryManager(db_instance)
        self.storage_locations = StorageLocationManager(db_instance)
        
        # --- 2. Partners ---
        self.suppliers = SupplierManager(db_instance)
        self.clients = ClientManager(db_instance)
        self.supplier_transactions = SupplierTransactionManager(db_instance)
        self.client_payments = ClientPaymentManager(db_instance)
        
        # --- 3. Operations (Inventory & Sales) ---
        self.inventory = InventoryManager(db_instance)
        self.sales = SalesManager(db_instance)
        self.sale_items = SaleItemManager(db_instance)
        
        # --- 4. Services & Treasury ---
        self.repairs = RepairManager(db_instance)
        self.expenses = ExpenseManager(db_instance)
        self.cash_box = CashBoxManager(db_instance)