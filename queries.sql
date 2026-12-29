-- QuickDeal Order Manager — Constraint Tests & Analytical Queries (Part B2 & B3)
-- Always enable foreign key enforcement before running queries.
PRAGMA foreign_keys = ON;

-- ============================================================================
-- PART B2: CONSTRAINT FAILURE TESTS
-- Each statement below is intentionally commented out because it MUST fail
-- with a SQLite constraint error when uncommented and executed individually.
-- ============================================================================

-- Test 1: CHECK constraint on products.unit_price (> 0)
-- Expected error: CHECK constraint failed: unit_price > 0
-- INSERT INTO products (product_code, name, category_id, unit_price, stock_qty)
-- VALUES ('P999', 'Invalid Price Item', 2, -50.00, 10);

-- Test 2: UNIQUE constraint on products.product_code (duplicate 'P001')
-- Expected error: UNIQUE constraint failed: products.product_code
-- INSERT INTO products (product_code, name, category_id, unit_price, stock_qty)
-- VALUES ('P001', 'Duplicate Laptop', 1, 60000.00, 5);

-- Test 3: FOREIGN KEY constraint on orders.customer_id (invalid customer_id = 99)
-- Expected error: FOREIGN KEY constraint failed
-- INSERT INTO orders (customer_id, order_date, status, discount_percent)
-- VALUES (99, '2026-11-20', 'Draft', 0);

-- Test 4: CHECK constraint on orders.discount_percent (0..30)
-- Expected error: CHECK constraint failed: discount_percent >= 0 AND discount_percent <= 30
-- INSERT INTO orders (customer_id, order_date, status, discount_percent)
-- VALUES (1, '2026-11-20', 'Draft', 35);

-- Test 5: UNIQUE constraint on order_items (order_id, product_id)
-- Expected error: UNIQUE constraint failed: order_items.order_id, order_items.product_id
-- INSERT INTO order_items (order_id, product_id, quantity, unit_price)
-- VALUES (1001, 1, 1, 65000.00);


-- ============================================================================
-- PART B3: ANALYTICAL & REPORTING QUERIES (Q1–Q8)
-- ============================================================================

-- Q1: Non-cancelled orders with customer name, status, and net_amount (2 dec), highest first
SELECT
    o.order_id,
    c.name AS customer_name,
    o.status,
    printf('%.2f', SUM(oi.quantity * oi.unit_price) * (1 - o.discount_percent / 100.0)) AS net_amount
FROM orders o
JOIN customers c ON c.customer_id = o.customer_id
JOIN order_items oi ON oi.order_id = o.order_id
WHERE o.status != 'Cancelled'
GROUP BY o.order_id, c.name, o.status, o.discount_percent
ORDER BY (SUM(oi.quantity * oi.unit_price) * (1 - o.discount_percent / 100.0)) DESC;

-- Q2: Distinct industries of customers with non-cancelled orders, in alphabetical order
-- Expected: Education, Healthcare, IT Services, Retail
SELECT DISTINCT c.industry
FROM customers c
JOIN orders o ON o.customer_id = c.customer_id
WHERE o.status != 'Cancelled'
ORDER BY c.industry ASC;

-- Q3: Customers with non-cancelled order count and total net value > 80000, highest first
SELECT
    c.name AS customer_name,
    COUNT(DISTINCT o.order_id) AS order_count,
    printf(
        '%.2f',
        SUM((oi.quantity * oi.unit_price) * (1 - o.discount_percent / 100.0))
    ) AS total_net
FROM customers c
JOIN orders o ON o.customer_id = c.customer_id
JOIN order_items oi ON oi.order_id = o.order_id
WHERE o.status != 'Cancelled'
GROUP BY c.customer_id, c.name
HAVING SUM((oi.quantity * oi.unit_price) * (1 - o.discount_percent / 100.0)) > 80000
ORDER BY SUM((oi.quantity * oi.unit_price) * (1 - o.discount_percent / 100.0)) DESC;

-- Q4: Top 3 products by total quantity sold in non-cancelled orders (tie-break: product name ASC)
-- Expected: Wireless Mouse (15), Mechanical Keyboard (14), Monitor 27 inch (7)
SELECT
    p.product_code,
    p.name AS product_name,
    SUM(oi.quantity) AS total_qty
FROM products p
JOIN order_items oi ON oi.product_id = p.product_id
JOIN orders o ON o.order_id = oi.order_id
WHERE o.status != 'Cancelled'
GROUP BY p.product_id, p.product_code, p.name
ORDER BY total_qty DESC, p.name ASC
LIMIT 3;

