import mysql.connector
from mysql.connector import errorcode, pooling
import logging
from contextlib import contextmanager
from datetime import datetime, date, timedelta
import os
import shutil
from decimal import Decimal
import pandas as pd
import sys
import codecs
import zipfile
import json
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
import functools
import logging
import sqlalchemy
import hashlib

# --- Force UTF-8 Encoding ---
try:
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
except (AttributeError, TypeError):
    try:
        sys.stdout = codecs.getwriter('utf-8')(sys.stdout.buffer, 'strict')
        sys.stderr = codecs.getwriter('utf-8')(sys.stderr.buffer, 'strict')
    except Exception as e:
        print(f"Warning: Could not force console to UTF-8. {e}")

# --- Logging Setup ---
root_logger = logging.getLogger()
if root_logger.hasHandlers():
    for handler in root_logger.handlers:
        root_logger.removeHandler(handler)

def get_external_path(filename):
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(os.path.dirname(sys.executable), filename)
    return os.path.join(os.path.abspath("."), filename)

log_file = get_external_path("app.log")
logging.basicConfig(
    level=logging.DEBUG, 
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(log_file, encoding='utf-8') 
    ]
)
logger = logging.getLogger("JEWELLERY_SYS")

# --- Constants ---
TABLE_IMPORT_ORDER = [
    'Users', 'MetalTypes', 'Categories', 'ProductNames', 'StorageLocations', 
    'Currencies', 'TreasuryLocations', 'ExpenseCategories', 'InvoiceNotes',
    'Suppliers', 'Clients', 'PartnerInitialBalances', 'TreasuryMetals',
    'RegisterSessions', 'SessionAudits', 'SessionAuditDetails', 'SessionReconciliations',
    'Inventory', 'Sales', 'SaleItems', 'ClientPayments', 'ClientWalletTransactions',
    'Repairs', 'SupplierTransactions', 'Expenses', 'MoneyTransactions', 
    'ClientGoldDeposits', 'ProductHistory', 'SystemLogs', 'BlackMarketRates'
]

ARCHIVE_VIEW_FLAG_FILE = 'archive_view.flag'

# --- JSON Encoder ---
class CustomJSONEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, (datetime, date)):
            return obj.isoformat()
        if isinstance(obj, Decimal):
            return float(obj)
        return super().default(obj)

