# QuickDeal Order Manager (Part B)

A Python command-line application backed by SQLite implementing **QuickDeal Electronics**' order management, discount policies, atomic inventory shipping, role-based security, audit logging, SQL reporting, JSON export, and automated testing.

## Project Structure

```text
quickdeal-orders/
├── schema.sql                          # DDL: 6 tables, constraints, v_order_summary view
├── seed.sql                            # Shared sample data (Section 2) + salted demo users
├── queries.sql                         # B2 constraint tests + B3 SQL queries Q1–Q8
├── models.py                           # OOP domain model, DiscountPolicy ABC, exceptions
├── repository.py                       # Repository ABC & parameterized SqliteOrderRepository
├── service.py                          # Business rules R1–R8, RBAC, logging, JSON export
├── main.py                             # Interactive CLI menu (0–9) with 3-attempt login
├── tests/
│   └── test_quickdeal.py               # unittest suite (TC01–TC10, security, B6, IT01 S1–S11)
├── docs/
│   ├── requirements.md                 # B1 requirements & 5-line technology note
│   ├── architecture_and_er.md          # B1 ER diagram, 3-tier architecture & SDLC table
│   ├── normalisation_and_sql_notes.md  # B2 1NF→2NF→3NF, SQL categories & B3 index note
│   ├── acid_security_rest.md           # B6 ACID, B8 hashing vs encryption, B9 REST table
│   ├── test_report.md                  # B7 test report table (TC01–TC10 + IT01)
│   └── debugging_log.md                # B7 debugging log (syntax, runtime, logical)
├── report.json                         # Generated JSON report from scenario S11
├── app.log                             # Sample run audit log (ignored by .gitignore; force-added for B9)
├── .gitignore                          # Ignores *.db, app.log, __pycache__/, .venv/
├── DEEPSEEK_SCREENSHOT_INSTRUCTIONS.md # Step-by-step screenshot capture guide (used with DeepSeek)
└── README.md
```

## Prerequisites & Setup

- **Python 3.10+** (verified on Python **3.12.10**).
- **Zero external `pip` dependencies** — uses only the Python standard library (`sqlite3`, `hashlib`, `hmac`, `secrets`, `abc`, `math`, `json`, `logging`, `datetime`, `pathlib`, `unittest`).

```powershell
cd quickdeal-orders
python --version
```

## Authentication & Password Hashing (B8)

Passwords are **never** stored as plain text. Each user's password is stored in `users.password_hash` using `PBKDF2-HMAC-SHA256` with **100,000 iterations** and a **unique random 16-byte salt**:

```text
pbkdf2_sha256$100000$<salt_hex>$<hash_hex>
```

At login, `verify_password(plain, stored)` extracts the salt, re-derives the hash via `hashlib.pbkdf2_hmac('sha256', ...)`, and compares digests in constant time using `hmac.compare_digest`.

| Username | Role | Demo Password | Note |
| --- | --- | --- | --- |
| `meera` | `CLERK` | `QuickDeal@2026` | Max `10%` **effective** discount; cannot cancel `Approved` orders |
| `karthik` | `MANAGER` | `QuickDeal@2026` | Max `30%` **effective** discount; can cancel `Approved` orders |

Because each user receives a different random 16-byte salt, `meera` and `karthik` produce **two visibly distinct `password_hash` values** in `users` despite sharing the same demo password.

To generate a hash for a new user from Python:

```powershell
python -c "from repository import hash_password; print(hash_password('NewStrongPass!'))"
```

## Initialize the Database

`main.py` automatically creates and seeds `quickdeal.db` on first launch if it does not exist. To initialize (or reset) `quickdeal.db` manually:

```powershell
Remove-Item quickdeal.db -ErrorAction SilentlyContinue
python -c "import sqlite3, pathlib; conn=sqlite3.connect('quickdeal.db'); conn.execute('PRAGMA foreign_keys=ON'); conn.executescript(pathlib.Path('schema.sql').read_text(encoding='utf-8')); conn.executescript(pathlib.Path('seed.sql').read_text(encoding='utf-8')); conn.commit(); conn.close(); print('DB initialized.')"
```

