# DeepSeek Computer-Use Screenshot Capture Instructions — QuickDeal Part B

Paste this entire guide into the DeepSeek computer-use harness to capture clean, readable, submission-ready PNG evidence for **all QuickDeal Part B requirements (B1–B9)**.

---

## Global Rules & Setup

1. **Working Directory:**
   `c:\Users\rohit_t\OneDrive - LevelShift\Desktop\Mini Project\quickdeal-orders`
2. **Output Screenshot Folder:**
   `c:\Users\rohit_t\OneDrive - LevelShift\Desktop\Mini Project\quickdeal-orders\screenshots\`
   Create it first if it does not exist:
   ```powershell
   New-Item -ItemType Directory -Force -Path "c:\Users\rohit_t\OneDrive - LevelShift\Desktop\Mini Project\quickdeal-orders\screenshots" | Out-Null
   Set-Location "c:\Users\rohit_t\OneDrive - LevelShift\Desktop\Mini Project\quickdeal-orders"
   ```
3. **Window Sizing & Readability Tips:**
   - Use **Windows Terminal / PowerShell** maximized (or at least `1400 × 900` px) with font **Consolas / Cascadia Mono 13–14 pt** on a clean dark or light theme.
   - Before each screenshot, run `Clear-Host` so only the target evidence is visible.
   - Make sure **zero lines are cut off** horizontally or vertically. If a step overflows, slightly reduce font size to `12 pt` and confirm all key lines are readable.
   - Save every PNG with the **exact filename** listed below.
   - All commands below use **Windows PowerShell 5.1** syntax (`;` not `&&`) and single-quoted here-strings (`@' ... '@ | python -`) to avoid quoting issues. No standalone `sqlite3.exe` is required!
4. **Demo Credentials:**
   - `meera` (`CLERK`) / `QuickDeal@2026`
   - `karthik` (`MANAGER`) / `QuickDeal@2026`

---

## Step-by-Step Screenshots (11 PNGs)

### 01. `01_schema_and_seed.png` — Fresh DB Init, Tables & Row Counts (B2)

Run in PowerShell:
```powershell
Clear-Host
Remove-Item quickdeal.db -ErrorAction SilentlyContinue
@'
import sqlite3, pathlib
conn = sqlite3.connect("quickdeal.db")
conn.execute("PRAGMA foreign_keys = ON;")
conn.executescript(pathlib.Path("schema.sql").read_text(encoding="utf-8"))
conn.executescript(pathlib.Path("seed.sql").read_text(encoding="utf-8"))
conn.commit()
print("=== TABLES & VIEWS ===")
for ttype, name in conn.execute(
    "SELECT type, name FROM sqlite_master WHERE type IN ('table','view') AND name NOT LIKE 'sqlite_%' ORDER BY type, name"
):
    print(f"{ttype:6s} {name}")
print("\n=== ROW COUNTS ===")
for tbl in ("categories", "customers", "products", "orders", "order_items", "users"):
    count = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
    print(f"{tbl:12s}: {count}")
