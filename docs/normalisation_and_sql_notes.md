# QuickDeal Order Manager — Normalisation & SQL Notes (B2 & B3)

## 1. Flat-Sheet Normalisation (1NF → 2NF → 3NF)

### Unnormalised Form (UNF) — Original Flat Sheet

| order | date | customer | city | items (product:qty) | product names | category | price | disc |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1001 | 2026-11-03 | Apex Solutions | Chennai | P001:2, P002:5 | Laptop Pro 14, Wireless Mouse | Computers, Accessories | 65000, 800 | 5 |
| 1002 | 2026-11-05 | BrightEdge Retail | Bengaluru | P003:10, P002:10 | Mechanical Keyboard, Wireless Mouse | Accessories, Accessories | 3500, 800 | 0 |

**Problems:** Multi-valued cells and repeating item groups (`P001:2, P002:5`), mixed entities in one sheet, and update/insert/delete anomalies.

---

### First Normal Form (1NF)

**Rule applied:** Eliminate repeating groups and multi-valued cells so every cell holds a single atomic value (one row per order line).

**Composite candidate key:** `(order_id, product_code)`

| order_id | order_date | customer | city | product_code | qty | product_name | category | unit_price | disc |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1001 | 2026-11-03 | Apex Solutions | Chennai | P001 | 2 | Laptop Pro 14 | Computers | 65000 | 5 |
| 1001 | 2026-11-03 | Apex Solutions | Chennai | P002 | 5 | Wireless Mouse | Accessories | 800 | 5 |
| 1002 | 2026-11-05 | BrightEdge Retail | Bengaluru | P003 | 10 | Mechanical Keyboard | Accessories | 3500 | 0 |
| 1002 | 2026-11-05 | BrightEdge Retail | Bengaluru | P002 | 10 | Wireless Mouse | Accessories | 800 | 0 |

**Remaining problems (partial dependencies):** `order_date`, `customer`, `city`, and `disc` depend only on `order_id`; `product_name`, `category`, and `unit_price` depend only on `product_code`.

---

### Second Normal Form (2NF)

**Rule applied:** Remove partial dependencies so every non-key attribute depends on the **entire** primary key.

- **`orders`** (PK: `order_id`): `(order_id, order_date, customer, city, discount_percent)`
  - `1001 | 2026-11-03 | Apex Solutions | Chennai | 5`
  - `1002 | 2026-11-05 | BrightEdge Retail | Bengaluru | 0`
- **`products`** (PK: `product_code`): `(product_code, product_name, category, unit_price)`
  - `P001 | Laptop Pro 14 | Computers | 65000`
  - `P002 | Wireless Mouse | Accessories | 800`
  - `P003 | Mechanical Keyboard | Accessories | 3500`
- **`order_items`** (Composite key / UNIQUE: `(order_id, product_code)`): `(order_id, product_code, quantity, unit_price)`
  - `1001 | P001 | 2 | 65000`
  - `1001 | P002 | 5 | 800`
  - `1002 | P003 | 10 | 3500`
  - `1002 | P002 | 10 | 800`

*(Note: `unit_price` is intentionally snapshot-copied into `order_items` to preserve historical invoiced prices when catalog prices later change.)*

**Remaining problems (transitive dependencies):** Inside `orders`, `city` depends on `customer` (not directly on `order_id`). Inside `products`, `category` repeats text labels and is better isolated in its own lookup table.

---

### Third Normal Form (3NF) — Final Schema

**Rule applied:** Remove transitive dependencies so every non-key attribute depends solely on its table's primary key.

1. **`customers`** `(customer_id PK, name, industry, city, email UNIQUE, created_at)`
2. **`categories`** `(category_id PK, category_name UNIQUE)`
3. **`products`** `(product_id PK, product_code UNIQUE, name, category_id FK → categories, unit_price CHECK > 0, stock_qty CHECK >= 0)`
4. **`orders`** `(order_id PK starting 1001, customer_id FK → customers, order_date, status CHECK 5 values, discount_percent CHECK 0..30, cancel_reason)`
5. **`order_items`** `(item_id PK, order_id FK → orders, product_id FK → products, quantity CHECK > 0, unit_price, UNIQUE(order_id, product_id))`
6. **`users`** *(application auth/RBAC table)* `(user_id PK, username UNIQUE, password_hash, role CHECK IN ('CLERK','MANAGER'))`

This matches `schema.sql` with `PRAGMA foreign_keys = ON`.

---

## 2. SQL Sub-Language Classification (B2)

| Statement | Category | Purpose |
| --- | --- | --- |
| `CREATE TABLE` | **DDL** (Data Definition Language) | Defines a new table schema and constraints. |
| `INSERT` | **DML** (Data Manipulation Language) | Adds new rows to a table. |
| `ALTER TABLE` | **DDL** | Modifies an existing table structure. |
| `REVOKE` | **DCL** (Data Control Language)* | Removes user/role privileges. |
| `SELECT` | **DQL** (Data Query Language) | Retrieves and filters data from tables/views. |
| `GRANT` | **DCL*** | Grants user/role privileges. |
| `UPDATE` | **DML** | Modifies existing rows in a table. |
| `DELETE` | **DML** | Removes existing rows from a table. |
| `COMMIT` | **TCL** (Transaction Control Language) | Permanently saves the current transaction. |
| `ROLLBACK` | **TCL** | Reverts all changes in the current transaction. |
| `DROP TABLE` | **DDL** | Deletes a table and its data permanently. |

*\*`GRANT` and `REVOKE` are conceptual/theory in SQLite because SQLite is an embedded file database without multi-user server accounts; in client-server RDBMS engines such as MySQL or PostgreSQL they execute directly.*

---

## 3. Index Note (B3 — Q8)

1. The B-tree index `idx_orders_customer` on `orders(customer_id)` lets SQLite jump directly to matching order rows (`SEARCH orders USING INDEX idx_orders_customer (customer_id=?)`) instead of performing a full table scan (`SCAN orders`).
2. Read-heavy queries that filter or join orders by `customer_id` become significantly faster as the `orders` table grows (in `queries.sql` Q8a/Q8c, using `CROSS JOIN orders o ON o.customer_id = c.customer_id` causes SQLite's optimizer to switch directly from an automatic partial covering index to **`SEARCH o USING INDEX idx_orders_customer (customer_id=?)`** even on the 6-row seed table).
3. The trade-off is extra disk storage and slightly slower writes (`INSERT`, `UPDATE` on `customer_id`, `DELETE`), because SQLite must update the index alongside the table on every modification.
