CREATE SCHEMA IF NOT EXISTS analytics;
REVOKE ALL ON SCHEMA analytics FROM PUBLIC;

CREATE TABLE analytics.regions (
    region_id integer PRIMARY KEY,
    region_name text NOT NULL UNIQUE,
    market text NOT NULL
);
CREATE TABLE analytics.categories (
    category_id integer PRIMARY KEY,
    category_name text NOT NULL UNIQUE
);
CREATE TABLE analytics.customers (
    customer_id integer PRIMARY KEY,
    region_id integer NOT NULL REFERENCES analytics.regions,
    acquired_at date NOT NULL,
    acquisition_channel text NOT NULL,
    segment text NOT NULL,
    synthetic_email text
);
CREATE TABLE analytics.products (
    product_id integer PRIMARY KEY,
    category_id integer NOT NULL REFERENCES analytics.categories,
    product_name text NOT NULL UNIQUE,
    list_price_usd numeric(12,2) NOT NULL CHECK (list_price_usd >= 0),
    launch_date date NOT NULL,
    discontinued_at date
);
CREATE TABLE analytics.marketing_campaigns (
    campaign_id integer PRIMARY KEY,
    campaign_name text NOT NULL,
    channel text NOT NULL,
    month_start date NOT NULL,
    spend_usd numeric(14,2) NOT NULL CHECK (spend_usd >= 0),
    UNIQUE (campaign_name, month_start)
);
CREATE TABLE analytics.orders (
    order_id integer PRIMARY KEY,
    customer_id integer NOT NULL REFERENCES analytics.customers,
    region_id integer NOT NULL REFERENCES analytics.regions,
    campaign_id integer REFERENCES analytics.marketing_campaigns,
    order_date date NOT NULL,
    status text NOT NULL CHECK (status IN ('completed', 'cancelled'))
);
CREATE TABLE analytics.order_items (
    order_item_id integer PRIMARY KEY,
    order_id integer NOT NULL REFERENCES analytics.orders,
    product_id integer NOT NULL REFERENCES analytics.products,
    quantity integer NOT NULL CHECK (quantity > 0),
    unit_price_usd numeric(12,2) NOT NULL,
    discount_pct numeric(5,2) NOT NULL CHECK (discount_pct BETWEEN 0 AND 100)
);
CREATE TABLE analytics.payments (
    payment_id integer PRIMARY KEY,
    order_id integer NOT NULL UNIQUE REFERENCES analytics.orders,
    paid_at date NOT NULL,
    payment_method text NOT NULL,
    amount_usd numeric(14,2) NOT NULL,
    status text NOT NULL CHECK (status IN ('captured', 'voided'))
);
CREATE TABLE analytics.returns (
    return_id integer PRIMARY KEY,
    order_item_id integer NOT NULL UNIQUE REFERENCES analytics.order_items,
    returned_at date NOT NULL,
    quantity integer NOT NULL CHECK (quantity > 0),
    refund_usd numeric(14,2) NOT NULL CHECK (refund_usd >= 0),
    reason text
);
CREATE TABLE analytics.web_sessions (
    session_id integer PRIMARY KEY,
    customer_id integer REFERENCES analytics.customers,
    region_id integer NOT NULL REFERENCES analytics.regions,
    order_id integer UNIQUE REFERENCES analytics.orders,
    campaign_id integer REFERENCES analytics.marketing_campaigns,
    session_date date NOT NULL,
    device text NOT NULL
);
CREATE TABLE analytics.inventory (
    inventory_id integer PRIMARY KEY,
    product_id integer NOT NULL REFERENCES analytics.products,
    region_id integer NOT NULL REFERENCES analytics.regions,
    snapshot_date date NOT NULL,
    on_hand integer NOT NULL CHECK (on_hand >= 0),
    reorder_point integer NOT NULL CHECK (reorder_point > 0),
    UNIQUE (product_id, region_id, snapshot_date)
);

CREATE INDEX orders_date_idx ON analytics.orders (order_date, region_id);
CREATE INDEX orders_customer_idx ON analytics.orders (customer_id, order_date);
CREATE INDEX order_items_order_idx ON analytics.order_items (order_id);
CREATE INDEX order_items_product_idx ON analytics.order_items (product_id);
CREATE INDEX web_sessions_date_idx ON analytics.web_sessions (session_date, region_id);
CREATE INDEX inventory_snapshot_idx ON analytics.inventory (snapshot_date, product_id);

CREATE VIEW analytics.sales_facts AS
SELECT
    i.order_item_id, o.order_id, o.customer_id, o.order_date, o.campaign_id,
    i.product_id, p.product_name, cat.category_name, r.region_name,
    c.segment, c.acquisition_channel, m.campaign_name,
    i.quantity, i.quantity * i.unit_price_usd AS gross_usd,
    round(i.quantity * i.unit_price_usd * (1 - i.discount_pct / 100), 2) AS booked_usd,
    coalesce(t.refund_usd, 0) AS refund_usd,
    round(i.quantity * i.unit_price_usd * (1 - i.discount_pct / 100), 2)
        - coalesce(t.refund_usd, 0) AS net_usd,
    coalesce(t.quantity, 0) AS returned_units
FROM analytics.order_items i
JOIN analytics.orders o ON o.order_id = i.order_id
JOIN analytics.customers c ON c.customer_id = o.customer_id
JOIN analytics.regions r ON r.region_id = o.region_id
JOIN analytics.products p ON p.product_id = i.product_id
JOIN analytics.categories cat ON cat.category_id = p.category_id
LEFT JOIN analytics.returns t ON t.order_item_id = i.order_item_id
LEFT JOIN analytics.marketing_campaigns m ON m.campaign_id = o.campaign_id
WHERE o.status = 'completed';

COMMENT ON VIEW analytics.sales_facts IS 'One row per completed order line with discount and observed refund applied.';
