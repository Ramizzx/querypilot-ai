-- Named bindings
-- start_date = "2025-10-01"
-- end_date = "2026-01-01"

SELECT f.segment, COUNT(DISTINCT f.order_id) AS completed_orders, ROUND(SUM(f.net_usd) / NULLIF(COUNT(DISTINCT f.order_id), 0), 2) AS average_order_value FROM analytics.sales_facts AS f WHERE f.order_date >= CAST(:start_date AS DATE) AND f.order_date < CAST(:end_date AS DATE) GROUP BY f.segment ORDER BY average_order_value DESC, f.segment;
