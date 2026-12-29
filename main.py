"""Menu-driven CLI entry point for QuickDeal Order Manager."""

from __future__ import annotations

import getpass
import math
from pathlib import Path
import sys
from typing import Optional

from models import (
    InsufficientStockError,
    InvalidDiscountError,
    MAX_UNIT_PRICE,
    OrderStateError,
    User,
)
from repository import SqliteOrderRepository
from service import QuickDealService

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BASE_DIR / "quickdeal.db"
DEFAULT_SCHEMA_PATH = BASE_DIR / "schema.sql"
DEFAULT_SEED_PATH = BASE_DIR / "seed.sql"
DEFAULT_LOG_PATH = BASE_DIR / "app.log"
DEFAULT_REPORT_PATH = BASE_DIR / "report.json"

MAX_LOGIN_ATTEMPTS = 3


def prompt_int(
    prompt: str,
    min_value: Optional[int] = None,
    max_value: Optional[int] = None,
) -> int:
    """Repeatedly prompt until the user enters a valid integer."""
    while True:
        raw = input(prompt).strip()
        try:
            value = int(raw)
        except ValueError:
            print("Please enter a valid whole number.")
            continue
        if min_value is not None and value < min_value:
            print(f"Please enter a whole number >= {min_value}.")
            continue
        if max_value is not None and value > max_value:
            print(f"Please enter a whole number <= {max_value}.")
            continue
        return value


SQLITE_INT64_MAX = (1 << 63) - 1


def prompt_float(
    prompt: str,
    default: Optional[float] = None,
    min_value: Optional[float] = None,
    max_value: Optional[float] = None,
) -> float:
    """Repeatedly prompt until the user enters a valid decimal number."""
    while True:
        raw = input(prompt).strip()
        if raw == "" and default is not None:
            return default
        try:
            value = float(raw)
        except ValueError:
            print("Please enter a valid number.")
            continue
        if math.isnan(value) or math.isinf(value):
            print("Please enter a valid finite number.")
            continue
        if min_value is not None and value < min_value:
            print(f"Please enter a number >= {min_value}.")
            continue
        if max_value is not None and value > max_value:
            print(f"Please enter a number <= {max_value}.")
            continue
        return value


def prompt_non_empty(prompt: str) -> str:
    """Repeatedly prompt until the user enters a non-blank string."""
    while True:
        value = input(prompt).strip()
        if not value:
            print("This field cannot be blank.")
            continue
        return value


def prompt_password(prompt: str = "Password: ") -> str:
    """Hide password input on interactive terminals; fall back cleanly when piped."""
    if sys.stdin.isatty():
        return getpass.getpass(prompt)
    return input(prompt)


def init_repository(db_path: Path = DEFAULT_DB_PATH) -> SqliteOrderRepository:
    """Open the SQLite database, initializing schema and seed data on first run."""
    needs_init = not db_path.exists()
    repo = SqliteOrderRepository(db_path)
    if needs_init:
        repo.init_db(DEFAULT_SCHEMA_PATH, DEFAULT_SEED_PATH)
    return repo


def login(service: QuickDealService) -> Optional[User]:
    """Authenticate a user with at most three login attempts."""
    print("QuickDeal Order Manager")
    for attempt in range(1, MAX_LOGIN_ATTEMPTS + 1):
        username = input("Username: ").strip()
        password = prompt_password("Password: ")
        user = service.authenticate(username, password)
        if user is not None:
            print(f"Welcome, {user.username} ({user.role})")
            return user
        print("Invalid username or password.")
        print(f"(Attempt {attempt} of {MAX_LOGIN_ATTEMPTS})")
    print("Too many failed login attempts. Exiting.")
    return None


def print_menu() -> None:
    print("\n--- QuickDeal Order Manager ---")
    print("1 Add customer")
    print("2 Add product")
    print("3 Place order")
    print("4 Ship order")
    print("5 Cancel order")
    print("6 View order")
    print("7 Reports")
    print("8 Search customer")
    print("9 Export report (JSON)")
    print("0 Exit")


def handle_add_customer(service: QuickDealService) -> None:
    name = prompt_non_empty("Customer name: ")
    industry = input("Industry: ").strip()
    city = input("City: ").strip()
    while True:
        email = prompt_non_empty("Email: ")
        if "@" not in email:
            print("Customer email must contain '@'.")
            continue
        break
    try:
        customer = service.add_customer(name, industry, city, email)
    except ValueError as exc:
        print(f"[ERROR] {exc}")
        return
    print(f"Customer {customer.customer_id} added: {customer.name} ({customer.email})")


def handle_add_product(service: QuickDealService) -> None:
    code = prompt_non_empty("Product code: ").upper()
    name = prompt_non_empty("Product name: ")
    category = prompt_non_empty("Category: ")
    while True:
        unit_price = prompt_float("Unit price: ")
        if unit_price <= 0:
            print("Unit price must be greater than 0.")
            continue
        if unit_price > MAX_UNIT_PRICE:
            print("Unit price exceeds supported numeric range.")
            continue
        break
    stock_qty = prompt_int("Opening stock: ", min_value=0, max_value=SQLITE_INT64_MAX)
    try:
        product = service.add_product(code, name, category, unit_price, stock_qty)
    except ValueError as exc:
        print(f"[ERROR] {exc}")
        return
    print(
        f"Product {product.product_code} added: {product.name} "
        f"@ {product.unit_price:.2f} (stock {product.stock_qty})"
    )