-- Q5: Products never sold in a non-cancelled order (subquery)
-- Expected: P006 | HD Webcam
SELECT
    p.product_code,
    p.name AS product_name
FROM products p
WHERE p.product_id NOT IN (
    SELECT oi.product_id
    FROM order_items oi
    JOIN orders o ON o.order_id = oi.order_id
    WHERE o.status != 'Cancelled'
)
ORDER BY p.product_code ASC;

-- Q6: Category summary (product count, avg/min/max unit price, total stock)
SELECT
    cat.category_name,
    COUNT(p.product_id) AS product_count,
    printf('%.2f', AVG(p.unit_price)) AS avg_price,
    printf('%.2f', MIN(p.unit_price)) AS min_price,
    printf('%.2f', MAX(p.unit_price)) AS max_price,
    SUM(p.stock_qty) AS total_stock
FROM categories cat
LEFT JOIN products p ON p.category_id = cat.category_id
GROUP BY cat.category_id, cat.category_name
ORDER BY cat.category_name ASC;

-- Q7: Insert Zenith Logistics (no orders), LEFT JOIN all customers including cancelled orders, then delete
INSERT INTO customers (name, industry, city, email)
VALUES ('Zenith Logistics', 'Logistics', 'Coimbatore', 'accounts@zenith.example');

SELECT
    c.name AS customer_name,
    COUNT(o.order_id) AS order_count_all_statuses
FROM customers c
LEFT JOIN orders o ON o.customer_id = c.customer_id
GROUP BY c.customer_id, c.name
ORDER BY c.name ASC;

DELETE FROM customers
WHERE email = 'accounts@zenith.example';

-- Q8: High Value orders from view + EXPLAIN QUERY PLAN before and after creating idx_orders_customer
SELECT *
FROM v_order_summary
WHERE priority = 'High Value'
ORDER BY net_amount DESC;

-- Q8a: EXPLAIN QUERY PLAN for Q3 BEFORE index idx_orders_customer
EXPLAIN QUERY PLAN
SELECT
    c.name AS customer_name,
    COUNT(DISTINCT o.order_id) AS order_count,
    printf(
        '%.2f',
        SUM((oi.quantity * oi.unit_price) * (1 - o.discount_percent / 100.0))
    ) AS total_net
FROM customers c
JOIN orders o ON o.customer_id = c.customer_id
JOIN order_items oi ON oi.order_id = o.order_id
WHERE o.status != 'Cancelled'
GROUP BY c.customer_id, c.name
HAVING SUM((oi.quantity * oi.unit_price) * (1 - o.discount_percent / 100.0)) > 80000
ORDER BY SUM((oi.quantity * oi.unit_price) * (1 - o.discount_percent / 100.0)) DESC;

-- Q8a (direct customer lookup): BEFORE index (full table scan on orders)
EXPLAIN QUERY PLAN
SELECT order_id, status FROM orders WHERE customer_id = 1;

-- Q8b: Create index on orders(customer_id)
CREATE INDEX idx_orders_customer ON orders(customer_id);

-- Q8c: EXPLAIN QUERY PLAN for Q3 AFTER index idx_orders_customer
-- Note: On the tiny 6-row seed table, SQLite's cost-based optimizer still chooses to
-- scan order_items first and join orders/customers via INTEGER PRIMARY KEY (rowid=?).
-- See the direct customer_id lookup below for the index plan switch on this dataset.
EXPLAIN QUERY PLAN
SELECT
    c.name AS customer_name,
    COUNT(DISTINCT o.order_id) AS order_count,
    printf(
        '%.2f',
        SUM((oi.quantity * oi.unit_price) * (1 - o.discount_percent / 100.0))
    ) AS total_net
FROM customers c
JOIN orders o ON o.customer_id = c.customer_id
JOIN order_items oi ON oi.order_id = o.order_id
WHERE o.status != 'Cancelled'
GROUP BY c.customer_id, c.name
HAVING SUM((oi.quantity * oi.unit_price) * (1 - o.discount_percent / 100.0)) > 80000
ORDER BY SUM((oi.quantity * oi.unit_price) * (1 - o.discount_percent / 100.0)) DESC;

-- Q8c (direct customer lookup): AFTER index (uses idx_orders_customer)
EXPLAIN QUERY PLAN
SELECT order_id, status FROM orders WHERE customer_id = 1;
