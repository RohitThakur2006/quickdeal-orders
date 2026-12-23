-- QuickDeal Order Manager — Seed Data (Part B2 / B8)
-- Always enable foreign key enforcement.
PRAGMA foreign_keys = ON;

-- 1. Categories (1..3)
INSERT INTO categories (category_id, category_name) VALUES
    (1, 'Computers'),
    (2, 'Accessories'),
    (3, 'Displays');

-- 2. Customers (1..4)
INSERT INTO customers (customer_id, name, industry, city, email) VALUES
    (1, 'Apex Solutions',    'IT Services', 'Chennai',    'accounts@apex.example'),
    (2, 'BrightEdge Retail', 'Retail',      'Bengaluru',  'accounts@brightedge.example'),
    (3, 'Nova Healthcare',   'Healthcare',  'Coimbatore', 'accounts@novahealth.example'),
    (4, 'Orion Education',   'Education',   'Hyderabad',  'accounts@orion-edu.example');

-- 3. Products (1..6) — opening stock balances (not decremented for historical seeded Shipped orders)
INSERT INTO products (product_id, product_code, name, category_id, unit_price, stock_qty) VALUES
    (1, 'P001', 'Laptop Pro 14',       1, 65000.00,  40),
    (2, 'P002', 'Wireless Mouse',      2,   800.00, 200),
    (3, 'P003', 'Mechanical Keyboard', 2,  3500.00, 120),
    (4, 'P004', 'Monitor 27 inch',     3, 18000.00,  60),
    (5, 'P005', 'USB-C Dock',          2,  7500.00,  80),
    (6, 'P006', 'HD Webcam',           2,  2500.00,  90);

-- 4. Orders (1001..1006)
INSERT INTO orders (order_id, customer_id, order_date, status, discount_percent, cancel_reason) VALUES
    (1001, 1, '2026-11-03', 'Shipped',   5,  NULL),
    (1002, 2, '2026-11-05', 'Submitted', 0,  NULL),
    (1003, 3, '2026-11-10', 'Shipped',   10, NULL),
    (1004, 1, '2026-11-12', 'Cancelled', 0,  'Customer postponed purchase'),
    (1005, 4, '2026-11-15', 'Submitted', 5,  NULL),
    (1006, 2, '2026-11-18', 'Shipped',   15, NULL);

-- 5. Order items (11 rows)
INSERT INTO order_items (order_id, product_id, quantity, unit_price) VALUES
    (1001, 1,  2, 65000.00),
    (1001, 2,  5,   800.00),
    (1002, 3, 10,  3500.00),
    (1002, 2, 10,   800.00),
    (1003, 4,  5, 18000.00),
    (1003, 5,  5,  7500.00),
    (1004, 6, 20,  2500.00),
    (1005, 1,  1, 65000.00),
    (1005, 5,  2,  7500.00),
    (1006, 4,  2, 18000.00),
    (1006, 3,  4,  3500.00);

-- 6. Users (PBKDF2-HMAC-SHA256, 100000 iterations, unique 16-byte random salt per user)
-- Format: pbkdf2_sha256$<iterations>$<salt_hex>$<hash_hex>
-- Demo password for both accounts: QuickDeal@2026
INSERT INTO users (username, password_hash, role) VALUES
    ('meera',   'pbkdf2_sha256$100000$460f006139b32c1c3e9ada911a80028b$dca812c5d36683ba889250f1f80b6a9fcc9cd724f5aea0bef5aed605627c3b58', 'CLERK'),
    ('karthik', 'pbkdf2_sha256$100000$6fc1cf32f4d0b83aca1e7d524a235576$23c4cb18ca635b0e436016f137d341646efe7fef43db101976af13b9bcfbba82', 'MANAGER');
