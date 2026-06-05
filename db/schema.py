from __future__ import annotations

from db.connection import ensure_database, get_connection

SCHEMA = [
    """
    CREATE TABLE IF NOT EXISTS products (
        product_id BIGINT PRIMARY KEY,
        name VARCHAR(255) NOT NULL,
        unit VARCHAR(100) NOT NULL,
        price_per_unit DECIMAL(12,2) NOT NULL DEFAULT 0,
        purchase_price DECIMAL(12,2) NOT NULL DEFAULT 0,
        stock_quantity DECIMAL(12,3) NOT NULL DEFAULT 0,
        min_stock_level DECIMAL(12,3) NOT NULL DEFAULT 0,
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        INDEX idx_products_name (name),
        INDEX idx_products_stock (stock_quantity, min_stock_level)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
    """
    CREATE TABLE IF NOT EXISTS clients (
        client_id BIGINT PRIMARY KEY,
        name VARCHAR(255) NOT NULL,
        phone VARCHAR(80),
        address TEXT,
        is_regular BOOLEAN NOT NULL DEFAULT FALSE,
        notes TEXT,
        INDEX idx_clients_name (name),
        INDEX idx_clients_phone (phone)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
    """
    CREATE TABLE IF NOT EXISTS sales (
        sale_id BIGINT PRIMARY KEY AUTO_INCREMENT,
        client_id BIGINT NULL,
        date DATE NOT NULL,
        subtotal DECIMAL(12,2) NOT NULL DEFAULT 0,
        sale_discount_amount DECIMAL(12,2) NOT NULL DEFAULT 0,
        delivery_price DECIMAL(12,2) NOT NULL DEFAULT 0,
        labor_cost DECIMAL(12,2) NOT NULL DEFAULT 0,
        total DECIMAL(12,2) NOT NULL DEFAULT 0,
        paid DECIMAL(12,2) NOT NULL DEFAULT 0,
        remaining DECIMAL(12,2) NOT NULL DEFAULT 0,
        is_credit BOOLEAN NOT NULL DEFAULT FALSE,
        CONSTRAINT fk_sales_client FOREIGN KEY (client_id) REFERENCES clients(client_id) ON DELETE SET NULL,
        INDEX idx_sales_date (date),
        INDEX idx_sales_client (client_id),
        INDEX idx_sales_credit (is_credit, remaining)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
    """
    CREATE TABLE IF NOT EXISTS sale_items (
        sale_item_id BIGINT PRIMARY KEY AUTO_INCREMENT,
        sale_id BIGINT NOT NULL,
        product_id BIGINT NOT NULL,
        quantity DECIMAL(12,3) NOT NULL DEFAULT 0,
        unit_price DECIMAL(12,2) NOT NULL DEFAULT 0,
        discount_amount DECIMAL(12,2) NOT NULL DEFAULT 0,
        total_price DECIMAL(12,2) NOT NULL DEFAULT 0,
        CONSTRAINT fk_sale_items_sale FOREIGN KEY (sale_id) REFERENCES sales(sale_id) ON DELETE CASCADE,
        CONSTRAINT fk_sale_items_product FOREIGN KEY (product_id) REFERENCES products(product_id),
        INDEX idx_sale_items_sale (sale_id),
        INDEX idx_sale_items_product (product_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
    """
    CREATE TABLE IF NOT EXISTS payments (
        payment_id BIGINT PRIMARY KEY,
        client_id BIGINT NOT NULL,
        date DATE NOT NULL,
        amount DECIMAL(12,2) NOT NULL DEFAULT 0,
        notes TEXT,
        CONSTRAINT fk_payments_client FOREIGN KEY (client_id) REFERENCES clients(client_id),
        INDEX idx_payments_date (date),
        INDEX idx_payments_client (client_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
    """
    CREATE TABLE IF NOT EXISTS purchase_orders (
        purchase_order_id BIGINT PRIMARY KEY AUTO_INCREMENT,
        supplier_id BIGINT NULL,
        date DATE NOT NULL,
        subtotal DECIMAL(12,2) NOT NULL DEFAULT 0,
        delivery_price DECIMAL(12,2) NOT NULL DEFAULT 0,
        total DECIMAL(12,2) NOT NULL DEFAULT 0,
        notes TEXT,
        INDEX idx_purchase_orders_date (date)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
]


def initialize_database() -> None:
    ensure_database()
    with get_connection() as conn:
        cur = conn.cursor()
        for statement in SCHEMA:
            cur.execute(statement)
        conn.commit()
        cur.close()
