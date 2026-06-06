"""
schema/tables.py
----------------
تعريفات جداول SQL (CREATE TABLE / ALTER TABLE / INSERT IGNORE).
كل قائمة مستقلة بحيث يسهل إضافة جداول جديدة أو تعديل الموجودة.
"""

REFERENCE_TABLE_QUERIES = [
    """CREATE USER IF NOT EXISTS 'root'@'%' IDENTIFIED BY 'root';""",
    """GRANT ALL PRIVILEGES ON jewellerydb.* TO 'root'@'%';""",
    """FLUSH PRIVILEGES;""",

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
        (1,  'Imp 750',    750.0, 'GOLD'),
        (2,  'Loc 705',    705.0, 'GOLD'),
        (3,  'Loc 710',    710.0, 'GOLD'),
        (4,  '21k',        875.0, 'GOLD'),
        (5,  '24k',        999.0, 'GOLD'),
        (6,  'Argent 925', 925.0, 'SILVER'),
        (7,  'Argent 800', 800.0, 'SILVER'),
        (8,  'Argent 999', 999.9, 'SILVER'),
        (9,  'Argent 500', 500.0, 'SILVER'),
        (10, 'Loc 730',    730.0, 'GOLD');""",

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
        is_base BOOLEAN DEFAULT FALSE,
        is_active BOOLEAN DEFAULT TRUE
    );""",
    """ALTER TABLE Currencies
       ADD COLUMN is_active BOOLEAN DEFAULT TRUE;""",
    """INSERT IGNORE INTO Currencies (id, code, name, symbol, is_base) VALUES
        (1, 'DZD', 'Dinar Algérien', 'DA', TRUE),
        (2, 'USD', 'US Dollar',      '$',  FALSE),
        (3, 'EUR', 'Euro',           '€',  FALSE),
        (4, 'OR',  'Or',             'g',  FALSE),
        (5, 'ARG', 'Argent',         'g',  FALSE),
        (6, 'TPE', 'TPE',            'DA', FALSE);""",

    """CREATE TABLE IF NOT EXISTS TreasuryLocations (
        id INT PRIMARY KEY AUTO_INCREMENT,
        name VARCHAR(100) NOT NULL,
        type ENUM('SAFE', 'REGISTER') NOT NULL DEFAULT 'REGISTER',
        description TEXT,
        is_active BOOLEAN DEFAULT TRUE,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );""",
    """INSERT IGNORE INTO TreasuryLocations (id, name, type, description) VALUES
        (1, 'Coffre Principal', 'SAFE',     'Coffre-fort central du magasin'),
        (2, 'Caisse 01',        'REGISTER', 'Boîte de vente n°1');""",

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

    """CREATE TABLE IF NOT EXISTS InvoiceNotes (
        id INT PRIMARY KEY AUTO_INCREMENT,
        note_text VARCHAR(255) UNIQUE NOT NULL
    );""",
]

