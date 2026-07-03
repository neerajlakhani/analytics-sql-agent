"""The three tools exposed to the LLM: list_tables, get_schema, run_sql.

All three are read-only by construction. run_sql is the guarded execution
path: guardrails.py validates the SQL text, then the query runs against a
read-only DuckDB connection as a second, structural safety layer.
"""
from __future__ import annotations

import duckdb

from agent.guardrails import GuardrailError, enforce_row_limit, validate_select_only
from agent.schema_context import ModelInfo, get_model


class AgentTools:
    def __init__(self, db_path: str, models: list[ModelInfo], max_rows: int = 200):
        self.db_path = db_path
        self.models = models
        self.max_rows = max_rows

    def list_tables(self) -> dict:
        return {
            "tables": [
                {"name": m.name, "description": m.description}
                for m in self.models
            ]
        }

    def get_schema(self, table_name: str) -> dict:
        model = get_model(self.models, table_name)
        if model is None:
            known = ", ".join(m.name for m in self.models)
            return {
                "success": False,
                "error": f"Unknown table {table_name!r}. Known tables: {known}",
            }
        return {
            "success": True,
            "table": model.name,
            "description": model.description,
            "columns": [
                {"name": c.name, "description": c.description} for c in model.columns
            ],
        }

    def run_sql(self, query: str) -> dict:
        try:
            validate_select_only(query)
        except GuardrailError as e:
            return {"success": False, "error": str(e)}

        guarded_query = enforce_row_limit(query, self.max_rows)

        try:
            con = duckdb.connect(self.db_path, read_only=True)
            try:
                result = con.execute(guarded_query)
                columns = [d[0] for d in result.description]
                rows = result.fetchall()
            finally:
                con.close()
        except duckdb.Error as e:
            return {"success": False, "error": str(e)}

        return {
            "success": True,
            "columns": columns,
            "rows": rows,
            "row_count": len(rows),
        }
