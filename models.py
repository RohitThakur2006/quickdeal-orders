"""Domain models, discount policies, and custom exceptions for QuickDeal Order Manager."""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Dict, Optional


class QuickDealError(Exception):
    """Base exception for all QuickDeal domain errors."""


SQLITE_INT64_MAX = (1 << 63) - 1
MAX_UNIT_PRICE: float = 1e12
MAX_MONETARY_VALUE: float = 1e15


def _validate_sqlite_int(value: object, field_name: str, *, allow_zero: bool = False) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{field_name} must be a whole number.")
    if (allow_zero and value < 0) or (not allow_zero and value <= 0):
        cmp_msg = "a non-negative integer" if allow_zero else "a positive integer"
        raise ValueError(f"{field_name} must be {cmp_msg}.")
    if value > SQLITE_INT64_MAX:
        raise ValueError(f"{field_name} exceeds maximum supported integer ({SQLITE_INT64_MAX}).")
    return value


def _validate_unit_price(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("Unit price must be a finite number greater than 0.")
    try:
        price = float(value)
    except OverflowError as exc:
        raise ValueError("Unit price exceeds supported numeric range.") from exc
    if not math.isfinite(price) or price <= 0.0:
        raise ValueError("Unit price must be a finite number greater than 0.")
    if price > MAX_UNIT_PRICE:
        raise ValueError("Unit price exceeds supported numeric range.")
    return price


def _validate_monetary_amount(amount: object) -> float:
    try:
        value = float(amount)  # type: ignore[arg-type]
    except (OverflowError, TypeError, ValueError) as exc:
        raise ValueError("Order amount exceeds supported numeric range.") from exc
    if not math.isfinite(value) or abs(value) > MAX_MONETARY_VALUE:
        raise ValueError("Order amount exceeds supported numeric range.")
    return round(value, 2)


class InsufficientStockError(QuickDealError):
    """Raised when a product does not have enough stock to fulfill a request."""

    def __init__(
        self,
        product_name: str = "",
        available: Optional[int] = None,
        requested: Optional[int] = None,
    ) -> None:
        if available is not None and requested is not None:
            self.product_name: Optional[str] = product_name
            self.available: Optional[int] = available
            self.requested: Optional[int] = requested
            message = (
                f"Insufficient stock for {product_name}. "
                f"Available: {available}, Requested: {requested}"
            )
        else:
            self.product_name = None
            self.available = available
            self.requested = requested
            message = product_name
        super().__init__(message)


class InvalidDiscountError(QuickDealError):
    """Raised when a discount policy receives an invalid percentage or parameter."""

    def __init__(self, message: str = "Discount must be between 0 and 30 percent.") -> None:
        super().__init__(message)


class OrderStateError(QuickDealError):
    """Raised when an invalid order status or state transition is attempted."""

    def __init__(self, message: str = "Invalid order state transition.") -> None:
        super().__init__(message)


class DiscountPolicy(ABC):
    """Abstract base class defining the contract for order discount policies."""

    @property
    @abstractmethod
    def percent(self) -> float:
        """Return the base discount percentage."""

    @abstractmethod
    def effective_percent(self, total_qty: int = 0) -> float:
        """Return the effective discount percentage applied for the given total quantity."""

    @abstractmethod
    def net_amount(self, gross: float, total_qty: int = 0) -> float:
        """Calculate the net order amount after applying this discount policy."""


class StandardDiscount(DiscountPolicy):
    """Flat percentage discount constrained between 0% and 30%."""

    def __init__(self, percent: float = 0.0) -> None:
        if isinstance(percent, bool) or not isinstance(percent, (int, float)):
            raise InvalidDiscountError("Discount must be between 0 and 30 percent.")
        pct = float(percent)
        if not math.isfinite(pct) or not (0.0 <= pct <= 30.0):
            raise InvalidDiscountError("Discount must be between 0 and 30 percent.")
        self._percent = pct

    @property
    def percent(self) -> float:
        return self._percent

    def effective_percent(self, total_qty: int = 0) -> float:
        return self._percent

    def net_amount(self, gross: float, total_qty: int = 0) -> float:
        gross_val = _validate_monetary_amount(gross)
        return _validate_monetary_amount(
            gross_val * (1.0 - self.effective_percent(total_qty) / 100.0)
        )

    def __repr__(self) -> str:
        return f"StandardDiscount(percent={self._percent})"


class BulkOrderDiscount(StandardDiscount):
    """Discount policy granting an extra percentage off when total quantity meets a threshold."""

    def __init__(self, percent: float = 0.0, min_qty: int = 20, extra: float = 2.0) -> None:
        super().__init__(percent)
        if isinstance(min_qty, bool) or not isinstance(min_qty, int) or min_qty < 0:
            raise ValueError("min_qty must be a non-negative integer.")
        if (
            isinstance(extra, bool)
            or not isinstance(extra, (int, float))
            or not math.isfinite(float(extra))
            or float(extra) < 0.0
        ):
            raise InvalidDiscountError("Extra bulk discount must be a finite non-negative number.")
        self.min_qty = min_qty
        self.extra = float(extra)

    def effective_percent(self, total_qty: int = 0) -> float:
        effective = self._percent + self.extra if total_qty >= self.min_qty else self._percent
        if not math.isfinite(effective) or effective > 30.0:
            raise InvalidDiscountError("Discount must be between 0 and 30 percent.")
        return effective

    def net_amount(self, gross: float, total_qty: int = 0) -> float:
        gross_val = _validate_monetary_amount(gross)
        effective = self.effective_percent(total_qty)
        return _validate_monetary_amount(gross_val * (1.0 - effective / 100.0))

    def __repr__(self) -> str:
        return (
            f"BulkOrderDiscount(percent={self._percent}, "
            f"min_qty={self.min_qty}, extra={self.extra})"
        )


class Product:
    """Catalog product with validated pricing and encapsulated stock quantity."""

    def __init__(
        self,
        product_id: Optional[int],
        product_code: str,
        name: str,
        category: str,
        unit_price: float,
        stock_qty: int,
    ) -> None:
        if not product_code or not str(product_code).strip():
            raise ValueError("Product code must be non-empty.")
        if not name or not str(name).strip():
            raise ValueError("Product name must be non-empty.")
        price = _validate_unit_price(unit_price)
        stock_qty = _validate_sqlite_int(stock_qty, "Stock quantity", allow_zero=True)

        self.product_id = product_id
        self.product_code = product_code.strip()
        self.name = name.strip()
        self.category = category
        self.unit_price = price
        self._stock_qty = stock_qty

    @property
    def stock_qty(self) -> int:
        """Current available stock quantity (read-only)."""
        return self._stock_qty

    def reduce_stock(self, qty: int) -> None:
        """Decrease stock by qty, raising InsufficientStockError if unavailable."""
        if isinstance(qty, bool) or not isinstance(qty, int) or qty <= 0:
            raise ValueError("Quantity to reduce must be a positive integer.")
        if qty > self._stock_qty:
            raise InsufficientStockError(self.name, self._stock_qty, qty)
        self._stock_qty -= qty

    def __str__(self) -> str:
        return f"{self.product_code} - {self.name} ({self.category}) @ {self.unit_price:.2f} [stock: {self._stock_qty}]"

    def __repr__(self) -> str:
        return (
            f"Product(product_id={self.product_id!r}, product_code={self.product_code!r}, "
            f"name={self.name!r}, category={self.category!r}, "
            f"unit_price={self.unit_price!r}, stock_qty={self._stock_qty!r})"
        )


class Customer:
    """B2B customer entity with basic name and email validation."""

    def __init__(
        self,
        customer_id: Optional[int],
        name: str,
        industry: str,
        city: str,
        email: str,
        created_at: Optional[str] = None,
    ) -> None:
        if not name or not str(name).strip():
            raise ValueError("Customer name must be non-empty.")
        if not email or "@" not in str(email):
            raise ValueError("Customer email must contain '@'.")

        self.customer_id = customer_id
        self.name = name.strip()
        self.industry = industry
        self.city = city
        self.email = email.strip()
        self.created_at = created_at

    def __str__(self) -> str:
        return f"{self.name} ({self.industry}, {self.city}) <{self.email}>"

    def __repr__(self) -> str:
        return (
            f"Customer(customer_id={self.customer_id!r}, name={self.name!r}, "
            f"industry={self.industry!r}, city={self.city!r}, "
            f"email={self.email!r}, created_at={self.created_at!r})"
        )


class OrderItem:
    """Single line item belonging to an order."""

    def __init__(
        self,
        product: Product,
        quantity: int = 1,
        unit_price: Optional[float] = None,
        item_id: Optional[int] = None,
    ) -> None:
        quantity = _validate_sqlite_int(quantity, "Quantity", allow_zero=False)
        price = product.unit_price if unit_price is None else _validate_unit_price(unit_price)

        self.product = product
        self.quantity = quantity
        self.unit_price = price
        self.item_id = item_id

    def line_total(self) -> float:
        """Return rounded line total (quantity * unit_price)."""
        try:
            raw_total = float(self.quantity) * self.unit_price
        except OverflowError as exc:
            raise ValueError("Order amount exceeds supported numeric range.") from exc
        return _validate_monetary_amount(raw_total)

    def __str__(self) -> str:
        return (
            f"{self.product.product_code} x {self.quantity} "
            f"@ {self.unit_price:.2f} = {self.line_total():.2f}"
        )

    def __repr__(self) -> str:
        return (
            f"OrderItem(product={self.product.product_code!r}, quantity={self.quantity!r}, "
            f"unit_price={self.unit_price!r}, item_id={self.item_id!r})"
        )


class Order:
    """Customer order aggregating unique OrderItems and a DiscountPolicy."""

    VALID_STATUSES: tuple[str, ...] = ("Draft", "Submitted", "Approved", "Shipped", "Cancelled")

    def __init__(
        self,
        customer: Customer,
        discount_policy: Optional[DiscountPolicy] = None,
        order_id: Optional[int] = None,
        order_date: Optional[str] = None,
        status: str = "Draft",
        cancel_reason: Optional[str] = None,
    ) -> None:
        if status not in self.VALID_STATUSES:
            raise OrderStateError(
                f"Invalid order status {status!r}. Must be one of {', '.join(self.VALID_STATUSES)}."
            )

        self.customer = customer
        self.discount_policy: DiscountPolicy = (
            discount_policy if discount_policy is not None else StandardDiscount(0.0)
        )
        self.order_id = order_id
        self.order_date = order_date
        self.status = status
        self.cancel_reason = cancel_reason
        self.items: Dict[str, OrderItem] = {}

    def add_item(self, product: Product, qty: int = 1) -> OrderItem:
        """Add a product line item to the order, rejecting duplicate product codes."""
        if product.product_code in self.items:
            raise ValueError(f"Duplicate product {product.product_code} in order")
        item = OrderItem(product, qty)
        self.items[product.product_code] = item
        return item

    def total_qty(self) -> int:
        """Return total unit quantity across all line items."""
        return sum(item.quantity for item in self.items.values())

    def gross(self) -> float:
        """Return rounded gross order total before discount."""
        total = sum(item.line_total() for item in self.items.values())
        return _validate_monetary_amount(total)

    def effective_discount_percent(self) -> float:
        """Return the effective discount percentage for this order's current quantity."""
        return self.discount_policy.effective_percent(self.total_qty())

    def net(self) -> float:
        """Return net order total after applying the configured discount policy."""
        return _validate_monetary_amount(
            self.discount_policy.net_amount(self.gross(), self.total_qty())
        )

    def priority(self) -> str:
        """Classify the order as 'High Value' (net >= 100000) or 'Standard'."""
        return "High Value" if self.net() >= 100000.0 else "Standard"

    def __str__(self) -> str:
        label = f"Order {self.order_id}" if self.order_id is not None else "Order (unsaved)"
        return (
            f"{label} | {self.customer.name} | "
            f"Gross: {self.gross():.2f} | Net: {self.net():.2f} | "
            f"{self.priority()} | {self.status}"
        )

    def __repr__(self) -> str:
        return (
            f"Order(order_id={self.order_id!r}, customer={self.customer.name!r}, "
            f"status={self.status!r}, items={list(self.items.keys())!r})"
        )


@dataclass
class User:
    """Authenticated system user with role-based access control metadata."""

    user_id: Optional[int]
    username: str
    role: str
    password_hash: str
