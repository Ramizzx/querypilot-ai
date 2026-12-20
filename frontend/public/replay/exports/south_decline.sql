-- Named bindings
-- start_date = "2025-10-01"
-- end_date = "2026-01-01"
-- region = "South"
-- prior_start = "2025-07-01"

WITH comparison AS (SELECT f.region_name AS region_name, COALESCE(SUM(f.net_usd) FILTER(WHERE f.order_date < CAST(:start_date AS DATE)), 0) AS previous_revenue, COALESCE(SUM(f.net_usd) FILTER(WHERE f.order_date >= CAST(:start_date AS DATE)), 0) AS current_revenue FROM analytics.sales_facts AS f WHERE f.order_date >= CAST(:prior_start AS DATE) AND f.order_date < CAST(:end_date AS DATE) AND f.region_name = :region GROUP BY f.region_name), changes AS (SELECT region_name, previous_revenue, current_revenue, current_revenue - previous_revenue AS revenue_change FROM comparison) SELECT region_name, previous_revenue, current_revenue, revenue_change, ROUND(100.0 * revenue_change / NULLIF(ABS(previous_revenue), 0), 2) AS change_pct, ROUND(100.0 * revenue_change / NULLIF(SUM(revenue_change) OVER (), 0), 2) AS contribution_pct FROM changes ORDER BY revenue_change, region_name;