def handle_place_order(service: QuickDealService, user: User) -> None:
    customer_id = prompt_int("Customer ID: ", min_value=1)
    customer = service.repo.get_customer_by_id(customer_id)
    if customer is None:
        print(f"[ERROR] Customer {customer_id} not found.")
        return

    cart: dict[str, int] = {}
    seen_codes: set[str] = set()
    while True:
        code = input("Product code (blank to finish): ").strip().upper()
        if not code:
            break
        if code in seen_codes:
            print(f"Duplicate product {code} already in cart.")
            continue
        product = service.repo.get_product_by_code(code)
        if product is None:
            print(f"Product '{code}' not found.")
            continue
        qty = prompt_int("Quantity: ", min_value=1, max_value=SQLITE_INT64_MAX)
        seen_codes.add(code)
        cart[code] = qty

    if not cart:
        print("No items added. Order cancelled.")
        return

    while True:
        discount_percent = prompt_float("Discount percent [0]: ", default=0.0)
        if not (0.0 <= discount_percent <= 30.0):
            print("Discount must be between 0 and 30 percent.")
            continue
        break
    use_bulk_raw = input("Apply bulk order policy (y/N): ").strip().lower()
    use_bulk = use_bulk_raw == "y"

    try:
        order = service.place_order(
            user=user,
            customer_id=customer_id,
            cart=cart,
            discount_percent=discount_percent,
            use_bulk_policy=use_bulk,
        )
    except PermissionError as exc:
        print(str(exc))
        return
    except (InvalidDiscountError, ValueError) as exc:
        print(f"[ERROR] {exc}")
        return

    print(f"Order {order.order_id} created for {order.customer.name}")
    print(f"Gross {order.gross():.2f} | Discount {order.effective_discount_percent():.2f}%")
    print(f"Net {order.net():.2f} | {order.priority()} | {order.status}")


def handle_ship_order(service: QuickDealService) -> None:
    order_id = prompt_int("Order ID: ", min_value=1)
    try:
        changes = service.ship_order(order_id)
    except InsufficientStockError as exc:
        print(f"[ERROR] {exc}")
        print("Transaction rolled back.")
        order = service.view_order(order_id)
        if order is not None:
            print(f"Order {order_id} remains {order.status}.")
            unchanged = ", ".join(
                f"{item.product.product_code} = {item.product.stock_qty}"
                for item in order.items.values()
            )
            print(f"Stock unchanged: {unchanged}")
        return
    except OrderStateError as exc:
        print(f"[ERROR] {exc}")
        return

    print(f"Order {order_id} shipped.")
    print("Stock updated:")
    for code, old_qty, new_qty in changes:
        print(f"  {code}: {old_qty} -> {new_qty}")


def handle_cancel_order(service: QuickDealService, user: User) -> None:
    order_id = prompt_int("Order ID: ", min_value=1)
    while True:
        reason = input("Reason: ").strip()
        if not reason:
            service.logger.warning("Cancel order %s rejected: missing reason", order_id)
            print("A cancellation reason is required.")
            continue
        break
    try:
        service.cancel_order(user, order_id, reason)
    except ValueError as exc:
        print(str(exc))
        return
    except PermissionError as exc:
        print(str(exc))
        return
    except OrderStateError as exc:
        print(f"[ERROR] {exc}")
        return
    print(f"Order {order_id} cancelled.")


def handle_view_order(service: QuickDealService) -> None:
    order_id = prompt_int("Order ID: ", min_value=1)
    order = service.view_order(order_id)
    if order is None:
        print(f"Order {order_id} not found.")
        return
    print(str(order))
    print(f"Date: {order.order_date} | Discount: {order.effective_discount_percent():.2f}%")
    if order.cancel_reason:
        print(f"Cancel reason: {order.cancel_reason}")
    print("Items:")
    for item in order.items.values():
        print(f"  {item}")


def handle_reports(service: QuickDealService) -> None:
    report = service.get_reports()
    print(f"Total net value (excl. cancelled): {report['total_net_value']:.2f}")
    print(f"Orders counted: {report['orders_counted']}")
    print(
        f"High Value: {report['high_value_count']} | Standard: {report['standard_count']}"
    )
    print("Top customers:")
    for idx, (cust_name, net_val) in enumerate(report["top_customers"], start=1):
        print(f"  {idx}. {cust_name}: {net_val:.2f}")


def handle_search_customer(service: QuickDealService) -> None:
    query = input("Search text: ").strip()
    matches = service.search_customers(query)
    if not matches:
        print("No customers found.")
        return
    for customer in matches:
        print(
            f"{customer.customer_id} | {customer.name} | "
            f"{customer.industry} | {customer.city}"
        )


def handle_export_report(service: QuickDealService, output_path: Path = DEFAULT_REPORT_PATH) -> None:
    service.export_report_json(output_path)
    print(f"Report exported to {output_path}")


def main() -> int:
    repo = init_repository(DEFAULT_DB_PATH)
    service = QuickDealService(repo, log_path=DEFAULT_LOG_PATH)
    try:
        user = login(service)
        if user is None:
            return 1

        while True:
            print_menu()
            choice = input("Select option: ").strip()
            if choice == "1":
                handle_add_customer(service)
            elif choice == "2":
                handle_add_product(service)
            elif choice == "3":
                handle_place_order(service, user)
            elif choice == "4":
                handle_ship_order(service)
            elif choice == "5":
                handle_cancel_order(service, user)
            elif choice == "6":
                handle_view_order(service)
            elif choice == "7":
                handle_reports(service)
            elif choice == "8":
                handle_search_customer(service)
            elif choice == "9":
                handle_export_report(service, DEFAULT_REPORT_PATH)
            elif choice == "0":
                print("Goodbye.")
                return 0
            else:
                print("Invalid option. Please choose 0-9.")
    finally:
        service.close()
        repo.close()


if __name__ == "__main__":
    raise SystemExit(main())