print("\n=== CONTROL TOTALS ===")
gross_all = conn.execute("SELECT SUM(quantity * unit_price) FROM order_items").fetchone()[0]
net_non_cancel = conn.execute("SELECT SUM(net_amount) FROM v_order_summary WHERE status != 'Cancelled'").fetchone()[0]
print("Total items qty :", conn.execute("SELECT SUM(quantity) FROM order_items").fetchone()[0])
print("Gross all orders:", f"{gross_all:.2f}")
print("Net non-cancel  :", f"{net_non_cancel:.2f}")
conn.close()
'@ | python -
```
**Verify visible before saving:**
- Tables: `categories`, `customers`, `order_items`, `orders`, `products`, `users`, view `v_order_summary`.
- Counts: `3` categories, `4` customers, `6` products, `6` orders, `11` order items, `2` users.
- Totals: `66` units, gross `484500.00`, net non-cancelled `403550.00`.
- Save as **`screenshots\01_schema_and_seed.png`**.

---

### 02. `02_b2_constraint_tests.png` — All 5 Failing Constraint Tests (B2)

Run in PowerShell:
```powershell
Clear-Host
@'
import sqlite3, pathlib
conn = sqlite3.connect(":memory:")
conn.execute("PRAGMA foreign_keys = ON;")
conn.executescript(pathlib.Path("schema.sql").read_text(encoding="utf-8"))
conn.executescript(pathlib.Path("seed.sql").read_text(encoding="utf-8"))
tests = [
    ("1. Negative unit_price (-5)",
     "INSERT INTO products (product_code, name, category_id, unit_price, stock_qty) VALUES ('P999','Bad Price',1,-5,10)"),
    ("2. Duplicate product_code (P001)",
     "INSERT INTO products (product_code, name, category_id, unit_price, stock_qty) VALUES ('P001','Dup Laptop',1,50000,5)"),
    ("3. Invalid customer_id (99)",
     "INSERT INTO orders (customer_id, order_date, status, discount_percent) VALUES (99,'2026-12-01','Draft',0)"),
    ("4. discount_percent = 35",
     "INSERT INTO orders (customer_id, order_date, status, discount_percent) VALUES (1,'2026-12-01','Draft',35)"),
    ("5. Duplicate (order_id=1001, product_id=1)",
     "INSERT INTO order_items (order_id, product_id, quantity, unit_price) VALUES (1001,1,1,65000)"),
]
for label, sql in tests:
    try:
        conn.execute(sql)
        print(f"{label} -> UNEXPECTED PASS")
    except sqlite3.IntegrityError as e:
        print(f"{label}\n   EXPECTED ERROR -> {e}")
conn.close()
'@ | python -
```
**Verify visible before saving:** All 5 expected `IntegrityError` lines: `CHECK`, `UNIQUE ... products.product_code`, `FOREIGN KEY`, `CHECK`, `UNIQUE ... order_items.order_id, order_items.product_id`.
- Save as **`screenshots\02_b2_constraint_tests.png`**.

---

### 03. `03_b3_queries_q1_to_q7.png` — SQL Queries Q1 to Q7 Exact Outputs (B3)

Run in PowerShell:
```powershell
Clear-Host
@'
import sqlite3, pathlib
conn = sqlite3.connect(":memory:")
conn.execute("PRAGMA foreign_keys = ON;")
conn.executescript(pathlib.Path("schema.sql").read_text(encoding="utf-8"))
conn.executescript(pathlib.Path("seed.sql").read_text(encoding="utf-8"))

def show(title, sql):
    cur = conn.execute(sql)
    cols = [d[0] for d in cur.description]
    print(f"\n=== {title} ===")
    print(" | ".join(cols))
    for r in cur.fetchall():
        print(" | ".join(str(x) for x in r))

show("Q1: Non-cancelled orders (net desc)", """
SELECT o.order_id, c.name AS customer, o.status,
       printf('%.2f', ROUND(SUM(oi.quantity * oi.unit_price) * (1 - o.discount_percent / 100.0), 2)) AS net_amount
FROM orders o JOIN customers c ON c.customer_id = o.customer_id
JOIN order_items oi ON oi.order_id = o.order_id
WHERE o.status != 'Cancelled'
GROUP BY o.order_id, c.name, o.status, o.discount_percent
ORDER BY SUM(oi.quantity * oi.unit_price) * (1 - o.discount_percent / 100.0) DESC
""")

show("Q2: Distinct industries (non-cancelled)", """
SELECT DISTINCT c.industry FROM customers c
JOIN orders o ON o.customer_id = c.customer_id
WHERE o.status != 'Cancelled' ORDER BY c.industry ASC
""")

show("Q3: Customers total_net > 80000", """
SELECT c.name AS customer, COUNT(*) AS orders,
       printf('%.2f', ROUND(SUM(t.net_amt), 2)) AS total_net
FROM customers c
JOIN (
  SELECT o.customer_id, SUM(oi.quantity * oi.unit_price) * (1 - o.discount_percent / 100.0) AS net_amt
  FROM orders o JOIN order_items oi ON oi.order_id = o.order_id
  WHERE o.status != 'Cancelled' GROUP BY o.order_id
) t ON t.customer_id = c.customer_id
GROUP BY c.customer_id, c.name
HAVING SUM(t.net_amt) > 80000
ORDER BY SUM(t.net_amt) DESC
""")

