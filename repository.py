"""SQLite repository layer and password hashing utilities for QuickDeal Order Manager."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date
import hashlib
import hmac
import os
from pathlib import Path
import sqlite3
from typing import Any, Optional

from models import (
    Customer,
    InsufficientStockError,
    Order,
    OrderItem,
    OrderStateError,
    Product,
    StandardDiscount,
    User,
)

PBKDF2_ALGORITHM = "sha256"
PBKDF2_ITERATIONS = 100000
PBKDF2_SCHEME = "pbkdf2_sha256"

SQLITE_INT64_MIN = -(1 << 63)
SQLITE_INT64_MAX = (1 << 63) - 1


def _is_sqlite_int64(value: Any) -> bool:
    """Return True if value is a non-bool integer fitting in SQLite signed 64-bit range."""
    return (
        not isinstance(value, bool)
        and isinstance(value, int)
        and SQLITE_INT64_MIN <= value <= SQLITE_INT64_MAX
    )


def hash_password(plain: str) -> str:
    """Hash a plaintext password using PBKDF2-HMAC-SHA256 with a random 16-byte salt."""
    if not isinstance(plain, str) or not plain:
        raise ValueError("Password must be a non-empty string.")
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac(
        PBKDF2_ALGORITHM,
        plain.encode("utf-8"),
        salt,
        PBKDF2_ITERATIONS,
    )
    return f"{PBKDF2_SCHEME}${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(plain: str, stored: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2-HMAC-SHA256 hash string."""
    if not plain or not stored:
        return False
    parts = stored.split("$")
    if len(parts) != 4:
        return False
    scheme, iter_str, salt_hex, expected_hex = parts
    if scheme != PBKDF2_SCHEME:
        return False
    try:
        iterations = int(iter_str)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(expected_hex)
    except ValueError:
        return False
    if iterations <= 0:
        return False
    actual = hashlib.pbkdf2_hmac(
        PBKDF2_ALGORITHM,
        plain.encode("utf-8"),
        salt,
        iterations,
    )
    return hmac.compare_digest(actual, expected)


class Repository(ABC):
    """Abstract CRUD repository interface for orders."""

    @abstractmethod
    def add(self, order: Order) -> Order:
        """Persist a new order and return it with assigned identifiers."""

    @abstractmethod
    def get(self, order_id: int) -> Optional[Order]:
        """Retrieve an order by ID, or None if not found."""

    @abstractmethod
    def update(self, order: Order) -> Order:
        """Update an existing persisted order and return it."""

    @abstractmethod
    def delete(self, order_id: int) -> bool:
        """Delete an order by ID, returning True if a row was removed."""


