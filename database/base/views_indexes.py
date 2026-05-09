"""
schema/views_indexes.py
-----------------------
تعريفات Views و Indexes لقاعدة البيانات.
"""

# ============================================================
# Views (مشاهد SQL)
# ============================================================
VIEW_QUERIES = [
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

    """CREATE OR REPLACE VIEW ZakatEstimationView AS
    SELECT
        (SELECT COALESCE(SUM(weight), 0) FROM Inventory WHERE status = 'Available') AS total_gold_weight,
        (SELECT COALESCE(SUM(amount), 0) FROM MoneyTransactions WHERE currency_id = 1) AS cash_balance_dzd,
        (SELECT COALESCE(SUM(remaining_amount), 0) FROM Sales WHERE payment_status != 'Paid') AS receivables_clients,
        (SELECT SUM(money_balance_dzd) FROM SupplierBalanceView WHERE money_balance_dzd > 0) AS payables_suppliers_money;""",
]

# ============================================================
# Indexes (فهارس الأداء)
# ============================================================
INDEX_QUERIES = [
    "CREATE INDEX idx_inv_barcode ON Inventory(barcode);",
    "CREATE INDEX idx_inv_status ON Inventory(status);",
    "CREATE INDEX idx_sales_date ON Sales(sale_date);",
    "CREATE INDEX idx_supplier_trans_date ON SupplierTransactions(transaction_date);",
    "CREATE INDEX idx_treasury_metals_status ON TreasuryMetals(status);",
    "CREATE INDEX idx_money_trans_date ON MoneyTransactions(transaction_date);",
]
