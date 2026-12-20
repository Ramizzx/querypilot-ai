-- Named bindings
-- start_date = "2025-01-01"
-- end_date = "2026-01-01"

SELECT CAST(DATE_TRUNC('MONTH', s.session_date) AS DATE) AS month, COUNT(*) AS sessions, COUNT(s.order_id) AS converted_sessions, ROUND(CAST(100.0 * COUNT(s.order_id) / NULLIF(COUNT(*), 0) AS DECIMAL), 2) AS conversion_pct FROM analytics.web_sessions AS s JOIN analytics.regions AS r ON s.region_id = r.region_id WHERE s.session_date >= CAST(:start_date AS DATE) AND s.session_date < CAST(:end_date AS DATE) GROUP BY 1 ORDER BY 1;
