import random
from datetime import datetime, timedelta, date
from decimal import Decimal
import logging
from faker import Faker
import mysql.connector
from database.base import Database

# إعداد اللوج
logging.basicConfig(level=logging.INFO, format='%(message)s')
logger = logging.getLogger("DataSeeder")

class DataSeeder:
    def __init__(self):
        self.db = Database()
        self.fake = Faker('fr_FR')
        self.conn = None
        self.cursor = None
        
        # فترة المحاكاة (سنة واحدة)
        self.START_DATE = date.today() - timedelta(days=365)
        self.END_DATE = date.today()
        
        # الحالة المالية
        self.current_date = self.START_DATE
        self.market_gold_price = 11500.0 # سعر أولي للذهب
        self.safe_balance_dzd = 20000000.0 # رأس مال الخزنة (2 مليار سنتيم)
        self.register_balance_dzd = 0.0    # رصيد الصندوق اليومي
        
        # تخزين المعرفات (Cache IDs)
        self.ids = {
            'users': [], 'metals': [], 'cats': [], 'storage': [], 
            'suppliers': [], 'clients': [], 'currencies': {}, 'locations': {},
            'expense_cats': []
        }
        
        # أسماء واقعية للمنتجات حسب الفئة
        self.product_names = {
            'Bagues': ['Solitaire', 'Alliance', 'Chevalière', 'Bague Infini', 'Bague Perle', 'Bague Royale'],
            'Colliers': ['Chaine Forçat', 'Collier Prénom', 'Sautoir', 'Chaine Grain de Café', 'Ras de cou'],
            'Bracelets': ['Gourmette', 'Jonc', 'Bracelet Tennis', 'Manchette', 'Bracelet Charm'],
            'Boucles': ['Créoles', 'Puces', 'Pendantes', 'Dormeuses'],
            'Parures': ['Parure Mariage', 'Ensemble 3 pièces', 'Parure Traditionnelle'],
            'Lingots': ['Lingot 10g', 'Lingot 20g', 'Once', 'Lingot 50g']
        }

    def connect(self):
        self.conn = self.db.get_raw_connection()
        self.cursor = self.conn.cursor()

    def close(self):
        if self.conn: self.conn.close()

    def clear_database(self):
        logger.info("🧹 تنظيف قاعدة البيانات (Truncate)...")
        self.cursor.execute("SET FOREIGN_KEY_CHECKS = 0;")
        
        # [UPDATED] إضافة الجداول الجديدة هنا لتجنب أخطاء المفاتيح الأجنبية
        tables = [
            'SessionAuditDetails', 'SessionAudits', # <--- الجداول الجديدة
            'SessionReconciliations', 'MoneyTransactions', 'RegisterSessions', 
            'Expenses', 'ExpenseCategories', 
            'ClientPayments', 'SaleItems', 'Sales', 'ProductHistory', 'Inventory', 
            'SupplierTransactions', 'Clients', 'Suppliers', 'TreasuryLocations', 
            'Currencies', 'StorageLocations', 'Categories', 'ClientGoldDeposits',
            'Repairs', 'SystemLogs'
        ]
        
        for t in tables:
            try: 
                self.cursor.execute(f"TRUNCATE TABLE {t};")
            except Exception as e: 
                # قد يفشل إذا الجدول غير موجود، نتجاهل
                pass
        self.cursor.execute("SET FOREIGN_KEY_CHECKS = 1;")
        self.conn.commit()

    def seed_basics(self):
        logger.info("⚙️ تهيئة الثوابت (عملات، خزنات، فئات، مصاريف)...")
        
        # 1. Currencies
        currencies = [('DZD', 'Dinar Algérien', 'DA', 1.0, 1), ('USD', 'US Dollar', '$', 215.0, 0), ('EUR', 'Euro', '€', 235.0, 0)]
        for c in currencies:
            self.cursor.execute("INSERT INTO Currencies (code, name, symbol, exchange_rate, is_base) VALUES (%s,%s,%s,%s,%s)", c)
        
        self.cursor.execute("SELECT code, id, exchange_rate FROM Currencies")
        for row in self.cursor.fetchall():
            self.ids['currencies'][row[0]] = {'id': row[1], 'rate': float(row[2])}

        # 2. Locations (Treasury)
        locs = [('Coffre Fort', 'SAFE'), ('Caisse Principale', 'REGISTER')]
        for name, ltype in locs:
            self.cursor.execute("INSERT INTO TreasuryLocations (name, type) VALUES (%s, %s)", (name, ltype))
        
        self.cursor.execute("SELECT type, id FROM TreasuryLocations")
        for row in self.cursor.fetchall():
            self.ids['locations'][row[0]] = row[1]

        # 3. Product Categories & Storage
        for c in self.product_names.keys(): 
            self.cursor.execute("INSERT INTO Categories (name) VALUES (%s)", (c,))
        
        stores = ['Vitrine A (Bagues)', 'Vitrine B (Colliers)', 'Vitrine C (Luxe)', 'Coffre Stock', 'Tiroir Réparation']
        for s in stores: 
            self.cursor.execute("INSERT INTO StorageLocations (name) VALUES (%s)", (s,))
        
        # 4. Metal Types
        self.cursor.execute("SELECT COUNT(*) FROM MetalTypes")
        if self.cursor.fetchone()[0] == 0:
             metals = [('18k (750)', 750), ('21k (875)', 875), ('24k (999)', 999), ('Casse (Import)', 750)]
             for m in metals: self.cursor.execute("INSERT INTO MetalTypes (name, purity_value) VALUES (%s, %s)", m)
        
        # 5. Expense Categories
        exp_cats = ['Loyer', 'Électricité', 'Eau', 'Internet', 'Transport', 'Repas', 'Salaires', 'Maintenance', 'Fournitures', 'Impôts', 'Zakat', 'Autre']
        for ec in exp_cats:
            self.cursor.execute("INSERT IGNORE INTO ExpenseCategories (name) VALUES (%s)", (ec,))
        
        self.conn.commit()

        # Cache IDs
        self.cursor.execute("SELECT id, name FROM Categories")
        self.ids['cats'] = {r[1]: r[0] for r in self.cursor.fetchall()} 
        
        self.cursor.execute("SELECT id FROM StorageLocations")
        self.ids['storage'] = [r[0] for r in self.cursor.fetchall()]
        
        self.cursor.execute("SELECT id, name FROM MetalTypes")
        self.ids['metals'] = {r[1]: r[0] for r in self.cursor.fetchall()} 
        self.ids['metals_list'] = list(self.ids['metals'].values())

        self.cursor.execute("SELECT id FROM ExpenseCategories")
        self.ids['expense_cats'] = [r[0] for r in self.cursor.fetchall()]

        # Users
        self.cursor.execute("SELECT id FROM Users")
        users = self.cursor.fetchall()
        if not users:
            # هنا نقوم بإنشاء مستخدم بصلاحية Admin إذا لم يوجد
            # ملاحظة: كلمة المرور 'hash' بسيطة للمحاكاة، في الواقع يجب أن تكون مشفرة
            import hashlib
            default_pass = hashlib.sha256("admin123".encode()).hexdigest()
            self.cursor.execute("INSERT INTO Users (username, password_hash, full_name, role) VALUES (%s, %s, %s, %s)", 
                                ('admin', default_pass, 'Administrateur', 'Admin'))
            self.ids['users'] = [self.cursor.lastrowid]
        else:
            self.ids['users'] = [u[0] for u in users]

    def seed_people(self):
        logger.info("👥 إنشاء الشركاء (موردين وزبائن)...")
        suppliers = ["Gold Import SARL", "Atelier Ahmed", "Bijoux Grossiste", "Dubai Gold Trader", "Artisan Local"]
        for s_name in suppliers:
            self.cursor.execute("INSERT INTO Suppliers (name, phone, base_metal_type_id) VALUES (%s, %s, %s)", 
                                (s_name, self.fake.phone_number(), random.choice(self.ids['metals_list'])))
        self.cursor.execute("SELECT id FROM Suppliers"); self.ids['suppliers'] = [r[0] for r in self.cursor.fetchall()]

        self.cursor.execute("INSERT INTO Clients (name, notes) VALUES ('Client Passager', 'Vente anonyme')")
        for _ in range(60):
            self.cursor.execute("INSERT INTO Clients (name, phone, address) VALUES (%s, %s, %s)", 
                                (self.fake.name(), self.fake.phone_number(), self.fake.city()))
        self.cursor.execute("SELECT id FROM Clients"); self.ids['clients'] = [r[0] for r in self.cursor.fetchall()]
        self.conn.commit()

    # --- Simulation Helpers ---

    def _generate_product(self, day_date):
        """توليد منتج واحد ببيانات واقعية"""
        cat_name = random.choice(list(self.product_names.keys()))
        prod_name = random.choice(self.product_names[cat_name])
        cat_id = self.ids['cats'][cat_name]
        
        metal_name = random.choice(list(self.ids['metals'].keys()))
        metal_id = self.ids['metals'][metal_name]
        
        weight = round(random.uniform(2.0, 15.0), 2)
        if cat_name == 'Parures' or cat_name == 'Lingots': weight *= 3
        
        labor = random.randint(800, 3000)
        unit_cost = (self.market_gold_price + labor) * weight
        sell_price = unit_cost * random.uniform(1.25, 1.45) 
        
        unit_cost = round(unit_cost, -1)
        sell_price = round(sell_price, -2) 
        
        supplier = random.choice(self.ids['suppliers'])
        loc = random.choice(self.ids['storage'])
        barcode = str(random.randint(100000000000, 999999999999))
        
        self.cursor.execute("""
            INSERT INTO Inventory (barcode, name, category_id, metal_type_id, weight, total_cost, selling_price, status, supplier_id, entry_date, location_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s, 'Available', %s, %s, %s)
        """, (barcode, f"{prod_name} {metal_name}", cat_id, metal_id, weight, unit_cost, sell_price, supplier, day_date, loc))
        
        return unit_cost

    def _seed_initial_stock(self):
        """ملء المحل ببضاعة أولية"""
        logger.info("📦 تعبئة المخزون الافتتاحي (Initial Stock)...")
        initial_items = random.randint(150, 200)
        total_value = 0
        
        start_setup_date = self.START_DATE - timedelta(days=10)
        
        for _ in range(initial_items):
            cost = self._generate_product(start_setup_date)
            total_value += cost
            
        self.safe_balance_dzd -= total_value
        logger.info(f"   ✅ تمت إضافة {initial_items} قطعة بقيمة {total_value:,.2f} DA")
        self.conn.commit()

    def _process_supply(self, day_date):
        """شراء دفعات جديدة"""
        items_count = random.randint(5, 12) 
        if day_date.month in [5, 6]: items_count += 5 
        
        total_cost = 0
        for _ in range(items_count):
            total_cost += self._generate_product(day_date)
            
        supplier_id = random.choice(self.ids['suppliers'])
        paid = total_cost * 0.7 
        
        # سجل المورد
        self.cursor.execute("INSERT INTO SupplierTransactions (supplier_id, transaction_date, type, description, amount_credit) VALUES (%s, %s, 'PURCHASE', 'Achat Stock', %s)", (supplier_id, day_date, total_cost))
        
        # دفع المال من الخزنة
        if self.safe_balance_dzd >= paid:
            self.safe_balance_dzd -= paid
            self.cursor.execute("INSERT INTO SupplierTransactions (supplier_id, transaction_date, type, description, amount_debit) VALUES (%s, %s, 'PAYMENT', 'Versement', %s)", (supplier_id, day_date, paid))
            
            trans_id = self.cursor.lastrowid
            self.cursor.execute("""
                INSERT INTO MoneyTransactions (transaction_date, location_id, currency_id, amount, transaction_type, description, related_supplier_transaction_id)
                VALUES (%s, %s, %s, %s, 'SUPPLIER_PAYMENT', %s, %s)
            """, (day_date, self.ids['locations']['SAFE'], self.ids['currencies']['DZD']['id'], -paid, f"Paiement Fournisseur", trans_id))

    def _process_sales(self, day_date, session_id):
        """محاكاة البيع"""
        max_clients = 3
        if day_date.month in [6, 7, 8, 9]: max_clients = 6
        
        num_sales = random.randint(0, max_clients)
        if num_sales == 0: return

        self.cursor.execute("SELECT id, selling_price, weight, name FROM Inventory WHERE status='Available' ORDER BY RAND() LIMIT 20")
        available_items = self.cursor.fetchall()
        
        if not available_items: return

        for _ in range(num_sales):
            if not available_items: break
            
            cart = [available_items.pop(0)] 
            total_base = sum(float(item[1]) for item in cart)
            discount = 0
            if random.random() > 0.5: discount = round(total_base * 0.05, -1)
            final_base = total_base - discount
            
            # العملة
            curr_code = 'DZD'
            if random.random() > 0.92: curr_code = random.choice(['USD', 'EUR'])
            curr_data = self.ids['currencies'][curr_code]
            paid_curr = final_base / curr_data['rate']
            
            client_id = random.choice(self.ids['clients'])
            if random.random() > 0.6: client_id = 1
            
            # Save Sales
            self.cursor.execute("""
                INSERT INTO Sales (client_id, sale_date, currency_id, total_amount, discount, final_amount, paid_amount, payment_status)
                VALUES (%s, %s, %s, %s, %s, %s, %s, 'Paid')
            """, (client_id, day_date, curr_data['id'], total_base, discount, final_base, final_base))
            sale_id = self.cursor.lastrowid
            
            # Save Items
            for item in cart:
                self.cursor.execute("INSERT INTO SaleItems (sale_id, inventory_id, sold_price, sold_weight) VALUES (%s,%s,%s,%s)", 
                                    (sale_id, item[0], float(item[1]), float(item[2])))
                self.cursor.execute("UPDATE Inventory SET status='Sold', sold_at=%s, sold_price=%s WHERE id=%s", (day_date, float(item[1]), item[0]))

            # Save Money
            self.cursor.execute("""
                INSERT INTO MoneyTransactions (transaction_date, location_id, currency_id, amount, transaction_type, description, session_id, related_sale_id)
                VALUES (%s, %s, %s, %s, 'SALE', %s, %s, %s)
            """, (day_date, self.ids['locations']['REGISTER'], curr_data['id'], paid_curr, f"Vente #{sale_id}", session_id, sale_id))
            
            self.register_balance_dzd += final_base

    def run_year_simulation(self):
        # 1. تعبئة المخزون أولاً
        self._seed_initial_stock()
        
        logger.info(f"⏳ بدء المحاكاة اليومية من {self.START_DATE}...")
        self.register_balance_dzd = 50000.0 
        
        while self.current_date <= self.END_DATE:
            self.market_gold_price += random.uniform(-200, 200)
            self.market_gold_price = max(10000, self.market_gold_price)

            if self.current_date.weekday() == 4: # الجمعة
                self.current_date += timedelta(days=1)
                continue

            # Open Session
            self.cursor.execute("INSERT INTO RegisterSessions (location_id, user_id, opened_at, status, opening_amount) VALUES (%s,%s,%s,'OPEN',%s)",
                                (self.ids['locations']['REGISTER'], self.ids['users'][0], 
                                 datetime.combine(self.current_date, datetime.min.time()), self.register_balance_dzd))
            session_id = self.cursor.lastrowid

            if random.random() < 0.15: self._process_supply(self.current_date)
            self._process_sales(self.current_date, session_id)
            
            # مصاريف
            if random.random() < 0.2:
                amt = float(random.randint(500, 2000))
                if self.register_balance_dzd >= amt:
                    self.register_balance_dzd -= amt
                    
                    cat_id = random.choice(self.ids['expense_cats'])
                    desc = "Dépense simulée"
                    
                    self.cursor.execute("""
                        INSERT INTO Expenses (expense_date, expense_category_id, amount, description, expense_type, currency_id, location_id)
                        VALUES (%s, %s, %s, %s, 'OPERATIONAL', %s, %s)
                    """, (self.current_date, cat_id, amt, desc, self.ids['currencies']['DZD']['id'], self.ids['locations']['REGISTER']))
                    exp_id = self.cursor.lastrowid
                    
                    self.cursor.execute("""
                        INSERT INTO MoneyTransactions (transaction_date, location_id, currency_id, amount, transaction_type, description, session_id, related_expense_id)
                        VALUES (%s, %s, %s, %s, 'EXPENSE', %s, %s, %s)
                    """, (self.current_date, self.ids['locations']['REGISTER'], self.ids['currencies']['DZD']['id'], -amt, desc, session_id, exp_id))

            # ترحيل المال للخزنة
            if self.register_balance_dzd > 200000:
                transfer = self.register_balance_dzd - 50000
                self.register_balance_dzd = 50000
                self.safe_balance_dzd += transfer
                
                self.cursor.execute("INSERT INTO MoneyTransactions (transaction_date, location_id, currency_id, amount, transaction_type, description, session_id) VALUES (%s,%s,%s,%s,'TRANSFER_OUT','Vers Coffre',%s)",
                                    (self.current_date, self.ids['locations']['REGISTER'], self.ids['currencies']['DZD']['id'], -transfer, session_id))
                self.cursor.execute("INSERT INTO MoneyTransactions (transaction_date, location_id, currency_id, amount, transaction_type, description) VALUES (%s,%s,%s,%s,'TRANSFER_IN','De Caisse')",
                                    (self.current_date, self.ids['locations']['SAFE'], self.ids['currencies']['DZD']['id'], transfer))

            # [NEW] محاكاة فحص مفاجئ (Audit) بنسبة 10%
            if random.random() < 0.1:
                # نفترض أن المدير وجد الصندوق ناقصاً أو زائداً قليلاً
                # هنا نحاكي الدينار فقط للتبسيط
                real_count = self.register_balance_dzd + random.randint(-500, 500)
                audit_note = "Vérification aléatoire système"
                
                # إدراج Audit Header
                self.cursor.execute("INSERT INTO SessionAudits (session_id, auditor_id, audit_time, notes) VALUES (%s, %s, %s, %s)",
                                    (session_id, self.ids['users'][0], datetime.combine(self.current_date, datetime.now().time()), audit_note))
                audit_id = self.cursor.lastrowid
                
                # إدراج Audit Details (DZD)
                self.cursor.execute("""
                    INSERT INTO SessionAuditDetails (audit_id, currency_id, expected_amount, counted_amount) 
                    VALUES (%s, %s, %s, %s)
                """, (audit_id, self.ids['currencies']['DZD']['id'], self.register_balance_dzd, real_count))

            # Close Session
            self.cursor.execute("UPDATE RegisterSessions SET closed_at=%s, status='CLOSED' WHERE id=%s", 
                                (datetime.combine(self.current_date, datetime.max.time()), session_id))
            
            self.cursor.execute("INSERT INTO SessionReconciliations (session_id, currency_id, expected_amount, counted_amount) VALUES (%s,%s,%s,%s)",
                                (session_id, self.ids['currencies']['DZD']['id'], self.register_balance_dzd, self.register_balance_dzd))

            self.current_date += timedelta(days=1)
            self.conn.commit()
            
            if self.current_date.day == 1:
                logger.info(f"   📅 {self.current_date.strftime('%Y-%m')} مكتمل.")

        logger.info("✅ تم إنشاء البيانات بنجاح!")

    def run(self):
        try:
            self.connect()
            self.clear_database()
            self.seed_basics()
            self.seed_people()
            self.run_year_simulation()
        except Exception as e:
            logger.error(f"❌ Error: {e}", exc_info=True)
            if self.conn: self.conn.rollback()
        finally:
            self.close()

if __name__ == "__main__":
    seeder = DataSeeder()
    seeder.run()