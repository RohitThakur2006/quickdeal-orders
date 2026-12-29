"""Unit and integration test suite for QuickDeal Order Manager (Part B7)."""

from __future__ import annotations

from io import StringIO
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

PROJECT_DIR = Path(__file__).resolve().parent.parent
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

from models import (
    BulkOrderDiscount,
    Customer,
    InsufficientStockError,
    InvalidDiscountError,
    MAX_MONETARY_VALUE,
    MAX_UNIT_PRICE,
    Order,
    OrderItem,
    OrderStateError,
    Product,
    StandardDiscount,
)
import main
from repository import SqliteOrderRepository, verify_password
from service import QuickDealService

SCHEMA_PATH = PROJECT_DIR / "schema.sql"
SEED_PATH = PROJECT_DIR / "seed.sql"


class QuickDealTestBase(unittest.TestCase):
    """Base test case provisioning a fresh :memory: SQLite database per test."""

    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.log_path = Path(self._tmpdir.name) / "test_app.log"
        self.report_path = Path(self._tmpdir.name) / "report.json"
        self.repo = SqliteOrderRepository(":memory:")
        self.repo.init_db(SCHEMA_PATH, SEED_PATH)
        self.service = QuickDealService(self.repo, log_path=self.log_path)
        self.meera = self.repo.get_user_by_username("meera")
        self.karthik = self.repo.get_user_by_username("karthik")
        assert self.meera is not None and self.karthik is not None

    def tearDown(self) -> None:
        self.service.close()
        self.repo.close()
        self._tmpdir.cleanup()


class TestCoreBusinessRules(QuickDealTestBase):
    """Core TC01-TC10 test cases from the QuickDeal Part B7 specification."""

    def test_tc01_standard_discount(self) -> None:
        """TC01: Standard discount on gross 134,000 at 5% yields 127300.00."""
        policy = StandardDiscount(5)
        self.assertEqual(policy.net_amount(134000, 7), 127300.00)

    def test_tc02_bulk_discount_applies(self) -> None:
        """TC02: Bulk discount applies extra 2% when total qty is 20."""
        policy = BulkOrderDiscount()
        self.assertEqual(policy.net_amount(50000, 20), 49000.00)

    def test_tc03_bulk_discount_does_not_apply(self) -> None:
        """TC03: Bulk discount does not apply when total qty is 19."""
        policy = BulkOrderDiscount()
        self.assertEqual(policy.net_amount(50000, 19), 50000.00)

    def test_tc04_invalid_discount_raises(self) -> None:
        """TC04: Discount of 35% raises InvalidDiscountError."""
        with self.assertRaises(InvalidDiscountError) as ctx:
            StandardDiscount(35)
        self.assertEqual(str(ctx.exception), "Discount must be between 0 and 30 percent.")

    def test_tc05_reduce_stock(self) -> None:
        """TC05: Reducing stock from 120 by 10 leaves 110."""
        keyboard = Product(3, "P003", "Mechanical Keyboard", "Accessories", 3500.0, 120)
        keyboard.reduce_stock(10)
        self.assertEqual(keyboard.stock_qty, 110)

    def test_tc06_insufficient_stock_leaves_stock_unchanged(self) -> None:
        """TC06: Reducing stock from 40 by 50 raises InsufficientStockError and keeps 40."""
        laptop = Product(1, "P001", "Laptop Pro 14", "Computers", 65000.0, 40)
        with self.assertRaises(InsufficientStockError) as ctx:
            laptop.reduce_stock(50)
        self.assertEqual(
            str(ctx.exception),
            "Insufficient stock for Laptop Pro 14. Available: 40, Requested: 50",
        )
        self.assertEqual(laptop.stock_qty, 40)

    def test_tc07_duplicate_item_in_order_raises(self) -> None:
        """TC07: Adding P002 twice raises ValueError with exact message."""
        customer = Customer(1, "Apex Solutions", "IT Services", "Chennai", "accounts@apex.example")
        mouse = Product(2, "P002", "Wireless Mouse", "Accessories", 800.0, 200)
        order = Order(customer, StandardDiscount(0))
        order.add_item(mouse, 5)
        with self.assertRaises(ValueError) as ctx:
            order.add_item(mouse, 1)
        self.assertEqual(str(ctx.exception), "Duplicate product P002 in order")

    def test_tc08_rollback_on_failed_shipping(self) -> None:
        """TC08: Failed ship (P003 x 3, P001 x 50) rolls back P003 completely."""
        order = self.service.place_order(self.meera, 1, {"P003": 3, "P001": 50}, 0)
        with self.assertRaises(InsufficientStockError) as ctx:
            self.service.ship_order(order.order_id)
        self.assertIn("Insufficient stock for Laptop Pro 14", str(ctx.exception))

        p003 = self.repo.get_product_by_code("P003")
        p001 = self.repo.get_product_by_code("P001")
        refreshed = self.repo.get(order.order_id)
        assert p003 is not None and p001 is not None and refreshed is not None
        self.assertEqual(p003.stock_qty, 120)
        self.assertEqual(p001.stock_qty, 40)
        self.assertEqual(refreshed.status, "Submitted")

    def test_tc09_foreign_key_protects_customer(self) -> None:
        """TC09: Deleting customer 1 (who has orders) is rejected and customer remains."""
        with self.assertRaises(sqlite3.IntegrityError) as ctx:
            self.repo.delete_customer(1)
        self.assertIn("FOREIGN KEY constraint failed", str(ctx.exception))
        customer = self.repo.get_customer_by_id(1)
        self.assertIsNotNone(customer)
        assert customer is not None
        self.assertEqual(customer.name, "Apex Solutions")

    def test_tc10_priority_label_boundary(self) -> None:
        """TC10: Net 99,999.99 is Standard; Net 100,000.00 is High Value."""
        customer = Customer(1, "Apex Solutions", "IT Services", "Chennai", "accounts@apex.example")
        below = Product(99, "P901", "Boundary Low", "Accessories", 99999.99, 10)
        at = Product(100, "P902", "Boundary Exact", "Accessories", 100000.00, 10)

        order_low = Order(customer, StandardDiscount(0))
        order_low.add_item(below, 1)
        order_high = Order(customer, StandardDiscount(0))
        order_high.add_item(at, 1)

        self.assertEqual(order_low.priority(), "Standard")
        self.assertEqual(order_high.priority(), "High Value")


