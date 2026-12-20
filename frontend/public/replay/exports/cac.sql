-- Named bindings
-- start_date = "2025-10-01"
-- end_date = "2026-01-01"

WITH spend AS (SELECT channel, SUM(spend_usd) AS spend_usd FROM analytics.marketing_campaigns WHERE month_start >= CAST(:start_date AS DATE) AND month_start < CAST(:end_date AS DATE) GROUP BY channel), acquired AS (SELECT acquisition_channel, COUNT(DISTINCT customer_id) AS customers FROM analytics.customers WHERE acquired_at >= CAST(:start_date AS DATE) AND acquired_at < CAST(:end_date AS DATE) GROUP BY acquisition_channel) SELECT COALESCE(a.acquisition_channel, s.channel) AS acquisition_channel, COALESCE(s.spend_usd, 0) AS spend_usd, COALESCE(a.customers, 0) AS acquired_customers, ROUND(COALESCE(s.spend_usd, 0) / NULLIF(a.customers, 0), 2) AS acquisition_cost FROM acquired AS a FULL JOIN spend AS s ON a.acquisition_channel = s.channel ORDER BY acquisition_cost DESC NULLS LAST, 1;
