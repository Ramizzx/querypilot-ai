import pytest
from app.guardrails.sql import PolicyError, SQLPolicy
from app.semantic_layer.catalog import CATALOG

POLICY = SQLPolicy("postgres")


@pytest.mark.parametrize("query", [
    "INSERT INTO orders (order_id) VALUES (1)",
    "UPDATE orders SET status = 'completed'",
    "DELETE FROM orders",
    "DROP TABLE orders",
    "ALTER TABLE orders ADD note TEXT",
    "CREATE TABLE anything (id INT)",
    "TRUNCATE orders",
    "GRANT SELECT ON orders TO PUBLIC",
    "REVOKE SELECT ON orders FROM PUBLIC",
    "COPY orders TO STDOUT",
    "SET statement_timeout = 0",
    "SELECT order_id FROM orders; SELECT region_id FROM regions",
    "SELECT order_id INTO other_orders FROM orders",
    "SELECT order_id FROM orders FOR UPDATE",
    "SELECT order_id FROM public.orders",
    "SELECT relname FROM pg_catalog.pg_class",
    "SELECT synthetic_email FROM customers",
    "SELECT c.synthetic_email FROM customers c",
    "WITH hidden AS (SELECT synthetic_email FROM customers) SELECT COUNT(*) FROM hidden",
    "SELECT order_id FROM orders WHERE order_id IN (SELECT contact_key FROM customers)",
    "SELECT o.order_id FROM orders o CROSS JOIN customers c",
    "SELECT o.order_id FROM orders o NATURAL JOIN customers c",
    "SELECT * FROM customers",
    "SELECT c.* FROM customers c",
    "SELECT unknown_analytics(order_id) FROM orders",
    "SELECT order_id FROM orders LIMIT 999999",
    "WITH RECURSIVE labels AS (SELECT order_id FROM orders) SELECT COUNT(*) FROM labels",
])
def test_policy_rejects_out_of_scope_queries(query):
    with pytest.raises(PolicyError):
        POLICY.validate(query)


def test_canonical_query_roundtrip_and_binding():
    original = """
    WITH day AS (SELECT order_date, COUNT(*) AS orders FROM orders
                 WHERE status = :status GROUP BY order_date)
    SELECT order_date, orders, LAG(orders) OVER (ORDER BY order_date) AS previous FROM day
    ORDER BY order_date LIMIT 4
    """
    query = POLICY.validate(original, {"status": "completed"})
    assert query.tables == ("orders",)
    assert "analytics.orders" in query.sql
    assert ":status" in query.sql
    rerun = POLICY.validate(query.sql, query.params)
    assert rerun.sql == query.sql
    assert rerun.params == query.params


def test_text_values_become_parameters():
    query = POLICY.validate("SELECT order_id FROM orders WHERE status = 'completed'")
    assert "completed" not in query.sql
    assert list(query.params.values()) == ["completed"]


def test_binding_mismatch_is_rejected():
    with pytest.raises(PolicyError):
        POLICY.validate("SELECT customer_id FROM customers WHERE segment = :segment", {"region": "North"})


def test_snowflake_policy_applies_same_catalog():
    query = SQLPolicy("snowflake").validate("SELECT COUNT(order_id) AS volume FROM ANALYTICS.ORDERS")
    assert query.tables == ("orders",)


def test_catalog_tables_and_relationships_are_contractual():
    assert "synthetic_email" not in CATALOG.tables["customers"].columns
    for relation in CATALOG.relationships:
        for endpoint in (relation.source, relation.target):
            table, column = endpoint.split(".")
            assert column in CATALOG.tables[table].columns
    for metric in CATALOG.metrics.values():
        assert set(metric.tables) <= set(CATALOG.tables)
