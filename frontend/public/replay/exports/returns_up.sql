-- Named bindings
-- start_date = "2025-07-01"
-- end_date = "2026-01-01"
-- prior_start = "2025-01-01"

WITH rates AS (SELECT f.product_name, ROUND(100.0 * SUM(f.returned_units) FILTER(WHERE f.order_date < CAST(:start_date AS DATE)) / NULLIF(SUM(f.quantity) FILTER(WHERE f.order_date < CAST(:start_date AS DATE)), 0), 2) AS previous_rate_pct, ROUND(100.0 * SUM(f.returned_units) FILTER(WHERE f.order_date >= CAST(:start_date AS DATE)) / NULLIF(SUM(f.quantity) FILTER(WHERE f.order_date >= CAST(:start_date AS DATE)), 0), 2) AS current_rate_pct FROM analytics.sales_facts AS f WHERE f.order_date >= CAST(:prior_start AS DATE) AND f.order_date < CAST(:end_date AS DATE) GROUP BY f.product_name) SELECT product_name, previous_rate_pct, current_rate_pct, current_rate_pct - previous_rate_pct AS change_pp FROM rates WHERE current_rate_pct > previous_rate_pct ORDER BY change_pp DESC, product_name;