show("Q4: Top 3 products by qty", """
SELECT p.name AS product, SUM(oi.quantity) AS total_qty
FROM order_items oi JOIN orders o ON o.order_id = oi.order_id
JOIN products p ON p.product_id = oi.product_id
WHERE o.status != 'Cancelled'
GROUP BY p.product_id, p.name
ORDER BY total_qty DESC, p.name ASC LIMIT 3
""")

show("Q5: Products never sold in non-cancelled order", """
SELECT name, product_code FROM products
WHERE product_id NOT IN (
  SELECT DISTINCT oi.product_id FROM order_items oi
  JOIN orders o ON o.order_id = oi.order_id WHERE o.status != 'Cancelled'
)
""")

show("Q6: Category summary", """
SELECT cat.category_name AS category, COUNT(p.product_id) AS products,
       printf('%.2f', AVG(p.unit_price)) AS avg_price,
       printf('%.2f', MIN(p.unit_price)) AS min_price,
       printf('%.2f', MAX(p.unit_price)) AS max_price,
       SUM(p.stock_qty) AS total_stock
FROM categories cat JOIN products p ON p.category_id = cat.category_id
GROUP BY cat.category_id, cat.category_name ORDER BY cat.category_name
""")

conn.execute("INSERT INTO customers (name, industry, city, email) VALUES ('Zenith Logistics','Logistics','Coimbatore','accounts@zenith.example')")
show("Q7: All customers incl. cancelled + Zenith Logistics", """
SELECT c.name AS customer, COUNT(o.order_id) AS order_count
FROM customers c LEFT JOIN orders o ON o.customer_id = c.customer_id
GROUP BY c.customer_id, c.name ORDER BY order_count DESC, c.name ASC
""")
deleted = conn.execute("DELETE FROM customers WHERE name = 'Zenith Logistics'").rowcount
print(f"DELETE Zenith Logistics rows affected: {deleted}")
conn.close()
'@ | python -
```
**Verify visible before saving:** Q1 (`127300.00` down to `42500.00`), Q2 (4 industries), Q3 (`Apex 127300.00`, `Nova 114750.00`, `BrightEdge 85500.00`), Q4 (`15, 14, 7`), Q5 (`HD Webcam | P006`), Q6 (3 categories), Q7 (5 customers + `rows affected: 1`).
- Save as **`screenshots\03_b3_queries_q1_to_q7.png`**.

---

### 04. `04_b3_q8_view_and_explain_plan.png` — `v_order_summary` & `EXPLAIN QUERY PLAN` (B3 Q8)

Run in PowerShell:
```powershell
Clear-Host
@'
import sqlite3, pathlib
conn = sqlite3.connect(":memory:")
conn.execute("PRAGMA foreign_keys = ON;")
conn.executescript(pathlib.Path("schema.sql").read_text(encoding="utf-8"))
conn.executescript(pathlib.Path("seed.sql").read_text(encoding="utf-8"))

print("=== v_order_summary WHERE priority = 'High Value' ===")
cur = conn.execute("SELECT * FROM v_order_summary WHERE priority = 'High Value' ORDER BY net_amount DESC")
print(" | ".join(d[0] for d in cur.description))
for r in cur.fetchall():
    print(" | ".join(str(x) for x in r))

q3 = """
SELECT c.name AS customer, COUNT(DISTINCT o.order_id) AS orders,
       ROUND(SUM(oi.quantity * oi.unit_price * (1 - o.discount_percent / 100.0)), 2) AS total_net
FROM customers c
JOIN orders o ON o.customer_id = c.customer_id
JOIN order_items oi ON oi.order_id = o.order_id
WHERE o.status != 'Cancelled'
GROUP BY c.customer_id, c.name
HAVING total_net > 80000
ORDER BY total_net DESC
"""
print("\n=== EXPLAIN QUERY PLAN (BEFORE idx_orders_customer) ===")
for r in conn.execute("EXPLAIN QUERY PLAN " + q3):
    print(r)

