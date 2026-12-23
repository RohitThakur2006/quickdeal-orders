# QuickDeal Order Manager — ACID, Security & REST Notes (B6, B8 & B9)

## 1. ACID Properties in QuickDeal (B6 — 4 Lines)

1. **Atomicity:** In `ship_order`, reducing `P003` stock and `P001` stock runs inside one transaction; when `P001` lacks stock (`40 < 50`) for order `1008`, SQLite rolls back the entire transaction so `P003` stays at `110` and `P001` stays at `40`.
2. **Consistency:** Constraints (`PRAGMA foreign_keys = ON`, `CHECK (unit_price > 0)`, `CHECK (stock_qty >= 0)`, `CHECK (discount_percent BETWEEN 0 AND 30)`, `UNIQUE`) ensure QuickDeal moves only from one valid database state to another.
3. **Isolation:** While a shipping transaction is uncommitted inside SQLite, no other connection sees half-updated stock quantities until `COMMIT` completes (or `ROLLBACK` restores the prior state).
4. **Durability:** Once `ship_order` commits order `1002` (`P003: 120 → 110`, `P002: 200 → 190`), the updated stock and `Shipped` status are persisted in `quickdeal.db` and survive restarts or crashes.

---

## 2. Hashing vs Encryption (B8 — 3 Lines)

1. **Hashing** is a one-way mathematical transformation (cannot be reversed to recover the original text), whereas **encryption** is two-way and reversible using a secret decryption key.
2. In QuickDeal, **salted hashing (`PBKDF2-HMAC-SHA256` with a unique random 16-byte salt per user)** belongs on `users.password_hash` so passwords can be verified at login without ever being stored or recoverable as plain text.
3. **Encryption** belongs on sensitive data that must later be read back—such as database/backup files at rest (disk encryption) and client-server API traffic in transit (TLS/HTTPS)—if QuickDeal is deployed over a network.

---

## 3. REST API Design Table & REST vs SOAP Note (B9)

If QuickDeal Order Manager were exposed over HTTP as a web API:

| Operation | HTTP Method | Example URL | Typical Success Code |
| --- | --- | --- | --- |
| Create an order | `POST` | `/orders` | `201 Created` |
| Read one order | `GET` | `/orders/1001` | `200 OK` |
| Update order status | `PUT` | `/orders/1001` | `200 OK` |
| Delete a draft order | `DELETE` | `/orders/1001` | `204 No Content` |

### REST (JSON) vs SOAP (XML) — 3 Lines

1. **REST** is a lightweight architectural style that maps resources directly to URLs and standard HTTP verbs (`GET`, `POST`, `PUT`, `DELETE`), exchanging compact, human-readable **JSON** payloads (such as `report.json`).
2. **SOAP** is a strict messaging protocol that wraps every request and response in a verbose **XML** `<Envelope>` defined by formal **WSDL** contracts, typically tunnelling operations over `POST`.
3. REST with JSON is preferred for modern web/mobile APIs and integrations due to lower payload overhead, caching, and easier tooling, while SOAP with XML remains common in legacy enterprise systems requiring built-in WS-Security or strict contract standards.