class SqliteOrderRepository(Repository):
    """SQLite implementation of the QuickDeal repository using parameterized queries."""

    def __init__(self, db_path: str | Path = "quickdeal.db") -> None:
        self.db_path = str(db_path)
        self.conn = sqlite3.connect(self.db_path, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON;")

    def close(self) -> None:
        """Close the underlying SQLite connection."""
        self.conn.close()

    def __enter__(self) -> SqliteOrderRepository:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def init_db(
        self,
        schema_path: str | Path,
        seed_path: Optional[str | Path] = None,
    ) -> None:
        """Initialize the database schema and optional seed data."""
        schema_sql = Path(schema_path).read_text(encoding="utf-8")
        self.conn.executescript(schema_sql)
        if seed_path is not None:
            seed_sql = Path(seed_path).read_text(encoding="utf-8")
            self.conn.executescript(seed_sql)
        self.conn.execute("PRAGMA foreign_keys = ON;")

    def _begin(self) -> None:
        """Start an explicit SQLite transaction if one is not already active."""
        if not self.conn.in_transaction:
            self.conn.execute("BEGIN")

    def _commit(self) -> None:
        if self.conn.in_transaction:
            self.conn.execute("COMMIT")

    def _rollback(self) -> None:
        if self.conn.in_transaction:
            self.conn.execute("ROLLBACK")

    def _resolve_product_id(self, product: Product) -> int:
        if product.product_id is not None:
            return product.product_id
        row = self.conn.execute(
            "SELECT product_id FROM products WHERE product_code = ?",
            (product.product_code,),
        ).fetchone()
        if row is None:
            raise ValueError(f"Product {product.product_code} not found.")
        return int(row["product_id"])

    # ------------------------------------------------------------------
    # Repository CRUD for Order
    # ------------------------------------------------------------------

    def add(self, order: Order) -> Order:
        """Insert an order and its line items inside one explicit transaction."""
        if order.customer.customer_id is None:
            raise ValueError("Order customer must be persisted with a valid customer_id.")
        order_date = order.order_date or date.today().isoformat()
        discount_pct = float(order.effective_discount_percent())

        self._begin()
        try:
            if order.order_id is not None:
                cur = self.conn.execute(
                    """
                    INSERT INTO orders (order_id, customer_id, order_date, status, discount_percent, cancel_reason)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        order.order_id,
                        order.customer.customer_id,
                        order_date,
                        order.status,
                        discount_pct,
                        order.cancel_reason,
                    ),
                )
            else:
                cur = self.conn.execute(
                    """
                    INSERT INTO orders (customer_id, order_date, status, discount_percent, cancel_reason)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        order.customer.customer_id,
                        order_date,
                        order.status,
                        discount_pct,
                        order.cancel_reason,
                    ),
                )
            order.order_id = int(cur.lastrowid)
            order.order_date = order_date

            for item in order.items.values():
                product_id = self._resolve_product_id(item.product)
                item_cur = self.conn.execute(
                    """
                    INSERT INTO order_items (order_id, product_id, quantity, unit_price)
                    VALUES (?, ?, ?, ?)
                    """,
                    (order.order_id, product_id, item.quantity, item.unit_price),
                )
                item.item_id = int(item_cur.lastrowid)

            self._commit()
            return order
        except Exception:
            self._rollback()
            raise

    def get(self, order_id: int) -> Optional[Order]:
        """Fetch an order with its customer and line items."""
        if not _is_sqlite_int64(order_id):
            return None
        row = self.conn.execute(
            """
            SELECT
                o.order_id,
                o.customer_id,
                o.order_date,
                o.status,
                o.discount_percent,
                o.cancel_reason,
                c.name AS customer_name,
                c.industry AS customer_industry,
                c.city AS customer_city,
                c.email AS customer_email,
                c.created_at AS customer_created_at
            FROM orders o
            JOIN customers c ON c.customer_id = o.customer_id
            WHERE o.order_id = ?
            """,
            (order_id,),
        ).fetchone()
        if row is None:
            return None

        customer = Customer(
            customer_id=int(row["customer_id"]),
            name=row["customer_name"],
            industry=row["customer_industry"] or "",
            city=row["customer_city"] or "",
            email=row["customer_email"],
            created_at=row["customer_created_at"],
        )
        order = Order(
            customer=customer,
            discount_policy=StandardDiscount(float(row["discount_percent"])),
            order_id=int(row["order_id"]),
            order_date=row["order_date"],
            status=row["status"],
            cancel_reason=row["cancel_reason"],
        )

        item_rows = self.conn.execute(
            """
            SELECT
                oi.item_id,
                oi.quantity,
                oi.unit_price AS item_unit_price,
                p.product_id,
                p.product_code,
                p.name AS product_name,
                cat.category_name,
                p.unit_price AS product_unit_price,
                p.stock_qty
            FROM order_items oi
            JOIN products p ON p.product_id = oi.product_id
            JOIN categories cat ON cat.category_id = p.category_id
            WHERE oi.order_id = ?
            ORDER BY oi.item_id ASC
            """,
            (order_id,),
        ).fetchall()

        for ir in item_rows:
            product = Product(
                product_id=int(ir["product_id"]),
                product_code=ir["product_code"],
                name=ir["product_name"],
                category=ir["category_name"],
                unit_price=float(ir["product_unit_price"]),
                stock_qty=int(ir["stock_qty"]),
            )
            order.items[product.product_code] = OrderItem(
                product=product,
                quantity=int(ir["quantity"]),
                unit_price=float(ir["item_unit_price"]),
                item_id=int(ir["item_id"]),
            )
        return order

    def update(self, order: Order) -> Order:
        """Update an order header and replace its line items inside one transaction."""
        if order.order_id is None:
            raise OrderStateError("Cannot update an order without an order_id.")
        if order.customer.customer_id is None:
            raise ValueError("Order customer must have a valid customer_id.")
        order_date = order.order_date or date.today().isoformat()
        discount_pct = float(order.effective_discount_percent())

        self._begin()
        try:
            exists = self.conn.execute(
                "SELECT order_id FROM orders WHERE order_id = ?",
                (order.order_id,),
            ).fetchone()
            if exists is None:
                raise OrderStateError(f"Order {order.order_id} not found.")

            self.conn.execute(
                """
                UPDATE orders
                SET customer_id = ?, order_date = ?, status = ?, discount_percent = ?, cancel_reason = ?
                WHERE order_id = ?
                """,
                (
                    order.customer.customer_id,
                    order_date,
                    order.status,
                    discount_pct,
                    order.cancel_reason,
                    order.order_id,
                ),
            )
            self.conn.execute("DELETE FROM order_items WHERE order_id = ?", (order.order_id,))
            for item in order.items.values():
                product_id = self._resolve_product_id(item.product)
                item_cur = self.conn.execute(
                    """
                    INSERT INTO order_items (order_id, product_id, quantity, unit_price)
                    VALUES (?, ?, ?, ?)
                    """,
                    (order.order_id, product_id, item.quantity, item.unit_price),
                )
                item.item_id = int(item_cur.lastrowid)

            self._commit()
            return order
        except Exception:
            self._rollback()
            raise

    def delete(self, order_id: int) -> bool:
        """Delete an order and its line items inside one transaction."""
        if not _is_sqlite_int64(order_id):
            return False
        self._begin()
        try:
            self.conn.execute("DELETE FROM order_items WHERE order_id = ?", (order_id,))
            cur = self.conn.execute("DELETE FROM orders WHERE order_id = ?", (order_id,))
            self._commit()
            return cur.rowcount > 0
        except Exception:
            self._rollback()
            raise

    # ------------------------------------------------------------------
    # Users
    # ------------------------------------------------------------------

    def get_user_by_username(self, username: str) -> Optional[User]:
        """Look up a user by exact username."""
        row = self.conn.execute(
            "SELECT user_id, username, role, password_hash FROM users WHERE username = ?",
            (username,),
        ).fetchone()
        if row is None:
            return None
        return User(
            user_id=int(row["user_id"]),
            username=row["username"],
            role=row["role"],
            password_hash=row["password_hash"],
        )

    # ------------------------------------------------------------------
    # Customers
    # ------------------------------------------------------------------

    def add_customer(
        self,
        name: str,
        industry: str,
        city: str,
        email: str,
    ) -> Customer:
        """Validate and insert a new customer."""
        customer = Customer(None, name, industry, city, email)
        self._begin()
        try:
            cur = self.conn.execute(
                """
                INSERT INTO customers (name, industry, city, email)
                VALUES (?, ?, ?, ?)
                """,
                (customer.name, customer.industry, customer.city, customer.email),
            )
            customer.customer_id = int(cur.lastrowid)
            row = self.conn.execute(
                "SELECT created_at FROM customers WHERE customer_id = ?",
                (customer.customer_id,),
            ).fetchone()
            if row is not None:
                customer.created_at = row["created_at"]
            self._commit()
            return customer
        except Exception:
            self._rollback()
            raise

    def get_customer_by_id(self, customer_id: int) -> Optional[Customer]:
        """Retrieve a customer by primary key."""
        if not _is_sqlite_int64(customer_id):
            return None
        row = self.conn.execute(
            """
            SELECT customer_id, name, industry, city, email, created_at
            FROM customers
            WHERE customer_id = ?
            """,
            (customer_id,),
        ).fetchone()
        if row is None:
            return None
        return self._row_to_customer(row)

    def search_customers(self, text: str) -> list[Customer]:
        """Search customers safely using parameterized LIKE with wildcards escaped."""
        escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{escaped}%"
        rows = self.conn.execute(
            """
            SELECT customer_id, name, industry, city, email, created_at
            FROM customers
            WHERE LOWER(name) LIKE LOWER(?) ESCAPE '\\'
               OR LOWER(COALESCE(industry, '')) LIKE LOWER(?) ESCAPE '\\'
               OR LOWER(COALESCE(city, '')) LIKE LOWER(?) ESCAPE '\\'
               OR LOWER(email) LIKE LOWER(?) ESCAPE '\\'
            ORDER BY customer_id ASC
            """,
            (pattern, pattern, pattern, pattern),
        ).fetchall()
        return [self._row_to_customer(r) for r in rows]

    def list_customers(self) -> list[Customer]:
        """Return all customers ordered by ID."""
        rows = self.conn.execute(
            """
            SELECT customer_id, name, industry, city, email, created_at
            FROM customers
            ORDER BY customer_id ASC
            """
        ).fetchall()
        return [self._row_to_customer(r) for r in rows]

    def delete_customer(self, customer_id: int) -> bool:
        """Delete a customer (foreign key constraints protect customers with orders)."""
        if not _is_sqlite_int64(customer_id):
            return False
        self._begin()
        try:
            cur = self.conn.execute(
                "DELETE FROM customers WHERE customer_id = ?",
                (customer_id,),
            )
            self._commit()
            return cur.rowcount > 0
        except Exception:
            self._rollback()
            raise

    @staticmethod
    def _row_to_customer(row: sqlite3.Row) -> Customer:
        return Customer(
            customer_id=int(row["customer_id"]),
            name=row["name"],
            industry=row["industry"] or "",
            city=row["city"] or "",
            email=row["email"],
            created_at=row["created_at"],
        )

    # ------------------------------------------------------------------
    # Categories & Products
    # ------------------------------------------------------------------

    def get_or_create_category(self, name: str) -> int:
        """Return category_id for name, creating the category if it does not exist."""
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("Category name must be non-empty.")
        row = self.conn.execute(
            "SELECT category_id FROM categories WHERE LOWER(category_name) = LOWER(?)",
            (clean_name,),
        ).fetchone()
        if row is not None:
            return int(row["category_id"])
        self._begin()
        try:
            cur = self.conn.execute(
                "INSERT INTO categories (category_name) VALUES (?)",
                (clean_name,),
            )
            self._commit()
            return int(cur.lastrowid)
        except Exception:
            self._rollback()
            raise

    def list_categories(self) -> list[tuple[int, str]]:
        """Return all categories as (category_id, category_name) tuples."""
        rows = self.conn.execute(
            "SELECT category_id, category_name FROM categories ORDER BY category_name ASC"
        ).fetchall()
        return [(int(r["category_id"]), r["category_name"]) for r in rows]

    def add_product(
        self,
        code: str,
        name: str,
        category_name: str,
        unit_price: float,
        stock_qty: int,
    ) -> Product:
        """Validate and insert a new product under the given category name."""
        product = Product(None, code, name, category_name.strip(), unit_price, stock_qty)
        self._begin()
        try:
            cat_row = self.conn.execute(
                "SELECT category_id, category_name FROM categories WHERE LOWER(category_name) = LOWER(?)",
                (product.category,),
            ).fetchone()
            if cat_row is not None:
                category_id = int(cat_row["category_id"])
                product.category = cat_row["category_name"]
            else:
                cat_cur = self.conn.execute(
                    "INSERT INTO categories (category_name) VALUES (?)",
                    (product.category,),
                )
                category_id = int(cat_cur.lastrowid)

            cur = self.conn.execute(
                """
                INSERT INTO products (product_code, name, category_id, unit_price, stock_qty)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    product.product_code,
                    product.name,
                    category_id,
                    product.unit_price,
                    product.stock_qty,
                ),
            )
            product.product_id = int(cur.lastrowid)
            self._commit()
            return product
        except Exception:
            self._rollback()
            raise

    def get_product_by_code(self, product_code: str) -> Optional[Product]:
        """Look up a product by its unique product code."""
        row = self.conn.execute(
            """
            SELECT
                p.product_id,
                p.product_code,
                p.name,
                c.category_name,
                p.unit_price,
                p.stock_qty
            FROM products p
            JOIN categories c ON c.category_id = p.category_id
            WHERE p.product_code = ?
            """,
            (product_code.strip(),),
        ).fetchone()
        if row is None:
            return None
        return self._row_to_product(row)

    def list_products(self) -> list[Product]:
        """Return all products ordered by product_code."""
        rows = self.conn.execute(
            """
            SELECT
                p.product_id,
                p.product_code,
                p.name,
                c.category_name,
                p.unit_price,
                p.stock_qty
            FROM products p
            JOIN categories c ON c.category_id = p.category_id
            ORDER BY p.product_code ASC
            """
        ).fetchall()
        return [self._row_to_product(r) for r in rows]

    @staticmethod
    def _row_to_product(row: sqlite3.Row) -> Product:
        return Product(
            product_id=int(row["product_id"]),
            product_code=row["product_code"],
            name=row["name"],
            category=row["category_name"],
            unit_price=float(row["unit_price"]),
            stock_qty=int(row["stock_qty"]),
        )

    # ------------------------------------------------------------------
    # Transactional Operations
    # ------------------------------------------------------------------

    def ship_order_atomic(self, order_id: int) -> list[tuple[str, int, int]]:
        """Atomically deduct stock for every item and mark the order as Shipped.

        Runs inside ONE explicit SQLite transaction. If any item lacks sufficient
        stock or the order is in an invalid state, the entire transaction is
        rolled back so no partial stock updates persist.
        """
        changes: list[tuple[str, int, int]] = []
        if not _is_sqlite_int64(order_id):
            raise OrderStateError(f"Order {order_id} not found.")
        self._begin()
        try:
            order_row = self.conn.execute(
                "SELECT order_id, status FROM orders WHERE order_id = ?",
                (order_id,),
            ).fetchone()
            if order_row is None:
                raise OrderStateError(f"Order {order_id} not found.")

            status = order_row["status"]
            if status == "Draft":
                raise OrderStateError(
                    f"Order {order_id} is Draft and must be Submitted or Approved before shipping."
                )
            if status == "Shipped":
                raise OrderStateError(f"Order {order_id} is already Shipped.")
            if status == "Cancelled":
                raise OrderStateError(f"Order {order_id} is Cancelled and cannot be shipped.")

            items = self.conn.execute(
                """
                SELECT oi.product_id, oi.quantity, p.product_code, p.name
                FROM order_items oi
                JOIN products p ON p.product_id = oi.product_id
                WHERE oi.order_id = ?
                ORDER BY oi.item_id ASC
                """,
                (order_id,),
            ).fetchall()
            if not items:
                raise OrderStateError(f"Order {order_id} has no items to ship.")

            for item in items:
                product_id = int(item["product_id"])
                qty = int(item["quantity"])
                prod_row = self.conn.execute(
                    "SELECT product_code, name, stock_qty FROM products WHERE product_id = ?",
                    (product_id,),
                ).fetchone()
                old_qty = int(prod_row["stock_qty"])
                prod_name = prod_row["name"]
                prod_code = prod_row["product_code"]

                if old_qty < qty:
                    raise InsufficientStockError(prod_name, old_qty, qty)

                upd = self.conn.execute(
                    """
                    UPDATE products
                    SET stock_qty = stock_qty - ?
                    WHERE product_id = ? AND stock_qty >= ?
                    """,
                    (qty, product_id, qty),
                )
                if upd.rowcount != 1:
                    raise InsufficientStockError(prod_name, old_qty, qty)

                changes.append((prod_code, old_qty, old_qty - qty))

            self.conn.execute(
                "UPDATE orders SET status = 'Shipped' WHERE order_id = ?",
                (order_id,),
            )
            self._commit()
            return changes
        except Exception:
            self._rollback()
            raise

    def cancel_order(self, order_id: int, reason: str) -> Order:
        """Cancel a non-shipped order inside a transaction and store the reason."""
        clean_reason = reason.strip()
        if not clean_reason:
            raise ValueError("A cancellation reason is required.")
        if not _is_sqlite_int64(order_id):
            raise OrderStateError(f"Order {order_id} not found.")

        self._begin()
        try:
            row = self.conn.execute(
                "SELECT order_id, status FROM orders WHERE order_id = ?",
                (order_id,),
            ).fetchone()
            if row is None:
                raise OrderStateError(f"Order {order_id} not found.")
            status = row["status"]
            if status == "Shipped":
                raise OrderStateError(f"Order {order_id} is already Shipped and cannot be cancelled.")
            if status == "Cancelled":
                raise OrderStateError(f"Order {order_id} is already Cancelled.")

            self.conn.execute(
                "UPDATE orders SET status = 'Cancelled', cancel_reason = ? WHERE order_id = ?",
                (clean_reason, order_id),
            )
            self._commit()
        except Exception:
            self._rollback()
            raise

        updated = self.get(order_id)
        if updated is None:
            raise OrderStateError(f"Order {order_id} not found after cancellation.")
        return updated

    def raise_category_prices_and_rollback(
        self,
        category_name: str,
        pct: float,
    ) -> tuple[list[tuple[str, float]], list[tuple[str, float]]]:
        """Raise prices for a category inside a transaction, capture them, and roll back."""
        cat_row = self.conn.execute(
            "SELECT category_id FROM categories WHERE LOWER(category_name) = LOWER(?)",
            (category_name.strip(),),
        ).fetchone()
        if cat_row is None:
            raise ValueError(f"Category '{category_name}' not found.")
        category_id = int(cat_row["category_id"])

        self._begin()
        try:
            self.conn.execute(
                """
                UPDATE products
                SET unit_price = ROUND(unit_price * (1.0 + ? / 100.0), 2)
                WHERE category_id = ?
                """,
                (float(pct), category_id),
            )
            inside_rows = self.conn.execute(
                """
                SELECT product_code, unit_price
                FROM products
                WHERE category_id = ?
                ORDER BY product_code ASC
                """,
                (category_id,),
            ).fetchall()
            inside_prices = [(r["product_code"], float(r["unit_price"])) for r in inside_rows]
        finally:
            self._rollback()

        after_rows = self.conn.execute(
            """
            SELECT product_code, unit_price
            FROM products
            WHERE category_id = ?
            ORDER BY product_code ASC
            """,
            (category_id,),
        ).fetchall()
        after_prices = [(r["product_code"], float(r["unit_price"])) for r in after_rows]
        return inside_prices, after_prices

    # ------------------------------------------------------------------
    # Reporting Queries
    # ------------------------------------------------------------------

    def get_summary_report(self) -> dict[str, Any]:
        """Aggregate non-cancelled order counts and net values from v_order_summary."""
        row = self.conn.execute(
            """
            SELECT
                COUNT(*) AS orders_counted,
                ROUND(COALESCE(SUM(net_amount), 0.0), 2) AS total_net_value,
                COALESCE(SUM(CASE WHEN priority = 'High Value' THEN 1 ELSE 0 END), 0) AS high_value_count,
                COALESCE(SUM(CASE WHEN priority = 'Standard' THEN 1 ELSE 0 END), 0) AS standard_count
            FROM v_order_summary
            WHERE status != 'Cancelled'
            """
        ).fetchone()
        return {
            "orders_counted": int(row["orders_counted"]),
            "total_net_value": float(row["total_net_value"]),
            "high_value_count": int(row["high_value_count"]),
            "standard_count": int(row["standard_count"]),
        }

    def get_top_customers(self, limit: int = 3) -> list[tuple[str, float]]:
        """Return top customers as (customer_name, net_value) tuples."""
        rows = self.conn.execute(
            """
            SELECT
                customer_name AS customer,
                ROUND(SUM(net_amount), 2) AS net_value
            FROM v_order_summary
            WHERE status != 'Cancelled'
            GROUP BY customer_name
            ORDER BY net_value DESC, customer_name ASC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [(str(r["customer"]), float(r["net_value"])) for r in rows]

    def get_all_orders_summary(self) -> list[dict[str, Any]]:
        """Return every row from v_order_summary ordered by order_id."""
        rows = self.conn.execute(
            """
            SELECT
                order_id,
                customer_name,
                status,
                gross_amount,
                discount_percent,
                net_amount,
                priority
            FROM v_order_summary
            ORDER BY order_id ASC
            """
        ).fetchall()
        return [
            {
                "order_id": int(r["order_id"]),
                "customer_name": r["customer_name"],
                "status": r["status"],
                "gross_amount": float(r["gross_amount"]),
                "discount_percent": float(r["discount_percent"]),
                "net_amount": float(r["net_amount"]),
                "priority": r["priority"],
            }
            for r in rows
        ]