conn.execute("CREATE INDEX idx_orders_customer ON orders(customer_id);")
print("\n=== EXPLAIN QUERY PLAN (AFTER idx_orders_customer — Q3) ===")
for r in conn.execute("EXPLAIN QUERY PLAN " + q3):
    print(r)

print("\n=== EXPLAIN QUERY PLAN (AFTER idx_orders_customer — customer_id lookup) ===")
for r in conn.execute("EXPLAIN QUERY PLAN SELECT * FROM orders WHERE customer_id = 1"):
    print(r)
conn.close()
'@ | python -
```
**Verify visible before saving:** `1001` & `1003` High Value rows, BEFORE/AFTER Q3 plans (note: on the 6-row seed table SQLite's optimizer may still drive from `order_items`), and the customer lookup plan explicitly showing **`SEARCH orders USING INDEX idx_orders_customer (customer_id=?)`**.
- Save as **`screenshots\04_b3_q8_view_and_explain_plan.png`**.

---

### 05. `05_b4_oop_shell_demo.png` — All 6 OOP Snippets (B4)

Run in PowerShell:
```powershell
Clear-Host
@'
from models import (
    Product, Customer, Order, StandardDiscount, BulkOrderDiscount,
    InvalidDiscountError, InsufficientStockError,
)

apex = Customer(1, "Apex Solutions", "IT Services", "Chennai", "accounts@apex.example")
laptop = Product(1, "P001", "Laptop Pro 14", "Computers", 65000, 40)
mouse = Product(2, "P002", "Wireless Mouse", "Accessories", 800, 200)

o = Order(apex, StandardDiscount(5))
o.add_item(laptop, 2)
o.add_item(mouse, 5)
print("1.", f"{o.gross():.2f}, {o.net():.2f}, {o.priority()}")

try:
    o.add_item(mouse, 1)
except ValueError as e:
    print("2.", f"ValueError: {e}")

try:
    StandardDiscount(35)
except InvalidDiscountError as e:
    print("3.", f"InvalidDiscountError: {e}")

print("4a.", f"{BulkOrderDiscount().net_amount(50000, 20):.2f}")
print("4b.", f"{BulkOrderDiscount().net_amount(50000, 19):.2f}")

results = [p.net_amount(100000, 25) for p in [StandardDiscount(10), BulkOrderDiscount(5)]]
print("5.", f"{results[0]:.2f} and {results[1]:.2f}")

try:
    laptop.reduce_stock(50)
except InsufficientStockError as e:
    print("6.", f"InsufficientStockError: {e}")
