-- Named bindings
-- start_date = "2025-10-01"
-- end_date = "2026-01-01"

SELECT r.region_name, COUNT(*) AS snapshots, SUM(CASE WHEN i.on_hand < i.reorder_point THEN 1 ELSE 0 END) AS low_stock_snapshots, ROUND(CAST(100.0 * SUM(CASE WHEN i.on_hand = 0 THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0) AS DECIMAL), 2) AS stockout_pct FROM analytics.inventory AS i JOIN analytics.regions AS r ON i.region_id = r.region_id WHERE i.snapshot_date >= CAST(:start_date AS DATE) AND i.snapshot_date < CAST(:end_date AS DATE) GROUP BY r.region_name ORDER BY low_stock_snapshots DESC, r.region_name;
