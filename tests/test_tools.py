import duckdb
import pytest

from agent.schema_context import ColumnInfo, ModelInfo
from agent.tools import AgentTools


@pytest.fixture
def models():
    return [
        ModelInfo(
            name="fct_orders",
            description="One row per order.",
            columns=[
                ColumnInfo(name="order_id", description="Primary key of the order."),
                ColumnInfo(name="revenue", description="Total revenue for the order."),
                ColumnInfo(name="status", description="Order status."),
            ],
        )
    ]


@pytest.fixture
def tools(tmp_duckdb, models):
    return AgentTools(db_path=tmp_duckdb, models=models, max_rows=10)


def test_list_tables_returns_known_tables(tools):
    result = tools.list_tables()
    names = [t["name"] for t in result["tables"]]
    assert names == ["fct_orders"]


def test_get_schema_known_table(tools):
    result = tools.get_schema("fct_orders")
    assert result["success"] is True
    assert result["table"] == "fct_orders"
    col_names = [c["name"] for c in result["columns"]]
    assert col_names == ["order_id", "revenue", "status"]


def test_get_schema_unknown_table_returns_error_not_exception(tools):
    result = tools.get_schema("nonexistent_table")
    assert result["success"] is False
    assert "Unknown table" in result["error"]


def test_run_sql_success(tools):
    result = tools.run_sql("SELECT * FROM fct_orders ORDER BY order_id")
    assert result["success"] is True
    assert result["row_count"] == 3
    assert result["columns"] == ["order_id", "revenue", "status"]


def test_run_sql_rejects_write_query_and_data_is_unchanged(tools, tmp_duckdb):
    result = tools.run_sql("DELETE FROM fct_orders")
    assert result["success"] is False
    assert "error" in result

    con = duckdb.connect(tmp_duckdb, read_only=True)
    remaining = con.execute("SELECT COUNT(*) FROM fct_orders").fetchone()[0]
    con.close()
    assert remaining == 3


def test_run_sql_enforces_row_cap(tools):
    result = tools.run_sql("SELECT * FROM fct_orders")
    assert result["row_count"] <= 10


def test_run_sql_returns_error_string_on_bad_sql(tools):
    result = tools.run_sql("SELECT nonexistent_column FROM fct_orders")
    assert result["success"] is False
    assert "error" in result