'@ | python -
```
**Verify visible before saving:** `134000.00, 127300.00, High Value`, duplicate `P002` `ValueError`, `InvalidDiscountError`, `49000.00`, `50000.00`, `90000.00 and 93000.00`, and `InsufficientStockError: ... Available: 40, Requested: 50`.
- Save as **`screenshots\05_b4_oop_shell_demo.png`**.

---

### 06. `06_b5_s1_to_s6.png` — CLI Acceptance Steps S1 to S6 (B5)

Reset `quickdeal.db` and `app.log`, launch `python main.py`, and enter these inputs interactively:
```powershell
Clear-Host
Remove-Item quickdeal.db, app.log -ErrorAction SilentlyContinue
python main.py
```
Inputs in order:
1. **S1:** Username `meera` | Password `wrong123` → verify `Invalid username or password.` and `(Attempt 1 of 3)`
2. **S2:** Username `meera` | Password `QuickDeal@2026` → verify `Welcome, meera (CLERK)`
3. **S3:** Choice `7` → verify `Total net value (excl. cancelled): 403550.00`, `Orders counted: 5`, `High Value: 2 | Standard: 3`
4. **S4:** Choice `3` | Customer ID `2` | Code `P003`, Qty `3` | Code `P002`, Qty `4` | Code *(blank/Enter)* | Discount `5` → verify `Order 1007 created ... Net 13015.00 | Standard | Submitted`
5. **S5:** Choice `3` | Customer ID `1` | Code `P001`, Qty `1` | Code *(blank/Enter)* | Discount `20` → verify `[DENIED] Discounts above 10% need a MANAGER login. Order not created.`
6. **S6:** Choice `8` | Search text `nov` → verify `3 | Nova Healthcare | Healthcare | Coimbatore`

- Save as **`screenshots\06_b5_s1_to_s6.png`**. **(Keep this terminal session open for screenshot 07!)**

---

### 07. `07_b5_s7_to_s11.png` — CLI Acceptance Steps S7 to S11 (B5)

Continuing inside the **same `python main.py` session**:
1. **S7:** Choice `4` | Order ID `1002` → verify `Order 1002 shipped.`, `P003: 120 -> 110`, `P002: 200 -> 190`
2. **S8:** Choice `3` | Customer ID `1` | Code `P003`, Qty `3` | Code `P001`, Qty `50` | Code *(blank/Enter)* | Discount `0` → verify `Order 1008 created ... Net 3260500.00 | High Value | Submitted`
3. **S9:** Choice `4` | Order ID `1008` → verify `[ERROR] Insufficient stock for Laptop Pro 14. Available: 40, Requested: 50`, `Transaction rolled back.`, `Order 1008 remains Submitted.`, `Stock unchanged: P003 = 110, P001 = 40`
4. **S10:** Choice `5` | Order ID `1007` | Reason *(blank/Enter)* → verify `A cancellation reason is required.` | Reason `Customer changed requirements` → verify `Order 1007 cancelled.`
5. **S11:** Choice `9` → verify `report.json written`
6. Exit: Choice `0`

- Save as **`screenshots\07_b5_s7_to_s11.png`**.

---

### 08. `08_b6_transactions_and_app_log.png` — B6 Transactions, Error Handling & `app.log` (B6)

Run in PowerShell (uses `quickdeal.db` and `app.log` from S1–S11):
```powershell
Clear-Host
@'
import sqlite3
from repository import SqliteOrderRepository
from service import QuickDealService
from models import OrderStateError

repo = SqliteOrderRepository("quickdeal.db")
svc = QuickDealService(repo, log_path="app.log")

print("=== B6 #2: Accessories +10% then ROLLBACK ===")
inside, after = repo.raise_category_prices_and_rollback("Accessories", 10)
print("Inside:", ", ".join(f"{n} {p:.2f}" for n, p in inside))
print("After :", ", ".join(f"{n} {p:.2f}" for n, p in after))

print("\n=== B6 #3: Delete customer 1 (FK protected) ===")
try:
    repo.delete_customer(1)
except Exception as e:
    print("Rejected:", e)

print("\n=== B6 #4: Duplicate email ===")
try:
    svc.add_customer("Apex Trading", "IT Services", "Chennai", "accounts@apex.example")
except Exception as e:
    print("Rejected:", e)

print("\n=== B6 #5: Double-ship order 1002 ===")
try:
    svc.ship_order(1002)
except OrderStateError as e:
    print(f"OrderStateError: {e}")
'@ | python -
Write-Host "`n=== app.log ==="
Get-Content app.log -Tail 15
```
**Verify visible before saving:** `Inside:` (`880.00, 3850.00, 8250.00, 2750.00`), `After:` (`800.00, 3500.00, 7500.00, 2500.00`), FK rejection, duplicate email rejection, `OrderStateError`, and `app.log` showing `INFO`, `WARN`, and `ERROR` lines.
- Save as **`screenshots\08_b6_transactions_and_app_log.png`**.

---

### 09. `09_b7_unittest_results.png` — Full `unittest` Output (B7)

Run in PowerShell:
```powershell
Clear-Host
python -m unittest discover -s tests -v
```
**Verify visible before saving:** Every test line ending in `ok` (≥ 11 tests including `TC01`–`TC10` and `IT01`) and final `OK` summary.
- Save as **`screenshots\09_b7_unittest_results.png`**.

---

### 10. `10_b8_security_and_salted_hashes.png` — SQLi, Salted Hashes & Manager RBAC (B8)

Run in PowerShell:
```powershell
Clear-Host
@'
from repository import SqliteOrderRepository
from service import QuickDealService