class TestConstraintsTransactionsAndSecurity(QuickDealTestBase):
    """Additional B2, B6, and B8 tests covering constraints, rollbacks, RBAC, and SQLi."""

    def test_b2_all_five_schema_constraints(self) -> None:
        """Verify all 5 B2 database constraints raise sqlite3.IntegrityError."""
        with self.assertRaises(sqlite3.IntegrityError) as c1:
            self.repo.conn.execute(
                "INSERT INTO products (product_code, name, category_id, unit_price, stock_qty) "
                "VALUES ('P999', 'Bad Price', 2, -5, 10)"
            )
        self.assertIn("CHECK constraint failed", str(c1.exception))

        with self.assertRaises(sqlite3.IntegrityError) as c2:
            self.repo.conn.execute(
                "INSERT INTO products (product_code, name, category_id, unit_price, stock_qty) "
                "VALUES ('P001', 'Dup Laptop', 1, 60000, 5)"
            )
        self.assertIn("UNIQUE constraint failed: products.product_code", str(c2.exception))

        with self.assertRaises(sqlite3.IntegrityError) as c3:
            self.repo.conn.execute(
                "INSERT INTO orders (customer_id, order_date, status, discount_percent) "
                "VALUES (99, '2026-11-20', 'Draft', 0)"
            )
        self.assertIn("FOREIGN KEY constraint failed", str(c3.exception))

        with self.assertRaises(sqlite3.IntegrityError) as c4:
            self.repo.conn.execute(
                "INSERT INTO orders (customer_id, order_date, status, discount_percent) "
                "VALUES (1, '2026-11-20', 'Draft', 35)"
            )
        self.assertIn("CHECK constraint failed", str(c4.exception))

        with self.assertRaises(sqlite3.IntegrityError) as c5:
            self.repo.conn.execute(
                "INSERT INTO order_items (order_id, product_id, quantity, unit_price) "
                "VALUES (1001, 1, 1, 65000)"
            )
        self.assertIn(
            "UNIQUE constraint failed: order_items.order_id, order_items.product_id",
            str(c5.exception),
        )

    def test_b6_accessories_price_increase_rollback(self) -> None:
        """B6 #2: +10% Accessories prices visible inside transaction and restored on rollback."""
        inside, after = self.repo.raise_category_prices_and_rollback("Accessories", 10.0)
        self.assertEqual(
            dict(inside),
            {"P002": 880.00, "P003": 3850.00, "P005": 8250.00, "P006": 2750.00},
        )
        self.assertEqual(
            dict(after),
            {"P002": 800.00, "P003": 3500.00, "P005": 7500.00, "P006": 2500.00},
        )

    def test_b6_duplicate_customer_email_friendly_error(self) -> None:
        """B6 #4: Duplicate customer email is rejected with exact friendly message and no row added."""
        before_count = len(self.repo.list_customers())
        with self.assertRaises(ValueError) as ctx:
            self.service.add_customer(
                "Apex Trading", "IT Services", "Chennai", "accounts@apex.example"
            )
        self.assertEqual(str(ctx.exception), "A customer with this email already exists.")
        self.assertEqual(len(self.repo.list_customers()), before_count)

    def test_b6_delete_customer_with_orders_friendly_error(self) -> None:
        """B6 #3: service.delete_customer raises friendly ValueError and logs FK failure."""
        with self.assertRaises(ValueError) as ctx:
            self.service.delete_customer(1)
        self.assertEqual(str(ctx.exception), "Customer has orders and cannot be deleted.")
        log_text = self.log_path.read_text(encoding="utf-8")
        self.assertIn("Delete customer 1 failed: FOREIGN KEY constraint failed", log_text)
        self.assertIsNotNone(self.repo.get_customer_by_id(1))

        temp_cust = self.service.add_customer(
            "Temp Co", "Logistics", "Pune", "temp@tempco.example"
        )
        assert temp_cust.customer_id is not None
        self.assertTrue(self.service.delete_customer(temp_cust.customer_id))
        self.assertIsNone(self.repo.get_customer_by_id(temp_cust.customer_id))

    def test_bulk_discount_persists_effective_percent_on_reload(self) -> None:
        """Bulk order discount (extra 2% at qty >= 20) persists and matches after reload."""
        order = self.service.place_order(
            self.karthik,
            2,
            {"P002": 20},
            discount_percent=5,
            use_bulk_policy=True,
        )
        self.assertEqual(order.effective_discount_percent(), 7.0)
        self.assertEqual(order.gross(), 16000.00)
        self.assertEqual(order.net(), 14880.00)

        reloaded = self.repo.get(order.order_id)
        assert reloaded is not None
        self.assertEqual(reloaded.effective_discount_percent(), 7.0)
        self.assertEqual(reloaded.net(), 14880.00)

        summary_rows = {r["order_id"]: r for r in self.repo.get_all_orders_summary()}
        self.assertEqual(summary_rows[order.order_id]["discount_percent"], 7.0)
        self.assertEqual(summary_rows[order.order_id]["net_amount"], 14880.00)

    def test_bulk_discount_effective_limits_rbac_and_cap(self) -> None:
        """Effective bulk discount enforces CLERK 10% RBAC and global 30% cap."""
        # CLERK: 9% base + 2% bulk at qty 20 = 11% effective -> denied
        with self.assertRaises(PermissionError) as ctx:
            self.service.place_order(
                self.meera,
                2,
                {"P002": 20},
                discount_percent=9,
                use_bulk_policy=True,
            )
        self.assertIn("[DENIED]", str(ctx.exception))
        log_text = self.log_path.read_text(encoding="utf-8")
        self.assertIn("WARN | Discount 11.00% denied for role CLERK", log_text)

        # CLERK: 9% base with qty 19 (< 20) = 9% effective -> allowed
        ok_order = self.service.place_order(
            self.meera,
            2,
            {"P002": 19},
            discount_percent=9,
            use_bulk_policy=True,
        )
        self.assertEqual(ok_order.effective_discount_percent(), 9.0)

        # MANAGER: 29% base + 2% bulk at qty 20 = 31% effective -> InvalidDiscountError
        with self.assertRaises(InvalidDiscountError) as inv_ctx:
            self.service.place_order(
                self.karthik,
                2,
                {"P002": 20},
                discount_percent=29,
                use_bulk_policy=True,
            )
        self.assertEqual(str(inv_ctx.exception), "Discount must be between 0 and 30 percent.")

    def test_ship_draft_order_rejected(self) -> None:
        """Shipping a Draft order raises OrderStateError requiring Submitted/Approved."""
        customer = self.repo.get_customer_by_id(1)
        product = self.repo.get_product_by_code("P002")
        assert customer is not None and product is not None
        draft = Order(customer, StandardDiscount(0), status="Draft")
        draft.add_item(product, 1)
        saved = self.repo.add(draft)
        with self.assertRaises(OrderStateError) as ctx:
            self.service.ship_order(saved.order_id)
        self.assertEqual(
            str(ctx.exception),
            f"Order {saved.order_id} is Draft and must be Submitted or Approved before shipping.",
        )

    def test_non_finite_float_inputs_rejected(self) -> None:
        """NaN and Inf floats are rejected across models and CLI prompt_float."""
        for bad in (float("nan"), float("inf"), float("-inf")):
            with self.assertRaises(InvalidDiscountError):
                StandardDiscount(bad)
            with self.assertRaises(InvalidDiscountError):
                BulkOrderDiscount(0.0, extra=bad)
            with self.assertRaises(ValueError):
                Product(1, "PX1", "Bad Float", "Accessories", bad, 5)
            good_prod = Product(1, "PX2", "Good", "Accessories", 100.0, 5)
            with self.assertRaises(ValueError):
                OrderItem(good_prod, 1, unit_price=bad)

        with patch("builtins.input", side_effect=["nan", "inf", "-inf", "12.5"]):
            buf = StringIO()
            with patch("sys.stdout", buf):
                val = main.prompt_float("Price: ")
        self.assertEqual(val, 12.5)
        self.assertIn("Please enter a valid finite number.", buf.getvalue())

    def test_huge_sqlite_ids_handled_safely(self) -> None:
        """Out-of-range int64 IDs do not crash SQLite with OverflowError."""
        huge_id = 10**30
        self.assertIsNone(self.repo.get(huge_id))
        self.assertIsNone(self.repo.get_customer_by_id(huge_id))
        self.assertFalse(self.repo.delete(huge_id))
        self.assertFalse(self.repo.delete_customer(huge_id))
        self.assertFalse(self.service.delete_customer(huge_id))
        with self.assertRaises(OrderStateError) as ship_ctx:
            self.repo.ship_order_atomic(huge_id)
        self.assertEqual(str(ship_ctx.exception), f"Order {huge_id} not found.")
        with self.assertRaises(OrderStateError) as cancel_ctx:
            self.repo.cancel_order(huge_id, "Invalid ID")
        self.assertEqual(str(cancel_ctx.exception), f"Order {huge_id} not found.")

    def test_cli_reports_and_search_wording(self) -> None:
        """CLI Reports (order + tuple types) and Search Customer match assessment brief wording."""
        rep = self.service.get_reports()
        self.assertIsInstance(rep["top_customers"][0], tuple)
        self.assertEqual(rep["top_customers"][0], ("Apex Solutions", 127300.00))

        rep_buf = StringIO()
        with patch("sys.stdout", rep_buf):
            main.handle_reports(self.service)
        out = rep_buf.getvalue()
        idx_net = out.find("Total net value (excl. cancelled): 403550.00")
        idx_cnt = out.find("Orders counted: 5")
        self.assertNotEqual(idx_net, -1)
        self.assertNotEqual(idx_cnt, -1)
        self.assertLess(idx_net, idx_cnt)

        search_buf = StringIO()
        with patch("builtins.input", return_value="nov"), patch("sys.stdout", search_buf):
            main.handle_search_customer(self.service)
        self.assertEqual(
            search_buf.getvalue().strip(),
            "3 | Nova Healthcare | Healthcare | Coimbatore",
        )

    def test_cli_s10_blank_reason_reprompts_and_cancels(self) -> None:
        """CLI S10 re-prompts on blank cancellation reason instead of returning to menu."""
        order = self.service.place_order(self.meera, 2, {"P003": 3, "P002": 4}, 5)
        buf = StringIO()
        with patch("builtins.input", side_effect=[str(order.order_id), "", "   ", "Customer changed requirements"]), patch("sys.stdout", buf):
            main.handle_cancel_order(self.service, self.meera)
        out = buf.getvalue()
        self.assertEqual(out.count("A cancellation reason is required."), 2)
        self.assertIn(f"Order {order.order_id} cancelled.", out)
        self.assertEqual(self.repo.get(order.order_id).status, "Cancelled")

    def test_cli_invalid_inputs_reprompt(self) -> None:
        """CLI re-prompts on invalid email, negative price, and 35% discount."""
        c_buf = StringIO()
        with patch("builtins.input", side_effect=["Bad Email Co", "Tech", "Pune", "invalid-email", "ok@example.com"]), patch("sys.stdout", c_buf):
            main.handle_add_customer(self.service)
        self.assertIn("Customer email must contain '@'.", c_buf.getvalue())
        self.assertIn("added:", c_buf.getvalue())

        p_buf = StringIO()
        with patch("builtins.input", side_effect=["P900", "Widget", "Accessories", "-50", "0", "250", "10"]), patch("sys.stdout", p_buf):
            main.handle_add_product(self.service)
        self.assertEqual(p_buf.getvalue().count("Unit price must be greater than 0."), 2)
        self.assertIn("Product P900 added:", p_buf.getvalue())

        o_buf = StringIO()
        with patch("builtins.input", side_effect=["1", "P002", "1", "", "35", "5", "N"]), patch("sys.stdout", o_buf):
            main.handle_place_order(self.service, self.meera)
        self.assertIn("Discount must be between 0 and 30 percent.", o_buf.getvalue())
        self.assertIn("Order 1007 created", o_buf.getvalue())

    def test_huge_quantity_and_stock_rejected(self) -> None:
        """Huge order quantities and product stock values raise ValueError instead of OverflowError."""
        huge = 10**30
        with self.assertRaises(ValueError):
            Product(None, "P999", "Huge Stock", "Accessories", 100.0, huge)
        prod = self.repo.get_product_by_code("P002")
        with self.assertRaises(ValueError):
            OrderItem(prod, huge)
        with self.assertRaises(ValueError):
            self.service.place_order(self.meera, 1, {"P002": huge}, 0)

    def test_huge_finite_price_overflow_rejected(self) -> None:
        """Huge finite prices like 1e308 are rejected cleanly across models, service, and CLI."""
        with self.assertRaises(ValueError) as p_ctx:
            Product(None, "P998", "Huge Price", "Accessories", 1e308, 1)
        self.assertEqual(str(p_ctx.exception), "Unit price exceeds supported numeric range.")

        with self.assertRaises(ValueError) as p_cap_ctx:
            self.service.add_product("P998", "Over Cap", "Accessories", MAX_UNIT_PRICE + 1, 1)
        self.assertEqual(str(p_cap_ctx.exception), "Unit price exceeds supported numeric range.")

        prod = self.repo.get_product_by_code("P002")
        assert prod is not None
        with self.assertRaises(ValueError) as oi_ctx:
            OrderItem(prod, 1, unit_price=1e308)
        self.assertEqual(str(oi_ctx.exception), "Unit price exceeds supported numeric range.")

        # Direct huge monetary amount passed to discount policies / mutated order item
        with self.assertRaises(ValueError) as d_ctx:
            StandardDiscount(0).net_amount(1e308)
        self.assertEqual(str(d_ctx.exception), "Order amount exceeds supported numeric range.")
        with self.assertRaises(ValueError) as bd_ctx:
            BulkOrderDiscount(0).net_amount(MAX_MONETARY_VALUE * 2, 20)
        self.assertEqual(str(bd_ctx.exception), "Order amount exceeds supported numeric range.")

        # Bypass via raw DB row must fail cleanly in place_order (never persist/report inf)
        self.repo.conn.execute(
            "INSERT INTO products (product_code, name, category_id, unit_price, stock_qty) "
            "VALUES ('P997', 'Raw Huge', 2, 1e308, 5)"
        )
        with self.assertRaises(ValueError) as ord_ctx:
            self.service.place_order(self.meera, 1, {"P997": 1}, 0)
        self.assertEqual(str(ord_ctx.exception), "Unit price exceeds supported numeric range.")

        # Line total overflow (finite price <= MAX_UNIT_PRICE * huge qty)
        cap_prod = self.service.add_product("P996", "At Cap", "Accessories", MAX_UNIT_PRICE, 5000)
        with self.assertRaises(ValueError) as gross_ctx:
            self.service.place_order(self.meera, 1, {cap_prod.product_code: 2000}, 0)
        self.assertEqual(str(gross_ctx.exception), "Order amount exceeds supported numeric range.")

        # CLI re-prompts cleanly on 1e308 price
        buf = StringIO()
        with patch("builtins.input", side_effect=["P995", "CLI Bound", "Accessories", "1e308", "250", "5"]), patch("sys.stdout", buf):
            main.handle_add_product(self.service)
        self.assertIn("Unit price exceeds supported numeric range.", buf.getvalue())
        self.assertIn("Product P995 added:", buf.getvalue())

        # Reports remain finite and clean
        report = self.service.get_reports()
        self.assertEqual(report["total_net_value"], 403550.00)

    def test_search_percent_wildcard_escaped(self) -> None:
        """Searching literal '%' or '_' does not return every customer."""
        self.assertEqual(self.service.search_customers("%"), [])
        self.assertEqual(self.service.search_customers("_"), [])

    def test_b6_double_ship_raises_order_state_error(self) -> None:
        """B6 #5: Shipping order 1002 a second time raises OrderStateError."""
        self.service.ship_order(1002)
        with self.assertRaises(OrderStateError) as ctx:
            self.service.ship_order(1002)
        self.assertEqual(str(ctx.exception), "Order 1002 is already Shipped.")

    def test_b8_sqli_customer_search_returns_empty(self) -> None:
        """B8: SQL injection payload is treated as literal text and returns no customers."""
        results = self.service.search_customers("' OR '1'='1")
        self.assertEqual(results, [])

    def test_b8_salted_password_hashes_unique_for_same_password(self) -> None:
        """B8: meera and karthik share QuickDeal@2026 but have distinct salted PBKDF2 hashes."""
        self.assertNotEqual(self.meera.password_hash, self.karthik.password_hash)
        self.assertTrue(self.meera.password_hash.startswith("pbkdf2_sha256$100000$"))
        self.assertTrue(self.karthik.password_hash.startswith("pbkdf2_sha256$100000$"))
        self.assertTrue(verify_password("QuickDeal@2026", self.meera.password_hash))
        self.assertTrue(verify_password("QuickDeal@2026", self.karthik.password_hash))
        self.assertFalse(verify_password("wrong123", self.meera.password_hash))

    def test_b8_rbac_discount_clerk_denied_manager_allowed(self) -> None:
        """B8: CLERK cannot give 20% discount (logs WARN); MANAGER can."""
        with self.assertRaises(PermissionError) as ctx:
            self.service.place_order(self.meera, 1, {"P001": 1}, 20)
        self.assertIn("[DENIED]", str(ctx.exception))
        log_text = self.log_path.read_text(encoding="utf-8")
        self.assertIn("WARN | Discount 20.00% denied for role CLERK", log_text)

        order = self.service.place_order(self.karthik, 1, {"P001": 1}, 20)
        self.assertEqual(order.order_id, 1007)
        self.assertEqual(order.net(), 52000.00)

    def test_b8_rbac_clerk_cannot_cancel_approved_order(self) -> None:
        """B8: Only MANAGER can cancel an order whose status is Approved."""
        order = self.service.place_order(self.karthik, 1, {"P002": 2}, 0)
        order.status = "Approved"
        self.repo.update(order)

        with self.assertRaises(PermissionError) as ctx:
            self.service.cancel_order(self.meera, order.order_id, "Test cancel")
        self.assertIn("[DENIED]", str(ctx.exception))

        cancelled = self.service.cancel_order(self.karthik, order.order_id, "Manager approved cancel")
        self.assertEqual(cancelled.status, "Cancelled")


