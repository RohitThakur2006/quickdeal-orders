# QuickDeal Order Manager — Test Report (B7)

**Test Runner:** `python -m unittest discover -s tests -v` (in-memory SQLite `:memory:` seeded from `schema.sql` + `seed.sql`)  
**Run Summary:** **`Ran 19 tests in 0.748s` — `OK`** (`0` failures, `0` errors)

## 1. Core Unit Tests (`TC01`–`TC10`) & Integration Test (`IT01`)

| Test ID | Scenario | Input | Expected | Actual | Result |
| --- | --- | --- | --- | --- | --- |
| **TC01** | Standard discount | Gross `134,000`, `5%` | `127300.00` | `127300.00` | **Pass** |
| **TC02** | Bulk discount applies | `50,000` with quantity `20` | `49000.00` | `49000.00` | **Pass** |
| **TC03** | Bulk discount does not apply | `50,000` with quantity `19` | `50000.00` | `50000.00` | **Pass** |
| **TC04** | Invalid discount | `35%` | Raises `InvalidDiscountError` | `InvalidDiscountError: Discount must be between 0 and 30 percent.` | **Pass** |
| **TC05** | Reduce stock | Stock `120`, reduce `10` | `110` | `110` | **Pass** |
| **TC06** | Insufficient stock | Stock `40`, reduce `50` | Raises `InsufficientStockError`, stock stays `40` | `InsufficientStockError: Insufficient stock for Laptop Pro 14. Available: 40, Requested: 50`; stock stayed `40` | **Pass** |
| **TC07** | Duplicate item in order | Add `P002` twice | `ValueError: Duplicate product P002 in order` | `ValueError: Duplicate product P002 in order` | **Pass** |
| **TC08** | Rollback on failed shipping | Order with `P003 x 3` and `P001 x 50` | `P003` stays at its original stock | `InsufficientStockError`; `P003=120`, `P001=40`; order remains `Submitted` | **Pass** |
| **TC09** | Foreign key protects customer | Delete customer `1` (`Apex Solutions`) | Delete rejected, customer still present | `sqlite3.IntegrityError: FOREIGN KEY constraint failed`; `Apex Solutions` still present | **Pass** |
| **TC10** | Priority label boundary | Net `99,999.99` and `100,000.00` | `Standard` and `High Value` | `Standard` and `High Value` | **Pass** |
| **IT01** | Full S1–S11 integration test | Freshly seeded DB executing S1 through S11 in order | Stock `P003=110`, `P002=190`, `P001=40`; statuses `1002=Shipped`, `1007=Cancelled`, `1008=Submitted`; `report.json`: `orders_counted=6`, `total_net_value=3664050.00`, `High Value=3`, `Standard=3` | Stock `P003=110`, `P002=190`, `P001=40`; statuses `1002=Shipped`, `1007=Cancelled`, `1008=Submitted`; `report.json`: `orders_counted=6`, `total_net_value=3664050.00`, `by_priority={"High Value": 3, "Standard": 3}`, top customers: Apex `3387800.00`, Nova `114750.00`, BrightEdge `85500.00`; `app.log` contains `INFO`, `WARN`, `ERROR` | **Pass** |

## 2. Additional Verification Coverage (B2, B6, B8 — 8 Extra Unit Tests)

| Test Area | Scenario | Expected | Actual | Result |
| --- | --- | --- | --- | --- |
| **B2 Constraints** | Negative price, duplicate `P001`, invalid `customer_id=99`, `discount_percent=35`, duplicate `(order_id, product_id)` | All 5 fail with SQLite constraint errors | All 5 raised exact `sqlite3.IntegrityError` messages | **Pass** |
| **B6 Transactions** | Accessories `+10%` price raise then `ROLLBACK` | Inside: `880.00 / 3850.00 / 8250.00 / 2750.00`; after: `800.00 / 3500.00 / 7500.00 / 2500.00` | Exact match inside and after rollback | **Pass** |
| **B6 Duplicate Email** | Add customer with `accounts@apex.example` | Friendly rejection, no row added | Friendly `ValueError`; row count unchanged | **Pass** |
| **B6 Double-Ship** | Ship order `1002` a second time | `OrderStateError: Order 1002 is already Shipped.` | `OrderStateError: Order 1002 is already Shipped.` | **Pass** |
| **B8 SQL Injection** | Search customer text `' OR '1'='1` | `[]` (no customers found) | Returned `[]` | **Pass** |
| **B8 Salted Hashes** | Compare `meera` vs `karthik` (`QuickDeal@2026`) | Both verify, reject `wrong123`, distinct hashes | Distinct salts/hashes; both verify `QuickDeal@2026` and reject `wrong123` | **Pass** |
| **B8 RBAC Discount** | `CLERK` `20%` vs `MANAGER` `20%` | `CLERK` denied + `WARN` log; `MANAGER` creates order | `CLERK` denied + `WARN \| Discount 20.00% denied for role CLERK` in `app.log`; `MANAGER` created order `1007` net `52000.00` | **Pass** |
| **B8 RBAC Cancel** | Cancel an `Approved` order as `CLERK` vs `MANAGER` | `CLERK` denied; `MANAGER` allowed | `CLERK` denied (`[DENIED]`); `MANAGER` succeeded | **Pass** |

## 3. End-to-End CLI, OOP & SQL Verification

| Check | Command / Artefact | Actual Observed Result | Status |
| --- | --- | --- | --- |
| **CLI S1–S11** | Piped `python main.py` on freshly seeded DB | Exited `0`; generated `report.json` (`2026-12-23`, `orders_counted: 6`, `total_net_value: 3664050.0`, `High Value: 3`, `Standard: 3`, exact top 3) and `app.log` (11 entries with `INFO`/`WARN`/`ERROR`) | **Pass** |
| **B4 OOP Snippets** | All 6 PDF Python shell checks | `B4_ALL_OK` | **Pass** |
| **B3 `queries.sql`** | Control totals, 5 constraints, Q1–Q7, Q8 view & plans | Counts `3/4/6/6/11`, `66` units, gross `484500.00`; Q1–Q7 exact (Zenith Logistics `Coimbatore` deleted, `rowcount=1`); Q8 High Value (`1001`, `1003`); lookup plan BEFORE `SCAN orders` → AFTER `SEARCH orders USING INDEX idx_orders_customer (customer_id=?)` | **Pass** |
