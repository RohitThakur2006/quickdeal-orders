# QuickDeal Order Manager — Test Report (B7)

**Test Runner:** `python -m unittest discover -s tests -v` (in-memory SQLite `:memory:` seeded from `schema.sql` + `seed.sql`)  
**Run Summary:** **`Ran 31 tests in 0.523s` — `OK`** (`0` failures, `0` errors)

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
| **IT01** | Full S1–S11 integration test (`N` at S8) | Freshly seeded DB executing S1 through S11 in order | Stock `P003=110`, `P002=190`, `P001=40`; statuses `1002=Shipped`, `1007=Cancelled`, `1008=Submitted`; S8 net `3260500.00`; `report.json`: `orders_counted=6`, `total_net_value=3664050.00`, `High Value=3`, `Standard=3` | Stock `P003=110`, `P002=190`, `P001=40`; statuses `1002=Shipped`, `1007=Cancelled`, `1008=Submitted`; `report.json`: `orders_counted=6`, `total_net_value=3664050.0`, `by_priority={"High Value": 3, "Standard": 3}`, top customers: Apex `3387800.0`, Nova `114750.0`, BrightEdge `85500.0`; `app.log` contains `INFO`, `WARN`, `ERROR` | **Pass** |

## 2. Additional Verification Coverage (B2, B6, B8 & Review Fixes — 20 Extra Unit Tests)

| Test Area | Scenario | Expected | Actual | Result |
| --- | --- | --- | --- | --- |
| **B2 Constraints** | Negative price, duplicate `P001`, invalid `customer_id=99`, `discount_percent=35`, duplicate `(order_id, product_id)` | All 5 fail with SQLite constraint errors | All 5 raised exact `sqlite3.IntegrityError` messages | **Pass** |
| **B6 #2 Transactions** | Accessories `+10%` price raise then `ROLLBACK` | Inside: `880.0 / 3850.0 / 8250.0 / 2750.0`; after: `800.0 / 3500.0 / 7500.0 / 2500.0` | Exact match inside and after rollback | **Pass** |
| **B6 #3 FK Delete Service** | `service.delete_customer(1)` | Friendly `ValueError`, logged | `ValueError: Customer has orders and cannot be deleted.` + audit log | **Pass** |
| **B6 #4 Duplicate Email** | Add customer with `accounts@apex.example` | Exact friendly message, no row added | `"A customer with this email already exists."`; row count unchanged | **Pass** |
| **B6 #5 Double-Ship** | Ship order `1002` a second time | `OrderStateError: Order 1002 is already Shipped.` | `OrderStateError: Order 1002 is already Shipped.` | **Pass** |
| **B8 SQL Injection** | Search customer text `' OR '1'='1` | `[]` (no customers found) | Returned `[]` | **Pass** |
| **B8 Salted Hashes** | Compare `meera` vs `karthik` (`QuickDeal@2026`) | Both verify, reject `wrong123`, distinct hashes | Distinct salts/hashes; both verify `QuickDeal@2026` and reject `wrong123` | **Pass** |
| **B8 RBAC Discount** | `CLERK` `20%` vs `MANAGER` `20%` | `CLERK` denied + `WARN` log; `MANAGER` creates order | `CLERK` denied + `WARN \| Discount 20.00% denied for role CLERK`; `MANAGER` created order | **Pass** |
| **B8 RBAC Cancel** | Cancel an `Approved` order as `CLERK` vs `MANAGER` | `CLERK` denied; `MANAGER` allowed | `CLERK` denied (`[DENIED]`); `MANAGER` succeeded | **Pass** |
| **Bulk Persistence** | Persist bulk order (`5% + 2% = 7%`) and reload via `get()` | Reloaded net equals in-memory (`14880.00`) | Effective `7%` persisted; reloaded `net() = 14880.00` | **Pass** |
| **Bulk Effective Limits** | `CLERK 9%+2%=11%` (qty ≥ 20), `CLERK 9%` (qty 19), `MANAGER 29%+2%=31%` | `CLERK 11%` denied + `WARN`; qty 19 allowed; `31%` raises `InvalidDiscountError` | Exact match on all three boundary cases | **Pass** |
| **Draft Ship Guard** | Call `ship_order_atomic()` on a `Draft` order | Raises `OrderStateError` | `OrderStateError` raised cleanly | **Pass** |
| **Non-Finite Floats** | Pass `nan`, `inf`, `-inf` into models & `prompt_float()` | Rejected cleanly | Rejected across models and `prompt_float()` | **Pass** |
| **Huge SQLite IDs** | Query/delete/ship/cancel with `10**30` ID | No `OverflowError` crash | Handled cleanly (returns `None` / friendly error) | **Pass** |
| **CLI Wording & Order** | Reports (`Total net value` before `Orders counted`, tuple types) & search customer output | Matches assessment brief verbatim | Verified order, `tuple` type, and exact formatting | **Pass** |
| **CLI S10 Loop** | Blank cancel reason entered twice via `handle_cancel_order()` | Re-prompts twice, then cancels `1007` | Printed `"A cancellation reason is required."` twice and cancelled `1007` | **Pass** |
| **CLI Invalid Re-prompt** | Invalid email, negative/zero price, discount `35%` | Re-prompts cleanly without returning to menu | Re-prompted on all three and saved valid inputs | **Pass** |
| **Huge Qty / Stock** | `10**30` stock or order quantity | Raises `ValueError` (no `OverflowError`) | `ValueError` raised across `Product`, `OrderItem`, and `place_order()` | **Pass** |
| **Search Wildcard Escape** | `search_customers("%")` and `search_customers("_")` | Returns `[]` (no wildcard match-all) | Returned `[]` for both | **Pass** |
| **Huge Finite Price Overflow (`1e308`)** | `1e308` / `MAX_UNIT_PRICE + 1` in `Product`, `service.add_product`, `OrderItem`, `StandardDiscount`, `BulkOrderDiscount`, raw-DB-bypass `place_order`, `MAX_UNIT_PRICE * 2000`, CLI re-prompt | Rejected with `ValueError` before DB commit; reports stay finite | Exact `ValueError` raised before `repo.add()`; CLI re-prompted; `get_reports()` stayed finite | **Pass** |

## 3. End-to-End CLI, `queries.sql` & Log Verification (Desktop Copy)

| Check | Command / Artefact | Actual Observed Result | Status |
| --- | --- | --- | --- |
| **CLI S1–S11 + B6** | Fresh `quickdeal.db`, piped `python main.py` (`N` at S8) + B6 #2–#5 | Exited `0`; S8 `Gross 3260500.00 \| Discount 0.00% \| Net 3260500.00` (no `3195290`); S9 rollback `P003 = 110, P001 = 40`; S10 `"A cancellation reason is required."` then `"Order 1007 cancelled."`; `report.json` (`2026-12-29`, `orders_counted: 6`, `total_net_value: 3664050.0`, `High Value: 3`, `Standard: 3`, exact top 3); `app.log` (14 entries incl. `INFO`/`WARN`/`ERROR` and B6 #3/#4/#5 lines) | **Pass** |
| **B3 `queries.sql`** | Fresh `:memory:` SQLite (`schema.sql` + `seed.sql`) | `QUERIES_SQL_VERIFIED_OK`: Q1–Q8 exact; Q2 strictly joins non-cancelled orders (verified `Education` drops when `1005` is cancelled); Q7 `Coimbatore` deleted (`rowcount=1`); Q8 view (`1001`, `1003`) + `CROSS JOIN` Q3 plan switches from automatic covering index to **`SEARCH o USING INDEX idx_orders_customer (customer_id=?)`** | **Pass** |