class TestIntegrationScenarioS1ToS11(QuickDealTestBase):
    """IT01: End-to-end acceptance scenario S1 through S11 on a freshly seeded DB."""

    def test_it01_full_acceptance_s1_to_s11(self) -> None:
        # S1: Invalid login attempt
        self.assertIsNone(self.service.authenticate("meera", "wrong123"))

        # S2: Valid login as meera (CLERK)
        user = self.service.authenticate("meera", "QuickDeal@2026")
        self.assertIsNotNone(user)
        assert user is not None
        self.assertEqual(user.username, "meera")
        self.assertEqual(user.role, "CLERK")

        # S3: Initial reports
        initial_report = self.service.get_reports()
        self.assertEqual(initial_report["total_net_value"], 403550.00)
        self.assertEqual(initial_report["orders_counted"], 5)
        self.assertEqual(initial_report["high_value_count"], 2)
        self.assertEqual(initial_report["standard_count"], 3)

        # S4: Place order 1007 for BrightEdge Retail (customer 2)
        order_1007 = self.service.place_order(user, 2, {"P003": 3, "P002": 4}, 5)
        self.assertEqual(order_1007.order_id, 1007)
        self.assertEqual(order_1007.gross(), 13700.00)
        self.assertEqual(order_1007.net(), 13015.00)
        self.assertEqual(order_1007.priority(), "Standard")
        self.assertEqual(order_1007.status, "Submitted")

        # S5: Clerk denied 20% discount
        with self.assertRaises(PermissionError) as s5_ctx:
            self.service.place_order(user, 1, {"P001": 1}, 20)
        self.assertIn("[DENIED]", str(s5_ctx.exception))
        self.assertIsNone(self.service.view_order(1008))

        # S6: Search customer "nov"
        matches = self.service.search_customers("nov")
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0].customer_id, 3)
        self.assertEqual(matches[0].name, "Nova Healthcare")
        self.assertEqual(matches[0].city, "Coimbatore")

        # S7: Ship order 1002
        changes = self.service.ship_order(1002)
        self.assertEqual(changes, [("P003", 120, 110), ("P002", 200, 190)])

        # S8: Place order 1008 for Apex Solutions (customer 1)
        order_1008 = self.service.place_order(user, 1, {"P003": 3, "P001": 50}, 0)
        self.assertEqual(order_1008.order_id, 1008)
        self.assertEqual(order_1008.gross(), 3260500.00)
        self.assertEqual(order_1008.net(), 3260500.00)
        self.assertEqual(order_1008.priority(), "High Value")
        self.assertEqual(order_1008.status, "Submitted")

        # S9: Ship order 1008 fails & rolls back completely
        with self.assertRaises(InsufficientStockError) as s9_ctx:
            self.service.ship_order(1008)
        self.assertEqual(
            str(s9_ctx.exception),
            "Insufficient stock for Laptop Pro 14. Available: 40, Requested: 50",
        )

        # S10: Cancel order 1007 blank rejected, then succeeds with reason
        with self.assertRaises(ValueError) as s10_ctx:
            self.service.cancel_order(user, 1007, "   ")
        self.assertEqual(str(s10_ctx.exception), "A cancellation reason is required.")
        cancelled_1007 = self.service.cancel_order(user, 1007, "Customer changed requirements")
        self.assertEqual(cancelled_1007.status, "Cancelled")
        self.assertEqual(cancelled_1007.cancel_reason, "Customer changed requirements")

        # S11: Export report.json and assert exact B9 figures
        self.service.export_report_json(self.report_path)
        payload = json.loads(self.report_path.read_text(encoding="utf-8"))
        self.assertIn("generated_on", payload)
        self.assertEqual(payload["orders_counted"], 6)
        self.assertEqual(payload["total_net_value"], 3664050.00)
        self.assertEqual(payload["by_priority"], {"High Value": 3, "Standard": 3})
        self.assertEqual(
            payload["top_customers"],
            [
                {"customer": "Apex Solutions", "net_value": 3387800.00},
                {"customer": "Nova Healthcare", "net_value": 114750.00},
                {"customer": "BrightEdge Retail", "net_value": 85500.00},
            ],
        )

        # Verify final stock and order statuses
        self.assertEqual(self.repo.get_product_by_code("P003").stock_qty, 110)
        self.assertEqual(self.repo.get_product_by_code("P002").stock_qty, 190)
        self.assertEqual(self.repo.get_product_by_code("P001").stock_qty, 40)
        self.assertEqual(self.repo.get(1002).status, "Shipped")
        self.assertEqual(self.repo.get(1007).status, "Cancelled")
        self.assertEqual(self.repo.get(1008).status, "Submitted")

        # Verify log file contains INFO, WARN, and ERROR entries
        log_text = self.log_path.read_text(encoding="utf-8")
        self.assertIn(" | INFO | Order 1007 created for customer 2, net 13015.00", log_text)
        self.assertIn(" | WARN | Discount 20.00% denied for role CLERK", log_text)
        self.assertIn(" | ERROR | Ship order 1008 failed: Insufficient stock for Laptop Pro 14.", log_text)
        self.assertIn(" | INFO | Transaction rolled back for order 1008", log_text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
