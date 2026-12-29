"""Service layer, RBAC enforcement, logging, and reporting for QuickDeal Order Manager."""

from __future__ import annotations

from datetime import date
import json
import logging
from pathlib import Path
import sqlite3
from typing import Any, Optional

from models import (
    BulkOrderDiscount,
    Customer,
    DiscountPolicy,
    InsufficientStockError,
    InvalidDiscountError,
    Order,
    OrderStateError,
    Product,
    StandardDiscount,
    User,
)
from repository import SqliteOrderRepository, hash_password, verify_password

__all__ = ["QuickDealService", "hash_password", "verify_password"]


class _QuickDealFormatter(logging.Formatter):
    """Formatter emitting 'WARN' instead of 'WARNING' to match project log format."""

    _LEVEL_MAP = {"WARNING": "WARN"}

    def format(self, record: logging.LogRecord) -> str:
        original = record.levelname
        record.levelname = self._LEVEL_MAP.get(original, original)
        try:
            return super().format(record)
        finally:
            record.levelname = original


class QuickDealService:
    """Application business logic coordinating validation, RBAC, logging, and persistence."""

    def __init__(
        self,
        repo: SqliteOrderRepository,
        log_path: str | Path = "app.log",
    ) -> None:
        self.repo = repo
        self.log_path = str(log_path)
        self.logger, self._log_handler = self._configure_logger(self.log_path)

    def _configure_logger(
        self,
        log_path: str,
    ) -> tuple[logging.Logger, logging.FileHandler]:
        logger = logging.getLogger(f"quickdeal.service.{id(self)}")
        logger.setLevel(logging.INFO)
        logger.propagate = False
        for existing in list(logger.handlers):
            logger.removeHandler(existing)
            existing.close()

        path = Path(log_path)
        if path.parent and str(path.parent) not in ("", "."):
            path.parent.mkdir(parents=True, exist_ok=True)

        handler = logging.FileHandler(path, encoding="utf-8")
        handler.setLevel(logging.INFO)
        handler.setFormatter(
            _QuickDealFormatter(
                fmt="%(asctime)s | %(levelname)s | %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            )
        )
        logger.addHandler(handler)
        return logger, handler

    def close(self) -> None:
        """Close the service log file handler."""
        self.logger.removeHandler(self._log_handler)
        self._log_handler.close()

    def authenticate(self, username: str, password: str) -> Optional[User]:
        """Authenticate a user against salted PBKDF2-HMAC-SHA256 password hashes."""
        clean_user = (username or "").strip()
        user = self.repo.get_user_by_username(clean_user)
        if user is None or not verify_password(password, user.password_hash):
            self.logger.warning("Failed login attempt for username %s", clean_user or "<blank>")
            return None
        self.logger.info("User %s logged in (%s)", user.username, user.role)
        return user

    def add_customer(
        self,
        name: str,
        industry: str,
        city: str,
        email: str,
    ) -> Customer:
        """Create a new customer with friendly duplicate-email handling."""
        try:
            customer = self.repo.add_customer(name, industry, city, email)
        except sqlite3.IntegrityError as exc:
            self.logger.warning("Duplicate customer email rejected: %s", email.strip())
            raise ValueError("A customer with this email already exists.") from exc
        self.logger.info("Customer %s created (%s)", customer.customer_id, customer.name)
        return customer

    def delete_customer(self, customer_id: int) -> bool:
        """Delete a customer, raising a friendly ValueError if orders reference it."""
        try:
            deleted = self.repo.delete_customer(customer_id)
        except sqlite3.IntegrityError as exc:
            self.logger.warning(
                "Delete customer %s failed: FOREIGN KEY constraint failed",
                customer_id,
            )
            raise ValueError("Customer has orders and cannot be deleted.") from exc
        if deleted:
            self.logger.info("Customer %s deleted", customer_id)
        return deleted

    def add_product(
        self,
        code: str,
        name: str,
        category_name: str,
        unit_price: float,
        stock_qty: int,
    ) -> Product:
        """Create a new product with friendly validation and duplicate-code handling."""
        if unit_price <= 0:
            raise ValueError("Unit price must be greater than 0.")
        if stock_qty < 0:
            raise ValueError("Stock quantity cannot be negative.")
        try:
            product = self.repo.add_product(code, name, category_name, unit_price, stock_qty)
        except sqlite3.IntegrityError as exc:
            self.logger.warning("Duplicate product code rejected: %s", code.strip())
            raise ValueError(
                f"A product with code '{code.strip()}' already exists."
            ) from exc
        self.logger.info(
            "Product %s created (%s, price %.2f, stock %d)",
            product.product_code,
            product.name,
            product.unit_price,
            product.stock_qty,
        )
        return product

    def place_order(
        self,
        user: User,
        customer_id: int,
        cart: dict[str, int],
        discount_percent: float = 0.0,
        use_bulk_policy: bool = False,
    ) -> Order:
        """Validate discount/RBAC rules and persist a Submitted order."""
        if not cart:
            raise ValueError("Order must contain at least one item.")

        policy: DiscountPolicy = (
            BulkOrderDiscount(discount_percent)
            if use_bulk_policy
            else StandardDiscount(discount_percent)
        )

        customer = self.repo.get_customer_by_id(customer_id)
        if customer is None:
            raise ValueError(f"Customer {customer_id} not found.")

        order = Order(customer=customer, discount_policy=policy, status="Submitted")
        for code, qty in cart.items():
            product = self.repo.get_product_by_code(code)
            if product is None:
                raise ValueError(f"Product {code} not found.")
            order.add_item(product, qty)

        eff_pct = order.effective_discount_percent()
        if user.role == "CLERK" and eff_pct > 10.0:
            self.logger.warning("Discount %.2f%% denied for role %s", eff_pct, user.role)
            raise PermissionError(
                "[DENIED] Discounts above 10% need a MANAGER login. Order not created."
            )

        # Validate line totals, gross, and net bounds BEFORE persisting.
        order.gross()
        net_total = order.net()

        saved = self.repo.add(order)
        self.logger.info(
            "Order %s created for customer %s, net %.2f",
            saved.order_id,
            customer_id,
            net_total,
        )
        return saved

    def ship_order(self, order_id: int) -> list[tuple[str, int, int]]:
        """Ship an order atomically, logging success or rollback details."""
        try:
            changes = self.repo.ship_order_atomic(order_id)
        except InsufficientStockError as exc:
            self.logger.error("Ship order %s failed: %s", order_id, exc)
            self.logger.info("Transaction rolled back for order %s", order_id)
            raise
        except OrderStateError as exc:
            self.logger.warning("Ship order %s rejected: %s", order_id, exc)
            raise
        self.logger.info("Order %s shipped", order_id)
        return changes

    def cancel_order(self, user: User, order_id: int, reason: str) -> Order:
        """Cancel an eligible order after validating reason, state, and role rules."""
        clean_reason = (reason or "").strip()
        if not clean_reason:
            self.logger.warning("Cancel order %s rejected: missing reason", order_id)
            raise ValueError("A cancellation reason is required.")

        order = self.repo.get(order_id)
        if order is None:
            raise OrderStateError(f"Order {order_id} not found.")
        if order.status == "Shipped":
            msg = f"Order {order_id} is already Shipped and cannot be cancelled."
            self.logger.warning("Cancel order %s rejected: %s", order_id, msg)
            raise OrderStateError(msg)
        if order.status == "Cancelled":
            msg = f"Order {order_id} is already Cancelled."
            self.logger.warning("Cancel order %s rejected: %s", order_id, msg)
            raise OrderStateError(msg)
        if order.status == "Approved" and user.role != "MANAGER":
            self.logger.warning(
                "Cancel Approved order %s denied for role %s",
                order_id,
                user.role,
            )
            raise PermissionError(
                "[DENIED] Only a MANAGER can cancel an Approved order."
            )

        updated = self.repo.cancel_order(order_id, clean_reason)
        self.logger.info(
            "Order %s cancelled by %s: %s",
            order_id,
            user.username,
            clean_reason,
        )
        return updated

    def view_order(self, order_id: int) -> Optional[Order]:
        """Return a persisted order by ID, or None if not found."""
        return self.repo.get(order_id)

    def search_customers(self, text: str) -> list[Customer]:
        """Search customers safely via parameterized LIKE queries."""
        return self.repo.search_customers(text)

    def list_customers(self) -> list[Customer]:
        """List all customers."""
        return self.repo.list_customers()

    def list_products(self) -> list[Product]:
        """List all products."""
        return self.repo.list_products()

    def get_reports(self) -> dict[str, Any]:
        """Return consolidated non-cancelled order statistics and top customers."""
        summary = self.repo.get_summary_report()
        top_customers = self.repo.get_top_customers(limit=3)
        return {
            "orders_counted": summary["orders_counted"],
            "total_net_value": summary["total_net_value"],
            "high_value_count": summary["high_value_count"],
            "standard_count": summary["standard_count"],
            "by_priority": {
                "High Value": summary["high_value_count"],
                "Standard": summary["standard_count"],
            },
            "top_customers": top_customers,
        }

    def export_report_json(self, output_path: str | Path = "report.json") -> dict[str, Any]:
        """Export the summary report to a formatted JSON file."""
        report = self.get_reports()
        payload = {
            "generated_on": date.today().isoformat(),
            "orders_counted": report["orders_counted"],
            "total_net_value": report["total_net_value"],
            "by_priority": report["by_priority"],
            "top_customers": [
                {"customer": name, "net_value": net_val}
                for name, net_val in report["top_customers"]
            ],
        }
        path = Path(output_path)
        if path.parent and str(path.parent) not in ("", "."):
            path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        self.logger.info("Report exported to %s", path)
        return payload
