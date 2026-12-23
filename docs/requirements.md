# QuickDeal Order Manager — Requirements (B1)

## 1. Scope

**QuickDeal Order Manager** is a Python command-line application backed by an embedded SQLite relational database for **QuickDeal Electronics**, a mid-size distributor of laptops, displays, and accessories. It replaces ad-hoc spreadsheets with structured order capture, discount enforcement, atomic stock deduction on shipment, audit logging, SQL reporting, and JSON export.

- **In scope:** Authentication and role-based access control (RBAC), customer and product catalog management, multi-line order creation and lifecycle tracking, atomic shipping with inventory deduction, order cancellation with mandatory reason, SQLite-backed reporting (CLI and JSON), and automated testing.
- **Out of scope:** Web/mobile UI, external payment gateways, multi-warehouse inventory, and Part A Salesforce org automation (Approval Processes for High Value orders under rule **R7a** apply to Part A only).

---

## 2. Users & Roles

| Username | Role | Responsibilities & Permissions |
| --- | --- | --- |
| `meera` | `CLERK` | Log in; add/search customers and products; place orders with discount **0%–10%**; ship orders; view orders/reports; export `report.json`; cancel non-`Shipped`, non-`Approved` orders with a reason. Denied discounts **> 10%** (**R7b**) and cancelling `Approved` orders. |
| `karthik` | `MANAGER` | All `CLERK` capabilities, plus applying discounts **> 10% up to 30%** (**R3**, **R7b**) and cancelling orders whose status is `Approved`. |

---

## 3. Functional Requirements (Mapped to Shared Business Rules R1–R8)

| ID | Rule | Requirement |
| --- | --- | --- |
| **FR-1** | R1 | Manage customers and products with unique email and product code; each order belongs to exactly one customer, contains one or more items, and allows each product to appear only once per order (`UNIQUE (order_id, product_id)` and cart duplicate check). |
| **FR-2** | R2 | Compute `gross = SUM(quantity × unit_price)` and `net = gross × (1 − discount_percent / 100)`, treating a blank discount as `0%`. |
| **FR-3** | R3 | Enforce discount bounds strictly within **0% to 30%** at both the database (`CHECK`) and application (`InvalidDiscountError`) layers. |
| **FR-4** | R4 | Label orders with `net >= 100,000.00` INR as **`High Value`** and all lower orders as **`Standard`** (in OOP models and `v_order_summary`). |
| **FR-5** | R5 | Track order status across `Draft`, `Submitted`, `Approved`, `Shipped`, and `Cancelled`. Require a non-blank `cancel_reason` whenever cancelling an order, and reject cancelling `Shipped` orders. |
| **FR-6** | R6 | Reduce product `stock_qty` only when transitioning an order to `Shipped`. Execute shipping as one atomic database transaction: if any line item lacks stock, roll back all updates so no stock changes occur for that order. |
| **FR-7** | R7b | Authenticate users against salted password hashes and enforce RBAC: only `MANAGER` may apply a discount above `10%` or cancel an `Approved` order; log denied attempts as `WARN` in `app.log`. |
| **FR-8** | R8 | Exclude `Cancelled` orders from revenue totals (`total_net_value`), priority counts, and top-customer aggregations in CLI reports, SQL queries (Q1–Q5), and `report.json` export. |
| **FR-9** | — | Provide safe, menu-driven CLI CRUD and search operations (`1`–`9`, `0` Exit) with loop-validated numeric/text input and parameterized SQL queries. |
| **FR-10** | — | Export a JSON summary snapshot (`report.json`) with generation date, order count, total net value, priority breakdown, and top customers. |

---

## 4. Non-Functional Requirements

| Category | Requirement |
| --- | --- |
| **Reliability** | All shipping updates execute inside a single ACID SQLite transaction (`COMMIT` on full success, `ROLLBACK` on any failure). Database constraints (`PRAGMA foreign_keys = ON`, `CHECK`, `UNIQUE`, `NOT NULL`) prevent corrupted state. Expected errors are caught with `try/except`, printed clearly, and logged (`INFO`/`WARN`/`ERROR`) to `app.log`. |
| **Security** | 100% of user-driven SQL uses parameterized `?` placeholders to block SQL injection. Passwords are stored exclusively as salted `PBKDF2-HMAC-SHA256` hashes (100,000 iterations, unique 16-byte random salt per user) and verified with constant-time comparison (`hmac.compare_digest`). RBAC guards privileged operations (`discount > 10%`, cancelling `Approved` orders). |
| **Performance** | Interactive CLI operations and SQL reporting complete in milliseconds on local SQLite storage. Adding index `idx_orders_customer` on `orders(customer_id)` eliminates full table scans during customer-order joins and aggregations. |

---

## 5. Technology Note

1. We chose **Python 3** with built-in **SQLite** (`sqlite3`) because it requires zero external packages, runs identically across laptops, and supports full relational constraints, ACID transactions, and OOP cleanly.
2. **Compiled languages** (such as C, C++, or Java bytecode ahead of AOT/JIT execution) translate source code into machine code before running for maximum raw speed, while **interpreted languages** (such as Python) execute code at runtime through an interpreter/VM for faster development and simpler debugging.
3. In QuickDeal, Python's interpreter parses `main.py`, `service.py`, `models.py`, and `repository.py` directly at launch with no separate build or compilation step.
4. The **frontend (presentation layer)** sits in `main.py`, rendering the text menu, prompting for user input, validating types, and formatting console output.
5. The **backend** spans `service.py` and `models.py` (business logic, RBAC, pricing, logging), `repository.py` (data-access layer), and `quickdeal.db` (persistent SQLite database engine).
