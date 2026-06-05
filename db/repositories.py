from __future__ import annotations

import time
from datetime import date
from decimal import Decimal
from typing import Any

from db.connection import get_connection, transaction


def new_id() -> int:
    return int(time.time() * 1000)


def rows(cur) -> list[dict[str, Any]]:
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, row)) for row in cur.fetchall()]


def one(cur) -> dict[str, Any] | None:
    r = cur.fetchone()
    if not r:
        return None
    cols = [d[0] for d in cur.description]
    return dict(zip(cols, r))


def money(value: Any) -> float:
    if value is None:
        return 0.0
    if isinstance(value, Decimal):
        return float(value)
    return float(value)


class ProductsRepository:
    def all(self, search: str = "", stock_filter: str = "all") -> list[dict[str, Any]]:
        query = "SELECT * FROM products"
        params: list[Any] = []
        where = []
        if search:
            where.append("name LIKE %s")
            params.append(f"%{search}%")
        if stock_filter == "low":
            where.append("stock_quantity <= min_stock_level")
        elif stock_filter == "normal":
            where.append("stock_quantity > min_stock_level")
        if where:
            query += " WHERE " + " AND ".join(where)
        query += " ORDER BY name"
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute(query, params)
            result = rows(cur)
            cur.close()
            return result

    def get(self, product_id: int) -> dict[str, Any] | None:
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT * FROM products WHERE product_id=%s", (product_id,))
            result = one(cur)
            cur.close()
            return result

    def add(self, product: dict[str, Any]) -> int:
        product_id = new_id()
        with transaction() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO products
                (product_id, name, unit, price_per_unit, purchase_price, stock_quantity, min_stock_level)
                VALUES (%s,%s,%s,%s,%s,%s,%s)
                """,
                (
                    product_id,
                    product["name"],
                    product["unit"],
                    product["price_per_unit"],
                    product["purchase_price"],
                    product["stock_quantity"],
                    product["min_stock_level"],
                ),
            )
            cur.close()
        return product_id

    def update(self, product_id: int, product: dict[str, Any]) -> None:
        with transaction() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                UPDATE products
                SET name=%s, unit=%s, price_per_unit=%s, purchase_price=%s, stock_quantity=%s, min_stock_level=%s
                WHERE product_id=%s
                """,
                (
                    product["name"], product["unit"], product["price_per_unit"], product["purchase_price"],
                    product["stock_quantity"], product["min_stock_level"], product_id,
                ),
            )
            cur.close()

    def delete(self, product_id: int) -> None:
        with transaction() as conn:
            cur = conn.cursor()
            cur.execute("DELETE FROM products WHERE product_id=%s", (product_id,))
            cur.close()

    def update_stock(self, conn, product_id: int, change: float) -> None:
        cur = conn.cursor()
        cur.execute("UPDATE products SET stock_quantity = stock_quantity + %s WHERE product_id=%s", (change, product_id))
        cur.close()

    def count(self) -> int:
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM products")
            value = cur.fetchone()[0]
            cur.close()
            return int(value or 0)

    def low_stock_count(self) -> int:
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM products WHERE stock_quantity <= min_stock_level")
            value = cur.fetchone()[0]
            cur.close()
            return int(value or 0)

    def capital(self, field: str) -> float:
        if field not in {"purchase_price", "price_per_unit"}:
            raise ValueError("invalid capital field")
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute(f"SELECT COALESCE(SUM({field} * stock_quantity),0) FROM products")
            value = cur.fetchone()[0]
            cur.close()
            return money(value)

    def top_selling(self, limit: int = 5) -> list[dict[str, Any]]:
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT p.product_id, p.name, p.unit, COALESCE(SUM(si.quantity),0) total_sold
                FROM products p LEFT JOIN sale_items si ON p.product_id=si.product_id
                GROUP BY p.product_id, p.name, p.unit
                ORDER BY total_sold DESC, p.name LIMIT %s
                """,
                (limit,),
            )
            result = rows(cur)
            cur.close()
            return result


class ClientsRepository:
    def all(self, search: str = "", filter_name: str = "all") -> list[dict[str, Any]]:
        params: list[Any] = []
        query = """
            SELECT c.*, COALESCE(SUM(CASE WHEN s.is_credit=1 AND s.remaining>0 THEN s.remaining ELSE 0 END),0) total_remaining
            FROM clients c LEFT JOIN sales s ON c.client_id=s.client_id
        """
        where = []
        if search:
            where.append("(c.name LIKE %s OR c.phone LIKE %s)")
            params.extend([f"%{search}%", f"%{search}%"])
        if filter_name == "regular":
            where.append("c.is_regular=1")
        if where:
            query += " WHERE " + " AND ".join(where)
        query += " GROUP BY c.client_id HAVING 1=1"
        if filter_name == "debt":
            query += " AND total_remaining > 0"
        query += " ORDER BY c.name"
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute(query, params)
            result = rows(cur)
            cur.close()
            return result

    def get(self, client_id: int) -> dict[str, Any] | None:
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT * FROM clients WHERE client_id=%s", (client_id,))
            result = one(cur)
            cur.close()
            return result

    def add(self, client: dict[str, Any]) -> int:
        client_id = new_id()
        with transaction() as conn:
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO clients (client_id,name,phone,address,is_regular,notes) VALUES (%s,%s,%s,%s,%s,%s)",
                (client_id, client["name"], client.get("phone"), client.get("address"), bool(client.get("is_regular")), client.get("notes")),
            )
            cur.close()
        return client_id

    def update(self, client_id: int, client: dict[str, Any]) -> None:
        with transaction() as conn:
            cur = conn.cursor()
            cur.execute(
                "UPDATE clients SET name=%s, phone=%s, address=%s, is_regular=%s, notes=%s WHERE client_id=%s",
                (client["name"], client.get("phone"), client.get("address"), bool(client.get("is_regular")), client.get("notes"), client_id),
            )
            cur.close()

    def delete(self, client_id: int) -> None:
        with transaction() as conn:
            cur = conn.cursor()
            cur.execute("DELETE FROM clients WHERE client_id=%s", (client_id,))
            cur.close()

    def combo(self) -> list[dict[str, Any]]:
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT client_id, name, phone FROM clients ORDER BY name")
            result = rows(cur)
            cur.close()
            return result

    def count(self) -> int:
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM clients")
            value = cur.fetchone()[0]
            cur.close()
            return int(value or 0)

    def debts(self, client_id: int) -> list[dict[str, Any]]:
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT * FROM sales WHERE client_id=%s AND is_credit=1 AND remaining>0 ORDER BY date, sale_id",
                (client_id,),
            )
            result = rows(cur)
            cur.close()
            return result

    def purchase_history(self, client_id: int) -> list[dict[str, Any]]:
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT s.*, c.name client_name
                FROM sales s LEFT JOIN clients c ON s.client_id=c.client_id
                WHERE s.client_id=%s
                ORDER BY s.date DESC, s.sale_id DESC
                """,
                (client_id,),
            )
            result = rows(cur)
            cur.close()
            return result

    def total_debt(self, client_id: int) -> float:
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT COALESCE(SUM(remaining),0) FROM sales WHERE client_id=%s AND is_credit=1 AND remaining>0", (client_id,))
            value = cur.fetchone()[0]
            cur.close()
            return money(value)

    def top_spenders(self, limit: int = 5) -> list[dict[str, Any]]:
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT c.client_id, c.name, c.phone, COALESCE(SUM(s.total),0) total_spent
                FROM clients c JOIN sales s ON c.client_id=s.client_id
                GROUP BY c.client_id, c.name, c.phone ORDER BY total_spent DESC LIMIT %s
                """,
                (limit,),
            )
            result = rows(cur)
            cur.close()
            return result


class SalesRepository:
    def add_sale(self, sale: dict[str, Any], items: list[dict[str, Any]]) -> int:
        with transaction() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO sales (client_id,date,subtotal,sale_discount_amount,delivery_price,labor_cost,total,paid,remaining,is_credit)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                """,
                (
                    sale.get("client_id"), sale["date"], sale["subtotal"], sale.get("sale_discount_amount", 0),
                    sale.get("delivery_price", 0), sale.get("labor_cost", 0), sale["total"], sale["paid"],
                    sale["remaining"], bool(sale.get("is_credit")),
                ),
            )
            sale_id = cur.lastrowid
            self._insert_items(conn, sale_id, items)
            cur.close()
            return int(sale_id)

    def update_sale(self, sale_id: int, sale: dict[str, Any], items: list[dict[str, Any]]) -> None:
        with transaction() as conn:
            cur = conn.cursor()
            old_items = self.items(sale_id, conn=conn)
            for item in old_items:
                cur.execute("UPDATE products SET stock_quantity=stock_quantity+%s WHERE product_id=%s", (item["quantity"], item["product_id"]))
            cur.execute("DELETE FROM sale_items WHERE sale_id=%s", (sale_id,))
            cur.execute(
                """
                UPDATE sales SET client_id=%s,date=%s,subtotal=%s,sale_discount_amount=%s,delivery_price=%s,
                labor_cost=%s,total=%s,paid=%s,remaining=%s,is_credit=%s WHERE sale_id=%s
                """,
                (
                    sale.get("client_id"), sale["date"], sale["subtotal"], sale.get("sale_discount_amount", 0),
                    sale.get("delivery_price", 0), sale.get("labor_cost", 0), sale["total"], sale["paid"],
                    sale["remaining"], bool(sale.get("is_credit")), sale_id,
                ),
            )
            self._insert_items(conn, sale_id, items)
            cur.close()

    def _insert_items(self, conn, sale_id: int, items: list[dict[str, Any]]) -> None:
        cur = conn.cursor()
        for item in items:
            cur.execute("SELECT stock_quantity, name FROM products WHERE product_id=%s FOR UPDATE", (item["product_id"],))
            row = cur.fetchone()
            if not row:
                raise ValueError("?????? ??? ?????")
            stock, name = row
            if money(stock) < float(item["quantity"]):
                raise ValueError(f"??????? ??? ???? ?????? {name}")
            cur.execute(
                "INSERT INTO sale_items (sale_id,product_id,quantity,unit_price,discount_amount,total_price) VALUES (%s,%s,%s,%s,%s,%s)",
                (sale_id, item["product_id"], item["quantity"], item["unit_price"], item.get("discount_amount", 0), item["total_price"]),
            )
            cur.execute("UPDATE products SET stock_quantity=stock_quantity-%s WHERE product_id=%s", (item["quantity"], item["product_id"]))
        cur.close()

    def delete(self, sale_id: int) -> None:
        with transaction() as conn:
            cur = conn.cursor()
            for item in self.items(sale_id, conn=conn):
                cur.execute("UPDATE products SET stock_quantity=stock_quantity+%s WHERE product_id=%s", (item["quantity"], item["product_id"]))
            cur.execute("DELETE FROM sales WHERE sale_id=%s", (sale_id,))
            cur.close()

    def get(self, sale_id: int) -> dict[str, Any] | None:
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT s.*, c.name client_name FROM sales s LEFT JOIN clients c ON s.client_id=c.client_id WHERE s.sale_id=%s",
                (sale_id,),
            )
            result = one(cur)
            cur.close()
            return result

    def items(self, sale_id: int, conn=None) -> list[dict[str, Any]]:
        def fetch(active_conn):
            cur = active_conn.cursor()
            cur.execute(
                """
                SELECT si.*, p.name product_name, p.purchase_price
                FROM sale_items si JOIN products p ON si.product_id=p.product_id
                WHERE si.sale_id=%s ORDER BY p.name
                """,
                (sale_id,),
            )
            result = rows(cur)
            cur.close()
            return result

        if conn is not None:
            return fetch(conn)
        with get_connection() as active_conn:
            return fetch(active_conn)

    def filtered(self, start: str = "", end: str = "", client_search: str = "", sale_type: str = "all", page: int = 1, page_size: int = 25) -> tuple[list[dict[str, Any]], int]:
        params: list[Any] = []
        where = []
        if start:
            where.append("s.date >= %s")
            params.append(start)
        if end:
            where.append("s.date <= %s")
            params.append(end)
        if client_search:
            where.append("c.name LIKE %s")
            params.append(f"%{client_search}%")
        if sale_type == "credit":
            where.append("s.is_credit=1")
        elif sale_type == "paid":
            where.append("s.is_credit=0")
        where_sql = " WHERE " + " AND ".join(where) if where else ""
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute(f"SELECT COUNT(*) FROM sales s LEFT JOIN clients c ON s.client_id=c.client_id {where_sql}", params)
            total = int(cur.fetchone()[0] or 0)
            cur.execute(
                f"""
                SELECT s.*, c.name client_name,
                    (s.total - COALESCE(SUM(si.quantity*p.purchase_price),0)) profit,
                    (s.sale_discount_amount + COALESCE(SUM(si.discount_amount),0)) total_discount
                FROM sales s
                LEFT JOIN clients c ON s.client_id=c.client_id
                LEFT JOIN sale_items si ON s.sale_id=si.sale_id
                LEFT JOIN products p ON si.product_id=p.product_id
                {where_sql}
                GROUP BY s.sale_id ORDER BY s.sale_id DESC LIMIT %s OFFSET %s
                """,
                params + [page_size, (page - 1) * page_size],
            )
            result = rows(cur)
            cur.close()
            return result, total

    def totals(self, start: str = "", end: str = "") -> dict[str, float]:
        where = []
        params: list[Any] = []
        if start:
            where.append("date >= %s")
            params.append(start)
        if end:
            where.append("date <= %s")
            params.append(end)
        where_sql = " WHERE " + " AND ".join(where) if where else ""
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute(f"SELECT COUNT(*), COALESCE(SUM(total),0), COALESCE(SUM(remaining),0), COALESCE(SUM(delivery_price),0), COALESCE(SUM(labor_cost),0) FROM sales {where_sql}", params)
            count, total, remaining, delivery, labor = cur.fetchone()
            cur.close()
            return {"count": int(count or 0), "total": money(total), "remaining": money(remaining), "delivery": money(delivery), "labor": money(labor)}


