# QuickDeal Order Manager — Architecture, ER Diagram & SDLC (B1)

## 1. Entity-Relationship (ER) Diagram

All primary keys (`PK`), foreign keys (`FK`), and unique constraints (`UK`) match `schema.sql` with `PRAGMA foreign_keys = ON`.

```mermaid
erDiagram
    customers ||--o{ orders : "places (1:N)"
    orders ||--|{ order_items : "contains (1:N)"
    products ||--o{ order_items : "referenced by (1:N)"
    categories ||--o{ products : "classifies (1:N)"

    customers {
        INTEGER customer_id PK
        TEXT name "NOT NULL"
        TEXT industry
        TEXT city
        TEXT email UK "NOT NULL"
        TEXT created_at "DEFAULT CURRENT_TIMESTAMP"
    }

    categories {
        INTEGER category_id PK
        TEXT category_name UK "NOT NULL"
    }

    products {
        INTEGER product_id PK
        TEXT product_code UK "NOT NULL"
        TEXT name "NOT NULL"
        INTEGER category_id FK "NOT NULL"
        REAL unit_price "NOT NULL, CHECK > 0"
        INTEGER stock_qty "NOT NULL, DEFAULT 0, CHECK >= 0"
    }

    orders {
        INTEGER order_id PK "AUTOINCREMENT from 1001"
        INTEGER customer_id FK "NOT NULL"
        TEXT order_date "NOT NULL"
        TEXT status "NOT NULL, DEFAULT Draft, CHECK 5 values"
        REAL discount_percent "NOT NULL, DEFAULT 0, CHECK 0..30"
        TEXT cancel_reason
    }

    order_items {
        INTEGER item_id PK
        INTEGER order_id FK "NOT NULL, UK(order_id, product_id)"
        INTEGER product_id FK "NOT NULL, UK(order_id, product_id)"
        INTEGER quantity "NOT NULL, CHECK > 0"
        REAL unit_price "NOT NULL"
    }

    users {
        INTEGER user_id PK
        TEXT username UK "NOT NULL"
        TEXT password_hash "NOT NULL (salted PBKDF2-SHA256)"
        TEXT role "NOT NULL, CHECK CLERK|MANAGER"
    }
```

### Cardinality Summary

- **`customers` 1 : N `orders`** — One customer places zero or more orders; each order belongs to exactly one customer.
- **`orders` 1 : N `order_items`** — One order contains one or more line items.
- **`products` 1 : N `order_items`** — One product can appear in zero or more order line items across orders.
- **`categories` 1 : N `products`** — One category groups zero or more products; each product belongs to one category.
- **`orders` M : N `products`** — Resolved via the `order_items` junction table with `UNIQUE (order_id, product_id)` preventing duplicate product lines inside the same order.
- **`users`** — Standalone authentication/RBAC table (`CLERK` or `MANAGER`) storing salted password hashes.

---

## 2. Three-Tier Architecture Diagram

```mermaid
flowchart TD
    subgraph Presentation["Tier 1: Presentation Layer (Frontend)"]
        CLI["main.py<br/>CLI Menu (0–9), Login Loop (3 attempts),<br/>Input Validation, Dict Cart & Set Dedup"]
    end

    subgraph Business["Tier 2: Business Logic Layer (Backend Core)"]
        SVC["service.py — QuickDealService<br/>Auth & RBAC (R7b), Order Workflows,<br/>Atomic Shipping Orchestration, JSON Export, Logging"]
        MOD["models.py — Domain & OOP Model<br/>Product, Customer, OrderItem, Order, User,<br/>DiscountPolicy / StandardDiscount / BulkOrderDiscount,<br/>Custom Exceptions"]
        SVC --> MOD
    end

    subgraph DataAccess["Tier 3: Data Access Layer"]
        REPO["repository.py<br/>Repository (ABC) & SqliteOrderRepository<br/>Parameterized SQL (?), Explicit Transactions"]
    end

    subgraph Database["Database & Persistent Artefacts"]
        DB[("quickdeal.db (SQLite)<br/>6 Tables, v_order_summary View,<br/>FK PRAGMA (idx_orders_customer in Q8b)")]
        LOG["app.log<br/>INFO / WARN / ERROR"]
        JSON["report.json<br/>Menu 9 Export"]
    end

    CLI --> SVC
    SVC --> REPO
    REPO --> DB
    SVC --> LOG
    SVC --> JSON
```

- **Presentation tier (`main.py`):** Handles terminal interaction, menu routing, safe type conversion (`int`/`float` loops), and user-friendly messages. Contains no SQL and no pricing rules.
- **Business logic tier (`service.py`, `models.py`):** Enforces shared rules **R1–R8**, RBAC checks, polymorphic discount policies, stock encapsulation, custom exception handling, and audit logging.
- **Data access tier (`repository.py`):** Implements the abstract `Repository` interface (`add`, `get`, `update`, `delete`) over SQLite using strictly parameterized queries and explicit `COMMIT`/`ROLLBACK` transaction boundaries.
- **Database (`quickdeal.db`):** Stores normalized relational data with integrity constraints and reporting view `v_order_summary`. Index `idx_orders_customer` is intentionally created in `queries.sql` Q8b (not pre-created in `schema.sql` / fresh `quickdeal.db`) so Q8 can demonstrate the before/after `EXPLAIN QUERY PLAN` switch.

---

## 3. SDLC Phase-to-Artefact Table

| SDLC Phase | Artefact Produced in QuickDeal |
| --- | --- |
| **1. Requirements** | `docs/requirements.md` — Scope, `CLERK`/`MANAGER` user roles, FR-1 to FR-10 mapped to shared business rules **R1–R8**, non-functional requirements, and 5-line technology note. |
| **2. Analysis** | `docs/normalisation_and_sql_notes.md` — Step-by-step flat-sheet normalisation (1NF → 2NF → 3NF), DDL/DML/DQL/DCL/TCL classification, and cross-check against Part A shared sample data (`403,550.00`). |
| **3. Design** | `docs/architecture_and_er.md`, `docs/acid_security_rest.md`, and `schema.sql` — ER diagram, three-tier architecture, relational schema with constraints, OOP class design, ACID/security/REST notes. |
| **4. Development** | `schema.sql`, `seed.sql`, `queries.sql`, `models.py`, `repository.py`, `service.py`, `main.py` — Working Python CLI application, SQL scripts, PBKDF2-salted authentication, and `feature/discount-policy` branch merged into `main`. |
| **5. Testing** | `tests/test_quickdeal.py`, `docs/test_report.md`, `docs/debugging_log.md` — Automated `unittest` suite (`TC01`–`TC10`, security/RBAC/constraint checks, `IT01` S1–S11 integration test), observed test report, and debugging log. |
| **6. Deployment** | `README.md`, `.gitignore`, `report.json`, `app.log`, and Git repository (`quickdeal-orders/`, ≥ 8 commits, `feature/discount-policy` → `main`) — Reproducible local setup, run, and verification package. |
| **7. Maintenance** | `app.log` structured audit logging, `idx_orders_customer` performance index + `EXPLAIN QUERY PLAN` check, modular `Repository` ABC enabling future migration from SQLite to PostgreSQL/MySQL, and `docs/acid_security_rest.md` REST API blueprint for web expansion. |
