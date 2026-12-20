-- Named bindings
-- start_date = "2025-10-01"
-- end_date = "2026-01-01"

WITH attributed AS (SELECT f.campaign_id, SUM(f.net_usd) AS net FROM analytics.sales_facts AS f WHERE f.order_date >= CAST(:start_date AS DATE) AND f.order_date < CAST(:end_date AS DATE) GROUP BY f.campaign_id) SELECT c.campaign_name, SUM(c.spend_usd) AS spend_usd, COALESCE(SUM(a.net), 0) AS attributed_net_revenue, ROUND(100.0 * (COALESCE(SUM(a.net), 0) - SUM(c.spend_usd)) / NULLIF(SUM(c.spend_usd), 0), 2) AS roi_pct FROM analytics.marketing_campaigns AS c LEFT JOIN attributed AS a ON c.campaign_id = a.campaign_id WHERE c.month_start >= CAST(:start_date AS DATE) AND c.month_start < CAST(:end_date AS DATE) GROUP BY c.campaign_name ORDER BY roi_pct DESC, c.campaign_name;