# --- Database Class ---
class Database:
    _instance = None
    _pool = None 

    def __new__(cls, *args, **kwargs):
        if not cls._instance:
            cls._instance = super(Database, cls).__new__(cls, *args, **kwargs)
        return cls._instance
    
    def __init__(self):
        if hasattr(self, 'db_config'):
            return
        
        env_path = get_external_path(".env")
        load_dotenv(env_path)
        
        self.db_config = {
            'host': os.getenv('DB_HOST', 'localhost'),
            'user': os.getenv('DB_USER', 'root'),
            'password': os.getenv('DB_PASSWORD', ''),
            'database': os.getenv('DB_NAME', 'JewelleryDB'), 
            'port': int(os.getenv('DB_PORT', 3306))
        }
        
        if not all([self.db_config['user']]):
            pass

        self._ensure_database_exists()

        if Database._pool is None:
            try:
                Database._pool = pooling.MySQLConnectionPool(
                    pool_name="jewel_pool",
                    pool_size=10,
                    pool_reset_session=True,
                    use_pure=True,
                    auth_plugin='mysql_native_password',
                    **self.db_config
                )
                logging.info("🚀 Connection Pool initialized successfully.")
            except Exception as e:
                logging.error(f"❌ Failed to initialize Connection Pool: {e}")
                raise

        try:
            import urllib.parse
            password_encoded = urllib.parse.quote_plus(self.db_config['password'])
            db_url = (f"mysql+mysqlconnector://{self.db_config['user']}:{password_encoded}"
                    f"@{self.db_config['host']}:{self.db_config['port']}/{self.db_config['database']}")
            self.engine = create_engine(db_url, connect_args={'use_pure': True, 'auth_plugin': 'mysql_native_password'}, echo=False)
        except Exception as e:
            logging.error(f"Failed to create SQLAlchemy engine: {e}")

        self._initialize_schema()

    def _ensure_database_exists(self):
        try:
            conn_config = self.db_config.copy()
            db_name = conn_config.pop('database')
            conn_config['use_pure'] = True
            conn_config['auth_plugin'] = 'mysql_native_password'

            with mysql.connector.connect(**conn_config) as conn:
                cursor = conn.cursor()
                cursor.execute(f"CREATE DATABASE IF NOT EXISTS {db_name} CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;")
                logging.info(f"✅ Database '{db_name}' verified/created.")
        except mysql.connector.Error as err:
            logging.error(f"❌ Could not verify/create database: {err}")
            raise

    @contextmanager
    def get_db_connection(self):
        conn = None
        try:
            conn = Database._pool.get_connection()
            yield conn
            conn.commit()
        except mysql.connector.Error as err:
            logging.error(f"Database error: {err}")
            if conn: conn.rollback()
            raise
        finally:
            if conn and conn.is_connected():
                conn.close()

    def get_raw_connection(self):
        return Database._pool.get_connection()
    
    def _initialize_schema(self):        
        schema_queries = [
            """CREATE TABLE IF NOT EXISTS Users (
                id INT PRIMARY KEY AUTO_INCREMENT,
                username VARCHAR(50) UNIQUE NOT NULL,
                password_hash VARCHAR(255) NOT NULL,
                full_name VARCHAR(100),
                role ENUM('Admin', 'Manager', 'Sales', 'Artisan') DEFAULT 'Sales',
                is_active BOOLEAN DEFAULT TRUE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                permissions JSON DEFAULT NULL
            );""",

            """CREATE TABLE IF NOT EXISTS TreasuryMetals (
                id INT PRIMARY KEY AUTO_INCREMENT,
                location_id INT NOT NULL,
                currency_id INT NOT NULL,
                gross_weight DECIMAL(10, 3) NOT NULL,
                loss_weight DECIMAL(10, 3) DEFAULT 0,
                net_weight DECIMAL(10, 3) AS (gross_weight - loss_weight) STORED,
                purity DECIMAL(5, 1) NOT NULL,
                is_assayed BOOLEAN DEFAULT FALSE,
                description TEXT,
                status ENUM('AVAILABLE', 'CONSUMED', 'TRANSFERRED') DEFAULT 'AVAILABLE',
                added_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                consumed_at DATETIME NULL,
                added_by_user_id INT NULL,
                FOREIGN KEY (location_id) REFERENCES TreasuryLocations(id),
                FOREIGN KEY (currency_id) REFERENCES Currencies(id),
                FOREIGN KEY (added_by_user_id) REFERENCES Users(id) ON DELETE SET NULL
            );""",
            
            """CREATE TABLE IF NOT EXISTS MetalTypes (
                id INT PRIMARY KEY AUTO_INCREMENT,
                name VARCHAR(50) NOT NULL,
                purity_value DECIMAL(5, 1) NOT NULL,
                metal_category ENUM('GOLD', 'SILVER') NOT NULL DEFAULT 'GOLD',
                description VARCHAR(100),
                invoice_display_name VARCHAR(255)
            );""",
            """ALTER TABLE MetalTypes
            ADD COLUMN metal_category ENUM('GOLD', 'SILVER') NOT NULL DEFAULT 'GOLD';""",
            """ALTER TABLE MetalTypes
            ADD COLUMN invoice_display_name VARCHAR(255) DEFAULT NULL;""",

            """INSERT IGNORE INTO MetalTypes (id, name, purity_value, metal_category) VALUES 
                (1, 'Imp 750', 750.0, 'GOLD'),
                (2, 'Loc 705', 705.0, 'GOLD'),
                (3, 'Loc 710', 710.0, 'GOLD'),
                (4, '21k', 875.0, 'GOLD'),
                (5, '24k', 999.0, 'GOLD'),
                (6, 'Argent 925', 925.0, 'SILVER'),
                (7, 'Argent 800', 800.0, 'SILVER'),
                (8, 'Argent 999', 999.9, 'SILVER'),
                (9, 'Argent 500', 500.0, 'SILVER'),
                (10, 'Loc 730', 730.0, 'GOLD');""",

            """CREATE TABLE IF NOT EXISTS Categories (
                id INT PRIMARY KEY AUTO_INCREMENT,
                name VARCHAR(100) NOT NULL,
                invoice_display_name VARCHAR(255)
            );""",
            """ALTER TABLE Categories
            ADD COLUMN invoice_display_name VARCHAR(255) DEFAULT NULL;""",

            """CREATE TABLE IF NOT EXISTS ProductNames (
                id INT PRIMARY KEY AUTO_INCREMENT,
                name VARCHAR(200) NOT NULL UNIQUE
            );""",

            """INSERT IGNORE INTO ProductNames (name) VALUES 
            ('Bague'), ('Alliance'), ('Solitaire'), ('Chevalière'), ('Demi-alliance'),
            ('Bracelet'), ('Gourmette'), ('Jonc'), ('Demi-jonc'), ('Chaîne de cheville'),
            ('Collier'), ('Chaîne'), ('Sautoir'), ('Ras de cou'),
            ('Boucles d''oreilles'), ('Créoles'), ('Puces d''oreilles'), ('Dormeuses'),
            ('Pendentif'), ('Médaillon'), ('Croix'), ('Main de Fatma'),
            ('Parure'), ('Demi-parure'), ('Montre'), 
            ('Broche'), ('Boutons de manchette'), ('Pince à cravate'), ('Piercing'), ('Ceinture en or');""",

            """CREATE TABLE IF NOT EXISTS StorageLocations (
                id INT PRIMARY KEY AUTO_INCREMENT,
                name VARCHAR(100) NOT NULL
            );""",

            """CREATE TABLE IF NOT EXISTS Currencies (
                id INT PRIMARY KEY AUTO_INCREMENT,
                code VARCHAR(10) NOT NULL UNIQUE,
                name VARCHAR(50),
                symbol VARCHAR(10),
                exchange_rate DECIMAL(15, 4) DEFAULT 1.0000,
                is_base BOOLEAN DEFAULT FALSE 
            );""",
            
            """INSERT IGNORE INTO Currencies (id, code, name, symbol, is_base) VALUES 
            (1, 'DZD', 'Dinar Algérien', 'DA', TRUE),
            (2, 'USD', 'US Dollar', '$', FALSE),
            (3, 'EUR', 'Euro', '€', FALSE),
            (4, 'OR', 'Or', 'g', FALSE),
            (5, 'ARG', 'Argent', 'g', FALSE),
            (6, 'TPE', 'TPE', 'DA', FALSE);""",

            """CREATE TABLE IF NOT EXISTS TreasuryLocations (
                id INT PRIMARY KEY AUTO_INCREMENT,
                name VARCHAR(100) NOT NULL,
                type ENUM('SAFE', 'REGISTER') NOT NULL DEFAULT 'REGISTER',
                description TEXT,
                is_active BOOLEAN DEFAULT TRUE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );""",

            """INSERT IGNORE INTO TreasuryLocations (id, name, type, description) VALUES 
            (1, 'Coffre Principal', 'SAFE', 'Coffre-fort central du magasin'),
            (2, 'Caisse 01', 'REGISTER', 'Boîte de vente n°1');""",

            """CREATE TABLE IF NOT EXISTS RegisterSessions (
                id INT PRIMARY KEY AUTO_INCREMENT,
                location_id INT NOT NULL,
                user_id INT NOT NULL,
                opened_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                closed_at DATETIME,
                status ENUM('OPEN', 'CLOSED') DEFAULT 'OPEN',
                opening_amount DECIMAL(15, 2) DEFAULT 0,
                opening_note TEXT,
                closing_note TEXT,
                FOREIGN KEY (location_id) REFERENCES TreasuryLocations(id),
                FOREIGN KEY (user_id) REFERENCES Users(id)
            );""",

            """CREATE TABLE IF NOT EXISTS InvoiceNotes (
                id INT PRIMARY KEY AUTO_INCREMENT,
                note_text VARCHAR(255) UNIQUE NOT NULL
            );""",

            """CREATE TABLE IF NOT EXISTS SessionReconciliations (
                id INT PRIMARY KEY AUTO_INCREMENT,
                session_id INT NOT NULL,
                currency_id INT NOT NULL,
                expected_amount DECIMAL(15, 2) DEFAULT 0,
                counted_amount DECIMAL(15, 2) DEFAULT 0,
                difference DECIMAL(15, 2) AS (counted_amount - expected_amount) STORED,
                FOREIGN KEY (session_id) REFERENCES RegisterSessions(id) ON DELETE CASCADE,
                FOREIGN KEY (currency_id) REFERENCES Currencies(id)
            );""",

            """CREATE TABLE IF NOT EXISTS Suppliers (
                id INT PRIMARY KEY AUTO_INCREMENT,
                name VARCHAR(150) NOT NULL,
                phone VARCHAR(20),
                address TEXT,
                supplier_type ENUM('SUPPLIER', 'ARTISAN', 'BOTH') DEFAULT 'SUPPLIER', 
                specialization VARCHAR(100), 
                is_active BOOLEAN DEFAULT TRUE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );""",

            """CREATE TABLE IF NOT EXISTS ClientWalletTransactions (
                id INT PRIMARY KEY AUTO_INCREMENT,
                client_id INT NOT NULL,
                currency_id INT NOT NULL DEFAULT 1,
                transaction_date DATETIME DEFAULT CURRENT_TIMESTAMP,
                transaction_type ENUM('DEPOSIT', 'WITHDRAWAL') NOT NULL,
                amount DECIMAL(15, 2) NOT NULL,
                description TEXT,
                user_id INT,
                FOREIGN KEY (client_id) REFERENCES Clients(id) ON DELETE CASCADE,
                FOREIGN KEY (currency_id) REFERENCES Currencies(id),
                FOREIGN KEY (user_id) REFERENCES Users(id) ON DELETE SET NULL
            );""",

            """CREATE TABLE IF NOT EXISTS PartnerInitialBalances (
                id INT PRIMARY KEY AUTO_INCREMENT,
                partner_type ENUM('SUPPLIER', 'CLIENT') NOT NULL,
                partner_id INT NOT NULL,
                currency_id INT NULL,           
                metal_type_id INT NULL,         
                initial_amount DECIMAL(15, 3) DEFAULT 0,
                FOREIGN KEY (currency_id) REFERENCES Currencies(id),
                FOREIGN KEY (metal_type_id) REFERENCES MetalTypes(id)
            );""",

            """CREATE TABLE IF NOT EXISTS Clients (
                id INT PRIMARY KEY AUTO_INCREMENT,
                name VARCHAR(150) NOT NULL,
                phone VARCHAR(20),
                address TEXT,
                notes TEXT
            );""",
            
            """INSERT IGNORE INTO Clients (id, name, notes) 
               VALUES (1, 'Client Passager', 'Client par défaut pour vente comptoir');""",

            """CREATE TABLE IF NOT EXISTS Inventory (
                id INT PRIMARY KEY AUTO_INCREMENT,
                barcode VARCHAR(50) UNIQUE,
                name VARCHAR(200) NOT NULL,
                category_id INT,
                metal_type_id INT NULL,
                item_type ENUM('WEIGHT', 'PIECE') DEFAULT 'WEIGHT', 
                weight DECIMAL(10, 3) NULL, 
                remaining_weight DECIMAL(10, 3) NULL,
                quantity INT DEFAULT 1, 
                remaining_quantity INT DEFAULT 1, 
                metal_cost_per_gram DECIMAL(10, 2) DEFAULT 0, 
                labor_cost_per_gram DECIMAL(10, 2) DEFAULT 0, 
                total_cost DECIMAL(15, 2) DEFAULT 0, 
                initial_cost DECIMAL(15, 2) DEFAULT 0,        
                profit_margin DECIMAL(10, 2) DEFAULT 0,
                margin_type ENUM('FIXED', 'PERCENTAGE') DEFAULT 'FIXED',
                selling_price DECIMAL(15, 2) DEFAULT 0,
                status ENUM('Available', 'Sold', 'Partially_Sold', 'Reserved', 'Scrap', 'Repair', 'Lost') DEFAULT 'Available',
                reserved_for_client_id INT NULL, 
                location_id INT,
                image_url VARCHAR(255),
                supplier_id INT,
                entry_date DATETIME DEFAULT CURRENT_TIMESTAMP,
                sold_at DATETIME,
                sold_price DECIMAL(15, 2),
                FOREIGN KEY (category_id) REFERENCES Categories(id) ON DELETE SET NULL,
                FOREIGN KEY (metal_type_id) REFERENCES MetalTypes(id),
                FOREIGN KEY (supplier_id) REFERENCES Suppliers(id) ON DELETE SET NULL,
                FOREIGN KEY (location_id) REFERENCES StorageLocations(id) ON DELETE SET NULL,
                FOREIGN KEY (reserved_for_client_id) REFERENCES Clients(id) ON DELETE SET NULL 
            );""",

            """CREATE TABLE IF NOT EXISTS SupplierTransactions (
                id INT PRIMARY KEY AUTO_INCREMENT,
                supplier_id INT NOT NULL,
                transaction_date DATETIME DEFAULT CURRENT_TIMESTAMP,
                type VARCHAR(50) DEFAULT 'PAYMENT',
                currency_id INT NULL,           
                metal_type_id INT NULL,         
                amount DECIMAL(15, 3) NOT NULL, 
                description TEXT,
                FOREIGN KEY (supplier_id) REFERENCES Suppliers(id) ON DELETE CASCADE,
                FOREIGN KEY (currency_id) REFERENCES Currencies(id),
                FOREIGN KEY (metal_type_id) REFERENCES MetalTypes(id)
            );""",

            """CREATE TABLE IF NOT EXISTS Sales (
                id INT PRIMARY KEY AUTO_INCREMENT,
                client_id INT,
                sale_date DATETIME DEFAULT CURRENT_TIMESTAMP,
                currency_id INT DEFAULT 1, 
                total_weight DECIMAL(10, 3) DEFAULT 0,
                total_cost DECIMAL(15, 2) DEFAULT 0,  
                total_amount DECIMAL(15, 2) NOT NULL,    
                discount DECIMAL(15, 2) DEFAULT 0,
                total_facon DECIMAL(15, 2) DEFAULT 0,    
                final_amount DECIMAL(15, 2) NOT NULL,   
                paid_amount DECIMAL(15, 2) DEFAULT 0,
                remaining_amount DECIMAL(15, 2) GENERATED ALWAYS AS (final_amount - paid_amount) STORED,
                paid_weight DECIMAL(10, 3) DEFAULT 0,     
                remaining_weight DECIMAL(10, 3) DEFAULT 0,
                payment_status ENUM('Paid', 'Partial', 'Unpaid') DEFAULT 'Unpaid',
                FOREIGN KEY (client_id) REFERENCES Clients(id) ON DELETE SET NULL,
                FOREIGN KEY (currency_id) REFERENCES Currencies(id)
            );""",
            
            """CREATE TABLE IF NOT EXISTS SaleItems (
                id INT PRIMARY KEY AUTO_INCREMENT,
                sale_id INT NOT NULL,
                inventory_id INT NOT NULL,
                sold_price DECIMAL(15, 2),
                sold_weight DECIMAL(10, 3),
                cost_price DECIMAL(15, 2) DEFAULT 0,
                initial_cost DECIMAL(15, 2) DEFAULT 0,
                metal_rate_at_sale DECIMAL(15, 2) DEFAULT 0,
                item_paid_weight DECIMAL(10, 3) DEFAULT 0,
                is_delivered BOOLEAN DEFAULT FALSE,
                delivery_date DATETIME NULL,
                FOREIGN KEY (sale_id) REFERENCES Sales(id) ON DELETE CASCADE,
                FOREIGN KEY (inventory_id) REFERENCES Inventory(id)
            );""",
            """ALTER TABLE SaleItems 
                ADD COLUMN item_paid_weight DECIMAL(10, 3) DEFAULT 0,
                ADD COLUMN is_delivered BOOLEAN DEFAULT FALSE,       
                ADD COLUMN delivery_date DATETIME NULL;""",            

            """CREATE TABLE IF NOT EXISTS ClientPayments (
                id INT PRIMARY KEY AUTO_INCREMENT,
                client_id INT NOT NULL,
                sale_id INT NULL,
                inventory_id INT NULL,
                
                payment_date DATETIME DEFAULT CURRENT_TIMESTAMP,
                
                amount DECIMAL(15, 2) NOT NULL,
                used_amount DECIMAL(15, 2) DEFAULT 0,
                remaining_amount DECIMAL(15, 2) GENERATED ALWAYS AS (amount - used_amount) STORED,
                
                payment_type VARCHAR(50) DEFAULT 'VERSEMENT_LIBRE', 
                
                payment_state ENUM('UNUSED', 'PARTIALLY_USED', 'FULLY_USED') GENERATED ALWAYS AS (
                    CASE 
                        WHEN used_amount = 0 THEN 'UNUSED'
                        WHEN used_amount > 0 AND used_amount < amount THEN 'PARTIALLY_USED'
                        ELSE 'FULLY_USED'
                    END
                ) STORED,
                
                -- 🟢 الحقول الجديدة الخاصة بنظام التسبيق بالأوزان
                metal_rate_at_payment DECIMAL(15, 2) DEFAULT 0,  
                purchased_weight DECIMAL(10, 3) DEFAULT 0,       
                
                notes TEXT,
                user_id INT,
                
                FOREIGN KEY (client_id) REFERENCES Clients(id) ON DELETE CASCADE,
                FOREIGN KEY (sale_id) REFERENCES Sales(id) ON DELETE CASCADE,
                FOREIGN KEY (inventory_id) REFERENCES Inventory(id) ON DELETE SET NULL,
                FOREIGN KEY (user_id) REFERENCES Users(id) ON DELETE SET NULL,
                
                INDEX (client_id),
                INDEX (payment_state),
                INDEX (payment_date)
            );""",
            """ALTER TABLE ClientPayments ADD COLUMN payment_type VARCHAR(50) DEFAULT 'VERSEMENT_LIBRE';""",

            """ALTER TABLE ClientPayments ADD COLUMN sale_id INT NULL AFTER client_id;""",
            """ALTER TABLE ClientPayments ADD COLUMN inventory_id INT NULL AFTER sale_id;""",
            """ALTER TABLE ClientPayments ADD COLUMN user_id INT NULL AFTER notes;""",
            """ALTER TABLE ClientPayments ADD COLUMN used_amount DECIMAL(15, 2) DEFAULT 0 AFTER amount;""",

            """ALTER TABLE ClientPayments ADD COLUMN remaining_amount DECIMAL(15, 2) GENERATED ALWAYS AS (amount - used_amount) STORED AFTER used_amount;""",
            """ALTER TABLE ClientPayments ADD COLUMN payment_state ENUM('UNUSED', 'PARTIALLY_USED', 'FULLY_USED') GENERATED ALWAYS AS (
                CASE 
                    WHEN used_amount = 0 THEN 'UNUSED'
                    WHEN used_amount > 0 AND used_amount < amount THEN 'PARTIALLY_USED'
                    ELSE 'FULLY_USED'
                END
            ) STORED AFTER remaining_amount;""",
            """ALTER TABLE ClientPayments ADD COLUMN metal_rate_at_payment DECIMAL(15, 2) DEFAULT 0 AFTER payment_state;""",
            """ALTER TABLE ClientPayments ADD COLUMN purchased_weight DECIMAL(10, 3) DEFAULT 0 AFTER metal_rate_at_payment;""",

            """ALTER TABLE ClientPayments ADD CONSTRAINT fk_clientpayments_sale FOREIGN KEY (sale_id) REFERENCES Sales(id) ON DELETE CASCADE;""",
            """ALTER TABLE ClientPayments ADD CONSTRAINT fk_clientpayments_inventory FOREIGN KEY (inventory_id) REFERENCES Inventory(id) ON DELETE SET NULL;""",
            """ALTER TABLE ClientPayments ADD CONSTRAINT fk_clientpayments_user FOREIGN KEY (user_id) REFERENCES Users(id) ON DELETE SET NULL;""",

            """ALTER TABLE ClientPayments ADD INDEX idx_client_payments_state (client_id, payment_state);""",
            """ALTER TABLE ClientPayments ADD INDEX idx_payment_date (payment_date);""",

            """CREATE TABLE IF NOT EXISTS ExpenseCategories (
                id INT PRIMARY KEY AUTO_INCREMENT,
                name VARCHAR(100) NOT NULL UNIQUE
            );""",

            """INSERT IGNORE INTO ExpenseCategories (name) VALUES 
            ('Loyer'), ('Électricité'), ('Eau'), ('Internet'), 
            ('Transport'), ('Repas'), ('Salaires'), ('Maintenance'), 
            ('Fournitures'), ('Impôts'), ('Zakat'), 
            ('Perte de Fonte (Argent)'), ('Perte de Fonte (Or)'),
            ('Autre');""",

            """CREATE TABLE IF NOT EXISTS Expenses (
                id INT PRIMARY KEY AUTO_INCREMENT,
                expense_date DATETIME DEFAULT CURRENT_TIMESTAMP,
                
                expense_category_id INT, 
                
                amount DECIMAL(15, 2) NOT NULL,
                exchange_rate_at_time DECIMAL(15, 4) DEFAULT 1.0000, -- 🟢 الحقل المضاف الجديد!
                description TEXT,
                expense_type ENUM('OPERATIONAL', 'PERSONAL_DRAWING', 'ZAKAT') DEFAULT 'OPERATIONAL',
                beneficiary_name VARCHAR(100),
                currency_id INT DEFAULT 1,
                location_id INT NULL,
                
                FOREIGN KEY (expense_category_id) REFERENCES ExpenseCategories(id) ON DELETE SET NULL,
                CONSTRAINT fk_expenses_currency FOREIGN KEY (currency_id) REFERENCES Currencies(id) ON DELETE SET NULL ON UPDATE CASCADE,
                CONSTRAINT fk_expenses_location FOREIGN KEY (location_id) REFERENCES TreasuryLocations(id) ON DELETE SET NULL ON UPDATE CASCADE
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;""",
            
            # 🟢 سكريبت التحديث التلقائي: سيضيف العمود إلى الجداول القديمة دون مسحها!
            """ALTER TABLE Expenses ADD COLUMN exchange_rate_at_time DECIMAL(15, 4) DEFAULT 1.0000;""",

            """CREATE TABLE IF NOT EXISTS MoneyTransactions (
                id INT PRIMARY KEY AUTO_INCREMENT,
                transaction_date DATETIME DEFAULT CURRENT_TIMESTAMP,
                client_id INT NULL,
                location_id INT NOT NULL, 
                currency_id INT NOT NULL DEFAULT 1, 
                amount DECIMAL(15, 3) NOT NULL, 
                transaction_type VARCHAR(50) NOT NULL, 
                description TEXT,
                session_id INT,
                related_sale_id INT,
                related_expense_id INT,
                related_supplier_transaction_id INT,
                related_payment_id INT,
                transfer_related_id INT,
                user_id INT,                  

                FOREIGN KEY (location_id) REFERENCES TreasuryLocations(id),
                FOREIGN KEY (currency_id) REFERENCES Currencies(id),
                FOREIGN KEY (session_id) REFERENCES RegisterSessions(id) ON DELETE SET NULL,
                FOREIGN KEY (related_sale_id) REFERENCES Sales(id) ON DELETE SET NULL,
                FOREIGN KEY (related_expense_id) REFERENCES Expenses(id) ON DELETE SET NULL,
                FOREIGN KEY (related_supplier_transaction_id) REFERENCES SupplierTransactions(id) ON DELETE SET NULL,
                FOREIGN KEY (related_payment_id) REFERENCES ClientPayments(id) ON DELETE SET NULL,
                FOREIGN KEY (user_id) REFERENCES Users(id) ON DELETE SET NULL,
                FOREIGN KEY (client_id) REFERENCES Clients(id) ON DELETE SET NULL
            );""",
            """ALTER TABLE MoneyTransactions ADD COLUMN client_id INT NULL AFTER transaction_date;""",
            """ALTER TABLE MoneyTransactions ADD CONSTRAINT fk_money_transactions_client FOREIGN KEY (client_id) REFERENCES Clients(id) ON DELETE SET NULL;""",

            """CREATE TABLE IF NOT EXISTS Repairs (
                id INT PRIMARY KEY AUTO_INCREMENT,
                client_name VARCHAR(150) NOT NULL,
                client_phone VARCHAR(20),         
                item_description TEXT,

                task_type ENUM('Reparation', 'Nettoyage', 'Soudage', 'Other') DEFAULT 'Reparation',
                task_description TEXT,

                weight_in DECIMAL(15, 3),      
                weight_added DECIMAL(15, 3) DEFAULT 0, 
                gold_source ENUM('SHOP', 'ARTISAN') DEFAULT 'SHOP', 
                weight_out DECIMAL(15, 3),     

                labor_cost DECIMAL(15, 2) DEFAULT 0,     
                labor_currency_id INT DEFAULT 1,         
                client_price DECIMAL(15, 2) DEFAULT 0,

                status ENUM('Received', 'SentToArtisan', 'Ready', 'Delivered') DEFAULT 'Received',
                current_location VARCHAR(100) DEFAULT 'Atelier',

                artisan_id INT,
                received_date DATETIME DEFAULT CURRENT_TIMESTAMP,
                delivery_date DATE,

                FOREIGN KEY (artisan_id) REFERENCES Suppliers(id) ON DELETE SET NULL,
                FOREIGN KEY (labor_currency_id) REFERENCES Currencies(id) ON DELETE SET NULL
            );""",
            """ALTER TABLE Repairs 
            ADD COLUMN task_type ENUM('Reparation', 'Nettoyage', 'Soudage', 'Other') 
            DEFAULT 'Reparation' AFTER item_description;""",

            """ALTER TABLE Repairs 
            ADD COLUMN task_description TEXT 
            AFTER task_type;""",

            """CREATE TABLE IF NOT EXISTS ClientGoldDeposits (
                id INT PRIMARY KEY AUTO_INCREMENT,
                depositor_name VARCHAR(150) NOT NULL, 
                depositor_phone VARCHAR(50),
                depositor_cni VARCHAR(50),
                metal_type_id INT NOT NULL,
                weight DECIMAL(10, 3) NOT NULL,
                transaction_type ENUM('DEPOSIT', 'WITHDRAWAL') NOT NULL,
                transaction_date DATETIME DEFAULT CURRENT_TIMESTAMP,
                item_description TEXT,
                status ENUM('HELD', 'RETURNED') DEFAULT 'HELD',
                image_url VARCHAR(255),
                notes TEXT,
                created_by_user_id INT,
                FOREIGN KEY (metal_type_id) REFERENCES MetalTypes(id),
                FOREIGN KEY (created_by_user_id) REFERENCES Users(id)
            );""",

            """CREATE TABLE IF NOT EXISTS ProductHistory (
                id INT PRIMARY KEY AUTO_INCREMENT,
                inventory_id INT NOT NULL,
                user_id INT,
                action_date DATETIME DEFAULT CURRENT_TIMESTAMP,
                action_type VARCHAR(50) NOT NULL,
                old_value VARCHAR(255),
                new_value VARCHAR(255),
                notes TEXT,
                FOREIGN KEY (inventory_id) REFERENCES Inventory(id) ON DELETE CASCADE,
                FOREIGN KEY (user_id) REFERENCES Users(id) ON DELETE SET NULL
            );""",

            """CREATE TABLE IF NOT EXISTS SystemLogs (
                id INT PRIMARY KEY AUTO_INCREMENT,
                user_id INT,
                log_date DATETIME DEFAULT CURRENT_TIMESTAMP,
                module VARCHAR(50), 
                action VARCHAR(100),
                details TEXT,
                ip_address VARCHAR(50),
                FOREIGN KEY (user_id) REFERENCES Users(id) ON DELETE SET NULL
            );""",

            

            
        ]
        view_queries = [
            """CREATE OR REPLACE VIEW SupplierBalanceView AS
            SELECT 
                s.id AS supplier_id,
                s.name AS supplier_name,
                (COALESCE((SELECT SUM(initial_amount) FROM PartnerInitialBalances WHERE partner_id=s.id AND partner_type='SUPPLIER' AND currency_id = 1), 0) +
                 COALESCE((SELECT SUM(amount) FROM SupplierTransactions WHERE supplier_id=s.id AND currency_id = 1 AND type='PURCHASE'), 0) -
                 COALESCE((SELECT SUM(amount) FROM SupplierTransactions WHERE supplier_id=s.id AND currency_id = 1 AND type='PAYMENT'), 0)) AS money_balance_dzd,
                (COALESCE((SELECT SUM(initial_amount) FROM PartnerInitialBalances WHERE partner_id=s.id AND partner_type='SUPPLIER' AND metal_type_id IN (1,2,3,4,5)), 0) +
                 COALESCE((SELECT SUM(amount) FROM SupplierTransactions WHERE supplier_id=s.id AND metal_type_id IN (1,2,3,4,5) AND type='PURCHASE'), 0) -
                 COALESCE((SELECT SUM(amount) FROM SupplierTransactions WHERE supplier_id=s.id AND metal_type_id IN (1,2,3,4,5) AND type='PAYMENT'), 0)) AS gold_balance_grams,
                (COALESCE((SELECT SUM(initial_amount) FROM PartnerInitialBalances WHERE partner_id=s.id AND partner_type='SUPPLIER' AND metal_type_id IN (6,7)), 0) +
                 COALESCE((SELECT SUM(amount) FROM SupplierTransactions WHERE supplier_id=s.id AND metal_type_id IN (6,7) AND type='PURCHASE'), 0) -
                 COALESCE((SELECT SUM(amount) FROM SupplierTransactions WHERE supplier_id=s.id AND metal_type_id IN (6,7) AND type='PAYMENT'), 0)) AS silver_balance_grams
            FROM Suppliers s;""",

            """CREATE TABLE IF NOT EXISTS BlackMarketRates (
                id INT PRIMARY KEY AUTO_INCREMENT,
                currency_name VARCHAR(50) NOT NULL,
                buy_price DECIMAL(10, 2) DEFAULT 0,
                sell_price DECIMAL(10, 2) DEFAULT 0,
                retrieved_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                source VARCHAR(100) DEFAULT 'carcost.cc'
            );""",

            """CREATE TABLE IF NOT EXISTS SessionAudits (
                id INT PRIMARY KEY AUTO_INCREMENT,
                session_id INT NOT NULL,
                auditor_id INT,
                audit_time DATETIME DEFAULT CURRENT_TIMESTAMP,
                notes TEXT,
                FOREIGN KEY (session_id) REFERENCES RegisterSessions(id) ON DELETE CASCADE,
                FOREIGN KEY (auditor_id) REFERENCES Users(id) ON DELETE SET NULL
            );""",

            """CREATE TABLE IF NOT EXISTS SessionAuditDetails (
                id INT PRIMARY KEY AUTO_INCREMENT,
                audit_id INT NOT NULL,
                currency_id INT NOT NULL,
                expected_amount DECIMAL(15, 2) DEFAULT 0,
                counted_amount DECIMAL(15, 2) DEFAULT 0,
                difference DECIMAL(15, 2) AS (counted_amount - expected_amount) STORED,
                FOREIGN KEY (audit_id) REFERENCES SessionAudits(id) ON DELETE CASCADE,
                FOREIGN KEY (currency_id) REFERENCES Currencies(id)
            );""",
            
            """CREATE OR REPLACE VIEW ZakatEstimationView AS
            SELECT 
                (SELECT COALESCE(SUM(weight), 0) FROM Inventory WHERE status = 'Available') AS total_gold_weight,
                (SELECT COALESCE(SUM(amount), 0) FROM MoneyTransactions WHERE currency_id = 1) AS cash_balance_dzd,
                (SELECT COALESCE(SUM(remaining_amount), 0) FROM Sales WHERE payment_status != 'Paid') AS receivables_clients,
                (SELECT SUM(money_balance_dzd) FROM SupplierBalanceView WHERE money_balance_dzd > 0) AS payables_suppliers_money;"""
        ]
        
        index_queries = [
            "CREATE INDEX idx_inv_barcode ON Inventory(barcode);",
            "CREATE INDEX idx_inv_status ON Inventory(status);",
            "CREATE INDEX idx_sales_date ON Sales(sale_date);",
            "CREATE INDEX idx_supplier_trans_date ON SupplierTransactions(transaction_date);",
            "CREATE INDEX idx_treasury_metals_status ON TreasuryMetals(status);",
            "CREATE INDEX idx_money_trans_date ON MoneyTransactions(transaction_date);"
        ]

        try:
            with self.get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SET FOREIGN_KEY_CHECKS = 0;")
                
                logging.info("Initializing Jewellery Schema...")
                
                for query in schema_queries:
                    try:
                        cursor.execute(query)
                        while cursor.nextset(): pass
                    except mysql.connector.Error as err:
                        logging.warning(f"Schema warning (Safe to ignore if ALTER): {err}")
                
                logging.info("Creating Views...")
                for query in view_queries:
                    try:
                        cursor.execute(query)
                        while cursor.nextset(): pass
                    except mysql.connector.Error as err:
                        logging.warning(f"View warning: {err}")

                logging.info("Creating Indexes...")
                for query in index_queries:
                    try:
                        cursor.execute(query)
                        while cursor.nextset(): pass
                    except mysql.connector.Error:
                        continue 
                
                self._create_default_admin(cursor)
                
                cursor.execute("SET FOREIGN_KEY_CHECKS = 1;")
                logging.info("✅ Schema initialized successfully.")

        except mysql.connector.Error as err:
            logging.error(f"❌ Failed to initialize schema: {err}")
    

    def _create_default_admin(self, cursor):
        import json
        import hashlib
        import logging
        try:
            default_pass_hash = hashlib.sha256("admin123".encode()).hexdigest()
            
            all_perms = [
                # 🟢 الواجهات الرئيسية (القائمة الجانبية)
                "nav_dashboard", "nav_inventory", "nav_sales", "nav_pos", "nav_versement",
                "nav_partners", "nav_services", "nav_finance", "nav_reports", "nav_history", 
                "nav_data", "nav_settings", "nav_market",
                "nav_data_view", "nav_reports_view", "nav_history_view", "nav_market_view",
                
                # 🟢 التبويبات الفرعية
                "tab_clients", "tab_suppliers", "tab_repairs", "tab_artisans", "finance_view", "tab_treasury",
                "tab_cashbox", "tab_expenses", "tab_hist_sessions", "tab_hist_sales", "tab_hist_products",
                "tab_config", "tab_users", "tab_metals", "tab_categories", "tab_product_names", 
                "tab_invoice_notes", "tab_locations", "tab_currencies", "tab_treasury_locs", 
                "tab_exp_cats", "tab_inv_list", "tab_inv_form", "tab_treasury_ops",
                
                # 🟢 الأدوات والآلات الحاسبة
                "tool_calculator", "tool_audit", "tool_zakat", "tool_market_prices",
                
                # 🟢 الإجراءات والعمليات (Actions)
                "act_pos_discount", "act_pos_cancel", "act_client_manage", "act_sup_manage", 
                "act_repair_manage", "act_artisan_manage", "act_cash_manage", "act_expense_manage", 
                "act_master_manage", "act_user_manage", "act_sys_settings", "act_report_export", 
                "act_hist_view", "act_inv_edit", "act_inv_cost", "dashboard_view", "act_view_stats", 
                "inventory_view", "act_inv_add", "act_inv_delete", "act_inv_print", "sales_view", 
                "act_session_open", "act_session_close", "act_client_add", "act_client_edit", 
                "act_client_delete", "act_sup_add", "act_sup_edit", "act_sup_delete", "act_repair_add", 
                "act_repair_update", "act_artisan_pay", "act_cash_transfer", "act_expense_add", 
                "act_expense_delete", "act_master_edit"
            ]
            
            cursor.execute("""
                INSERT INTO Users (username, password_hash, full_name, role, permissions) 
                VALUES (%s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE 
                    role = VALUES(role), 
                    permissions = VALUES(permissions)
            """, ('admin', default_pass_hash, 'Administrator', 'Admin', json.dumps(all_perms)))
            
        except Exception as e:
            logging.error(f"Error creating default admin: {e}")
            
    def backup_database_csv(self, output_zip_path):
        temp_dir = os.path.abspath('temp_backup_csv')
        conn_sqlalchemy = None
        try:
            if os.path.exists(temp_dir): shutil.rmtree(temp_dir)
            os.makedirs(temp_dir, exist_ok=True)

            try:
                conn_sqlalchemy = self.engine.connect()
            except Exception as e:
                logging.error(f"❌ SQLAlchemy Connection Failed: {e}")
                return False, str(e)

            inspector = sqlalchemy.inspect(self.engine)
            all_db_tables = inspector.get_table_names()
            
            tables_to_export = [tbl for tbl in TABLE_IMPORT_ORDER if tbl in all_db_tables]
            for tbl in all_db_tables:
                if tbl not in tables_to_export:
                    tables_to_export.append(tbl)

            exported_count = 0
            for table_name in tables_to_export:
                csv_path = os.path.join(temp_dir, f"{table_name}.csv")
                try:
                    df = pd.read_sql_query(text(f"SELECT * FROM `{table_name}`"), conn_sqlalchemy)
                    if df.empty:
                        df.to_csv(csv_path, index=False, encoding='utf-8', na_rep='<NULL>')
                    else:
                        for col in df.select_dtypes(include=['datetime64[ns]', 'datetime']).columns:
                            df[col] = df[col].dt.strftime('%Y-%m-%d %H:%M:%S').replace('NaT', None)
                        df.to_csv(csv_path, index=False, encoding='utf-8', na_rep='<NULL>')
                        exported_count += 1
                except Exception as e:
                    logging.warning(f"⚠️ Export error {table_name}: {e}")

            if exported_count >= 0:
                with zipfile.ZipFile(output_zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
                    for root, _, files in os.walk(temp_dir):
                        for file in files:
                            zipf.write(os.path.join(root, file), file)
                return True, f"Backup created: {os.path.basename(output_zip_path)}"
            else:
                return False, "No data exported."
        except Exception as e:
            return False, str(e)
        finally:
            if conn_sqlalchemy: conn_sqlalchemy.close()
            if os.path.exists(temp_dir): shutil.rmtree(temp_dir)

    def restore_database_csv(self, input_zip_path):
        import numpy as np
        temp_dir = 'temp_restore_csv'
        conn = None
        try:
            if os.path.exists(temp_dir): shutil.rmtree(temp_dir)
            os.makedirs(temp_dir)

            with zipfile.ZipFile(input_zip_path, 'r') as zip_ref:
                zip_ref.extractall(temp_dir)

            conn = self.get_raw_connection()
            conn.start_transaction() 
            cursor = conn.cursor()
            cursor.execute("SET FOREIGN_KEY_CHECKS = 0;")
            
            backup_files = [f for f in os.listdir(temp_dir) if f.endswith('.csv')]
            tables_to_restore_data = []

            for file_name in backup_files:
                table_name = file_name.replace('.csv', '')
                csv_path = os.path.join(temp_dir, file_name)
                try:
                    df_check = pd.read_csv(csv_path, nrows=1) 
                    if df_check.empty: continue
                    tables_to_restore_data.append(table_name)
                except: continue

            if not tables_to_restore_data:
                cursor.execute("SET FOREIGN_KEY_CHECKS = 1;")
                return False, "Backup file is empty."

            cursor.execute("SHOW TABLES")
            existing_db_tables = [row[0] for row in cursor.fetchall()]

            for table_to_clean in tables_to_restore_data:
                match = next((t for t in existing_db_tables if t.lower() == table_to_clean.lower()), None)
                if match:
                    try:
                        cursor.execute(f"DELETE FROM `{match}`")
                    except Exception as e:
                        logging.warning(f"Failed to clear {match}: {e}")

            ordered_tables = [t for t in TABLE_IMPORT_ORDER if t in tables_to_restore_data]
            remaining_tables = [t for t in tables_to_restore_data if t not in TABLE_IMPORT_ORDER]
            final_restore_list = ordered_tables + remaining_tables

            for table_name in final_restore_list:
                csv_file = os.path.join(temp_dir, f"{table_name}.csv")
                try:
                    df = pd.read_csv(csv_file, keep_default_na=False, na_values=['<NULL>', 'nan', 'NaN'])
                except: continue

                df = df.replace({np.nan: None})
                df.columns = df.columns.astype(str)
                df = df.loc[:, ~df.columns.str.contains('^Unnamed', na=False)]
                
                with self.engine.connect() as conn_inner:
                    try:
                        result = conn_inner.execute(text(f"SHOW COLUMNS FROM `{table_name}`"))
                        # 🟢 التعديل: تصفية الأعمدة المحسوبة لاستثنائها من عملية الإدخال
                        db_columns = []
                        for row in result.fetchall():
                            col_name = row[0]
                            # جلب معلومات العمود (Extra) لمعرفة إذا كان محسوباً
                            extra_info = str(row[5]).upper() if len(row) > 5 and row[5] else ""
                            
                            if "GENERATED" not in extra_info and "VIRTUAL" not in extra_info:
                                db_columns.append(col_name)
                    except: continue
                common_cols = [col for col in df.columns if col in db_columns]
                if not common_cols: continue
                df = df[common_cols]
                
                cols = ",".join([f"`{col}`" for col in common_cols])
                placeholders = ",".join(["%s"] * len(common_cols))
                sql = f"INSERT INTO `{table_name}` ({cols}) VALUES ({placeholders})"

                cleaned_data = []
                for row in df.values.tolist():
                    new_row = [None if (val == '<NULL>' or pd.isna(val) or val == 'NaT' or val == '') else val for val in row]
                    cleaned_data.append(tuple(new_row))

                batch_size = 1000
                for i in range(0, len(cleaned_data), batch_size):
                    batch = cleaned_data[i:i + batch_size]
                    cursor.executemany(sql, batch)
                
            cursor.execute("SET FOREIGN_KEY_CHECKS = 1;")
            conn.commit()
            return True, "Restored successfully."

        except Exception as e:
            if conn: conn.rollback()
            return False, str(e)
        finally:
            if conn and conn.is_connected(): conn.close()
            if os.path.exists(temp_dir): shutil.rmtree(temp_dir)

    def backup_database_excel(self, output_zip_path):
        import pandas as pd
        temp_dir = 'temp_backup_excel'
        try:
            if os.path.exists(temp_dir): shutil.rmtree(temp_dir)
            os.makedirs(temp_dir)
            
            with self.engine.connect() as conn:
                inspector = sqlalchemy.inspect(self.engine)
                all_db_tables = inspector.get_table_names()
                
                for table_name in all_db_tables:
                    excel_path = os.path.join(temp_dir, f"{table_name}.xlsx")
                    try:
                        df = pd.read_sql(text(f"SELECT * FROM `{table_name}`"), conn)
                        df.to_excel(excel_path, index=False, engine='openpyxl')
                    except Exception: pass
            
            with zipfile.ZipFile(output_zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
                for root, _, files in os.walk(temp_dir):
                    for file in files:
                        zipf.write(os.path.join(root, file), file)
            return True, "Success"
        except Exception as e:
            return False, str(e)
        finally:
            if os.path.exists(temp_dir): shutil.rmtree(temp_dir)

    def restore_database_excel(self, input_zip_path):
        import pandas as pd
        temp_dir = 'temp_restore_excel'
        conn = None
        try:
            if os.path.exists(temp_dir): shutil.rmtree(temp_dir)
            os.makedirs(temp_dir)

            with zipfile.ZipFile(input_zip_path, 'r') as zip_ref:
                zip_ref.extractall(temp_dir)

            conn = self.get_raw_connection()
            conn.start_transaction()
            cursor = conn.cursor()
            cursor.execute("SET FOREIGN_KEY_CHECKS = 0;")
            
            excel_files = [f for f in os.listdir(temp_dir) if f.endswith('.xlsx')]
            
            ordered_files = [f"{t}.xlsx" for t in TABLE_IMPORT_ORDER if f"{t}.xlsx" in excel_files]
            other_files = [f for f in excel_files if f not in ordered_files]
            
            for file_name in (ordered_files + other_files):
                table_name = file_name.replace('.xlsx', '')
                file_path = os.path.join(temp_dir, file_name)
                try:
                    df = pd.read_excel(file_path, engine='openpyxl')
                    df.columns = df.columns.astype(str)
                    df = df.loc[:, ~df.columns.str.contains('^Unnamed', na=False)]
                    
                    if df.empty: continue
                    
                    # 🟢 جلب الأعمدة الصالحة فقط واستثناء الأعمدة المحسوبة
                    cursor.execute(f"SHOW COLUMNS FROM `{table_name}`")
                    valid_cols = []
                    for row in cursor.fetchall():
                        extra_info = str(row[5]).upper() if len(row) > 5 and row[5] else ""
                        if "GENERATED" not in extra_info and "VIRTUAL" not in extra_info:
                            valid_cols.append(row[0])
                    
                    # تصفية الأعمدة في ملف الإكسل لتطابق الأعمدة الصالحة فقط
                    common_cols = [c for c in df.columns if c in valid_cols]
                    if not common_cols: continue
                    df = df[common_cols]

                    cursor.execute(f"DELETE FROM `{table_name}`")
                    
                    cleaned_data = []
                    for _, row_data in df.iterrows():
                        row_list = []
                        for col in df.columns:
                            val = row_data[col]
                            if pd.isna(val) or str(val).strip() == 'None' or str(val).strip() == 'NaT':
                                row_list.append(None)
                            else:
                                row_list.append(val)
                        cleaned_data.append(tuple(row_list))

                    cols_str = ", ".join([f"`{c}`" for c in df.columns])
                    placeholders = ", ".join(["%s"] * len(df.columns))
                    sql = f"INSERT INTO `{table_name}` ({cols_str}) VALUES ({placeholders})"
                    
                    if cleaned_data:
                        cursor.executemany(sql, cleaned_data)

                except Exception as e:
                    logging.error(f"❌ Error restoring {table_name}: {e}")

            cursor.execute("SET FOREIGN_KEY_CHECKS = 1;")
            conn.commit()
            return True, "Excel Restore Success."

        except Exception as e:
            if conn: conn.rollback()
            return False, f"Restore failed: {str(e)}"
        finally:
            if conn and conn.is_connected(): conn.close()
            if os.path.exists(temp_dir): shutil.rmtree(temp_dir)

    def export_and_purge_tables(self, output_zip_path, days_to_keep=365):
        tables_to_archive = ['SupplierTransactions', 'MoneyTransactions']
        cutoff_date = date.today() - timedelta(days=days_to_keep)
        temp_dir = 'temp_archive_logs'
        
        try:
            if os.path.exists(temp_dir): shutil.rmtree(temp_dir)
            os.makedirs(temp_dir)
            
            has_data = False
            with self.engine.connect() as conn:
                for table in tables_to_archive:
                    query = text(f"SELECT * FROM {table} WHERE transaction_date < :cutoff")
                    df = pd.read_sql(query, conn, params={"cutoff": cutoff_date})
                    
                    if not df.empty:
                        has_data = True
                        csv_path = os.path.join(temp_dir, f"{table}.csv")
                        df.to_csv(csv_path, index=False, encoding='utf-8')
            
            if has_data:
                with self.get_db_connection() as del_conn:
                    del_cursor = del_conn.cursor()
                    for table in tables_to_archive:
                         del_query = f"DELETE FROM {table} WHERE transaction_date < %s"
                         del_cursor.execute(del_query, (cutoff_date,))
                    del_conn.commit()

                with zipfile.ZipFile(output_zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
                    for root, _, files in os.walk(temp_dir):
                        for file in files:
                            zipf.write(os.path.join(root, file), file)
                return True, f"Archived old logs to:\n{output_zip_path}"
            else:
                return False, "No old records found to archive."

        except Exception as e:
            return False, str(e)
        finally:
            if os.path.exists(temp_dir): shutil.rmtree(temp_dir)

    def restore_table_from_file(self, table_name, file_path):
        try:
            if file_path.endswith('.csv'):
                df = pd.read_csv(file_path)
            else:
                df = pd.read_excel(file_path)

            df.columns = df.columns.astype(str)
            df = df.loc[:, ~df.columns.str.contains('^Unnamed', na=False)]
            df = df.where(pd.notnull(df), None)

            with self.engine.begin() as conn:
                df.to_sql(name=table_name, con=conn, if_exists='append', index=False)
            return True
        except Exception as e:
            return False

    def activate_archive_view(self, input_zip_path):
        temp_dir = 'temp_view_archive'
        archive_prefix = "ARCHIVE_VIEW_"
        
        try:
            if hasattr(self, 'is_archive_mode') and self.is_archive_mode:
                return False, "Archive mode already active."

            if os.path.exists(temp_dir): shutil.rmtree(temp_dir)
            os.makedirs(temp_dir)

            with zipfile.ZipFile(input_zip_path, 'r') as zip_ref:
                zip_ref.extractall(temp_dir)

            conn = self.get_raw_connection()
            cursor = conn.cursor()
            
            files = [f for f in os.listdir(temp_dir) if f.endswith('.csv')]
            if not files: return False, "No CSV files found."

            self.table_map = {}

            for csv_file in files:
                original_table = os.path.splitext(csv_file)[0]
                archive_table = f"{archive_prefix}{original_table}"
                
                cursor.execute(f"DROP TABLE IF EXISTS {archive_table}")
                cursor.execute(f"CREATE TABLE {archive_table} LIKE {original_table}")
                
                csv_path = os.path.join(temp_dir, csv_file)
                df = pd.read_csv(csv_path)
                
                df.columns = df.columns.astype(str)
                df = df.loc[:, ~df.columns.str.contains('^Unnamed', na=False)]
                df = df.where(pd.notnull(df), None)
                
                if not df.empty:
                    cols = ",".join([f"`{col}`" for col in df.columns])
                    placeholders = ",".join(["%s"] * len(df.columns))
                    sql = f"INSERT INTO {archive_table} ({cols}) VALUES ({placeholders})"
                    data = [tuple(x) for x in df.to_numpy()]
                    cursor.executemany(sql, data)
                
                self.table_map[original_table] = archive_table

            conn.commit()
            conn.close()
            
            self.is_archive_mode = True
            with open(ARCHIVE_VIEW_FLAG_FILE, 'w') as f: f.write('1')
            return True, "Archive View Activated (Read-Only)."

        except Exception as e:
            self.deactivate_archive_view()
            return False, f"Failed to load archive: {e}"
        finally:
            if os.path.exists(temp_dir): shutil.rmtree(temp_dir)

    def deactivate_archive_view(self):
        try:
            conn = self.get_raw_connection()
            cursor = conn.cursor()
            cursor.execute("SHOW TABLES LIKE 'ARCHIVE_VIEW_%'")
            tables = cursor.fetchall()
            for (tbl,) in tables:
                cursor.execute(f"DROP TABLE IF EXISTS {tbl}")
            conn.commit()
            conn.close()
        except Exception: pass
        
        self.table_map = {} 
        self.is_archive_mode = False
        if os.path.exists(ARCHIVE_VIEW_FLAG_FILE):
            os.remove(ARCHIVE_VIEW_FLAG_FILE)
        return True, "Archive closed."
    
    def hard_reset_database(self, password):
        STATIC_PASSWORD = "MySuperSecretPassword123!" 
        
        if password != STATIC_PASSWORD:
            return False, "كلمة المرور غير صحيحة. تم إلغاء العملية."

        try:
            with self.get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SET FOREIGN_KEY_CHECKS = 0;")
                cursor.execute("SHOW FULL TABLES WHERE Table_type = 'BASE TABLE'")
                tables = cursor.fetchall()
                
                if tables:
                    for (table_name, _) in tables:
                        cursor.execute(f"DROP TABLE IF EXISTS `{table_name}`")
                
                cursor.execute("SHOW FULL TABLES WHERE Table_type = 'VIEW'")
                views = cursor.fetchall()
                for (view_name, _) in views:
                    cursor.execute(f"DROP VIEW IF EXISTS `{view_name}`")
                
                cursor.execute("SET FOREIGN_KEY_CHECKS = 1;")
                conn.commit()

            self._initialize_schema()
            return True, "تم مسح جميع البيانات وإعادة تهيئة قاعدة البيانات بنجاح."

        except Exception as e:
            return False, f"حدث خطأ أثناء مسح البيانات: {e}"
        
    def truncate_all_tables(self, password): 
        return self.hard_reset_database(password)

    def get_table(self, table_name):
        if hasattr(self, 'is_archive_mode') and self.is_archive_mode:
            return self.table_map.get(table_name, table_name)
        return table_name
    
    def export_all_tables_to_csv_zip(self, output_zip_path='backup_csv.zip'): return self.backup_database_csv(output_zip_path)
    def restore_from_archive_zip_destructive(self, input_zip_path, tables_to_restore=None): return self.restore_database_csv(input_zip_path)
    def get_available_archives(self): return []
    def is_archive_view_mode(self): return os.path.exists(ARCHIVE_VIEW_FLAG_FILE)
    def get_archive_view_tables(self): return getattr(self, 'table_map', {})
    def get_archive_view_status(self): return {"active": self.is_archive_view_mode(), "file": None}