# ============================================================
# 2. جداول العملاء والموردين
# ============================================================
PARTNER_TABLE_QUERIES = [
    """CREATE TABLE IF NOT EXISTS Suppliers (
        id INT PRIMARY KEY AUTO_INCREMENT,
        name VARCHAR(150) NOT NULL,
        phone VARCHAR(20),
        address TEXT,
        base_metal_type_id INT NULL,
        supplier_type ENUM('SUPPLIER', 'ARTISAN', 'BOTH') DEFAULT 'SUPPLIER',
        specialization VARCHAR(100),
        is_active BOOLEAN DEFAULT TRUE,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (base_metal_type_id) REFERENCES MetalTypes(id)
    );""",
    """ALTER TABLE Suppliers
       ADD COLUMN base_metal_type_id INT NULL;""",

    """CREATE TABLE IF NOT EXISTS Clients (
        id INT PRIMARY KEY AUTO_INCREMENT,
        name VARCHAR(150) NOT NULL,
        phone VARCHAR(20),
        address TEXT,
        notes TEXT
    );""",
    """INSERT IGNORE INTO Clients (id, name, notes)
       VALUES (1, 'Client Passager', 'Client par défaut pour vente comptoir');""",

    """CREATE TABLE IF NOT EXISTS PartnerInitialBalances (
        id INT PRIMARY KEY AUTO_INCREMENT,
        partner_type ENUM('SUPPLIER', 'CLIENT') NOT NULL,
        partner_id INT NOT NULL,
        supplier_account_id INT NULL,
        currency_id INT NULL,
        metal_type_id INT NULL,
        initial_amount DECIMAL(15, 3) DEFAULT 0,
        FOREIGN KEY (currency_id) REFERENCES Currencies(id),
        FOREIGN KEY (metal_type_id) REFERENCES MetalTypes(id)
    );""",
    """CREATE TABLE IF NOT EXISTS SupplierAccounts (
        id INT PRIMARY KEY AUTO_INCREMENT,
        supplier_id INT NOT NULL,
        code VARCHAR(30) NOT NULL DEFAULT 'DEFAULT',
        name VARCHAR(100) NOT NULL DEFAULT 'Default',
        account_type ENUM('DEFAULT', 'LOCAL', 'IMPORT', 'LABOR', 'OTHER') NOT NULL DEFAULT 'DEFAULT',
        reference_metal_type_id INT NULL,
        reference_purity DECIMAL(7, 2) NULL,
        is_active BOOLEAN DEFAULT TRUE,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE KEY uq_supplier_accounts_supplier_code (supplier_id, code),
        FOREIGN KEY (supplier_id) REFERENCES Suppliers(id) ON DELETE CASCADE,
        FOREIGN KEY (reference_metal_type_id) REFERENCES MetalTypes(id)
    );""",
    """CREATE TABLE IF NOT EXISTS OfficialSuppliers (
        id INT PRIMARY KEY AUTO_INCREMENT,
        supplier_id INT NULL,
        official_code VARCHAR(50) NULL,
        name VARCHAR(150) NOT NULL,
        phone VARCHAR(50) NULL,
        tax_identifier VARCHAR(80) NULL,
        register_number VARCHAR(80) NULL,
        address TEXT NULL,
        notes TEXT NULL,
        is_active BOOLEAN DEFAULT TRUE,
        created_by_user_id INT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        UNIQUE KEY uq_official_suppliers_code (official_code),
        UNIQUE KEY uq_official_suppliers_supplier (supplier_id),
        KEY idx_official_suppliers_name (name),
        FOREIGN KEY (supplier_id) REFERENCES Suppliers(id) ON DELETE SET NULL,
        FOREIGN KEY (created_by_user_id) REFERENCES Users(id) ON DELETE SET NULL
    );""",
    """CREATE TABLE IF NOT EXISTS OfficialSupplierOperations (
        id BIGINT PRIMARY KEY AUTO_INCREMENT,
        official_supplier_id INT NULL,
        operation_date DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        operation_type ENUM('INCOMING', 'OUTGOING') NOT NULL,
        metal_type_id INT NULL,
        weight_g DECIMAL(15, 3) NOT NULL DEFAULT 0,
        amount_da DECIMAL(15, 2) NOT NULL DEFAULT 0,
        unit_price_per_gram DECIMAL(15, 2)
            GENERATED ALWAYS AS (
                CASE
                    WHEN weight_g <> 0 THEN amount_da / weight_g
                    ELSE 0
                END
            ) STORED,
        document_number VARCHAR(80) NULL,
        description VARCHAR(255) NULL,
        notes TEXT NULL,
        source_kind ENUM('MANUAL', 'IMPORT', 'SALE', 'ADJUSTMENT') NOT NULL DEFAULT 'MANUAL',
        created_by_user_id INT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        KEY idx_official_supplier_ops_supplier_date (official_supplier_id, operation_date),
        KEY idx_official_supplier_ops_type_date (operation_type, operation_date),
        KEY idx_official_supplier_ops_month (operation_date, official_supplier_id, operation_type),
        FOREIGN KEY (official_supplier_id) REFERENCES OfficialSuppliers(id) ON DELETE CASCADE,
        FOREIGN KEY (metal_type_id) REFERENCES MetalTypes(id) ON DELETE SET NULL,
        FOREIGN KEY (created_by_user_id) REFERENCES Users(id) ON DELETE SET NULL
    );""",
    """ALTER TABLE OfficialSupplierOperations
       MODIFY COLUMN official_supplier_id INT NULL;""",
    """CREATE TABLE IF NOT EXISTS LegacyImportBatches (
        id BIGINT PRIMARY KEY AUTO_INCREMENT,
        import_domain ENUM('SUPPLIER_CREDIT', 'CLIENT_CREDIT', 'MIXED_LEGACY', 'OTHER')
            NOT NULL DEFAULT 'SUPPLIER_CREDIT',
        source_file_name VARCHAR(255) NOT NULL,
        source_checksum CHAR(64) NOT NULL,
        workbook_year SMALLINT NULL,
        source_sheet_count INT NOT NULL DEFAULT 0,
        analyzed_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        analyzed_by_user_id INT NOT NULL,
        status ENUM('STAGED', 'NEEDS_REVIEW', 'OUT_OF_SCOPE', 'REJECTED', 'PUBLISHED') NOT NULL
            DEFAULT 'NEEDS_REVIEW',
        total_rows INT NOT NULL DEFAULT 0,
        error_rows INT NOT NULL DEFAULT 0,
        scope_report_json JSON NULL,
        publication_mode ENUM('HISTORICAL_ROWS', 'OPENING_BALANCE') NULL,
        cutoff_date DATE NULL,
        reconciliation_report_json JSON NULL,
        published_at DATETIME NULL,
        published_by_user_id INT NULL,
        override_reason TEXT NULL,
        override_by_user_id INT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        UNIQUE KEY uq_legacy_import_batch_checksum (source_checksum),
        KEY idx_legacy_import_batch_status_date (status, analyzed_at),
        FOREIGN KEY (analyzed_by_user_id) REFERENCES Users(id),
        FOREIGN KEY (published_by_user_id) REFERENCES Users(id) ON DELETE SET NULL,
        FOREIGN KEY (override_by_user_id) REFERENCES Users(id) ON DELETE SET NULL
    );""",
    """ALTER TABLE LegacyImportBatches ADD COLUMN import_domain
       ENUM('SUPPLIER_CREDIT', 'CLIENT_CREDIT', 'MIXED_LEGACY', 'OTHER')
       NOT NULL DEFAULT 'SUPPLIER_CREDIT' AFTER id;""",
    """ALTER TABLE LegacyImportBatches ADD COLUMN workbook_year SMALLINT NULL AFTER source_checksum;""",
    """ALTER TABLE LegacyImportBatches ADD COLUMN source_sheet_count INT NOT NULL DEFAULT 0 AFTER workbook_year;""",
    """ALTER TABLE LegacyImportBatches ADD UNIQUE KEY uq_legacy_import_domain_checksum (import_domain, source_checksum);""",
    """ALTER TABLE LegacyImportBatches ADD INDEX idx_legacy_import_domain_status (import_domain, status);""",
    """CREATE TABLE IF NOT EXISTS LegacyImportRows (
        id BIGINT PRIMARY KEY AUTO_INCREMENT,
        batch_id BIGINT NOT NULL,
        sheet_name VARCHAR(255) NOT NULL,
        sheet_classification VARCHAR(40) NOT NULL,
        section_hint VARCHAR(60) NOT NULL DEFAULT '',
        segment_start_column INT NULL,
        row_number INT NOT NULL DEFAULT 0,
        row_identity CHAR(64) NOT NULL,
        raw_values_json JSON NULL,
        normalized_values_json JSON NULL,
        proposed_operation_type VARCHAR(40) NULL,
        proposed_supplier_id INT NULL,
        proposed_supplier_name VARCHAR(150) NULL,
        proposed_supplier_account_id INT NULL,
        proposed_account_code VARCHAR(30) NULL,
        proposed_client_id INT NULL,
        proposed_client_name VARCHAR(150) NULL,
        proposed_reference_metal_type_id INT NULL,
        proposed_reference_purity DECIMAL(7, 2) NULL,
        published_operation_id INT NULL,
        published_sale_id INT NULL,
        published_payment_id INT NULL,
        validation_status ENUM('NEEDS_REVIEW', 'READY', 'OUT_OF_SCOPE', 'IGNORED_TOTAL', 'INVALID')
            NOT NULL DEFAULT 'NEEDS_REVIEW',
        validation_message TEXT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        UNIQUE KEY uq_legacy_import_row_identity (batch_id, row_identity),
        KEY idx_legacy_import_rows_batch_status (batch_id, validation_status),
        KEY idx_legacy_import_rows_sheet_section (batch_id, sheet_name, section_hint, segment_start_column),
        KEY idx_legacy_import_rows_client_status (proposed_client_id, validation_status),
        KEY idx_legacy_import_rows_published_client (published_sale_id, published_payment_id),
        FOREIGN KEY (batch_id) REFERENCES LegacyImportBatches(id) ON DELETE CASCADE,
        FOREIGN KEY (proposed_supplier_id) REFERENCES Suppliers(id) ON DELETE SET NULL,
        FOREIGN KEY (proposed_supplier_account_id) REFERENCES SupplierAccounts(id) ON DELETE SET NULL,
        FOREIGN KEY (proposed_client_id) REFERENCES Clients(id) ON DELETE SET NULL,
        FOREIGN KEY (proposed_reference_metal_type_id) REFERENCES MetalTypes(id) ON DELETE SET NULL
    );""",
    """ALTER TABLE LegacyImportRows ADD COLUMN proposed_client_id INT NULL;""",
    """ALTER TABLE LegacyImportRows ADD COLUMN proposed_client_name VARCHAR(150) NULL;""",
    """ALTER TABLE LegacyImportRows ADD COLUMN published_sale_id INT NULL;""",
    """ALTER TABLE LegacyImportRows ADD COLUMN published_payment_id INT NULL;""",
    """ALTER TABLE LegacyImportRows ADD INDEX idx_legacy_import_rows_client_status (proposed_client_id, validation_status);""",
    """ALTER TABLE LegacyImportRows ADD INDEX idx_legacy_import_rows_published_client (published_sale_id, published_payment_id);""",
    """ALTER TABLE LegacyImportRows
       ADD CONSTRAINT fk_legacy_import_rows_client
       FOREIGN KEY (proposed_client_id) REFERENCES Clients(id) ON DELETE SET NULL;""",
    """ALTER TABLE LegacyImportBatches MODIFY status
       ENUM('STAGED', 'NEEDS_REVIEW', 'OUT_OF_SCOPE', 'REJECTED', 'PUBLISHED')
       NOT NULL DEFAULT 'NEEDS_REVIEW';""",
    """ALTER TABLE LegacyImportBatches ADD COLUMN publication_mode
       ENUM('HISTORICAL_ROWS', 'OPENING_BALANCE') NULL;""",
    """ALTER TABLE LegacyImportBatches ADD COLUMN cutoff_date DATE NULL;""",
    """ALTER TABLE LegacyImportBatches ADD COLUMN reconciliation_report_json JSON NULL;""",
    """ALTER TABLE LegacyImportBatches ADD COLUMN published_at DATETIME NULL;""",
    """ALTER TABLE LegacyImportBatches ADD COLUMN published_by_user_id INT NULL;""",
    """ALTER TABLE LegacyImportBatches ADD COLUMN override_reason TEXT NULL;""",
    """ALTER TABLE LegacyImportBatches ADD COLUMN override_by_user_id INT NULL;""",
    """ALTER TABLE LegacyImportRows ADD COLUMN proposed_reference_metal_type_id INT NULL;""",
    """ALTER TABLE LegacyImportRows ADD COLUMN proposed_reference_purity DECIMAL(7, 2) NULL;""",
    """ALTER TABLE LegacyImportRows ADD COLUMN published_operation_id INT NULL;""",

    """CREATE TABLE IF NOT EXISTS LegacyClientCreditRows (
        id BIGINT PRIMARY KEY AUTO_INCREMENT,
        batch_id BIGINT NOT NULL,
        import_row_id BIGINT NULL,
        row_number INT NOT NULL DEFAULT 0,
        row_identity CHAR(64) NOT NULL,
        client_id INT NULL,
        client_name VARCHAR(150) NOT NULL,
        credit_date DATE NULL,
        object_description VARCHAR(255) NULL,
        weight_g DECIMAL(15, 3) DEFAULT 0,
        amount_da DECIMAL(15, 2) DEFAULT 0,
        paid_amount_da DECIMAL(15, 2) DEFAULT 0,
        remaining_amount_da DECIMAL(15, 2) DEFAULT 0,
        observation TEXT NULL,
        raw_values_json JSON NULL,
        normalized_values_json JSON NULL,
        validation_status ENUM('NEEDS_REVIEW', 'READY', 'OUT_OF_SCOPE', 'INVALID', 'PUBLISHED')
            NOT NULL DEFAULT 'NEEDS_REVIEW',
        validation_message TEXT NULL,
        published_sale_id INT NULL,
        published_payment_id INT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        UNIQUE KEY uq_legacy_client_credit_row_identity (batch_id, row_identity),
        KEY idx_legacy_client_credit_batch_status (batch_id, validation_status),
        KEY idx_legacy_client_credit_client (client_id, validation_status),
        KEY idx_legacy_client_credit_published_sale (published_sale_id),
        FOREIGN KEY (batch_id) REFERENCES LegacyImportBatches(id) ON DELETE CASCADE,
        FOREIGN KEY (import_row_id) REFERENCES LegacyImportRows(id) ON DELETE SET NULL,
        FOREIGN KEY (client_id) REFERENCES Clients(id) ON DELETE SET NULL
    );""",
    """ALTER TABLE LegacyClientCreditRows ADD COLUMN import_row_id BIGINT NULL AFTER batch_id;""",
    """ALTER TABLE LegacyClientCreditRows ADD COLUMN row_number INT NOT NULL DEFAULT 0 AFTER import_row_id;""",
    """ALTER TABLE LegacyClientCreditRows ADD COLUMN row_identity CHAR(64) NOT NULL AFTER row_number;""",
    """ALTER TABLE LegacyClientCreditRows ADD COLUMN client_id INT NULL AFTER row_identity;""",
    """ALTER TABLE LegacyClientCreditRows ADD COLUMN client_name VARCHAR(150) NOT NULL AFTER client_id;""",
    """ALTER TABLE LegacyClientCreditRows ADD COLUMN credit_date DATE NULL AFTER client_name;""",
    """ALTER TABLE LegacyClientCreditRows ADD COLUMN object_description VARCHAR(255) NULL AFTER credit_date;""",
    """ALTER TABLE LegacyClientCreditRows ADD COLUMN weight_g DECIMAL(15, 3) DEFAULT 0 AFTER object_description;""",
    """ALTER TABLE LegacyClientCreditRows ADD COLUMN amount_da DECIMAL(15, 2) DEFAULT 0 AFTER weight_g;""",
    """ALTER TABLE LegacyClientCreditRows ADD COLUMN paid_amount_da DECIMAL(15, 2) DEFAULT 0 AFTER amount_da;""",
    """ALTER TABLE LegacyClientCreditRows ADD COLUMN remaining_amount_da DECIMAL(15, 2) DEFAULT 0 AFTER paid_amount_da;""",
    """ALTER TABLE LegacyClientCreditRows ADD COLUMN observation TEXT NULL AFTER remaining_amount_da;""",
    """ALTER TABLE LegacyClientCreditRows ADD COLUMN raw_values_json JSON NULL AFTER observation;""",
    """ALTER TABLE LegacyClientCreditRows ADD COLUMN normalized_values_json JSON NULL AFTER raw_values_json;""",
    """ALTER TABLE LegacyClientCreditRows ADD COLUMN validation_status
       ENUM('NEEDS_REVIEW', 'READY', 'OUT_OF_SCOPE', 'INVALID', 'PUBLISHED')
       NOT NULL DEFAULT 'NEEDS_REVIEW' AFTER normalized_values_json;""",
    """ALTER TABLE LegacyClientCreditRows ADD COLUMN validation_message TEXT NULL AFTER validation_status;""",
    """ALTER TABLE LegacyClientCreditRows ADD COLUMN published_sale_id INT NULL AFTER validation_message;""",
    """ALTER TABLE LegacyClientCreditRows ADD COLUMN published_payment_id INT NULL AFTER published_sale_id;""",
    """ALTER TABLE LegacyClientCreditRows ADD UNIQUE KEY uq_legacy_client_credit_row_identity (batch_id, row_identity);""",
    """ALTER TABLE LegacyClientCreditRows ADD INDEX idx_legacy_client_credit_batch_status (batch_id, validation_status);""",
    """ALTER TABLE LegacyClientCreditRows ADD INDEX idx_legacy_client_credit_client (client_id, validation_status);""",
    """ALTER TABLE LegacyClientCreditRows ADD INDEX idx_legacy_client_credit_published_sale (published_sale_id);""",
    """ALTER TABLE LegacyClientCreditRows
       ADD CONSTRAINT fk_legacy_client_credit_batch
       FOREIGN KEY (batch_id) REFERENCES LegacyImportBatches(id) ON DELETE CASCADE;""",
    """ALTER TABLE LegacyClientCreditRows
       ADD CONSTRAINT fk_legacy_client_credit_import_row
       FOREIGN KEY (import_row_id) REFERENCES LegacyImportRows(id) ON DELETE SET NULL;""",
    """ALTER TABLE LegacyClientCreditRows
       ADD CONSTRAINT fk_legacy_client_credit_client
       FOREIGN KEY (client_id) REFERENCES Clients(id) ON DELETE SET NULL;""",

    """CREATE TABLE IF NOT EXISTS LegacySupplierCreditRows (
        id BIGINT PRIMARY KEY AUTO_INCREMENT,
        batch_id BIGINT NOT NULL,
        import_row_id BIGINT NULL,
        sheet_name VARCHAR(255) NOT NULL,
        sheet_classification VARCHAR(40) NOT NULL,
        ledger_domain ENUM('SUPPLIER', 'TPE', 'SCRAP_GOLD', 'MERCHANDISE', 'ASSET', 'GENERAL', 'UNKNOWN')
            NOT NULL DEFAULT 'SUPPLIER',
        section_hint VARCHAR(60) NOT NULL DEFAULT '',
        segment_start_column INT NULL,
        row_number INT NOT NULL DEFAULT 0,
        row_identity CHAR(64) NOT NULL,
        supplier_id INT NULL,
        supplier_account_id INT NULL,
        supplier_name VARCHAR(150) NULL,
        account_code VARCHAR(30) NULL,
        operation_date DATE NULL,
        article_description VARCHAR(255) NULL,
        raw_weight DECIMAL(15, 3) DEFAULT 0,
        input_purity DECIMAL(7, 2) NULL,
        accounted_weight DECIMAL(15, 3) DEFAULT 0,
        labor_price_per_gram DECIMAL(15, 2) DEFAULT 0,
        labor_amount DECIMAL(15, 2) DEFAULT 0,
        money_amount DECIMAL(15, 2) DEFAULT 0,
        tpe_amount DECIMAL(15, 2) DEFAULT 0,
        card_number VARCHAR(80) NULL,
        phone_number VARCHAR(80) NULL,
        purchase_price DECIMAL(15, 2) DEFAULT 0,
        sale_price DECIMAL(15, 2) DEFAULT 0,
        loss_weight DECIMAL(15, 3) DEFAULT 0,
        visible_total_weight DECIMAL(15, 3) DEFAULT 0,
        visible_total_amount DECIMAL(15, 2) DEFAULT 0,
        weight_difference DECIMAL(15, 3) DEFAULT 0,
        amount_difference DECIMAL(15, 2) DEFAULT 0,
        observation TEXT NULL,
        raw_values_json JSON NULL,
        normalized_values_json JSON NULL,
        validation_status ENUM('NEEDS_REVIEW', 'READY', 'OUT_OF_SCOPE', 'IGNORED_TOTAL', 'INVALID', 'PUBLISHED')
            NOT NULL DEFAULT 'NEEDS_REVIEW',
        validation_message TEXT NULL,
        published_operation_id INT NULL,
        published_transaction_id INT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        UNIQUE KEY uq_legacy_supplier_credit_row_identity (batch_id, row_identity),
        KEY idx_legacy_supplier_credit_batch_status (batch_id, validation_status),
        KEY idx_legacy_supplier_credit_sheet_domain (batch_id, sheet_name, ledger_domain),
        KEY idx_legacy_supplier_credit_supplier (supplier_id, supplier_account_id),
        KEY idx_legacy_supplier_credit_operation (published_operation_id),
        FOREIGN KEY (batch_id) REFERENCES LegacyImportBatches(id) ON DELETE CASCADE,
        FOREIGN KEY (import_row_id) REFERENCES LegacyImportRows(id) ON DELETE SET NULL,
        FOREIGN KEY (supplier_id) REFERENCES Suppliers(id) ON DELETE SET NULL,
        FOREIGN KEY (supplier_account_id) REFERENCES SupplierAccounts(id) ON DELETE SET NULL
    );""",
    """ALTER TABLE LegacySupplierCreditRows ADD COLUMN import_row_id BIGINT NULL AFTER batch_id;""",
    """ALTER TABLE LegacySupplierCreditRows ADD COLUMN sheet_name VARCHAR(255) NOT NULL AFTER import_row_id;""",
    """ALTER TABLE LegacySupplierCreditRows ADD COLUMN sheet_classification VARCHAR(40) NOT NULL AFTER sheet_name;""",
    """ALTER TABLE LegacySupplierCreditRows ADD COLUMN ledger_domain
       ENUM('SUPPLIER', 'TPE', 'SCRAP_GOLD', 'MERCHANDISE', 'ASSET', 'GENERAL', 'UNKNOWN')
       NOT NULL DEFAULT 'SUPPLIER' AFTER sheet_classification;""",
    """ALTER TABLE LegacySupplierCreditRows ADD COLUMN section_hint VARCHAR(60) NOT NULL DEFAULT '' AFTER ledger_domain;""",
    """ALTER TABLE LegacySupplierCreditRows ADD COLUMN segment_start_column INT NULL AFTER section_hint;""",
    """ALTER TABLE LegacySupplierCreditRows ADD COLUMN row_number INT NOT NULL DEFAULT 0 AFTER segment_start_column;""",
    """ALTER TABLE LegacySupplierCreditRows ADD COLUMN row_identity CHAR(64) NOT NULL AFTER row_number;""",
    """ALTER TABLE LegacySupplierCreditRows ADD COLUMN supplier_id INT NULL AFTER row_identity;""",
    """ALTER TABLE LegacySupplierCreditRows ADD COLUMN supplier_account_id INT NULL AFTER supplier_id;""",
    """ALTER TABLE LegacySupplierCreditRows ADD COLUMN supplier_name VARCHAR(150) NULL AFTER supplier_account_id;""",
    """ALTER TABLE LegacySupplierCreditRows ADD COLUMN account_code VARCHAR(30) NULL AFTER supplier_name;""",
    """ALTER TABLE LegacySupplierCreditRows ADD COLUMN operation_date DATE NULL AFTER account_code;""",
    """ALTER TABLE LegacySupplierCreditRows ADD COLUMN article_description VARCHAR(255) NULL AFTER operation_date;""",
    """ALTER TABLE LegacySupplierCreditRows ADD COLUMN raw_weight DECIMAL(15, 3) DEFAULT 0 AFTER article_description;""",
    """ALTER TABLE LegacySupplierCreditRows ADD COLUMN input_purity DECIMAL(7, 2) NULL AFTER raw_weight;""",
    """ALTER TABLE LegacySupplierCreditRows ADD COLUMN accounted_weight DECIMAL(15, 3) DEFAULT 0 AFTER input_purity;""",
    """ALTER TABLE LegacySupplierCreditRows ADD COLUMN labor_price_per_gram DECIMAL(15, 2) DEFAULT 0 AFTER accounted_weight;""",
    """ALTER TABLE LegacySupplierCreditRows ADD COLUMN labor_amount DECIMAL(15, 2) DEFAULT 0 AFTER labor_price_per_gram;""",
    """ALTER TABLE LegacySupplierCreditRows ADD COLUMN money_amount DECIMAL(15, 2) DEFAULT 0 AFTER labor_amount;""",
    """ALTER TABLE LegacySupplierCreditRows ADD COLUMN tpe_amount DECIMAL(15, 2) DEFAULT 0 AFTER money_amount;""",
    """ALTER TABLE LegacySupplierCreditRows ADD COLUMN card_number VARCHAR(80) NULL AFTER tpe_amount;""",
    """ALTER TABLE LegacySupplierCreditRows ADD COLUMN phone_number VARCHAR(80) NULL AFTER card_number;""",
    """ALTER TABLE LegacySupplierCreditRows ADD COLUMN purchase_price DECIMAL(15, 2) DEFAULT 0 AFTER phone_number;""",
    """ALTER TABLE LegacySupplierCreditRows ADD COLUMN sale_price DECIMAL(15, 2) DEFAULT 0 AFTER purchase_price;""",
    """ALTER TABLE LegacySupplierCreditRows ADD COLUMN loss_weight DECIMAL(15, 3) DEFAULT 0 AFTER sale_price;""",
    """ALTER TABLE LegacySupplierCreditRows ADD COLUMN visible_total_weight DECIMAL(15, 3) DEFAULT 0 AFTER loss_weight;""",
    """ALTER TABLE LegacySupplierCreditRows ADD COLUMN visible_total_amount DECIMAL(15, 2) DEFAULT 0 AFTER visible_total_weight;""",
    """ALTER TABLE LegacySupplierCreditRows ADD COLUMN weight_difference DECIMAL(15, 3) DEFAULT 0 AFTER visible_total_amount;""",
    """ALTER TABLE LegacySupplierCreditRows ADD COLUMN amount_difference DECIMAL(15, 2) DEFAULT 0 AFTER weight_difference;""",
    """ALTER TABLE LegacySupplierCreditRows ADD COLUMN observation TEXT NULL AFTER amount_difference;""",
    """ALTER TABLE LegacySupplierCreditRows ADD COLUMN raw_values_json JSON NULL AFTER observation;""",
    """ALTER TABLE LegacySupplierCreditRows ADD COLUMN normalized_values_json JSON NULL AFTER raw_values_json;""",
    """ALTER TABLE LegacySupplierCreditRows ADD COLUMN validation_status
       ENUM('NEEDS_REVIEW', 'READY', 'OUT_OF_SCOPE', 'IGNORED_TOTAL', 'INVALID', 'PUBLISHED')
       NOT NULL DEFAULT 'NEEDS_REVIEW' AFTER normalized_values_json;""",
    """ALTER TABLE LegacySupplierCreditRows ADD COLUMN validation_message TEXT NULL AFTER validation_status;""",
    """ALTER TABLE LegacySupplierCreditRows ADD COLUMN published_operation_id INT NULL AFTER validation_message;""",
    """ALTER TABLE LegacySupplierCreditRows ADD COLUMN published_transaction_id INT NULL AFTER published_operation_id;""",
    """ALTER TABLE LegacySupplierCreditRows ADD UNIQUE KEY uq_legacy_supplier_credit_row_identity (batch_id, row_identity);""",
    """ALTER TABLE LegacySupplierCreditRows ADD INDEX idx_legacy_supplier_credit_batch_status (batch_id, validation_status);""",
    """ALTER TABLE LegacySupplierCreditRows ADD INDEX idx_legacy_supplier_credit_sheet_domain (batch_id, sheet_name, ledger_domain);""",
    """ALTER TABLE LegacySupplierCreditRows ADD INDEX idx_legacy_supplier_credit_supplier (supplier_id, supplier_account_id);""",
    """ALTER TABLE LegacySupplierCreditRows ADD INDEX idx_legacy_supplier_credit_operation (published_operation_id);""",
    """ALTER TABLE LegacySupplierCreditRows
       ADD CONSTRAINT fk_legacy_supplier_credit_batch
       FOREIGN KEY (batch_id) REFERENCES LegacyImportBatches(id) ON DELETE CASCADE;""",
    """ALTER TABLE LegacySupplierCreditRows
       ADD CONSTRAINT fk_legacy_supplier_credit_import_row
       FOREIGN KEY (import_row_id) REFERENCES LegacyImportRows(id) ON DELETE SET NULL;""",
    """ALTER TABLE LegacySupplierCreditRows
       ADD CONSTRAINT fk_legacy_supplier_credit_supplier
       FOREIGN KEY (supplier_id) REFERENCES Suppliers(id) ON DELETE SET NULL;""",
    """ALTER TABLE LegacySupplierCreditRows
       ADD CONSTRAINT fk_legacy_supplier_credit_account
       FOREIGN KEY (supplier_account_id) REFERENCES SupplierAccounts(id) ON DELETE SET NULL;""",

    """CREATE TABLE IF NOT EXISTS SupplierOperations (
        id INT PRIMARY KEY AUTO_INCREMENT,
        supplier_id INT NOT NULL,
        supplier_account_id INT NOT NULL,
        operation_type VARCHAR(40) NOT NULL,
        operation_date DATETIME DEFAULT CURRENT_TIMESTAMP,
        description TEXT,
        status ENUM('DRAFT', 'POSTED', 'REVERSED') NOT NULL DEFAULT 'DRAFT',
        source_kind VARCHAR(30) NOT NULL DEFAULT 'MANUAL',
        legacy_batch_id BIGINT NULL,
        created_by_user_id INT NULL,
        posted_by_user_id INT NULL,
        posted_at DATETIME NULL,
        reversed_operation_id INT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        FOREIGN KEY (supplier_id) REFERENCES Suppliers(id) ON DELETE CASCADE,
        FOREIGN KEY (supplier_account_id) REFERENCES SupplierAccounts(id),
        FOREIGN KEY (created_by_user_id) REFERENCES Users(id) ON DELETE SET NULL,
        FOREIGN KEY (reversed_operation_id) REFERENCES SupplierOperations(id) ON DELETE SET NULL
    );""",
    """CREATE TABLE IF NOT EXISTS SupplierOperationLines (
        id INT PRIMARY KEY AUTO_INCREMENT,
        operation_id INT NOT NULL,
        line_type VARCHAR(40) NOT NULL,
        asset_code VARCHAR(20) NULL,
        item_description VARCHAR(255) NULL,
        input_metal_type_id INT NULL,
        input_purity DECIMAL(7, 2) NULL,
        raw_weight DECIMAL(15, 3) DEFAULT 0,
        accounted_weight DECIMAL(15, 3) DEFAULT 0,
        labor_price_per_gram DECIMAL(15, 2) DEFAULT 0,
        fixing_price_per_gram DECIMAL(15, 2) DEFAULT 0,
        labor_amount DECIMAL(15, 2) DEFAULT 0,
        money_amount DECIMAL(15, 2) DEFAULT 0,
        amount_difference DECIMAL(15, 2) DEFAULT 0,
        requires_review BOOLEAN DEFAULT FALSE,
        currency_id INT NULL,
        notes TEXT,
        source_row_reference VARCHAR(100) NULL,
        inventory_id INT NULL,
        FOREIGN KEY (operation_id) REFERENCES SupplierOperations(id) ON DELETE CASCADE,
        FOREIGN KEY (input_metal_type_id) REFERENCES MetalTypes(id),
        FOREIGN KEY (currency_id) REFERENCES Currencies(id)
    );""",
    """ALTER TABLE SupplierOperationLines ADD COLUMN amount_difference DECIMAL(15, 2) DEFAULT 0;""",
    """ALTER TABLE SupplierOperationLines ADD COLUMN requires_review BOOLEAN DEFAULT FALSE;""",
    """ALTER TABLE SupplierOperationLines ADD COLUMN inventory_id INT NULL;""",
    """ALTER TABLE SupplierOperations ADD COLUMN posted_by_user_id INT NULL;""",
    """ALTER TABLE SupplierOperations ADD COLUMN posted_at DATETIME NULL;""",
    """ALTER TABLE SupplierOperations
       ADD CONSTRAINT fk_supplier_operations_posted_by
       FOREIGN KEY (posted_by_user_id) REFERENCES Users(id) ON DELETE SET NULL;""",
    """ALTER TABLE LegacyImportBatches
       ADD CONSTRAINT fk_legacy_import_published_by
       FOREIGN KEY (published_by_user_id) REFERENCES Users(id) ON DELETE SET NULL;""",
    """ALTER TABLE LegacyImportBatches
       ADD CONSTRAINT fk_legacy_import_override_by
       FOREIGN KEY (override_by_user_id) REFERENCES Users(id) ON DELETE SET NULL;""",
    """ALTER TABLE LegacyImportRows
       ADD CONSTRAINT fk_legacy_import_reference_metal
       FOREIGN KEY (proposed_reference_metal_type_id) REFERENCES MetalTypes(id) ON DELETE SET NULL;""",
    """ALTER TABLE LegacyImportRows
       ADD CONSTRAINT fk_legacy_import_published_operation
       FOREIGN KEY (published_operation_id) REFERENCES SupplierOperations(id) ON DELETE SET NULL;""",
    """ALTER TABLE PartnerInitialBalances ADD COLUMN supplier_account_id INT NULL;""",
    """ALTER TABLE PartnerInitialBalances
       ADD CONSTRAINT fk_partner_initial_supplier_account
       FOREIGN KEY (supplier_account_id) REFERENCES SupplierAccounts(id) ON DELETE SET NULL;""",
    """UPDATE Suppliers s
       SET base_metal_type_id = (
           SELECT pib.metal_type_id
           FROM PartnerInitialBalances pib
           WHERE pib.partner_id = s.id
             AND pib.partner_type = 'SUPPLIER'
             AND pib.metal_type_id IS NOT NULL
           ORDER BY pib.id
           LIMIT 1
       )
       WHERE s.base_metal_type_id IS NULL;""",
]

