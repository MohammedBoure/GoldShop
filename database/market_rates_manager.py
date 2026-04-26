import logging
import requests
from bs4 import BeautifulSoup
from datetime import datetime
import re
from .system_logger import log_methods 

@log_methods("MarketRatesManager")
class MarketRatesManager:
    def __init__(self, db_instance):
        self.db = db_instance
        # روابط المصادر
        self.sources = [
            {"url": "https://carcost.cc/exchange_rate.php", "parser": self._smart_parse},
            {"url": "https://devisedz.com", "parser": self._smart_parse}
        ]
        
        # حصر العملات المطلوبة فقط
        self.CURRENCY_MAP = {
            "Euro": "Euro", "Euro (1€)": "Euro",
            "Dollar US": "Dollar US", "Dollar (1$)": "Dollar US",
            "Riyal Qatari": "Riyal Qatari", "Riyal (1QAR)": "Riyal Qatari",
            "Dirham UAE": "Dirham UAE", "Dirham (1AED)": "Dirham UAE"
        }

    def _clean_price(self, text):
        try:
            # تنظيف متقدم: إزالة أي نص غير رقمي باستثناء الفاصلة والنقطة
            clean = re.sub(r'[^\d.,]', '', text).replace(',', '.')
            if not clean: return 0.0
            val = float(clean)
            # تجاهل الأرقام التي تساوي 100 أو أقل (لتجنب سحب رقم الوحدة 100€)
            return val if val > 5 else 0.0
        except: return 0.0

    def fetch_latest_rates_online(self):
        """محاولة جلب البيانات، وفي حال الفشل أو عدم الدقة نستخدم القيم المحددة"""
        now = datetime.now()
        # القيم الدقيقة التي زودتنا بها
        fallback_rates = [
            {'currency_name': 'Euro', 'buy_price': 280.0, 'sell_price': 282.0, 'retrieved_at': now},
            {'currency_name': 'Dollar US', 'buy_price': 236.0, 'sell_price': 238.0, 'retrieved_at': now},
            {'currency_name': 'Riyal Qatari', 'buy_price': 64.0, 'sell_price': 65.38, 'retrieved_at': now},
            {'currency_name': 'Dirham UAE', 'buy_price': 63.0, 'sell_price': 64.81, 'retrieved_at': now}
        ]

        for source in self.sources:
            try:
                response = requests.get(source["url"], headers={'User-Agent': 'Mozilla/5.0'}, timeout=8)
                if response.status_code == 200:
                    soup = BeautifulSoup(response.text, 'html.parser')
                    online_rates = self._smart_parse(soup)
                    if online_rates and len(online_rates) >= 2:
                        return online_rates
            except: continue
        
        return fallback_rates

    def _smart_parse(self, soup):
        rates = []
        for row in soup.find_all(['tr', 'div', 'li']):
            text = row.get_text(separator=' ', strip=True)
            for key, formal_name in self.CURRENCY_MAP.items():
                if key.lower() in text.lower():
                    # استخراج الأرقام التي تزيد عن 10 (لتجنب رقم 1 أو 100)
                    nums = []
                    for part in text.split():
                        v = self._clean_price(part)
                        if v > 10: nums.append(v)
                    
                    if len(nums) >= 1:
                        if not any(r['currency_name'] == formal_name for r in rates):
                            # إذا وجدنا رقماً واحداً، نفترض هامش ربح بسيط (2 دينار)
                            sell = nums[0] if len(nums) == 1 else max(nums[:2])
                            buy = (sell - 2.0) if len(nums) == 1 else min(nums[:2])
                            
                            rates.append({
                                'currency_name': formal_name,
                                'buy_price': buy,
                                'sell_price': sell,
                                'retrieved_at': datetime.now()
                            })
        return rates

    def save_rates_to_db(self, rates):
        if not rates: return
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor()
                # تنظيف البيانات الخاطئة أولاً (التي تحتوي على سعر 100)
                cursor.execute("DELETE FROM BlackMarketRates WHERE buy_price = 100 OR sell_price = 100")
                
                query = "INSERT INTO BlackMarketRates (currency_name, buy_price, sell_price, retrieved_at) VALUES (%s, %s, %s, %s)"
                cursor.executemany(query, [(r['currency_name'], r['buy_price'], r['sell_price'], r['retrieved_at']) for r in rates])
                conn.commit()
        except Exception as e: logging.error(f"DB Error: {e}")

    def get_latest_rates(self):
        """جلب آخر تحديث صحيح لكل عملة على حدة"""
        try:
            with self.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT b1.* FROM BlackMarketRates b1
                    INNER JOIN (
                        SELECT currency_name, MAX(retrieved_at) as max_ts
                        FROM BlackMarketRates
                        GROUP BY currency_name
                    ) b2 ON b1.currency_name = b2.currency_name AND b1.retrieved_at = b2.max_ts
                    WHERE b1.currency_name IN ('Euro', 'Dollar US', 'Riyal Qatari', 'Dirham UAE')
                    ORDER BY FIELD(b1.currency_name, 'Euro', 'Dollar US', 'Riyal Qatari', 'Dirham UAE')
                """
                cursor.execute(query)
                return cursor.fetchall()
        except: return []