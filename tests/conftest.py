import duckdb
import pytest


@pytest.fixture
def fake_manifest():
    """A minimal hand-written manifest.json shape, enough to exercise schema_context."""
    return {
        "nodes": {
            "model.analytics_sql_agent.fct_orders": {
                "resource_type": "model",
                "name": "fct_orders",
                "alias": "fct_orders",
                "path": "marts/fct_orders.sql",
                "description": "One row per order.",
                "columns": {
                    "order_id": {"description": "Primary key of the order."},
                    "revenue": {"description": "Total revenue for the order."},
                },
            },
            "model.analytics_sql_agent.dim_customers": {
                "resource_type": "model",
                "name": "dim_customers",
                "alias": "dim_customers",
                "path": "marts/dim_customers.sql",
                "description": "One row per customer.",
                "columns": {
                    "customer_id": {"description": "Primary key of the customer."},
                },
            },
            "model.analytics_sql_agent.stg_orders": {
                "resource_type": "model",
                "name": "stg_orders",
                "alias": "stg_orders",
                "path": "staging/stg_orders.sql",
                "description": "Staging model, should be excluded.",
                "columns": {},
            },
            "seed.analytics_sql_agent.customers": {
                "resource_type": "seed",
                "name": "customers",
                "alias": "customers",
                "path": "customers.csv",
                "description": "Raw seed, should be excluded.",
                "columns": {},
            },
        }
    }


@pytest.fixture
def tmp_duckdb(tmp_path):
    """A throwaway DuckDB file with one simple table, independent of the real dbt build."""
    db_path = tmp_path / "test.duckdb"
    con = duckdb.connect(str(db_path))
    con.execute(
        "CREATE TABLE fct_orders (order_id INTEGER, revenue DECIMAL(10,2), status VARCHAR)"
    )
    con.executemany(
        "INSERT INTO fct_orders VALUES (?, ?, ?)",
        [(1, 100.0, "completed"), (2, 50.0, "completed"), (3, 0.0, "cancelled")],
    )
    con.close()
    return str(db_path)