# ============================================================
# 3. جداول الخزينة والجلسات
# ============================================================
TREASURY_SESSION_TABLE_QUERIES = [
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
        received_supplier_operation_id INT NULL,
        consumed_by_supplier_operation_id INT NULL,
        FOREIGN KEY (location_id) REFERENCES TreasuryLocations(id),
        FOREIGN KEY (currency_id) REFERENCES Currencies(id),
        FOREIGN KEY (added_by_user_id) REFERENCES Users(id) ON DELETE SET NULL,
        FOREIGN KEY (received_supplier_operation_id) REFERENCES SupplierOperations(id) ON DELETE SET NULL,
        FOREIGN KEY (consumed_by_supplier_operation_id) REFERENCES SupplierOperations(id) ON DELETE SET NULL
    );""",
    """ALTER TABLE TreasuryMetals ADD COLUMN received_supplier_operation_id INT NULL;""",
    """ALTER TABLE TreasuryMetals ADD COLUMN consumed_by_supplier_operation_id INT NULL;""",
    """ALTER TABLE TreasuryMetals
       ADD CONSTRAINT fk_treasury_metals_received_supplier_operation
       FOREIGN KEY (received_supplier_operation_id) REFERENCES SupplierOperations(id) ON DELETE SET NULL;""",
    """ALTER TABLE TreasuryMetals
       ADD CONSTRAINT fk_treasury_metals_consumed_supplier_operation
       FOREIGN KEY (consumed_by_supplier_operation_id) REFERENCES SupplierOperations(id) ON DELETE SET NULL;""",
    """ALTER TABLE TreasuryMetals ADD INDEX idx_treasury_metals_received_supplier_operation (received_supplier_operation_id);""",
    """ALTER TABLE TreasuryMetals ADD INDEX idx_treasury_metals_consumed_supplier_operation (consumed_by_supplier_operation_id);""",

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
]

# ============================================================
# 4. جداول المخزون والمبيعات
# ============================================================
INVENTORY_SALES_TABLE_QUERIES = [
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

    """CREATE TABLE IF NOT EXISTS InventoryCountDocumentSequence (
        id TINYINT PRIMARY KEY,
        last_value INT NOT NULL DEFAULT 0,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
    );""",
    """INSERT IGNORE INTO InventoryCountDocumentSequence (id, last_value)
       VALUES (1, 0);""",

    """CREATE TABLE IF NOT EXISTS InventoryCountSessions (
        id INT PRIMARY KEY AUTO_INCREMENT,
        count_sequence INT NULL,
        count_number VARCHAR(30) NULL,
        scope ENUM('FULL') NOT NULL DEFAULT 'FULL',
        status ENUM('DRAFT', 'COUNTING', 'REVIEW', 'CLOSED', 'CANCELLED')
            NOT NULL DEFAULT 'DRAFT',
        started_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        closed_at DATETIME NULL,
        cancelled_at DATETIME NULL,
        created_by_user_id INT NULL,
        closed_by_user_id INT NULL,
        expected_item_count INT NOT NULL DEFAULT 0,
        counted_item_count INT NOT NULL DEFAULT 0,
        matched_item_count INT NOT NULL DEFAULT 0,
        missing_item_count INT NOT NULL DEFAULT 0,
        different_item_count INT NOT NULL DEFAULT 0,
        extra_item_count INT NOT NULL DEFAULT 0,
        expected_weight DECIMAL(15, 3) NOT NULL DEFAULT 0,
        counted_weight DECIMAL(15, 3) NOT NULL DEFAULT 0,
        weight_difference DECIMAL(15, 3)
            GENERATED ALWAYS AS (counted_weight - expected_weight) STORED,
        notes TEXT NULL,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        UNIQUE KEY uq_inventory_count_sequence (count_sequence),
        UNIQUE KEY uq_inventory_count_number (count_number),
        KEY idx_inventory_count_status_started (status, started_at),
        FOREIGN KEY (created_by_user_id) REFERENCES Users(id) ON DELETE SET NULL,
        FOREIGN KEY (closed_by_user_id) REFERENCES Users(id) ON DELETE SET NULL
    );""",

    """CREATE TABLE IF NOT EXISTS InventoryCountItems (
        id BIGINT PRIMARY KEY AUTO_INCREMENT,
        count_id INT NOT NULL,
        inventory_id INT NULL,
        snapshot_barcode VARCHAR(50) NULL,
        snapshot_name VARCHAR(200) NOT NULL,
        snapshot_status VARCHAR(40) NULL,
        snapshot_item_type ENUM('WEIGHT', 'PIECE') NOT NULL DEFAULT 'WEIGHT',
        snapshot_category_id INT NULL,
        snapshot_metal_type_id INT NULL,
        snapshot_location_id INT NULL,
        expected_weight DECIMAL(15, 3) NOT NULL DEFAULT 0,
        expected_quantity INT NOT NULL DEFAULT 0,
        expected_remaining_weight DECIMAL(15, 3) NOT NULL DEFAULT 0,
        expected_remaining_quantity INT NOT NULL DEFAULT 0,
        count_status ENUM('NOT_COUNTED', 'FOUND', 'MISSING', 'DIFFERENT', 'IGNORED')
            NOT NULL DEFAULT 'NOT_COUNTED',
        counted_weight DECIMAL(15, 3) NULL,
        counted_quantity INT NULL,
        count_method ENUM('BARCODE', 'MANUAL', 'IMPORT') NULL,
        counted_at DATETIME NULL,
        counted_by_user_id INT NULL,
        difference_weight DECIMAL(15, 3)
            GENERATED ALWAYS AS (COALESCE(counted_weight, 0) - expected_remaining_weight) STORED,
        difference_quantity INT
            GENERATED ALWAYS AS (COALESCE(counted_quantity, 0) - expected_remaining_quantity) STORED,
        notes TEXT NULL,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        UNIQUE KEY uq_inventory_count_item (count_id, inventory_id),
        KEY idx_inventory_count_items_status (count_id, count_status),
        KEY idx_inventory_count_items_inventory (inventory_id),
        KEY idx_inventory_count_items_barcode (snapshot_barcode),
        FOREIGN KEY (count_id) REFERENCES InventoryCountSessions(id) ON DELETE CASCADE,
        CONSTRAINT fk_inventory_count_items_inventory
            FOREIGN KEY (inventory_id) REFERENCES Inventory(id) ON DELETE SET NULL,
        FOREIGN KEY (snapshot_category_id) REFERENCES Categories(id) ON DELETE SET NULL,
        FOREIGN KEY (snapshot_metal_type_id) REFERENCES MetalTypes(id) ON DELETE SET NULL,
        FOREIGN KEY (snapshot_location_id) REFERENCES StorageLocations(id) ON DELETE SET NULL,
        FOREIGN KEY (counted_by_user_id) REFERENCES Users(id) ON DELETE SET NULL
    );""",
    """ALTER TABLE InventoryCountItems DROP FOREIGN KEY inventorycountitems_ibfk_2;""",
    """ALTER TABLE InventoryCountItems MODIFY COLUMN inventory_id INT NULL;""",
    """ALTER TABLE InventoryCountItems
       ADD CONSTRAINT fk_inventory_count_items_inventory
       FOREIGN KEY (inventory_id) REFERENCES Inventory(id) ON DELETE SET NULL;""",

    """CREATE TABLE IF NOT EXISTS InventoryCountExtraItems (
        id BIGINT PRIMARY KEY AUTO_INCREMENT,
        count_id INT NOT NULL,
        observed_barcode VARCHAR(50) NULL,
        observed_name VARCHAR(200) NULL,
        observed_item_type ENUM('WEIGHT', 'PIECE') NOT NULL DEFAULT 'WEIGHT',
        observed_weight DECIMAL(15, 3) NOT NULL DEFAULT 0,
        observed_quantity INT NOT NULL DEFAULT 1,
        category_id INT NULL,
        metal_type_id INT NULL,
        location_id INT NULL,
        status ENUM('NEW', 'LINKED', 'IGNORED') NOT NULL DEFAULT 'NEW',
        linked_inventory_id INT NULL,
        recorded_by_user_id INT NULL,
        recorded_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        notes TEXT NULL,
        UNIQUE KEY uq_inventory_count_extra_barcode (count_id, observed_barcode),
        KEY idx_inventory_count_extra_status (count_id, status),
        KEY idx_inventory_count_extra_inventory (linked_inventory_id),
        FOREIGN KEY (count_id) REFERENCES InventoryCountSessions(id) ON DELETE CASCADE,
        FOREIGN KEY (category_id) REFERENCES Categories(id) ON DELETE SET NULL,
        FOREIGN KEY (metal_type_id) REFERENCES MetalTypes(id) ON DELETE SET NULL,
        FOREIGN KEY (location_id) REFERENCES StorageLocations(id) ON DELETE SET NULL,
        FOREIGN KEY (linked_inventory_id) REFERENCES Inventory(id) ON DELETE SET NULL,
        FOREIGN KEY (recorded_by_user_id) REFERENCES Users(id) ON DELETE SET NULL
    );""",

    """CREATE TABLE IF NOT EXISTS InventoryCountAdjustments (
        id BIGINT PRIMARY KEY AUTO_INCREMENT,
        count_id INT NOT NULL,
        count_item_id BIGINT NULL,
        extra_item_id BIGINT NULL,
        inventory_id INT NULL,
        action_type ENUM(
            'MARK_LOST',
            'UPDATE_WEIGHT',
            'UPDATE_QUANTITY',
            'UPDATE_LOCATION',
            'CREATE_INVENTORY',
            'IGNORE'
        ) NOT NULL,
        previous_payload_json JSON NULL,
        new_payload_json JSON NULL,
        applied_by_user_id INT NULL,
        applied_at DATETIME NULL,
        notes TEXT NULL,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        KEY idx_inventory_count_adjustments_count (count_id, action_type),
        KEY idx_inventory_count_adjustments_inventory (inventory_id),
        FOREIGN KEY (count_id) REFERENCES InventoryCountSessions(id) ON DELETE CASCADE,
        FOREIGN KEY (count_item_id) REFERENCES InventoryCountItems(id) ON DELETE SET NULL,
        FOREIGN KEY (extra_item_id) REFERENCES InventoryCountExtraItems(id) ON DELETE SET NULL,
        FOREIGN KEY (inventory_id) REFERENCES Inventory(id) ON DELETE SET NULL,
        FOREIGN KEY (applied_by_user_id) REFERENCES Users(id) ON DELETE SET NULL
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
        facture_sequence INT NULL,
        facture_number VARCHAR(30) NULL,
        paid_amount DECIMAL(15, 2) DEFAULT 0,
        remaining_amount DECIMAL(15, 2) GENERATED ALWAYS AS (final_amount - paid_amount) STORED,
        paid_weight DECIMAL(10, 3) DEFAULT 0,
        remaining_weight DECIMAL(10, 3) DEFAULT 0,
        payment_status ENUM('Paid', 'Partial', 'Unpaid') DEFAULT 'Unpaid',
        source_type ENUM('NORMAL', 'LEGACY_CLIENT_CREDIT', 'LEGACY_OPENING_BALANCE') NOT NULL DEFAULT 'NORMAL',
        legacy_import_batch_id BIGINT NULL,
        legacy_import_row_id BIGINT NULL,
        legacy_source_ref VARCHAR(255) NULL,
        legacy_description TEXT NULL,
        legacy_imported_at DATETIME NULL,
        source_versement_id INT NULL,
        FOREIGN KEY (client_id) REFERENCES Clients(id) ON DELETE SET NULL,
        FOREIGN KEY (currency_id) REFERENCES Currencies(id)
    );""",
    """ALTER TABLE Sales ADD COLUMN facture_sequence INT NULL AFTER final_amount;""",
    """ALTER TABLE Sales ADD COLUMN facture_number VARCHAR(30) NULL AFTER facture_sequence;""",
    """ALTER TABLE Sales ADD COLUMN source_type
        ENUM('NORMAL', 'LEGACY_CLIENT_CREDIT', 'LEGACY_OPENING_BALANCE') NOT NULL DEFAULT 'NORMAL';""",
    """ALTER TABLE Sales ADD COLUMN legacy_import_batch_id BIGINT NULL;""",
    """ALTER TABLE Sales ADD COLUMN legacy_import_row_id BIGINT NULL;""",
    """ALTER TABLE Sales ADD COLUMN legacy_source_ref VARCHAR(255) NULL;""",
    """ALTER TABLE Sales ADD COLUMN legacy_description TEXT NULL;""",
    """ALTER TABLE Sales ADD COLUMN legacy_imported_at DATETIME NULL;""",
    """ALTER TABLE Sales ADD COLUMN source_versement_id INT NULL;""",
    """ALTER TABLE Sales ADD UNIQUE KEY uq_sales_facture_sequence (facture_sequence);""",
    """ALTER TABLE Sales ADD UNIQUE KEY uq_sales_facture_number (facture_number);""",
    """ALTER TABLE Sales ADD INDEX idx_sales_source_date (source_type, sale_date);""",
    """ALTER TABLE Sales ADD INDEX idx_sales_legacy_import_batch (legacy_import_batch_id);""",
    """ALTER TABLE Sales ADD INDEX idx_sales_source_versement (source_versement_id);""",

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

    """CREATE TABLE IF NOT EXISTS ClientCommandDocumentSequence (
        id TINYINT PRIMARY KEY,
        last_value INT NOT NULL DEFAULT 0,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
    );""",
    """INSERT IGNORE INTO ClientCommandDocumentSequence (id, last_value)
       VALUES (1, 0);""",

    """CREATE TABLE IF NOT EXISTS ClientCommands (
        id INT PRIMARY KEY AUTO_INCREMENT,
        command_sequence INT NULL,
        command_number VARCHAR(30) NULL,
        client_id INT NOT NULL,
        command_date DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        expected_delivery_date DATE NULL,
        status ENUM('PENDING', 'CONFIRMED', 'IN_PROGRESS', 'READY', 'DELIVERED', 'CANCELLED')
            NOT NULL DEFAULT 'PENDING',
        currency_id INT NOT NULL DEFAULT 1,
        total_amount DECIMAL(15, 2) NOT NULL DEFAULT 0,
        paid_amount DECIMAL(15, 2) NOT NULL DEFAULT 0,
        remaining_amount DECIMAL(15, 2)
            GENERATED ALWAYS AS (GREATEST(total_amount - paid_amount, 0)) STORED,
        payment_status ENUM('UNPAID', 'PARTIAL', 'PAID') NOT NULL DEFAULT 'UNPAID',
        barcode VARCHAR(50) NULL,
        product_name VARCHAR(200) NOT NULL,
        product_name_id INT NULL,
        category_id INT NULL,
        metal_type_id INT NULL,
        item_type ENUM('WEIGHT', 'PIECE') NOT NULL DEFAULT 'WEIGHT',
        weight DECIMAL(10, 3) NULL,
        quantity INT NOT NULL DEFAULT 1,
        metal_cost_per_gram DECIMAL(10, 2) DEFAULT 0,
        labor_cost_per_gram DECIMAL(10, 2) DEFAULT 0,
        total_cost DECIMAL(15, 2) DEFAULT 0,
        initial_cost DECIMAL(15, 2) DEFAULT 0,
        profit_margin DECIMAL(10, 2) DEFAULT 0,
        margin_type ENUM('FIXED', 'PERCENTAGE') DEFAULT 'FIXED',
        selling_price DECIMAL(15, 2) DEFAULT 0,
        supplier_id INT NULL,
        location_id INT NULL,
        image_url VARCHAR(255) NULL,
        product_description TEXT NULL,
        product_payload_json JSON NULL,
        linked_inventory_id INT NULL,
        linked_sale_id INT NULL,
        delivered_at DATETIME NULL,
        cancelled_at DATETIME NULL,
        notes TEXT NULL,
        user_id INT NULL,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        UNIQUE KEY uq_client_commands_sequence (command_sequence),
        UNIQUE KEY uq_client_commands_number (command_number),
        KEY idx_client_commands_client_status (client_id, status),
        KEY idx_client_commands_command_date (command_date),
        KEY idx_client_commands_expected_delivery (expected_delivery_date),
        KEY idx_client_commands_payment_status (payment_status),
        KEY idx_client_commands_linked_inventory (linked_inventory_id),
        KEY idx_client_commands_linked_sale (linked_sale_id),
        FOREIGN KEY (client_id) REFERENCES Clients(id) ON DELETE CASCADE,
        FOREIGN KEY (currency_id) REFERENCES Currencies(id),
        FOREIGN KEY (product_name_id) REFERENCES ProductNames(id) ON DELETE SET NULL,
        FOREIGN KEY (category_id) REFERENCES Categories(id) ON DELETE SET NULL,
        FOREIGN KEY (metal_type_id) REFERENCES MetalTypes(id) ON DELETE SET NULL,
        FOREIGN KEY (supplier_id) REFERENCES Suppliers(id) ON DELETE SET NULL,
        FOREIGN KEY (location_id) REFERENCES StorageLocations(id) ON DELETE SET NULL,
        FOREIGN KEY (linked_inventory_id) REFERENCES Inventory(id) ON DELETE SET NULL,
        FOREIGN KEY (linked_sale_id) REFERENCES Sales(id) ON DELETE SET NULL,
        FOREIGN KEY (user_id) REFERENCES Users(id) ON DELETE SET NULL
    );""",
    """ALTER TABLE ClientCommands ADD COLUMN command_sequence INT NULL AFTER id;""",
    """ALTER TABLE ClientCommands ADD COLUMN command_number VARCHAR(30) NULL AFTER command_sequence;""",
    """ALTER TABLE ClientCommands ADD COLUMN expected_delivery_date DATE NULL AFTER command_date;""",
    """ALTER TABLE ClientCommands ADD COLUMN status
       ENUM('PENDING', 'CONFIRMED', 'IN_PROGRESS', 'READY', 'DELIVERED', 'CANCELLED')
       NOT NULL DEFAULT 'PENDING' AFTER expected_delivery_date;""",
    """ALTER TABLE ClientCommands ADD COLUMN currency_id INT NOT NULL DEFAULT 1 AFTER status;""",
    """ALTER TABLE ClientCommands ADD COLUMN total_amount DECIMAL(15, 2) NOT NULL DEFAULT 0 AFTER currency_id;""",
    """ALTER TABLE ClientCommands ADD COLUMN paid_amount DECIMAL(15, 2) NOT NULL DEFAULT 0 AFTER total_amount;""",
    """ALTER TABLE ClientCommands ADD COLUMN remaining_amount DECIMAL(15, 2)
       GENERATED ALWAYS AS (GREATEST(total_amount - paid_amount, 0)) STORED AFTER paid_amount;""",
    """ALTER TABLE ClientCommands ADD COLUMN payment_status
       ENUM('UNPAID', 'PARTIAL', 'PAID') NOT NULL DEFAULT 'UNPAID' AFTER remaining_amount;""",
    """ALTER TABLE ClientCommands ADD COLUMN barcode VARCHAR(50) NULL AFTER payment_status;""",
    """ALTER TABLE ClientCommands ADD COLUMN product_name VARCHAR(200) NOT NULL AFTER barcode;""",
    """ALTER TABLE ClientCommands ADD COLUMN product_name_id INT NULL AFTER product_name;""",
    """ALTER TABLE ClientCommands ADD COLUMN category_id INT NULL AFTER product_name_id;""",
    """ALTER TABLE ClientCommands ADD COLUMN metal_type_id INT NULL AFTER category_id;""",
    """ALTER TABLE ClientCommands ADD COLUMN item_type ENUM('WEIGHT', 'PIECE') NOT NULL DEFAULT 'WEIGHT' AFTER metal_type_id;""",
    """ALTER TABLE ClientCommands ADD COLUMN weight DECIMAL(10, 3) NULL AFTER item_type;""",
    """ALTER TABLE ClientCommands ADD COLUMN quantity INT NOT NULL DEFAULT 1 AFTER weight;""",
    """ALTER TABLE ClientCommands ADD COLUMN metal_cost_per_gram DECIMAL(10, 2) DEFAULT 0 AFTER quantity;""",
    """ALTER TABLE ClientCommands ADD COLUMN labor_cost_per_gram DECIMAL(10, 2) DEFAULT 0 AFTER metal_cost_per_gram;""",
    """ALTER TABLE ClientCommands ADD COLUMN total_cost DECIMAL(15, 2) DEFAULT 0 AFTER labor_cost_per_gram;""",
    """ALTER TABLE ClientCommands ADD COLUMN initial_cost DECIMAL(15, 2) DEFAULT 0 AFTER total_cost;""",
    """ALTER TABLE ClientCommands ADD COLUMN profit_margin DECIMAL(10, 2) DEFAULT 0 AFTER initial_cost;""",
    """ALTER TABLE ClientCommands ADD COLUMN margin_type ENUM('FIXED', 'PERCENTAGE') DEFAULT 'FIXED' AFTER profit_margin;""",
    """ALTER TABLE ClientCommands ADD COLUMN selling_price DECIMAL(15, 2) DEFAULT 0 AFTER margin_type;""",
    """ALTER TABLE ClientCommands ADD COLUMN supplier_id INT NULL AFTER selling_price;""",
    """ALTER TABLE ClientCommands ADD COLUMN location_id INT NULL AFTER supplier_id;""",
    """ALTER TABLE ClientCommands ADD COLUMN image_url VARCHAR(255) NULL AFTER location_id;""",
    """ALTER TABLE ClientCommands ADD COLUMN product_description TEXT NULL AFTER image_url;""",
    """ALTER TABLE ClientCommands ADD COLUMN product_payload_json JSON NULL AFTER product_description;""",
    """ALTER TABLE ClientCommands ADD COLUMN linked_inventory_id INT NULL AFTER product_payload_json;""",
    """ALTER TABLE ClientCommands ADD COLUMN linked_sale_id INT NULL AFTER linked_inventory_id;""",
    """ALTER TABLE ClientCommands ADD COLUMN delivered_at DATETIME NULL AFTER linked_sale_id;""",
    """ALTER TABLE ClientCommands ADD COLUMN cancelled_at DATETIME NULL AFTER delivered_at;""",
    """ALTER TABLE ClientCommands ADD COLUMN notes TEXT NULL AFTER cancelled_at;""",
    """ALTER TABLE ClientCommands ADD COLUMN user_id INT NULL AFTER notes;""",
    """ALTER TABLE ClientCommands ADD COLUMN created_at DATETIME DEFAULT CURRENT_TIMESTAMP AFTER user_id;""",
    """ALTER TABLE ClientCommands ADD COLUMN updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP AFTER created_at;""",
    """ALTER TABLE ClientCommands ADD UNIQUE KEY uq_client_commands_sequence (command_sequence);""",
    """ALTER TABLE ClientCommands ADD UNIQUE KEY uq_client_commands_number (command_number);""",
    """ALTER TABLE ClientCommands ADD INDEX idx_client_commands_client_status (client_id, status);""",
    """ALTER TABLE ClientCommands ADD INDEX idx_client_commands_command_date (command_date);""",
    """ALTER TABLE ClientCommands ADD INDEX idx_client_commands_expected_delivery (expected_delivery_date);""",
    """ALTER TABLE ClientCommands ADD INDEX idx_client_commands_payment_status (payment_status);""",
    """ALTER TABLE ClientCommands ADD INDEX idx_client_commands_linked_inventory (linked_inventory_id);""",
    """ALTER TABLE ClientCommands ADD INDEX idx_client_commands_linked_sale (linked_sale_id);""",
    """ALTER TABLE ClientCommands ADD CONSTRAINT fk_client_commands_client FOREIGN KEY (client_id) REFERENCES Clients(id) ON DELETE CASCADE;""",
    """ALTER TABLE ClientCommands ADD CONSTRAINT fk_client_commands_currency FOREIGN KEY (currency_id) REFERENCES Currencies(id);""",
    """ALTER TABLE ClientCommands ADD CONSTRAINT fk_client_commands_product_name FOREIGN KEY (product_name_id) REFERENCES ProductNames(id) ON DELETE SET NULL;""",
    """ALTER TABLE ClientCommands ADD CONSTRAINT fk_client_commands_category FOREIGN KEY (category_id) REFERENCES Categories(id) ON DELETE SET NULL;""",
    """ALTER TABLE ClientCommands ADD CONSTRAINT fk_client_commands_metal_type FOREIGN KEY (metal_type_id) REFERENCES MetalTypes(id) ON DELETE SET NULL;""",
    """ALTER TABLE ClientCommands ADD CONSTRAINT fk_client_commands_supplier FOREIGN KEY (supplier_id) REFERENCES Suppliers(id) ON DELETE SET NULL;""",
    """ALTER TABLE ClientCommands ADD CONSTRAINT fk_client_commands_location FOREIGN KEY (location_id) REFERENCES StorageLocations(id) ON DELETE SET NULL;""",
    """ALTER TABLE ClientCommands ADD CONSTRAINT fk_client_commands_inventory FOREIGN KEY (linked_inventory_id) REFERENCES Inventory(id) ON DELETE SET NULL;""",
    """ALTER TABLE ClientCommands ADD CONSTRAINT fk_client_commands_sale FOREIGN KEY (linked_sale_id) REFERENCES Sales(id) ON DELETE SET NULL;""",
    """ALTER TABLE ClientCommands ADD CONSTRAINT fk_client_commands_user FOREIGN KEY (user_id) REFERENCES Users(id) ON DELETE SET NULL;""",
]

# ============================================================
# 5. جداول المدفوعات والمحفظة
# ============================================================
PAYMENT_TABLE_QUERIES = [
    """CREATE TABLE IF NOT EXISTS VersementOperations (
        id INT PRIMARY KEY AUTO_INCREMENT,
        operation_number VARCHAR(30) UNIQUE,
        client_id INT NOT NULL,
        sale_id INT NULL,
        source_payment_id INT NULL,
        operation_type ENUM('PRODUCT', 'FREE', 'GENERAL') DEFAULT 'GENERAL',
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        FOREIGN KEY (client_id) REFERENCES Clients(id) ON DELETE CASCADE,
        FOREIGN KEY (sale_id) REFERENCES Sales(id) ON DELETE CASCADE,
        UNIQUE KEY uq_versement_operation_client_sale (client_id, sale_id),
        UNIQUE KEY uq_versement_operation_source_payment (source_payment_id),
        INDEX idx_versement_operation_client (client_id),
        INDEX idx_versement_operation_number (operation_number)
    );""",
    """ALTER TABLE VersementOperations ADD COLUMN operation_number VARCHAR(30) UNIQUE AFTER id;""",
    """ALTER TABLE VersementOperations ADD COLUMN sale_id INT NULL AFTER client_id;""",
    """ALTER TABLE VersementOperations ADD COLUMN source_payment_id INT NULL AFTER sale_id;""",
    """ALTER TABLE VersementOperations ADD COLUMN operation_type ENUM('PRODUCT', 'FREE', 'GENERAL') DEFAULT 'GENERAL' AFTER source_payment_id;""",
    """ALTER TABLE VersementOperations ADD COLUMN created_at DATETIME DEFAULT CURRENT_TIMESTAMP AFTER operation_type;""",
    """ALTER TABLE VersementOperations ADD COLUMN updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP AFTER created_at;""",
    """ALTER TABLE VersementOperations ADD UNIQUE KEY uq_versement_operation_client_sale (client_id, sale_id);""",
    """ALTER TABLE VersementOperations ADD UNIQUE KEY uq_versement_operation_source_payment (source_payment_id);""",

    """CREATE TABLE IF NOT EXISTS ClientFactureDocumentSequence (
        id TINYINT PRIMARY KEY,
        last_value INT NOT NULL DEFAULT 0,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
    );""",
    """INSERT IGNORE INTO ClientFactureDocumentSequence (id, last_value)
       VALUES (1, 0);""",

    """CREATE TABLE IF NOT EXISTS ClientVersementDocumentSequence (
        id TINYINT PRIMARY KEY,
        last_value INT NOT NULL DEFAULT 0,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
    );""",
    """INSERT IGNORE INTO ClientVersementDocumentSequence (id, last_value)
       VALUES (1, 0);""",

    """CREATE TABLE IF NOT EXISTS ClientVersements (
        id INT PRIMARY KEY AUTO_INCREMENT,
        versement_sequence INT NULL,
        versement_number VARCHAR(30) NULL,
        client_id INT NOT NULL,
        versement_type ENUM('VERSEMENT_PRODUIT', 'VERSEMENT_POIDS', 'VERSEMENT_LIBRE') NOT NULL DEFAULT 'VERSEMENT_PRODUIT',
        status ENUM('OPEN', 'PAID', 'CANCELLED', 'ABANDONED', 'INVOICED') NOT NULL DEFAULT 'OPEN',
        opened_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        completed_at DATETIME NULL,
        cancelled_at DATETIME NULL,
        invoiced_at DATETIME NULL,
        currency_id INT NOT NULL DEFAULT 1,
        total_amount DECIMAL(15, 2) NOT NULL DEFAULT 0,
        paid_amount DECIMAL(15, 2) NOT NULL DEFAULT 0,
        used_amount DECIMAL(15, 2) NOT NULL DEFAULT 0,
        remaining_amount DECIMAL(15, 2) GENERATED ALWAYS AS (GREATEST(total_amount - paid_amount, 0)) STORED,
        available_amount DECIMAL(15, 2) GENERATED ALWAYS AS (GREATEST(total_amount - used_amount, 0)) STORED,
        total_weight DECIMAL(10, 3) NOT NULL DEFAULT 0,
        paid_weight DECIMAL(10, 3) NOT NULL DEFAULT 0,
        remaining_weight DECIMAL(10, 3) GENERATED ALWAYS AS (GREATEST(total_weight - paid_weight, 0)) STORED,
        metal_type_id INT NULL,
        metal_purity DECIMAL(7, 2) DEFAULT 0,
        metal_rate_reference DECIMAL(15, 2) DEFAULT 0,
        linked_sale_id INT NULL,
        source_free_versement_id INT NULL,
        legacy_versement_operation_id INT NULL,
        notes TEXT,
        user_id INT NULL,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        UNIQUE KEY uq_client_versements_sequence (versement_sequence),
        UNIQUE KEY uq_client_versements_number (versement_number),
        UNIQUE KEY uq_client_versements_linked_sale (linked_sale_id),
        INDEX idx_client_versements_client_status (client_id, status),
        INDEX idx_client_versements_type_status (versement_type, status),
        INDEX idx_client_versements_opened_at (opened_at),
        INDEX idx_client_versements_source_free (source_free_versement_id),
        INDEX idx_client_versements_legacy_operation (legacy_versement_operation_id),
        FOREIGN KEY (client_id) REFERENCES Clients(id) ON DELETE CASCADE,
        FOREIGN KEY (currency_id) REFERENCES Currencies(id),
        FOREIGN KEY (metal_type_id) REFERENCES MetalTypes(id) ON DELETE SET NULL,
        FOREIGN KEY (linked_sale_id) REFERENCES Sales(id) ON DELETE SET NULL,
        FOREIGN KEY (source_free_versement_id) REFERENCES ClientVersements(id) ON DELETE SET NULL,
        FOREIGN KEY (legacy_versement_operation_id) REFERENCES VersementOperations(id) ON DELETE SET NULL,
        FOREIGN KEY (user_id) REFERENCES Users(id) ON DELETE SET NULL
    );""",
    """ALTER TABLE ClientVersements ADD COLUMN versement_sequence INT NULL AFTER id;""",
    """ALTER TABLE ClientVersements ADD COLUMN versement_number VARCHAR(30) NULL AFTER versement_sequence;""",
    """ALTER TABLE ClientVersements ADD COLUMN versement_type ENUM('VERSEMENT_PRODUIT', 'VERSEMENT_POIDS', 'VERSEMENT_LIBRE') NOT NULL DEFAULT 'VERSEMENT_PRODUIT' AFTER client_id;""",
    """ALTER TABLE ClientVersements ADD COLUMN status ENUM('OPEN', 'PAID', 'CANCELLED', 'ABANDONED', 'INVOICED') NOT NULL DEFAULT 'OPEN' AFTER versement_type;""",
    """ALTER TABLE ClientVersements ADD COLUMN opened_at DATETIME DEFAULT CURRENT_TIMESTAMP AFTER status;""",
    """ALTER TABLE ClientVersements ADD COLUMN completed_at DATETIME NULL AFTER opened_at;""",
    """ALTER TABLE ClientVersements ADD COLUMN cancelled_at DATETIME NULL AFTER completed_at;""",
    """ALTER TABLE ClientVersements ADD COLUMN invoiced_at DATETIME NULL AFTER cancelled_at;""",
    """ALTER TABLE ClientVersements ADD COLUMN currency_id INT NOT NULL DEFAULT 1 AFTER invoiced_at;""",
    """ALTER TABLE ClientVersements ADD COLUMN total_amount DECIMAL(15, 2) NOT NULL DEFAULT 0 AFTER currency_id;""",
    """ALTER TABLE ClientVersements ADD COLUMN paid_amount DECIMAL(15, 2) NOT NULL DEFAULT 0 AFTER total_amount;""",
    """ALTER TABLE ClientVersements ADD COLUMN used_amount DECIMAL(15, 2) NOT NULL DEFAULT 0 AFTER paid_amount;""",
    """ALTER TABLE ClientVersements ADD COLUMN remaining_amount DECIMAL(15, 2) GENERATED ALWAYS AS (GREATEST(total_amount - paid_amount, 0)) STORED AFTER used_amount;""",
    """ALTER TABLE ClientVersements ADD COLUMN available_amount DECIMAL(15, 2) GENERATED ALWAYS AS (GREATEST(total_amount - used_amount, 0)) STORED AFTER remaining_amount;""",
    """ALTER TABLE ClientVersements ADD COLUMN total_weight DECIMAL(10, 3) NOT NULL DEFAULT 0 AFTER available_amount;""",
    """ALTER TABLE ClientVersements ADD COLUMN paid_weight DECIMAL(10, 3) NOT NULL DEFAULT 0 AFTER total_weight;""",
    """ALTER TABLE ClientVersements ADD COLUMN remaining_weight DECIMAL(10, 3) GENERATED ALWAYS AS (GREATEST(total_weight - paid_weight, 0)) STORED AFTER paid_weight;""",
    """ALTER TABLE ClientVersements ADD COLUMN metal_type_id INT NULL AFTER remaining_weight;""",
    """ALTER TABLE ClientVersements ADD COLUMN metal_purity DECIMAL(7, 2) DEFAULT 0 AFTER metal_type_id;""",
    """ALTER TABLE ClientVersements ADD COLUMN metal_rate_reference DECIMAL(15, 2) DEFAULT 0 AFTER metal_purity;""",
    """ALTER TABLE ClientVersements ADD COLUMN linked_sale_id INT NULL AFTER metal_rate_reference;""",
    """ALTER TABLE ClientVersements ADD COLUMN source_free_versement_id INT NULL AFTER linked_sale_id;""",
    """ALTER TABLE ClientVersements ADD COLUMN legacy_versement_operation_id INT NULL AFTER source_free_versement_id;""",
    """ALTER TABLE ClientVersements ADD COLUMN notes TEXT AFTER legacy_versement_operation_id;""",
    """ALTER TABLE ClientVersements ADD COLUMN user_id INT NULL AFTER notes;""",
    """ALTER TABLE ClientVersements ADD COLUMN created_at DATETIME DEFAULT CURRENT_TIMESTAMP AFTER user_id;""",
    """ALTER TABLE ClientVersements ADD COLUMN updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP AFTER created_at;""",
    """ALTER TABLE ClientVersements ADD UNIQUE KEY uq_client_versements_sequence (versement_sequence);""",
    """ALTER TABLE ClientVersements ADD UNIQUE KEY uq_client_versements_number (versement_number);""",
    """ALTER TABLE ClientVersements ADD UNIQUE KEY uq_client_versements_linked_sale (linked_sale_id);""",
    """ALTER TABLE ClientVersements ADD INDEX idx_client_versements_client_status (client_id, status);""",
    """ALTER TABLE ClientVersements ADD INDEX idx_client_versements_type_status (versement_type, status);""",
    """ALTER TABLE ClientVersements ADD INDEX idx_client_versements_opened_at (opened_at);""",
    """ALTER TABLE ClientVersements ADD INDEX idx_client_versements_source_free (source_free_versement_id);""",
    """ALTER TABLE ClientVersements ADD INDEX idx_client_versements_legacy_operation (legacy_versement_operation_id);""",
    """ALTER TABLE ClientVersements ADD CONSTRAINT fk_client_versements_client FOREIGN KEY (client_id) REFERENCES Clients(id) ON DELETE CASCADE;""",
    """ALTER TABLE ClientVersements ADD CONSTRAINT fk_client_versements_currency FOREIGN KEY (currency_id) REFERENCES Currencies(id);""",
    """ALTER TABLE ClientVersements ADD CONSTRAINT fk_client_versements_metal_type FOREIGN KEY (metal_type_id) REFERENCES MetalTypes(id) ON DELETE SET NULL;""",
    """ALTER TABLE ClientVersements ADD CONSTRAINT fk_client_versements_linked_sale FOREIGN KEY (linked_sale_id) REFERENCES Sales(id) ON DELETE SET NULL;""",
    """ALTER TABLE ClientVersements ADD CONSTRAINT fk_client_versements_source_free FOREIGN KEY (source_free_versement_id) REFERENCES ClientVersements(id) ON DELETE SET NULL;""",
    """ALTER TABLE ClientVersements ADD CONSTRAINT fk_client_versements_legacy_operation FOREIGN KEY (legacy_versement_operation_id) REFERENCES VersementOperations(id) ON DELETE SET NULL;""",
    """ALTER TABLE ClientVersements ADD CONSTRAINT fk_client_versements_user FOREIGN KEY (user_id) REFERENCES Users(id) ON DELETE SET NULL;""",
    """ALTER TABLE Sales ADD CONSTRAINT fk_sales_source_client_versement FOREIGN KEY (source_versement_id) REFERENCES ClientVersements(id) ON DELETE SET NULL;""",

    """CREATE TABLE IF NOT EXISTS ClientVersementItems (
        id INT PRIMARY KEY AUTO_INCREMENT,
        versement_id INT NOT NULL,
        inventory_id INT NULL,
        sale_item_id INT NULL,
        item_kind ENUM('PRODUCT', 'WEIGHT', 'FREE') NOT NULL DEFAULT 'PRODUCT',
        description VARCHAR(255) NULL,
        total_amount DECIMAL(15, 2) NOT NULL DEFAULT 0,
        total_weight DECIMAL(10, 3) NOT NULL DEFAULT 0,
        paid_weight DECIMAL(10, 3) NOT NULL DEFAULT 0,
        remaining_weight DECIMAL(10, 3) GENERATED ALWAYS AS (GREATEST(total_weight - paid_weight, 0)) STORED,
        metal_type_id INT NULL,
        metal_purity DECIMAL(7, 2) DEFAULT 0,
        metal_rate_reference DECIMAL(15, 2) DEFAULT 0,
        status ENUM('OPEN', 'PAID', 'DELIVERED', 'CANCELLED') NOT NULL DEFAULT 'OPEN',
        notes TEXT,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        INDEX idx_client_versement_items_versement (versement_id),
        INDEX idx_client_versement_items_inventory (inventory_id),
        INDEX idx_client_versement_items_status (status),
        FOREIGN KEY (versement_id) REFERENCES ClientVersements(id) ON DELETE CASCADE,
        FOREIGN KEY (inventory_id) REFERENCES Inventory(id) ON DELETE SET NULL,
        FOREIGN KEY (sale_item_id) REFERENCES SaleItems(id) ON DELETE SET NULL,
        FOREIGN KEY (metal_type_id) REFERENCES MetalTypes(id) ON DELETE SET NULL
    );""",
    """ALTER TABLE ClientVersementItems ADD COLUMN inventory_id INT NULL AFTER versement_id;""",
    """ALTER TABLE ClientVersementItems ADD COLUMN sale_item_id INT NULL AFTER inventory_id;""",
    """ALTER TABLE ClientVersementItems ADD COLUMN item_kind ENUM('PRODUCT', 'WEIGHT', 'FREE') NOT NULL DEFAULT 'PRODUCT' AFTER sale_item_id;""",
    """ALTER TABLE ClientVersementItems ADD COLUMN description VARCHAR(255) NULL AFTER item_kind;""",
    """ALTER TABLE ClientVersementItems ADD COLUMN total_amount DECIMAL(15, 2) NOT NULL DEFAULT 0 AFTER description;""",
    """ALTER TABLE ClientVersementItems ADD COLUMN total_weight DECIMAL(10, 3) NOT NULL DEFAULT 0 AFTER total_amount;""",
    """ALTER TABLE ClientVersementItems ADD COLUMN paid_weight DECIMAL(10, 3) NOT NULL DEFAULT 0 AFTER total_weight;""",
    """ALTER TABLE ClientVersementItems ADD COLUMN remaining_weight DECIMAL(10, 3) GENERATED ALWAYS AS (GREATEST(total_weight - paid_weight, 0)) STORED AFTER paid_weight;""",
    """ALTER TABLE ClientVersementItems ADD COLUMN metal_type_id INT NULL AFTER remaining_weight;""",
    """ALTER TABLE ClientVersementItems ADD COLUMN metal_purity DECIMAL(7, 2) DEFAULT 0 AFTER metal_type_id;""",
    """ALTER TABLE ClientVersementItems ADD COLUMN metal_rate_reference DECIMAL(15, 2) DEFAULT 0 AFTER metal_purity;""",
    """ALTER TABLE ClientVersementItems ADD COLUMN status ENUM('OPEN', 'PAID', 'DELIVERED', 'CANCELLED') NOT NULL DEFAULT 'OPEN' AFTER metal_rate_reference;""",
    """ALTER TABLE ClientVersementItems ADD COLUMN notes TEXT AFTER status;""",
    """ALTER TABLE ClientVersementItems ADD COLUMN created_at DATETIME DEFAULT CURRENT_TIMESTAMP AFTER notes;""",
    """ALTER TABLE ClientVersementItems ADD COLUMN updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP AFTER created_at;""",
    """ALTER TABLE ClientVersementItems ADD INDEX idx_client_versement_items_versement (versement_id);""",
    """ALTER TABLE ClientVersementItems ADD INDEX idx_client_versement_items_inventory (inventory_id);""",
    """ALTER TABLE ClientVersementItems ADD INDEX idx_client_versement_items_status (status);""",
    """ALTER TABLE ClientVersementItems ADD CONSTRAINT fk_client_versement_items_versement FOREIGN KEY (versement_id) REFERENCES ClientVersements(id) ON DELETE CASCADE;""",
    """ALTER TABLE ClientVersementItems ADD CONSTRAINT fk_client_versement_items_inventory FOREIGN KEY (inventory_id) REFERENCES Inventory(id) ON DELETE SET NULL;""",
    """ALTER TABLE ClientVersementItems ADD CONSTRAINT fk_client_versement_items_sale_item FOREIGN KEY (sale_item_id) REFERENCES SaleItems(id) ON DELETE SET NULL;""",
    """ALTER TABLE ClientVersementItems ADD CONSTRAINT fk_client_versement_items_metal_type FOREIGN KEY (metal_type_id) REFERENCES MetalTypes(id) ON DELETE SET NULL;""",

    """CREATE TABLE IF NOT EXISTS ClientVersementReceiptSequence (
        id TINYINT PRIMARY KEY,
        last_value INT NOT NULL DEFAULT 0,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
    );""",
    """INSERT IGNORE INTO ClientVersementReceiptSequence (id, last_value)
       VALUES (1, 0);""",

    """CREATE TABLE IF NOT EXISTS ClientCreditReceiptSequence (
        id TINYINT PRIMARY KEY,
        last_value INT NOT NULL DEFAULT 0,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
    );""",
    """INSERT IGNORE INTO ClientCreditReceiptSequence (id, last_value)
       VALUES (1, 0);""",

    """CREATE TABLE IF NOT EXISTS ClientPayments (
        id INT PRIMARY KEY AUTO_INCREMENT,
        client_id INT NOT NULL,
        sale_id INT NULL,
        versement_operation_id INT NULL,
        inventory_id INT NULL,
        payment_date DATETIME DEFAULT CURRENT_TIMESTAMP,
        amount DECIMAL(15, 2) NOT NULL,
        used_amount DECIMAL(15, 2) DEFAULT 0,
        remaining_amount DECIMAL(15, 2) GENERATED ALWAYS AS (amount - used_amount) STORED,
        payment_type VARCHAR(50) DEFAULT 'VERSEMENT_LIBRE',
        document_type VARCHAR(40) NULL,
        receipt_sequence INT NULL,
        receipt_number VARCHAR(30) NULL,
        payment_state ENUM('UNUSED', 'PARTIALLY_USED', 'FULLY_USED') GENERATED ALWAYS AS (
            CASE
                WHEN used_amount = 0 THEN 'UNUSED'
                WHEN used_amount > 0 AND used_amount < amount THEN 'PARTIALLY_USED'
                ELSE 'FULLY_USED'
            END
        ) STORED,
        metal_rate_at_payment DECIMAL(15, 2) DEFAULT 0,
        purchased_weight DECIMAL(10, 3) DEFAULT 0,
        metal_purity_at_payment DECIMAL(7, 2) DEFAULT 0,
        source_payment_id INT NULL,
        notes TEXT,
        user_id INT,
        currency_id INT DEFAULT 1,
        FOREIGN KEY (client_id) REFERENCES Clients(id) ON DELETE CASCADE,
        FOREIGN KEY (sale_id) REFERENCES Sales(id) ON DELETE CASCADE,
        FOREIGN KEY (versement_operation_id) REFERENCES VersementOperations(id) ON DELETE SET NULL,
        FOREIGN KEY (inventory_id) REFERENCES Inventory(id) ON DELETE SET NULL,
        FOREIGN KEY (user_id) REFERENCES Users(id) ON DELETE SET NULL,
        INDEX (client_id),
        INDEX (versement_operation_id),
        INDEX (payment_state),
        INDEX (payment_date),
        UNIQUE KEY uq_client_payments_receipt_number (receipt_number),
        INDEX idx_client_payments_document_type (document_type),
        INDEX idx_client_payments_receipt_sequence (receipt_sequence)
    );""",
    """ALTER TABLE ClientPayments ADD COLUMN payment_type VARCHAR(50) DEFAULT 'VERSEMENT_LIBRE';""",
    """ALTER TABLE ClientPayments ADD COLUMN document_type VARCHAR(40) NULL AFTER payment_type;""",
    """ALTER TABLE ClientPayments ADD COLUMN receipt_sequence INT NULL AFTER document_type;""",
    """ALTER TABLE ClientPayments ADD COLUMN receipt_number VARCHAR(30) NULL AFTER receipt_sequence;""",
    """ALTER TABLE ClientPayments ADD COLUMN sale_id INT NULL AFTER client_id;""",
    """ALTER TABLE ClientPayments ADD COLUMN versement_operation_id INT NULL AFTER sale_id;""",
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
    """ALTER TABLE ClientPayments ADD COLUMN metal_purity_at_payment DECIMAL(7, 2) DEFAULT 0 AFTER purchased_weight;""",
    """ALTER TABLE ClientPayments ADD COLUMN source_payment_id INT NULL AFTER metal_purity_at_payment;""",
    """ALTER TABLE ClientPayments ADD CONSTRAINT fk_clientpayments_versement_operation FOREIGN KEY (versement_operation_id) REFERENCES VersementOperations(id) ON DELETE SET NULL;""",
    """ALTER TABLE ClientPayments ADD CONSTRAINT fk_clientpayments_sale FOREIGN KEY (sale_id) REFERENCES Sales(id) ON DELETE CASCADE;""",
    """ALTER TABLE ClientPayments ADD CONSTRAINT fk_clientpayments_inventory FOREIGN KEY (inventory_id) REFERENCES Inventory(id) ON DELETE SET NULL;""",
    """ALTER TABLE ClientPayments ADD CONSTRAINT fk_clientpayments_user FOREIGN KEY (user_id) REFERENCES Users(id) ON DELETE SET NULL;""",
    """ALTER TABLE ClientPayments ADD INDEX idx_client_payments_state (client_id, payment_state);""",
    """ALTER TABLE ClientPayments ADD INDEX idx_client_payments_source (source_payment_id);""",
    """ALTER TABLE ClientPayments ADD INDEX idx_client_payments_versement_operation (versement_operation_id);""",
    """ALTER TABLE ClientPayments ADD INDEX idx_payment_date (payment_date);""",
    """ALTER TABLE ClientPayments ADD UNIQUE KEY uq_client_payments_receipt_number (receipt_number);""",
    """ALTER TABLE ClientPayments ADD INDEX idx_client_payments_document_type (document_type);""",
    """ALTER TABLE ClientPayments ADD INDEX idx_client_payments_receipt_sequence (receipt_sequence);""",

    """CREATE TABLE IF NOT EXISTS ClientVersementPayments (
        id INT PRIMARY KEY AUTO_INCREMENT,
        versement_id INT NOT NULL,
        inventory_id INT NULL,
        payment_date DATETIME DEFAULT CURRENT_TIMESTAMP,
        amount DECIMAL(15, 2) NOT NULL DEFAULT 0,
        currency_id INT NOT NULL DEFAULT 1,
        exchange_rate_at_time DECIMAL(15, 4) NOT NULL DEFAULT 1.0000,
        amount_base DECIMAL(15, 2) NOT NULL DEFAULT 0,
        paid_weight DECIMAL(10, 3) NOT NULL DEFAULT 0,
        metal_rate_reference DECIMAL(15, 2) DEFAULT 0,
        payment_method VARCHAR(50) NULL,
        source_type ENUM('CASH', 'MULTI_CURRENCY', 'VERSEMENT_LIBRE', 'CORRECTION', 'LEGACY', 'OTHER') NOT NULL DEFAULT 'CASH',
        source_free_versement_id INT NULL,
        source_client_payment_id INT NULL,
        legacy_client_payment_id INT NULL,
        money_transaction_id INT NULL,
        notes TEXT,
        user_id INT NULL,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        INDEX idx_client_versement_payments_versement (versement_id, payment_date),
        INDEX idx_client_versement_payments_inventory (inventory_id),
        INDEX idx_client_versement_payments_source_free (source_free_versement_id),
        INDEX idx_client_versement_payments_money_transaction (money_transaction_id),
        INDEX idx_client_versement_payments_legacy_client_payment (legacy_client_payment_id),
        FOREIGN KEY (versement_id) REFERENCES ClientVersements(id) ON DELETE CASCADE,
        FOREIGN KEY (inventory_id) REFERENCES Inventory(id) ON DELETE SET NULL,
        FOREIGN KEY (currency_id) REFERENCES Currencies(id),
        FOREIGN KEY (source_free_versement_id) REFERENCES ClientVersements(id) ON DELETE SET NULL,
        FOREIGN KEY (source_client_payment_id) REFERENCES ClientPayments(id) ON DELETE SET NULL,
        FOREIGN KEY (legacy_client_payment_id) REFERENCES ClientPayments(id) ON DELETE SET NULL,
        FOREIGN KEY (user_id) REFERENCES Users(id) ON DELETE SET NULL
    );""",
    """ALTER TABLE ClientVersementPayments ADD COLUMN inventory_id INT NULL AFTER versement_id;""",
    """ALTER TABLE ClientVersementPayments ADD COLUMN payment_date DATETIME DEFAULT CURRENT_TIMESTAMP AFTER versement_id;""",
    """ALTER TABLE ClientVersementPayments ADD COLUMN amount DECIMAL(15, 2) NOT NULL DEFAULT 0 AFTER payment_date;""",
    """ALTER TABLE ClientVersementPayments ADD COLUMN currency_id INT NOT NULL DEFAULT 1 AFTER amount;""",
    """ALTER TABLE ClientVersementPayments ADD COLUMN exchange_rate_at_time DECIMAL(15, 4) NOT NULL DEFAULT 1.0000 AFTER currency_id;""",
    """ALTER TABLE ClientVersementPayments ADD COLUMN amount_base DECIMAL(15, 2) NOT NULL DEFAULT 0 AFTER exchange_rate_at_time;""",
    """ALTER TABLE ClientVersementPayments ADD COLUMN paid_weight DECIMAL(10, 3) NOT NULL DEFAULT 0 AFTER amount_base;""",
    """ALTER TABLE ClientVersementPayments ADD COLUMN metal_rate_reference DECIMAL(15, 2) DEFAULT 0 AFTER paid_weight;""",
    """ALTER TABLE ClientVersementPayments ADD COLUMN payment_method VARCHAR(50) NULL AFTER metal_rate_reference;""",
    """ALTER TABLE ClientVersementPayments ADD COLUMN source_type ENUM('CASH', 'MULTI_CURRENCY', 'VERSEMENT_LIBRE', 'CORRECTION', 'LEGACY', 'OTHER') NOT NULL DEFAULT 'CASH' AFTER payment_method;""",
    """ALTER TABLE ClientVersementPayments ADD COLUMN source_free_versement_id INT NULL AFTER source_type;""",
    """ALTER TABLE ClientVersementPayments ADD COLUMN source_client_payment_id INT NULL AFTER source_free_versement_id;""",
    """ALTER TABLE ClientVersementPayments ADD COLUMN legacy_client_payment_id INT NULL AFTER source_client_payment_id;""",
    """ALTER TABLE ClientVersementPayments ADD COLUMN money_transaction_id INT NULL AFTER legacy_client_payment_id;""",
    """ALTER TABLE ClientVersementPayments ADD COLUMN notes TEXT AFTER money_transaction_id;""",
    """ALTER TABLE ClientVersementPayments ADD COLUMN user_id INT NULL AFTER notes;""",
    """ALTER TABLE ClientVersementPayments ADD COLUMN created_at DATETIME DEFAULT CURRENT_TIMESTAMP AFTER user_id;""",
    """ALTER TABLE ClientVersementPayments ADD COLUMN updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP AFTER created_at;""",
    """ALTER TABLE ClientVersementPayments ADD INDEX idx_client_versement_payments_versement (versement_id, payment_date);""",
    """ALTER TABLE ClientVersementPayments ADD INDEX idx_client_versement_payments_inventory (inventory_id);""",
    """ALTER TABLE ClientVersementPayments ADD INDEX idx_client_versement_payments_source_free (source_free_versement_id);""",
    """ALTER TABLE ClientVersementPayments ADD INDEX idx_client_versement_payments_money_transaction (money_transaction_id);""",
    """ALTER TABLE ClientVersementPayments ADD INDEX idx_client_versement_payments_legacy_client_payment (legacy_client_payment_id);""",
    """ALTER TABLE ClientVersementPayments ADD CONSTRAINT fk_client_versement_payments_versement FOREIGN KEY (versement_id) REFERENCES ClientVersements(id) ON DELETE CASCADE;""",
    """ALTER TABLE ClientVersementPayments ADD CONSTRAINT fk_client_versement_payments_inventory FOREIGN KEY (inventory_id) REFERENCES Inventory(id) ON DELETE SET NULL;""",
    """ALTER TABLE ClientVersementPayments ADD CONSTRAINT fk_client_versement_payments_currency FOREIGN KEY (currency_id) REFERENCES Currencies(id);""",
    """ALTER TABLE ClientVersementPayments ADD CONSTRAINT fk_client_versement_payments_source_free FOREIGN KEY (source_free_versement_id) REFERENCES ClientVersements(id) ON DELETE SET NULL;""",
    """ALTER TABLE ClientVersementPayments ADD CONSTRAINT fk_client_versement_payments_source_client_payment FOREIGN KEY (source_client_payment_id) REFERENCES ClientPayments(id) ON DELETE SET NULL;""",
    """ALTER TABLE ClientVersementPayments ADD CONSTRAINT fk_client_versement_payments_legacy_client_payment FOREIGN KEY (legacy_client_payment_id) REFERENCES ClientPayments(id) ON DELETE SET NULL;""",
    """ALTER TABLE ClientVersementPayments ADD CONSTRAINT fk_client_versement_payments_user FOREIGN KEY (user_id) REFERENCES Users(id) ON DELETE SET NULL;""",

    """CREATE TABLE IF NOT EXISTS ClientCommandPayments (
        id INT PRIMARY KEY AUTO_INCREMENT,
        command_id INT NOT NULL,
        payment_date DATETIME DEFAULT CURRENT_TIMESTAMP,
        amount DECIMAL(15, 2) NOT NULL DEFAULT 0,
        currency_id INT NOT NULL DEFAULT 1,
        exchange_rate_at_time DECIMAL(15, 4) NOT NULL DEFAULT 1.0000,
        amount_base DECIMAL(15, 2) NOT NULL DEFAULT 0,
        payment_method VARCHAR(50) NULL,
        source_type ENUM('CASH', 'MULTI_CURRENCY', 'VERSEMENT_LIBRE', 'TPE', 'CORRECTION', 'OTHER')
            NOT NULL DEFAULT 'CASH',
        source_free_versement_id INT NULL,
        source_client_payment_id INT NULL,
        money_transaction_id INT NULL,
        notes TEXT NULL,
        user_id INT NULL,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        INDEX idx_client_command_payments_command (command_id, payment_date),
        INDEX idx_client_command_payments_source_free (source_free_versement_id),
        INDEX idx_client_command_payments_source_client_payment (source_client_payment_id),
        INDEX idx_client_command_payments_money_transaction (money_transaction_id),
        FOREIGN KEY (command_id) REFERENCES ClientCommands(id) ON DELETE CASCADE,
        FOREIGN KEY (currency_id) REFERENCES Currencies(id),
        FOREIGN KEY (source_free_versement_id) REFERENCES ClientVersements(id) ON DELETE SET NULL,
        FOREIGN KEY (source_client_payment_id) REFERENCES ClientPayments(id) ON DELETE SET NULL,
        FOREIGN KEY (user_id) REFERENCES Users(id) ON DELETE SET NULL
    );""",
    """ALTER TABLE ClientCommandPayments ADD COLUMN payment_date DATETIME DEFAULT CURRENT_TIMESTAMP AFTER command_id;""",
    """ALTER TABLE ClientCommandPayments ADD COLUMN amount DECIMAL(15, 2) NOT NULL DEFAULT 0 AFTER payment_date;""",
    """ALTER TABLE ClientCommandPayments ADD COLUMN currency_id INT NOT NULL DEFAULT 1 AFTER amount;""",
    """ALTER TABLE ClientCommandPayments ADD COLUMN exchange_rate_at_time DECIMAL(15, 4) NOT NULL DEFAULT 1.0000 AFTER currency_id;""",
    """ALTER TABLE ClientCommandPayments ADD COLUMN amount_base DECIMAL(15, 2) NOT NULL DEFAULT 0 AFTER exchange_rate_at_time;""",
    """ALTER TABLE ClientCommandPayments ADD COLUMN payment_method VARCHAR(50) NULL AFTER amount_base;""",
    """ALTER TABLE ClientCommandPayments ADD COLUMN source_type
       ENUM('CASH', 'MULTI_CURRENCY', 'VERSEMENT_LIBRE', 'TPE', 'CORRECTION', 'OTHER')
       NOT NULL DEFAULT 'CASH' AFTER payment_method;""",
    """ALTER TABLE ClientCommandPayments ADD COLUMN source_free_versement_id INT NULL AFTER source_type;""",
    """ALTER TABLE ClientCommandPayments ADD COLUMN source_client_payment_id INT NULL AFTER source_free_versement_id;""",
    """ALTER TABLE ClientCommandPayments ADD COLUMN money_transaction_id INT NULL AFTER source_client_payment_id;""",
    """ALTER TABLE ClientCommandPayments ADD COLUMN notes TEXT NULL AFTER money_transaction_id;""",
    """ALTER TABLE ClientCommandPayments ADD COLUMN user_id INT NULL AFTER notes;""",
    """ALTER TABLE ClientCommandPayments ADD COLUMN created_at DATETIME DEFAULT CURRENT_TIMESTAMP AFTER user_id;""",
    """ALTER TABLE ClientCommandPayments ADD COLUMN updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP AFTER created_at;""",
    """ALTER TABLE ClientCommandPayments ADD INDEX idx_client_command_payments_command (command_id, payment_date);""",
    """ALTER TABLE ClientCommandPayments ADD INDEX idx_client_command_payments_source_free (source_free_versement_id);""",
    """ALTER TABLE ClientCommandPayments ADD INDEX idx_client_command_payments_source_client_payment (source_client_payment_id);""",
    """ALTER TABLE ClientCommandPayments ADD INDEX idx_client_command_payments_money_transaction (money_transaction_id);""",
    """ALTER TABLE ClientCommandPayments ADD CONSTRAINT fk_client_command_payments_command FOREIGN KEY (command_id) REFERENCES ClientCommands(id) ON DELETE CASCADE;""",
    """ALTER TABLE ClientCommandPayments ADD CONSTRAINT fk_client_command_payments_currency FOREIGN KEY (currency_id) REFERENCES Currencies(id);""",
    """ALTER TABLE ClientCommandPayments ADD CONSTRAINT fk_client_command_payments_source_free FOREIGN KEY (source_free_versement_id) REFERENCES ClientVersements(id) ON DELETE SET NULL;""",
    """ALTER TABLE ClientCommandPayments ADD CONSTRAINT fk_client_command_payments_source_client_payment FOREIGN KEY (source_client_payment_id) REFERENCES ClientPayments(id) ON DELETE SET NULL;""",
    """ALTER TABLE ClientCommandPayments ADD CONSTRAINT fk_client_command_payments_user FOREIGN KEY (user_id) REFERENCES Users(id) ON DELETE SET NULL;""",

    """UPDATE ClientPayments cp
       LEFT JOIN Sales s ON cp.sale_id = s.id
       SET cp.document_type = CASE
           WHEN COALESCE(s.source_type, '') IN ('LEGACY_CLIENT_CREDIT', 'LEGACY_OPENING_BALANCE')
                OR cp.payment_type IN ('LEGACY_CLIENT_CREDIT', 'LEGACY_OPENING_BALANCE', 'LEGACY_CLIENT_CREDIT_PAYMENT')
               THEN 'CREDIT_CLIENT'
           WHEN cp.sale_id IS NULL AND COALESCE(cp.payment_type, 'VERSEMENT_LIBRE') = 'VERSEMENT_LIBRE'
               THEN 'VERSEMENT_LIBRE'
           WHEN cp.sale_id IS NOT NULL
                OR cp.payment_type IN ('ACOMPTE_PRODUIT', 'PAIEMENT_FACTURE', 'CORRECTION_ADMIN')
               THEN 'VERSEMENT_PRODUIT'
           ELSE COALESCE(NULLIF(cp.payment_type, ''), 'VERSEMENT_LIBRE')
       END
       WHERE cp.document_type IS NULL OR cp.document_type = '';""",

    """UPDATE ClientVersementReceiptSequence
       SET last_value = GREATEST(
           last_value,
           COALESCE((
               SELECT MAX(receipt_sequence)
               FROM ClientPayments
               WHERE document_type IN ('VERSEMENT_LIBRE', 'VERSEMENT_PRODUIT')
           ), 0)
       )
       WHERE id = 1;""",

    """UPDATE ClientVersementDocumentSequence
       SET last_value = GREATEST(
           last_value,
           COALESCE((
               SELECT MAX(versement_sequence)
               FROM ClientVersements
           ), 0),
           COALESCE((
               SELECT MAX(receipt_sequence)
               FROM ClientPayments
               WHERE document_type IN ('VERSEMENT_LIBRE', 'VERSEMENT_PRODUIT')
           ), 0)
       )
       WHERE id = 1;""",

    """UPDATE ClientCreditReceiptSequence
       SET last_value = GREATEST(
           last_value,
           COALESCE((
               SELECT MAX(receipt_sequence)
               FROM ClientPayments
               WHERE document_type = 'CREDIT_CLIENT'
           ), 0),
           COALESCE((
               SELECT MAX(id)
               FROM ClientPayments
               WHERE document_type = 'CREDIT_CLIENT'
           ), 0)
       )
       WHERE id = 1;""",

    """INSERT IGNORE INTO VersementOperations
        (client_id, sale_id, operation_type, created_at, updated_at)
       SELECT client_id, sale_id, 'PRODUCT', MIN(payment_date), MAX(payment_date)
       FROM ClientPayments
       WHERE sale_id IS NOT NULL
         AND document_type = 'VERSEMENT_PRODUIT'
       GROUP BY client_id, sale_id;""",

    """INSERT IGNORE INTO VersementOperations
        (client_id, source_payment_id, operation_type, created_at, updated_at)
       SELECT client_id, id, 'FREE', payment_date, payment_date
       FROM ClientPayments
       WHERE sale_id IS NULL
         AND document_type = 'VERSEMENT_LIBRE'
         AND (payment_type IS NULL OR payment_type = 'VERSEMENT_LIBRE');""",

    """UPDATE VersementOperations
       SET operation_number = CONCAT('VRS-', LPAD(id, 6, '0'))
       WHERE operation_number IS NULL OR operation_number = '';""",

    """UPDATE ClientPayments cp
       JOIN VersementOperations vo
         ON vo.client_id = cp.client_id
        AND vo.sale_id = cp.sale_id
       SET cp.versement_operation_id = vo.id
       WHERE cp.versement_operation_id IS NULL
         AND cp.sale_id IS NOT NULL
         AND cp.document_type = 'VERSEMENT_PRODUIT';""",

    """UPDATE ClientPayments cp
       JOIN VersementOperations vo
         ON vo.source_payment_id = cp.id
       SET cp.versement_operation_id = vo.id
       WHERE cp.versement_operation_id IS NULL
         AND cp.sale_id IS NULL
         AND cp.document_type = 'VERSEMENT_LIBRE'
         AND (cp.payment_type IS NULL OR cp.payment_type = 'VERSEMENT_LIBRE');""",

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
]

# ============================================================
# 6. جداول الموردين والمعاملات المالية
# ============================================================
FINANCIAL_TABLE_QUERIES = [
    """CREATE TABLE IF NOT EXISTS SupplierTransactions (
        id INT PRIMARY KEY AUTO_INCREMENT,
        supplier_id INT NOT NULL,
        supplier_account_id INT NULL,
        operation_id INT NULL,
        transaction_date DATETIME DEFAULT CURRENT_TIMESTAMP,
        type VARCHAR(50) DEFAULT 'PAYMENT',
        currency_id INT NULL,
        metal_type_id INT NULL,
        amount DECIMAL(15, 3) NOT NULL DEFAULT 0,
        amount_debit DECIMAL(15, 2) DEFAULT 0,
        amount_credit DECIMAL(15, 2) DEFAULT 0,
        accounted_weight_debit DECIMAL(15, 3) DEFAULT 0,
        accounted_weight_credit DECIMAL(15, 3) DEFAULT 0,
        labor_price_per_gram DECIMAL(10, 2) DEFAULT 0,
        fixing_price_per_gram DECIMAL(15, 2) DEFAULT 0,
        input_metal_type_id INT NULL,
        raw_weight DECIMAL(15, 3) DEFAULT 0,
        description TEXT,
        FOREIGN KEY (supplier_id) REFERENCES Suppliers(id) ON DELETE CASCADE,
        FOREIGN KEY (currency_id) REFERENCES Currencies(id),
        FOREIGN KEY (metal_type_id) REFERENCES MetalTypes(id),
        FOREIGN KEY (input_metal_type_id) REFERENCES MetalTypes(id)
    );""",
    """ALTER TABLE SupplierTransactions MODIFY amount DECIMAL(15, 3) NOT NULL DEFAULT 0;""",
    """ALTER TABLE SupplierTransactions ADD COLUMN amount_debit DECIMAL(15, 2) DEFAULT 0;""",
    """ALTER TABLE SupplierTransactions ADD COLUMN amount_credit DECIMAL(15, 2) DEFAULT 0;""",
    """ALTER TABLE SupplierTransactions ADD COLUMN accounted_weight_debit DECIMAL(15, 3) DEFAULT 0;""",
    """ALTER TABLE SupplierTransactions ADD COLUMN accounted_weight_credit DECIMAL(15, 3) DEFAULT 0;""",
    """ALTER TABLE SupplierTransactions ADD COLUMN labor_price_per_gram DECIMAL(10, 2) DEFAULT 0;""",
    """ALTER TABLE SupplierTransactions ADD COLUMN fixing_price_per_gram DECIMAL(15, 2) DEFAULT 0;""",
    """ALTER TABLE SupplierTransactions ADD COLUMN input_metal_type_id INT NULL;""",
    """ALTER TABLE SupplierTransactions ADD COLUMN raw_weight DECIMAL(15, 3) DEFAULT 0;""",
    """ALTER TABLE SupplierTransactions ADD COLUMN supplier_account_id INT NULL;""",
    """ALTER TABLE SupplierTransactions ADD COLUMN operation_id INT NULL;""",
    """ALTER TABLE SupplierTransactions
       ADD CONSTRAINT fk_supplier_transactions_account
       FOREIGN KEY (supplier_account_id) REFERENCES SupplierAccounts(id) ON DELETE SET NULL;""",
    """ALTER TABLE SupplierTransactions
       ADD CONSTRAINT fk_supplier_transactions_operation
       FOREIGN KEY (operation_id) REFERENCES SupplierOperations(id) ON DELETE SET NULL;""",
    """ALTER TABLE SupplierOperationLines
       ADD CONSTRAINT fk_supplier_operation_lines_inventory
       FOREIGN KEY (inventory_id) REFERENCES Inventory(id) ON DELETE SET NULL;""",

    """CREATE TABLE IF NOT EXISTS Expenses (
        id INT PRIMARY KEY AUTO_INCREMENT,
        expense_date DATETIME DEFAULT CURRENT_TIMESTAMP,
        expense_category_id INT,
        amount DECIMAL(15, 2) NOT NULL,
        exchange_rate_at_time DECIMAL(15, 4) DEFAULT 1.0000,
        description TEXT,
        expense_type ENUM('OPERATIONAL', 'PERSONAL_DRAWING', 'ZAKAT') DEFAULT 'OPERATIONAL',
        beneficiary_name VARCHAR(100),
        currency_id INT DEFAULT 1,
        location_id INT NULL,
        FOREIGN KEY (expense_category_id) REFERENCES ExpenseCategories(id) ON DELETE SET NULL,
        CONSTRAINT fk_expenses_currency FOREIGN KEY (currency_id) REFERENCES Currencies(id) ON DELETE SET NULL ON UPDATE CASCADE,
        CONSTRAINT fk_expenses_location FOREIGN KEY (location_id) REFERENCES TreasuryLocations(id) ON DELETE SET NULL ON UPDATE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;""",
    """ALTER TABLE Expenses ADD COLUMN exchange_rate_at_time DECIMAL(15, 4) DEFAULT 1.0000;""",

    """CREATE TABLE IF NOT EXISTS MoneyTransactions (
        id INT PRIMARY KEY AUTO_INCREMENT,
        transaction_date DATETIME DEFAULT CURRENT_TIMESTAMP,
        client_id INT NULL,
        location_id INT NOT NULL,
        currency_id INT NOT NULL DEFAULT 1,
        amount DECIMAL(15, 3) NOT NULL,
        transaction_type VARCHAR(50) NOT NULL,
        client_operation_type VARCHAR(40) NULL,
        description TEXT,
        session_id INT,
        related_sale_id INT,
        related_expense_id INT,
        related_supplier_transaction_id INT,
        supplier_operation_id INT NULL,
        related_payment_id INT,
        related_client_versement_id INT NULL,
        related_client_versement_payment_id INT NULL,
        related_client_command_id INT NULL,
        related_client_command_payment_id INT NULL,
        transfer_related_id INT,
        user_id INT,
        FOREIGN KEY (location_id) REFERENCES TreasuryLocations(id),
        FOREIGN KEY (currency_id) REFERENCES Currencies(id),
        FOREIGN KEY (session_id) REFERENCES RegisterSessions(id) ON DELETE SET NULL,
        FOREIGN KEY (related_sale_id) REFERENCES Sales(id) ON DELETE SET NULL,
        FOREIGN KEY (related_expense_id) REFERENCES Expenses(id) ON DELETE SET NULL,
        FOREIGN KEY (related_supplier_transaction_id) REFERENCES SupplierTransactions(id) ON DELETE SET NULL,
        FOREIGN KEY (supplier_operation_id) REFERENCES SupplierOperations(id) ON DELETE SET NULL,
        CONSTRAINT fk_money_transactions_payment FOREIGN KEY (related_payment_id) REFERENCES ClientPayments(id) ON DELETE SET NULL,
        CONSTRAINT fk_money_transactions_client_versement FOREIGN KEY (related_client_versement_id) REFERENCES ClientVersements(id) ON DELETE SET NULL,
        CONSTRAINT fk_money_transactions_client_versement_payment FOREIGN KEY (related_client_versement_payment_id) REFERENCES ClientVersementPayments(id) ON DELETE SET NULL,
        CONSTRAINT fk_money_transactions_client_command FOREIGN KEY (related_client_command_id) REFERENCES ClientCommands(id) ON DELETE SET NULL,
        CONSTRAINT fk_money_transactions_client_command_payment FOREIGN KEY (related_client_command_payment_id) REFERENCES ClientCommandPayments(id) ON DELETE SET NULL,
        FOREIGN KEY (user_id) REFERENCES Users(id) ON DELETE SET NULL,
        FOREIGN KEY (client_id) REFERENCES Clients(id) ON DELETE SET NULL
    );""",
    """ALTER TABLE MoneyTransactions ADD COLUMN client_id INT NULL AFTER transaction_date;""",
    """ALTER TABLE MoneyTransactions ADD COLUMN client_operation_type VARCHAR(40) NULL AFTER transaction_type;""",
    """ALTER TABLE MoneyTransactions ADD COLUMN related_payment_id INT NULL AFTER related_supplier_transaction_id;""",
    """ALTER TABLE MoneyTransactions ADD COLUMN supplier_operation_id INT NULL AFTER related_supplier_transaction_id;""",
    """ALTER TABLE MoneyTransactions ADD COLUMN related_client_versement_id INT NULL AFTER related_payment_id;""",
    """ALTER TABLE MoneyTransactions ADD COLUMN related_client_versement_payment_id INT NULL AFTER related_client_versement_id;""",
    """ALTER TABLE MoneyTransactions ADD COLUMN related_client_command_id INT NULL AFTER related_client_versement_payment_id;""",
    """ALTER TABLE MoneyTransactions ADD COLUMN related_client_command_payment_id INT NULL AFTER related_client_command_id;""",
    """ALTER TABLE MoneyTransactions ADD CONSTRAINT fk_money_transactions_client FOREIGN KEY (client_id) REFERENCES Clients(id) ON DELETE SET NULL;""",
    """ALTER TABLE MoneyTransactions ADD CONSTRAINT fk_money_transactions_payment FOREIGN KEY (related_payment_id) REFERENCES ClientPayments(id) ON DELETE SET NULL;""",
    """ALTER TABLE MoneyTransactions ADD CONSTRAINT fk_money_transactions_client_versement FOREIGN KEY (related_client_versement_id) REFERENCES ClientVersements(id) ON DELETE SET NULL;""",
    """ALTER TABLE MoneyTransactions ADD CONSTRAINT fk_money_transactions_client_versement_payment FOREIGN KEY (related_client_versement_payment_id) REFERENCES ClientVersementPayments(id) ON DELETE SET NULL;""",
    """ALTER TABLE MoneyTransactions ADD CONSTRAINT fk_money_transactions_client_command FOREIGN KEY (related_client_command_id) REFERENCES ClientCommands(id) ON DELETE SET NULL;""",
    """ALTER TABLE MoneyTransactions ADD CONSTRAINT fk_money_transactions_client_command_payment FOREIGN KEY (related_client_command_payment_id) REFERENCES ClientCommandPayments(id) ON DELETE SET NULL;""",
    """ALTER TABLE ClientVersementPayments ADD CONSTRAINT fk_client_versement_payments_money_transaction FOREIGN KEY (money_transaction_id) REFERENCES MoneyTransactions(id) ON DELETE SET NULL;""",
    """ALTER TABLE ClientCommandPayments ADD CONSTRAINT fk_client_command_payments_money_transaction FOREIGN KEY (money_transaction_id) REFERENCES MoneyTransactions(id) ON DELETE SET NULL;""",
    """ALTER TABLE MoneyTransactions
       ADD CONSTRAINT fk_money_transactions_supplier_operation
       FOREIGN KEY (supplier_operation_id) REFERENCES SupplierOperations(id) ON DELETE SET NULL;""",
    """ALTER TABLE MoneyTransactions ADD INDEX idx_money_transactions_payment (related_payment_id);""",
    """ALTER TABLE MoneyTransactions ADD INDEX idx_money_transactions_client_versement (related_client_versement_id);""",
    """ALTER TABLE MoneyTransactions ADD INDEX idx_money_transactions_client_versement_payment (related_client_versement_payment_id);""",
    """ALTER TABLE MoneyTransactions ADD INDEX idx_money_transactions_client_command (related_client_command_id);""",
    """ALTER TABLE MoneyTransactions ADD INDEX idx_money_transactions_client_command_payment (related_client_command_payment_id);""",
    """ALTER TABLE MoneyTransactions ADD INDEX idx_money_transactions_supplier_operation (supplier_operation_id);""",
    """ALTER TABLE MoneyTransactions ADD INDEX idx_money_transactions_client_operation_type (client_operation_type);""",
    """UPDATE MoneyTransactions mt
       LEFT JOIN ClientPayments cp ON mt.related_payment_id = cp.id
       LEFT JOIN ClientVersementPayments cvp ON mt.related_client_versement_payment_id = cvp.id
       LEFT JOIN ClientVersements cv ON cv.id = COALESCE(mt.related_client_versement_id, cvp.versement_id)
       LEFT JOIN ClientCommandPayments ccp ON mt.related_client_command_payment_id = ccp.id
       LEFT JOIN ClientCommands cc ON cc.id = COALESCE(mt.related_client_command_id, ccp.command_id)
       LEFT JOIN Sales s ON mt.related_sale_id = s.id
       SET mt.client_operation_type = CASE
           WHEN mt.transaction_type = 'SALE' THEN 'FACTURE_VENTE'
           WHEN cv.id IS NOT NULL THEN cv.versement_type
           WHEN cc.id IS NOT NULL THEN 'CLIENT_COMMAND'
           WHEN cp.document_type IN ('VERSEMENT_LIBRE', 'VERSEMENT_PRODUIT', 'CREDIT_CLIENT')
               THEN cp.document_type
           WHEN COALESCE(s.source_type, '') IN ('LEGACY_CLIENT_CREDIT', 'LEGACY_OPENING_BALANCE')
               THEN 'CREDIT_CLIENT'
           WHEN mt.transaction_type IN ('DEBT_PAYMENT', 'VERSEMENT_CLIENT')
                AND mt.related_sale_id IS NOT NULL
               THEN 'VERSEMENT_PRODUIT'
           ELSE mt.client_operation_type
       END
       WHERE mt.client_operation_type IS NULL OR mt.client_operation_type = '';""",
]

# ============================================================
# 7. جداول الخدمات والسجلات
# ============================================================
SERVICES_LOG_TABLE_QUERIES = [
    """CREATE TABLE IF NOT EXISTS OperationalDeletionArchive (
        id BIGINT PRIMARY KEY AUTO_INCREMENT,
        entity_type VARCHAR(40) NOT NULL,
        entity_id BIGINT NULL,
        document_number VARCHAR(80) NULL,
        client_id BIGINT NULL,
        deleted_by_user_id BIGINT NULL,
        reason TEXT NULL,
        payload_json LONGTEXT NOT NULL,
        metadata_json LONGTEXT NULL,
        restore_status VARCHAR(20) NOT NULL DEFAULT 'AVAILABLE',
        restored_at DATETIME NULL,
        restored_by_user_id BIGINT NULL,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        INDEX idx_operational_deletion_entity (entity_type, entity_id),
        INDEX idx_operational_deletion_client (client_id),
        INDEX idx_operational_deletion_created (created_at),
        INDEX idx_operational_deletion_status (restore_status)
    );""",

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
       ADD COLUMN task_description TEXT AFTER task_type;""",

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

    """CREATE TABLE IF NOT EXISTS BlackMarketRates (
        id INT PRIMARY KEY AUTO_INCREMENT,
        currency_name VARCHAR(50) NOT NULL,
        buy_price DECIMAL(10, 2) DEFAULT 0,
        sell_price DECIMAL(10, 2) DEFAULT 0,
        retrieved_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        source VARCHAR(100) DEFAULT 'carcost.cc'
    );""",
]
