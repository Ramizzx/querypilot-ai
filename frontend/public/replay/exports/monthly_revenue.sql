-- Named bindings
-- start_date = "2025-01-01"
-- end_date = "2026-01-01"

WITH months AS (SELECT CAST(DATE_TRUNC('MONTH', f.order_date) AS DATE) AS month, ROUND(SUM(f.net_usd), 2) AS revenue, COUNT(DISTINCT f.order_id) AS orders FROM analytics.sales_facts AS f WHERE f.order_date >= CAST(:start_date AS DATE) AND f.order_date < CAST(:end_date AS DATE) GROUP BY 1), series AS (SELECT month, revenue, orders, LAG(revenue) OVER (ORDER BY month) AS previous_revenue FROM months) SELECT month, revenue, orders, ROUND(100.0 * (revenue - previous_revenue) / NULLIF(ABS(previous_revenue), 0), 2) AS mom_growth_pct FROM series ORDER BY month;
