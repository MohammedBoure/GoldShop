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
        (
            COALESCE((
                SELECT SUM(initial_amount)
                FROM PartnerInitialBalances
                WHERE partner_id=s.id AND partner_type='SUPPLIER' AND currency_id = 1
            ), 0)
            +
            COALESCE((
                SELECT SUM(
                    CASE
                        WHEN COALESCE(t.amount_debit, 0) <> 0 OR COALESCE(t.amount_credit, 0) <> 0
                            THEN COALESCE(t.amount_credit, 0) - COALESCE(t.amount_debit, 0)
                        WHEN t.currency_id = 1 AND UPPER(COALESCE(t.type, '')) LIKE 'PURCHASE%'
                            THEN COALESCE(t.amount, 0)
                        WHEN t.currency_id = 1 AND (
                            UPPER(COALESCE(t.type, '')) LIKE 'PAYMENT%'
                            OR UPPER(COALESCE(t.type, '')) LIKE 'RETURN%'
                        )
                            THEN -COALESCE(t.amount, 0)
                        ELSE 0
                    END
                )
                FROM SupplierTransactions t
                WHERE t.supplier_id=s.id
                  AND (
                      t.operation_id IS NULL
                      OR EXISTS (
                          SELECT 1 FROM SupplierOperations so
                          WHERE so.id = t.operation_id AND so.status = 'POSTED'
                      )
                  )
            ), 0)
        ) AS money_balance_dzd,
        (
            COALESCE((
                SELECT SUM(pib.initial_amount)
                FROM PartnerInitialBalances pib
                LEFT JOIN MetalTypes mt ON mt.id = pib.metal_type_id
                WHERE pib.partner_id=s.id
                  AND pib.partner_type='SUPPLIER'
                  AND pib.metal_type_id IS NOT NULL
                  AND (
                      mt.metal_category = 'GOLD'
                      OR (
                          COALESCE(mt.metal_category, '') <> 'SILVER'
                          AND LOWER(COALESCE(mt.name, '')) NOT LIKE '%argent%'
                          AND pib.metal_type_id NOT IN (6,7,8,9)
                      )
                  )
            ), 0)
            +
            COALESCE((
                SELECT SUM(
                    CASE
                        WHEN COALESCE(t.accounted_weight_debit, 0) <> 0 OR COALESCE(t.accounted_weight_credit, 0) <> 0
                            THEN COALESCE(t.accounted_weight_credit, 0) - COALESCE(t.accounted_weight_debit, 0)
                        WHEN t.metal_type_id IS NOT NULL AND UPPER(COALESCE(t.type, '')) LIKE 'PURCHASE%'
                            THEN COALESCE(t.amount, 0)
                        WHEN t.metal_type_id IS NOT NULL AND (
                            UPPER(COALESCE(t.type, '')) LIKE 'PAYMENT%'
                            OR UPPER(COALESCE(t.type, '')) LIKE 'RETURN%'
                        )
                            THEN -COALESCE(t.amount, 0)
                        ELSE 0
                    END
                )
                FROM SupplierTransactions t
                LEFT JOIN MetalTypes mt ON mt.id = COALESCE(t.input_metal_type_id, t.metal_type_id)
                WHERE t.supplier_id=s.id
                  AND (
                      t.operation_id IS NULL
                      OR EXISTS (
                          SELECT 1 FROM SupplierOperations so
                          WHERE so.id = t.operation_id AND so.status = 'POSTED'
                      )
                  )
                  AND (
                      mt.metal_category = 'GOLD'
                      OR (
                          COALESCE(mt.metal_category, '') <> 'SILVER'
                          AND LOWER(COALESCE(mt.name, '')) NOT LIKE '%argent%'
                          AND COALESCE(t.input_metal_type_id, t.metal_type_id, 0) NOT IN (6,7,8,9)
                      )
                  )
            ), 0)
        ) AS gold_balance_grams,
        (
            COALESCE((
                SELECT SUM(pib.initial_amount)
                FROM PartnerInitialBalances pib
                LEFT JOIN MetalTypes mt ON mt.id = pib.metal_type_id
                WHERE pib.partner_id=s.id
                  AND pib.partner_type='SUPPLIER'
                  AND pib.metal_type_id IS NOT NULL
                  AND (
                      mt.metal_category = 'SILVER'
                      OR LOWER(COALESCE(mt.name, '')) LIKE '%argent%'
                      OR pib.metal_type_id IN (6,7,8,9)
                  )
            ), 0)
            +
            COALESCE((
                SELECT SUM(
                    CASE
                        WHEN COALESCE(t.accounted_weight_debit, 0) <> 0 OR COALESCE(t.accounted_weight_credit, 0) <> 0
                            THEN COALESCE(t.accounted_weight_credit, 0) - COALESCE(t.accounted_weight_debit, 0)
                        WHEN t.metal_type_id IS NOT NULL AND UPPER(COALESCE(t.type, '')) LIKE 'PURCHASE%'
                            THEN COALESCE(t.amount, 0)
                        WHEN t.metal_type_id IS NOT NULL AND (
                            UPPER(COALESCE(t.type, '')) LIKE 'PAYMENT%'
                            OR UPPER(COALESCE(t.type, '')) LIKE 'RETURN%'
                        )
                            THEN -COALESCE(t.amount, 0)
                        ELSE 0
                    END
                )
                FROM SupplierTransactions t
                LEFT JOIN MetalTypes mt ON mt.id = COALESCE(t.input_metal_type_id, t.metal_type_id)
                WHERE t.supplier_id=s.id
                  AND (
                      t.operation_id IS NULL
                      OR EXISTS (
                          SELECT 1 FROM SupplierOperations so
                          WHERE so.id = t.operation_id AND so.status = 'POSTED'
                      )
                  )
                  AND (
                      mt.metal_category = 'SILVER'
                      OR LOWER(COALESCE(mt.name, '')) LIKE '%argent%'
                      OR COALESCE(t.input_metal_type_id, t.metal_type_id) IN (6,7,8,9)
                  )
            ), 0)
        ) AS silver_balance_grams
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
    "CREATE INDEX idx_supplier_trans_supplier_date ON SupplierTransactions(supplier_id, transaction_date);",
    "CREATE INDEX idx_supplier_trans_account_date ON SupplierTransactions(supplier_account_id, transaction_date);",
    "CREATE INDEX idx_supplier_trans_operation ON SupplierTransactions(operation_id);",
    "CREATE INDEX idx_supplier_trans_currency ON SupplierTransactions(currency_id);",
    "CREATE INDEX idx_supplier_trans_metal ON SupplierTransactions(metal_type_id, input_metal_type_id);",
    "CREATE INDEX idx_supplier_accounts_supplier_type ON SupplierAccounts(supplier_id, account_type, is_active);",
    "CREATE INDEX idx_supplier_operations_supplier_date ON SupplierOperations(supplier_id, operation_date);",
    "CREATE INDEX idx_supplier_operations_account_date ON SupplierOperations(supplier_account_id, operation_date);",
    "CREATE INDEX idx_supplier_operation_lines_operation ON SupplierOperationLines(operation_id);",
    "CREATE INDEX idx_partner_initial_supplier_account ON PartnerInitialBalances(supplier_account_id);",
    "CREATE INDEX idx_treasury_metals_status ON TreasuryMetals(status);",
    "CREATE INDEX idx_money_trans_date ON MoneyTransactions(transaction_date);",
]