class PaymentsRepository:
    def all(self, start: str = "", end: str = "") -> list[dict[str, Any]]:
        params: list[Any] = []
        query = "SELECT p.*, c.name client_name FROM payments p JOIN clients c ON p.client_id=c.client_id"
        where = []
        if start:
            where.append("p.date >= %s")
            params.append(start)
        if end:
            where.append("p.date <= %s")
            params.append(end)
        if where:
            query += " WHERE " + " AND ".join(where)
        query += " ORDER BY p.date DESC, p.payment_id DESC"
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute(query, params)
            result = rows(cur)
            cur.close()
            return result

    def get(self, payment_id: int) -> dict[str, Any] | None:
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT p.*, c.name client_name FROM payments p JOIN clients c ON p.client_id=c.client_id WHERE payment_id=%s", (payment_id,))
            result = one(cur)
            cur.close()
            return result

    def add(self, payment: dict[str, Any]) -> int:
        payment_id = new_id()
        sale_ids = payment.get("sale_ids") or []
        with transaction() as conn:
            self._apply_payment(conn, payment["client_id"], float(payment["amount"]), sale_ids)
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO payments (payment_id, client_id, date, amount, notes) VALUES (%s,%s,%s,%s,%s)",
                (payment_id, payment["client_id"], payment["date"], payment["amount"], payment.get("notes")),
            )
            cur.close()
        return payment_id

    def update(self, payment_id: int, payment: dict[str, Any]) -> None:
        old = self.get(payment_id)
        if not old:
            raise ValueError("?????? ??? ??????")
        with transaction() as conn:
            self._revert_payment(conn, old["client_id"], float(old["amount"]))
            self._apply_payment(conn, payment["client_id"], float(payment["amount"]), [])
            cur = conn.cursor()
            cur.execute(
                "UPDATE payments SET client_id=%s,date=%s,amount=%s,notes=%s WHERE payment_id=%s",
                (payment["client_id"], payment["date"], payment["amount"], payment.get("notes"), payment_id),
            )
            cur.close()

    def delete(self, payment_id: int) -> None:
        old = self.get(payment_id)
        if not old:
            raise ValueError("?????? ??? ??????")
        with transaction() as conn:
            self._revert_payment(conn, old["client_id"], float(old["amount"]))
            cur = conn.cursor()
            cur.execute("DELETE FROM payments WHERE payment_id=%s", (payment_id,))
            cur.close()

    def _apply_payment(self, conn, client_id: int, amount: float, sale_ids: list[int]) -> None:
        cur = conn.cursor()
        params: list[Any] = [client_id]
        extra = ""
        if sale_ids:
            extra = " AND sale_id IN (" + ",".join(["%s"] * len(sale_ids)) + ")"
            params.extend(sale_ids)
        cur.execute(
            f"SELECT sale_id, remaining FROM sales WHERE client_id=%s AND is_credit=1 AND remaining>0 {extra} ORDER BY date, sale_id FOR UPDATE",
            params,
        )
        remaining_amount = amount
        for sale_id, remaining in cur.fetchall():
            if remaining_amount <= 0:
                break
            applied = min(remaining_amount, float(remaining))
            cur.execute("UPDATE sales SET remaining=remaining-%s, paid=paid+%s WHERE sale_id=%s", (applied, applied, sale_id))
            remaining_amount -= applied
        cur.close()

    def _revert_payment(self, conn, client_id: int, amount: float) -> None:
        cur = conn.cursor()
        cur.execute("SELECT sale_id, paid FROM sales WHERE client_id=%s AND is_credit=1 AND paid>0 ORDER BY date, sale_id FOR UPDATE", (client_id,))
        remaining_amount = amount
        for sale_id, paid in cur.fetchall():
            if remaining_amount <= 0:
                break
            reverted = min(remaining_amount, float(paid))
            cur.execute("UPDATE sales SET remaining=remaining+%s, paid=paid-%s WHERE sale_id=%s", (reverted, reverted, sale_id))
            remaining_amount -= reverted
        cur.close()

    def total(self, start: str = "", end: str = "") -> float:
        params: list[Any] = []
        query = "SELECT COALESCE(SUM(amount),0) FROM payments"
        where = []
        if start:
            where.append("date >= %s")
            params.append(start)
        if end:
            where.append("date <= %s")
            params.append(end)
        if where:
            query += " WHERE " + " AND ".join(where)
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute(query, params)
            value = cur.fetchone()[0]
            cur.close()
            return money(value)

    def settle_client_debts(self, client_id: int, notes: str | None = None) -> int | None:
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT sale_id, remaining FROM sales WHERE client_id=%s AND is_credit=1 AND remaining>0 ORDER BY date, sale_id", (client_id,))
            debt_rows = cur.fetchall()
            cur.close()
        amount = sum(float(row[1] or 0) for row in debt_rows)
        if amount <= 0:
            return None
        return self.add({
            "client_id": client_id,
            "date": date.today().isoformat(),
            "amount": amount,
            "notes": notes or "تسوية كل الديون",
            "sale_ids": [int(row[0]) for row in debt_rows],
        })