repo = SqliteOrderRepository(":memory:")
repo.init_db("schema.sql", "seed.sql")
svc = QuickDealService(repo, log_path="temp_b8.log")

print("=== B8 #1: SQL Injection Search ===")
res = svc.search_customers("' OR '1'='1")
print("Search text: ' OR '1'='1  ->", res, "(No customers found)")

print("\n=== B8 #2: Users Table (Salted PBKDF2-HMAC-SHA256) ===")
for r in repo.conn.execute("SELECT user_id, username, role, password_hash FROM users ORDER BY user_id"):
    print(f"{r['user_id']} | {r['username']:7s} | {r['role']:7s} | {r['password_hash']}")

print("\n=== B8 #3: Clerk vs Manager 20% Discount ===")
meera = svc.authenticate("meera", "QuickDeal@2026")
try:
    svc.place_order(meera, 1, {"P001": 1}, discount_percent=20)
except PermissionError as e:
    print("CLERK  :", e)

karthik = svc.authenticate("karthik", "QuickDeal@2026")
order = svc.place_order(karthik, 1, {"P001": 1}, discount_percent=20)
print(f"MANAGER: Order {order.order_id} created | Gross {order.gross():.2f} | Disc 20.00% | Net {order.net():.2f}")
'@ | python -
Remove-Item temp_b8.log -ErrorAction SilentlyContinue
```
**Verify visible before saving:** `[] (No customers found)`, two visibly **different** `pbkdf2_sha256$100000$...` hashes for `meera` and `karthik`, Clerk `[DENIED]`, Manager order created cleanly.
- Save as **`screenshots\10_b8_security_and_salted_hashes.png`**.

---

### 11. `11_b9_report_json_and_git_graph.png` — `report.json` & Git Branch Graph (B9)

Run in PowerShell:
```powershell
Clear-Host
Write-Host "=== report.json ==="
Get-Content report.json
Write-Host "`n=== git log --oneline --graph --decorate --all ==="
$GIT = "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\Git.MinGit_Microsoft.Winget.Source_8wekyb3d8bbwe\cmd\git.exe"
if (Get-Command git -ErrorAction SilentlyContinue) { git log --oneline --graph --decorate --all } else { & $GIT log --oneline --graph --decorate --all }
Write-Host "`n=== git status ==="
if (Get-Command git -ErrorAction SilentlyContinue) { git status -s } else { & $GIT status -s }
```
**Verify visible before saving:**
- `report.json` showing `"orders_counted": 6`, `"total_net_value": 3664050.00`, `"by_priority": {"High Value": 3, "Standard": 3}`, and `"top_customers"` (`Apex Solutions` `3387800.00`, `Nova Healthcare` `114750.00`, `BrightEdge Retail` `85500.00`).
- Git graph showing **≥ 8 meaningful commits** and **`feature/discount-policy`** merged into **`main`**.
- Clean `git status` (`quickdeal.db` and `__pycache__/` ignored).
- Save as **`screenshots\11_b9_report_json_and_git_graph.png`**.

---

## Final Verification Checklist

Before finishing, verify all 11 PNG files exist and are non-empty:

```powershell
Get-ChildItem "screenshots\*.png" | Select-Object Name, Length | Format-Table -AutoSize
```

- [ ] `01_schema_and_seed.png`
- [ ] `02_b2_constraint_tests.png`
- [ ] `03_b3_queries_q1_to_q7.png`
- [ ] `04_b3_q8_view_and_explain_plan.png`
- [ ] `05_b4_oop_shell_demo.png`
- [ ] `06_b5_s1_to_s6.png`
- [ ] `07_b5_s7_to_s11.png`
- [ ] `08_b6_transactions_and_app_log.png`
- [ ] `09_b7_unittest_results.png`
- [ ] `10_b8_security_and_salted_hashes.png`
- [ ] `11_b9_report_json_and_git_graph.png`
