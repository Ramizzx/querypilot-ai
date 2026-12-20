-- Named bindings
-- start_date = "2025-01-01"
-- end_date = "2026-01-01"

SELECT f.region_name, ROUND(SUM(f.net_usd), 2) AS net_revenue, COUNT(DISTINCT f.order_id) AS completed_orders FROM analytics.sales_facts AS f WHERE f.order_date >= CAST(:start_date AS DATE) AND f.order_date < CAST(:end_date AS DATE) GROUP BY f.region_name ORDER BY net_revenue DESC, f.region_name;