def _date_where(alias: str, start: str = "", end: str = "") -> tuple[str, list[Any]]:
    where = []
    params: list[Any] = []
    prefix = f"{alias}." if alias else ""
    if start:
        where.append(f"{prefix}date >= %s")
        params.append(start)
    if end:
        where.append(f"{prefix}date <= %s")
        params.append(end)
    return (" WHERE " + " AND ".join(where), params) if where else ("", params)


def comprehensive_stats(start: str = "", end: str = "") -> dict[str, Any]:
    products = ProductsRepository()
    clients = ClientsRepository()
    sales = SalesRepository()
    payments = PaymentsRepository()
    sale_totals = sales.totals(start, end)
    return {
        "products_count": products.count(),
        "low_stock_count": products.low_stock_count(),
        "clients_count": clients.count(),
        "purchase_capital": products.capital("purchase_price"),
        "sell_capital": products.capital("price_per_unit"),
        "sales_count": sale_totals["count"],
        "sales_total": sale_totals["total"],
        "remaining_total": sale_totals["remaining"],
        "payments_total": payments.total(start, end),
        "top_products": products.top_selling(5),
        "top_clients": clients.top_spenders(5),
    }


def dashboard_stats(start: str = "", end: str = "") -> dict[str, Any]:
    products = ProductsRepository()
    clients = ClientsRepository()
    payments = PaymentsRepository()
    sales_where, sales_params = _date_where("s", start, end)
    payments_total = payments.total(start, end)

    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            f"""
            SELECT COUNT(*) sales_count,
                   COALESCE(SUM(s.total),0) revenue_total,
                   COALESCE(SUM(s.remaining),0) remaining_total,
                   COALESCE(SUM(s.paid),0) paid_total,
                   COALESCE(SUM(s.delivery_price),0) delivery_total,
                   COALESCE(SUM(s.labor_cost),0) labor_total
            FROM sales s
            {sales_where}
            """,
            sales_params,
        )
        sales_row = one(cur) or {}

        cur.execute(
            f"""
            SELECT COALESCE(SUM(si.quantity),0) total_items_sold,
                   COALESCE(SUM(si.quantity * p.purchase_price),0) purchase_cost_total,
                   COALESCE(SUM(si.total_price),0) item_revenue_total
            FROM sale_items si
            JOIN sales s ON si.sale_id=s.sale_id
            JOIN products p ON si.product_id=p.product_id
            {sales_where}
            """,
            sales_params,
        )
        item_row = one(cur) or {}

        cur.execute(
            f"""
            SELECT p.product_id, p.name, p.unit,
                   COALESCE(SUM(si.quantity),0) total_quantity,
                   COALESCE(SUM(si.total_price),0) total_revenue
            FROM sale_items si
            JOIN sales s ON si.sale_id=s.sale_id
            JOIN products p ON si.product_id=p.product_id
            {sales_where}
            GROUP BY p.product_id, p.name, p.unit
            ORDER BY total_quantity DESC, total_revenue DESC
            LIMIT 8
            """,
            sales_params,
        )
        top_products = rows(cur)

        not_exists_filters = []
        not_exists_params: list[Any] = []
        if start:
            not_exists_filters.append("s.date >= %s")
            not_exists_params.append(start)
        if end:
            not_exists_filters.append("s.date <= %s")
            not_exists_params.append(end)
        not_exists_sql = " AND " + " AND ".join(not_exists_filters) if not_exists_filters else ""
        cur.execute(
            f"""
            SELECT p.product_id, p.name, p.unit, p.stock_quantity
            FROM products p
            WHERE NOT EXISTS (
                SELECT 1
                FROM sale_items si
                JOIN sales s ON si.sale_id=s.sale_id
                WHERE si.product_id=p.product_id {not_exists_sql}
            )
            ORDER BY p.stock_quantity DESC, p.name
            LIMIT 8
            """,
            not_exists_params,
        )
        unsold_products = rows(cur)

        cur.execute(
            f"""
            SELECT c.client_id, c.name, c.phone, COALESCE(SUM(s.total),0) total_spent
            FROM clients c
            JOIN sales s ON c.client_id=s.client_id
            {sales_where}
            GROUP BY c.client_id, c.name, c.phone
            ORDER BY total_spent DESC
            LIMIT 8
            """,
            sales_params,
        )
        top_clients = rows(cur)

        debt_where = sales_where + (" AND " if sales_where else " WHERE ") + "s.is_credit=1 AND s.remaining>0"
        cur.execute(
            f"""
            SELECT c.client_id, c.name, c.phone, COALESCE(SUM(s.remaining),0) total_remaining
            FROM clients c
            JOIN sales s ON c.client_id=s.client_id
            {debt_where}
            GROUP BY c.client_id, c.name, c.phone
            ORDER BY total_remaining DESC
            LIMIT 8
            """,
            sales_params,
        )
        clients_with_debt = rows(cur)

        cur.execute(
            f"""
            SELECT s.date, COALESCE(SUM(s.total),0) daily_revenue,
                   COALESCE(SUM(s.paid),0) daily_paid,
                   COALESCE(SUM(s.remaining),0) daily_remaining
            FROM sales s
            {sales_where}
            GROUP BY s.date
            ORDER BY s.date
            LIMIT 90
            """,
            sales_params,
        )
        revenue_trend = rows(cur)
        cur.close()

    revenue_total = money(sales_row.get("revenue_total"))
    purchase_cost_total = money(item_row.get("purchase_cost_total"))
    return {
        "sales_count": int(sales_row.get("sales_count") or 0),
        "revenue_total": revenue_total,
        "remaining_total": money(sales_row.get("remaining_total")),
        "paid_total": money(sales_row.get("paid_total")),
        "payments_total": payments_total,
        "delivery_total": money(sales_row.get("delivery_total")),
        "labor_total": money(sales_row.get("labor_total")),
        "total_items_sold": money(item_row.get("total_items_sold")),
        "item_revenue_total": money(item_row.get("item_revenue_total")),
        "purchase_cost_total": purchase_cost_total,
        "gross_profit": revenue_total - purchase_cost_total,
        "products_count": products.count(),
        "low_stock_count": products.low_stock_count(),
        "clients_count": clients.count(),
        "purchase_capital": products.capital("purchase_price"),
        "sell_capital": products.capital("price_per_unit"),
        "top_products": top_products,
        "unsold_products": unsold_products,
        "top_clients": top_clients,
        "clients_with_debt": clients_with_debt,
        "revenue_trend": revenue_trend,
    }