Expected seeded counts: **3** categories, **4** customers, **6** products, **6** orders (`1001`–`1006`), **11** order items, **2** users (`meera`, `karthik`).
Control total (non-cancelled orders): **`403550.00`** (`5` orders: `2` High Value, `3` Standard).

## Run the CLI Application

```powershell
python main.py
```

Menu options:

`1 Add customer` | `2 Add product` | `3 Place order` | `4 Ship order` | `5 Cancel order` | `6 View order` | `7 Reports` | `8 Search customer` | `9 Export report (JSON)` | `0 Exit`

- **Effective Discount Policy (R2, R3, R7b):** When `BulkOrderDiscount` applies (total quantity ≥ `20`, `+2%` extra), both persistence (`orders.discount_percent`) and RBAC/range checks evaluate the **effective discount** (`CLERK ≤ 10%`, overall `≤ 30%`). Answer **`N`** at the bulk-discount prompt during scenario **S8** to match the assessment net total (`3260500.00`).
- Follow scenarios **S1–S11** on a freshly seeded database to reproduce the acceptance run (`1007` created & cancelled, `1002` shipped, `1008` atomic rollback on `P001`, and `report.json` exported).

## Run SQL Queries & Constraint Tests

All **B2 constraint tests** (5 failing cases) and **B3 queries (Q1–Q8, `v_order_summary`, `EXPLAIN QUERY PLAN` before/after `idx_orders_customer`)** live in [queries.sql](./queries.sql). Run them via `sqlite3` (if installed) or Python's built-in `sqlite3` module. Step-by-step PowerShell screenshot commands (authored for DeepSeek computer-use evidence capture) are documented in [DEEPSEEK_SCREENSHOT_INSTRUCTIONS.md](./DEEPSEEK_SCREENSHOT_INSTRUCTIONS.md).

## Documentation Index (`docs/`)

- [Requirements & Technology Note (B1)](./docs/requirements.md)
- [ER Diagram, Three-Tier Architecture & SDLC Table (B1)](./docs/architecture_and_er.md)
- [Normalisation (1NF → 2NF → 3NF), SQL Categories & Index Note (B2 & B3)](./docs/normalisation_and_sql_notes.md)
- [ACID, Hashing vs Encryption & REST API Notes (B6, B8 & B9)](./docs/acid_security_rest.md)
- [Test Report (B7)](./docs/test_report.md)
- [Debugging Log (B7)](./docs/debugging_log.md)

## Run Automated Tests (B7)

```powershell
python -m unittest discover -s tests -v
```

Covers `TC01`–`TC10`, B2 constraints, B6 rollback/duplicate/state/FK-delete errors, B8 SQLi/salted-hash/RBAC tests, bulk-discount persistence & effective-limit enforcement, `nan`/`inf` float and huge-ID guards, `Draft`-order ship rejection, and `IT01` (full **S1–S11** integration flow) against an isolated `:memory:` SQLite database.

## Expected `report.json` Output (After S10 / Menu 9)

```json
{
  "generated_on": "2026-12-01",
  "orders_counted": 6,
  "total_net_value": 3664050.00,
  "by_priority": {"High Value": 3, "Standard": 3},
  "top_customers": [
    {"customer": "Apex Solutions", "net_value": 3387800.00},
    {"customer": "Nova Healthcare", "net_value": 114750.00},
    {"customer": "BrightEdge Retail", "net_value": 85500.00}
  ]
}
```

*(Note: `generated_on` reflects the system date when menu option `9` is executed.)*

## Git Workflow & `app.log` Note (B9)

- Minimum **8 meaningful commits** on the repository.
- `.gitignore` excludes `app.log`, `*.db`, `*.sqlite`, `*.sqlite3`, `__pycache__/`, `*.pyc`, `.venv/`, and `.pytest_cache/` (while keeping `report.json` tracked).
- **Sample `app.log` submission note:** `app.log` stays ignored by default in `.gitignore` so routine local CLI runs do not dirty Git history; for the Part B Section 3 deliverable ("and a sample `app.log`"), commit a clean S1–S11 run log explicitly with:

```powershell
git add -f app.log
```

- `BulkOrderDiscount` was developed on branch **`feature/discount-policy`** and merged into **`main`** using `--no-ff`.
- Inspect history:

```powershell
git log --oneline --graph --decorate --all
```
