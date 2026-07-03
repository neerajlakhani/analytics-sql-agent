import duckdb
import pytest

from agent.guardrails import GuardrailError, enforce_row_limit, validate_select_only


@pytest.mark.parametrize("sql", [
    "SELECT * FROM fct_orders",
    "  select order_id from fct_orders  ",
    "WITH t AS (SELECT * FROM fct_orders) SELECT * FROM t",
])
def test_validate_select_only_accepts_read_queries(sql):
    validate_select_only(sql)  # should not raise


@pytest.mark.parametrize("sql", [
    "INSERT INTO fct_orders VALUES (1, 2, 3)",
    "UPDATE fct_orders SET revenue = 0",
    "DELETE FROM fct_orders",
    "DROP TABLE fct_orders",
    "ALTER TABLE fct_orders ADD COLUMN x INT",
    "CREATE TABLE evil AS SELECT * FROM fct_orders",
    "ATTACH 'other.duckdb' AS other",
    "PRAGMA database_list",
    "COPY fct_orders TO 'out.csv'",
])
def test_validate_select_only_rejects_write_statements(sql):
    with pytest.raises(GuardrailError):
        validate_select_only(sql)


def test_validate_select_only_rejects_multiple_statements():
    with pytest.raises(GuardrailError):
        validate_select_only("SELECT 1; DROP TABLE fct_orders")


def test_validate_select_only_rejects_empty_query():
    with pytest.raises(GuardrailError):
        validate_select_only("   ")


def test_validate_select_only_does_not_false_positive_on_substrings():
    # "created_at" contains "create" but is not a forbidden statement
    validate_select_only("SELECT created_at FROM fct_orders")


def test_enforce_row_limit_produces_valid_executable_sql(tmp_duckdb):
    wrapped = enforce_row_limit("SELECT * FROM fct_orders", max_rows=2)
    con = duckdb.connect(tmp_duckdb, read_only=True)
    rows = con.execute(wrapped).fetchall()
    con.close()

    assert len(rows) == 2
