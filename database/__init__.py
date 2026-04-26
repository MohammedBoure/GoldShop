# database/__init__.py

from .base import Database

# --- Core Managers ---
from .user_manager import UserManager

# --- Settings & Definitions ---
from .metal_type_manager import MetalTypeManager
from .category_manager import CategoryManager
from .product_name_manager import ProductNameManager  
from .storage_location_manager import StorageLocationManager
# [NEW] الجدد
from .currency_manager import CurrencyManager
from .treasury_manager import TreasuryManager
# [NEW] مدير تصنيفات المصاريف
from .expense_category_manager import ExpenseCategoryManager 

# --- Partners ---
from .supplier_manager import SupplierManager
from .client_manager import ClientManager
from .supplier_transaction_manager import SupplierTransactionManager
from .client_payment_manager import ClientPaymentManager

# --- Inventory & Gold ---
from .inventory_manager import InventoryManager
from .gold_deposit_manager import GoldDepositManager

# --- Sales & Operations ---
from .sales_manager import SalesManager
from .sale_item_manager import SaleItemManager
from .repair_manager import RepairManager

# --- Financials & Cash Flow ---
from .expense_manager import ExpenseManager
from .cash_box_manager import CashBoxManager
from .session_manager import SessionManager
from .reconciliation_manager import ReconciliationManager

# --- Analytics & History ---
from .reports_manager import ReportsManager
from .statistics_manager import StatisticsManager
from .history_manager import HistoryManager


from .market_rates_manager import MarketRatesManager 

from .customer_manager import CustomerManager

from .treasury_metals_manager import TreasuryMetalsManager

from .invoice_note_manager import InvoiceNoteManager

from .system_log_manager import SystemLogManager
from .system_logger import active_user_id,log_methods


class LabDataManager:
    """
    Central Access Point for all database managers.
    """

    def __init__(self, db_instance: Database):
        self.db = db_instance

        # 0. User Management
        self.users = UserManager(db_instance)
        
        # 1. Master Data & Definitions
        self.metal_types = MetalTypeManager(db_instance)
        self.categories = CategoryManager(db_instance)
        self.product_names = ProductNameManager(db_instance) 
        self.storage_locations = StorageLocationManager(db_instance)
        self.currencies = CurrencyManager(db_instance)
        self.treasury = TreasuryManager(db_instance)
        
        # [ADDED] هنا تمت إضافة مدير تصنيفات المصاريف
        self.expense_categories = ExpenseCategoryManager(db_instance)
        
        # 2. Partners
        self.suppliers = SupplierManager(db_instance)
        self.clients = ClientManager(db_instance)
        self.supplier_transactions = SupplierTransactionManager(db_instance)
        self.client_payments = ClientPaymentManager(db_instance)
        
        # 3. Inventory & Physical Assets
        self.inventory = InventoryManager(db_instance)
        self.gold_deposits = GoldDepositManager(db_instance)
        
        # 4. Sales & Services
        self.sales = SalesManager(db_instance)
        self.sale_items = SaleItemManager(db_instance)
        self.repairs = RepairManager(db_instance)
        
        # 5. Financials & Cash Flow
        self.expenses = ExpenseManager(db_instance)
        self.cash_box = CashBoxManager(db_instance)
        
        # 6. Shift Management & Audit
        self.sessions = SessionManager(db_instance)
        self.reconciliation = ReconciliationManager(db_instance)

        # 7. Analytics & Logs
        self.reports = ReportsManager(db_instance)
        self.stats = StatisticsManager(db_instance)
        self.history = HistoryManager(db_instance)

        self.market = MarketRatesManager(db_instance)

        self.customers = CustomerManager(self.db)

        self.treasury_metals = TreasuryMetalsManager(self.db)

        self.invoice_notes = InvoiceNoteManager(db_instance)

        self.system_log = SystemLogManager(db_instance)