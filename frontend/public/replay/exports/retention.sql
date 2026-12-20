-- Named bindings
-- start_date = "2025-10-01"
-- end_date = "2026-01-01"
-- prior_start = "2025-07-01"
-- qp_literal_121 = "completed"

WITH active AS (SELECT o.customer_id, MAX(CASE WHEN o.order_date < CAST(:start_date AS DATE) THEN 1 ELSE 0 END) AS baseline, MAX(CASE WHEN o.order_date >= CAST(:start_date AS DATE) THEN 1 ELSE 0 END) AS retained FROM analytics.orders AS o WHERE o.status = :qp_literal_121 AND o.order_date >= CAST(:prior_start AS DATE) AND o.order_date < CAST(:end_date AS DATE) GROUP BY o.customer_id) SELECT c.acquisition_channel, COUNT(*) AS baseline_customers, SUM(a.retained) AS retained_customers, ROUND(100.0 * SUM(a.retained) / NULLIF(COUNT(*), 0), 2) AS retention_pct FROM active AS a JOIN analytics.customers AS c ON a.customer_id = c.customer_id JOIN analytics.regions AS r ON r.region_id = c.region_id WHERE a.baseline = 1 GROUP BY c.acquisition_channel ORDER BY retention_pct DESC, c.acquisition_channel;
