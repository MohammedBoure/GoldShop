# database/data_seeder.py

import random
import json
import hashlib
from datetime import datetime, timedelta, date, time
import logging
from faker import Faker
from database.base import Database
from permissions_catalog import ALL_PERMISSION_KEYS

logging.basicConfig(level=logging.INFO, format='%(message)s')
logger = logging.getLogger("DataSeeder")
from .system_logger import log_methods 

@log_methods("DataSeeder")
class DataSeeder:
    def __init__(self):
        self.db = Database()
        self.fake = Faker('fr_FR')
        self.conn = None
        self.cursor = None
        
        # فترة المحاكاة (آخر 3 أشهر)
        self.START_DATE = date.today() - timedelta(days=90)
        self.END_DATE = date.today()
        
        # أسعار مرجعية
        self.market_gold_price = 11500.0 
        
        # كاش لتخزين المعرفات (IDs)
        self.ids = {
            'users': [], 'metals': [], 'cats': [], 'storage': [], 
            'suppliers': [], 'clients': [], 'currencies': {}, 'locations': {},
            'expense_cats': [], 'inventory': []
        }

    def connect(self):
        self.conn = self.db.get_raw_connection()
        self.cursor = self.conn.cursor(dictionary=True)
        logger.info("✅ Connected to Database.")

    def clear_database(self):
        logger.info("🧹 Clearing old data (Truncating tables)...")
        # ترتيب الحذف مهم بسبب العلاقات (Foreign Keys)
        tables = [
            "SessionReconciliations", "MoneyTransactions", "RegisterSessions", 
            "Repairs", "Expenses", "SupplierTransactions", "ClientCommandPayments",
            "ClientCommands", "ClientPayments", "VersementOperations",
            "PartnerInitialBalances", "SaleItems", "Sales", "ProductHistory", 
            "Inventory", "Suppliers", "Clients", "Users", "MetalTypes", 
            "Categories", "StorageLocations", "Currencies", "TreasuryLocations", 
            "ExpenseCategories"
        ]
        self.cursor.execute("SET FOREIGN_KEY_CHECKS = 0")
        for table in tables:
            try:
                self.cursor.execute(f"TRUNCATE TABLE {table}")
            except Exception:
                pass 
        self.cursor.execute("SET FOREIGN_KEY_CHECKS = 1")
        self.conn.commit()

    def seed_basics(self):
        logger.info("🏗️ Seeding Basic Settings...")
        
        # 1. Currencies (العملات)
        currencies = [('DZD', 'Dinar Algérien', 'DA', 1.0, 1), ('EUR', 'Euro', '€', 240.0, 0)]
        for code, name, sym, rate, base in currencies:
            self.cursor.execute(
                "INSERT INTO Currencies (code, name, symbol, exchange_rate, is_base) VALUES (%s, %s, %s, %s, %s)",
                (code, name, sym, rate, base)
            )
            self.ids['currencies'][code] = self.cursor.lastrowid

        # 2. Treasury Locations (الخزائن)
        self.cursor.execute("INSERT INTO TreasuryLocations (name, type, description) VALUES ('Coffre Principal', 'SAFE', 'Khazna Central')")
        self.ids['locations']['SAFE'] = self.cursor.lastrowid
        self.cursor.execute("INSERT INTO TreasuryLocations (name, type, description) VALUES ('Caisse Magasin', 'REGISTER', 'Caisse de Vente')")
        self.ids['locations']['REGISTER'] = self.cursor.lastrowid

        # 3. Metal Types (المعادن)
        metals = [("Or 18K", 750.0), ("Or 21K", 875.0), ("Argent 925", 925.0)]
        for name, purity in metals:
            self.cursor.execute("INSERT INTO MetalTypes (name, purity_value) VALUES (%s, %s)", (name, purity))
            self.ids['metals'].append(self.cursor.lastrowid)

        # 4. Categories (الأصناف)
        for c in ["Bagues", "Colliers", "Bracelets", "Boucles"]:
            self.cursor.execute("INSERT INTO Categories (name) VALUES (%s)", (c,))
            self.ids['cats'].append(self.cursor.lastrowid)
            
        for ec in ["Loyer", "Électricité", "Salaires", "Consommables"]:
            self.cursor.execute("INSERT INTO ExpenseCategories (name) VALUES (%s)", (ec,))
            self.ids['expense_cats'].append(self.cursor.lastrowid)
            
        self.conn.commit()

    def seed_users_and_partners(self):
        logger.info("👥 Creating Admin and Partners...")
        
        # الصلاحيات الشاملة
        all_perms = list(ALL_PERMISSION_KEYS)
        
        # 1. Admin
        admin_pwd = hashlib.sha256("admin123".encode()).hexdigest()
        self.cursor.execute("""
            INSERT INTO Users (username, password_hash, full_name, role, permissions)
            VALUES (%s, %s, 'Super Admin', 'Admin', %s)
        """, ('admin', admin_pwd, json.dumps(all_perms)))
        self.ids['users'].append(self.cursor.lastrowid)

        # 2. Clients
        for _ in range(10):
            self.cursor.execute("INSERT INTO Clients (name, phone, address) VALUES (%s, %s, %s)", 
                                (self.fake.name(), self.fake.phone_number(), self.fake.address()))
            self.ids['clients'].append(self.cursor.lastrowid)
            
        # 3. Suppliers (الموردين) - تم حذف supplier_type ليتوافق مع base.py
        for _ in range(5):
            self.cursor.execute("INSERT INTO Suppliers (name, phone, address) VALUES (%s, %s, %s)", 
                                (self.fake.company(), self.fake.phone_number(), self.fake.address()))
            self.ids['suppliers'].append(self.cursor.lastrowid)

        self.conn.commit()

    def seed_initial_balances(self):
        logger.info("💰 Seeding Initial Balances (Unified Assets)...")
        # إضافة أرصدة افتتاحي لبعض الموردين (ذهب ومال)
        for sup_id in self.ids['suppliers']:
            # دين مالي بالدينار
            self.cursor.execute("""
                INSERT INTO PartnerInitialBalances (partner_type, partner_id, currency_id, initial_amount)
                VALUES ('SUPPLIER', %s, %s, %s)
            """, (sup_id, self.ids['currencies']['DZD'], random.uniform(10000, 50000)))
            
            # دين ذهب عيار 18
            self.cursor.execute("""
                INSERT INTO PartnerInitialBalances (partner_type, partner_id, metal_type_id, initial_amount)
                VALUES ('SUPPLIER', %s, %s, %s)
            """, (sup_id, self.ids['metals'][0], random.uniform(5, 20)))

        self.conn.commit()

    def seed_inventory(self):
        logger.info("💍 Generating Jewelry Stock...")
        for i in range(1, 51):
            metal_id = random.choice(self.ids['metals'])
            weight = round(random.uniform(2.0, 15.0), 2)
            labor = random.choice([800, 1200, 1500])
            total_cost = (weight * self.market_gold_price) + (weight * labor)
            selling_price = total_cost * 1.2
            
            self.cursor.execute("""
                INSERT INTO Inventory (barcode, name, category_id, metal_type_id, weight, selling_price, status)
                VALUES (%s, %s, %s, %s, %s, %s, 'Available')
            """, (f"BAR-{1000+i}", f"Bijou {i}", random.choice(self.ids['cats']), metal_id, weight, selling_price))
            
            self.ids['inventory'].append({'id': self.cursor.lastrowid, 'price': selling_price, 'weight': weight})
        self.conn.commit()

    def simulate_transactions(self):
        logger.info("⏳ Simulating Daily Operations...")
        current = self.START_DATE
        user_id = self.ids['users'][0]
        reg_id = self.ids['locations']['REGISTER']
        dzd_id = self.ids['currencies']['DZD']
        
        while current <= self.END_DATE:
            if current.weekday() == 4: # تخطي الجمعة
                current += timedelta(days=1); continue

            # فتح جلسة
            opened_at = datetime.combine(current, time(9, 0))
            self.cursor.execute(
                "INSERT INTO RegisterSessions (location_id, user_id, opened_at, opening_amount, status) VALUES (%s, %s, %s, 0, 'OPEN')",
                (reg_id, user_id, opened_at)
            )
            session_id = self.cursor.lastrowid
            
            # مبيعات وهمية
            if random.random() > 0.3:
                item = random.choice(self.ids['inventory'])
                sale_time = opened_at + timedelta(hours=2)
                # تسجيل البيع
                self.cursor.execute("""
                    INSERT INTO Sales (client_id, sale_date, total_amount, final_amount, paid_amount, payment_status)
                    VALUES (%s, %s, %s, %s, %s, 'Paid')
                """, (random.choice(self.ids['clients']), sale_time, item['price'], item['price'], item['price']))
                sale_id = self.cursor.lastrowid
                
                # تحديث المال في الخزينة (MoneyTransactions)
                self.cursor.execute("""
                    INSERT INTO MoneyTransactions (location_id, currency_id, amount, transaction_type, description, session_id, user_id)
                    VALUES (%s, %s, %s, 'SALE', %s, %s, %s)
                """, (reg_id, dzd_id, item['price'], f"Vente #{sale_id}", session_id, user_id))

            # إغلاق الجلسة
            self.cursor.execute("UPDATE RegisterSessions SET closed_at=%s, status='CLOSED' WHERE id=%s", 
                                (datetime.combine(current, time(18, 0)), session_id))

            current += timedelta(days=1)
            self.conn.commit()

    def run(self):
        try:
            self.connect()
            self.clear_database()
            self.seed_basics()
            self.seed_users_and_partners()
            self.seed_initial_balances()
            self.seed_inventory()
            self.simulate_transactions()
            logger.info("🎉 Database Seeded PERFECTLY!")
        except Exception as e:
            logger.error(f"❌ Error: {e}")
        finally:
            if self.conn: self.conn.close()

if __name__ == "__main__":
    DataSeeder().run()
