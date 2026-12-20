-- Named bindings
-- start_date = "2025-01-01"
-- end_date = "2026-01-01"
-- qp_literal_19 = "Weekday"
-- qp_literal_28 = "Weekend"

WITH daily AS (SELECT f.order_date, SUM(f.net_usd) AS net FROM analytics.sales_facts AS f WHERE f.order_date >= CAST(:start_date AS DATE) AND f.order_date < CAST(:end_date AS DATE) GROUP BY f.order_date) SELECT CASE WHEN EXTRACT(ISODOW FROM order_date) >= 6 THEN :qp_literal_28 ELSE :qp_literal_19 END AS day_type, COUNT(*) AS active_days, ROUND(CAST(AVG(net) AS DECIMAL), 2) AS average_daily_revenue FROM daily GROUP BY 1 ORDER BY average_daily_revenue DESC;
