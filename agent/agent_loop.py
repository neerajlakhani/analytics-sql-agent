"""The agentic orchestration loop: system prompt, tool dispatch, bounded retries."""
from __future__ import annotations

import datetime
import decimal
import json
from dataclasses import dataclass, field

from agent.llm_client import chat_completion
from agent.tools import AgentTools

MAX_ROUND_TRIPS = 6

SYSTEM_PROMPT_TEMPLATE = """You are an analytics engineering assistant. You answer questions \
about the business by writing and running SQL against a DuckDB warehouse.

Ground rules:
- Only reference tables and columns listed in the schema below. If you're unsure of a \
table's columns, call get_schema first rather than guessing.
- Only SELECT (or WITH ... SELECT) queries are allowed. The run_sql tool will reject \
anything else.
- If run_sql returns an error, read the error message and try a corrected query. Do not \
repeat the exact same query.
- Once you have the results you need, respond with a concise natural-language answer \
that references the actual numbers. Do not just dump a raw table.

Available tables:
{schema}
"""


def build_system_prompt(schema_text: str) -> str:
    return SYSTEM_PROMPT_TEMPLATE.format(schema=schema_text)


@dataclass
class AgentResult:
    answer: str
    sql_used: list[str] = field(default_factory=list)
    retries: int = 0


def _json_safe(value):
    if isinstance(value, decimal.Decimal):
        return float(value)
    if isinstance(value, (datetime.date, datetime.datetime)):
        return value.isoformat()
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    if isinstance(value, dict):
        return {k: _json_safe(v) for k, v in value.items()}
    return value


TOOL_DISPATCH = {
    "list_tables": lambda tools, args: tools.list_tables(),
    "get_schema": lambda tools, args: tools.get_schema(args["table_name"]),
    "run_sql": lambda tools, args: tools.run_sql(args["query"]),
}


def run_agent_turn(
    question: str,
    history: list[dict],
    client,
    tools: AgentTools,
    max_retries: int = 2,
) -> AgentResult:
    history.append({"role": "user", "content": question})

    sql_used: list[str] = []
    sql_retry_count = 0

    for round_trip in range(MAX_ROUND_TRIPS):
        force_final = sql_retry_count > max_retries
        response = chat_completion(
            client, history, tool_choice="none" if force_final else "auto"
        )
        message = response.choices[0].message
        history.append(message.model_dump(exclude_none=True))

        if not message.tool_calls:
            return AgentResult(
                answer=message.content or "",
                sql_used=sql_used,
                retries=sql_retry_count,
            )

        for call in message.tool_calls:
            args = json.loads(call.function.arguments or "{}")
            handler = TOOL_DISPATCH.get(call.function.name)

            if handler is None:
                result = {"success": False, "error": f"Unknown tool {call.function.name!r}"}
            else:
                result = handler(tools, args)

            if call.function.name == "run_sql":
                sql_used.append(args.get("query", ""))
                if isinstance(result, dict) and result.get("success") is False:
                    sql_retry_count += 1

            history.append({
                "role": "tool",
                "tool_call_id": call.id,
                "name": call.function.name,
                "content": json.dumps(_json_safe(result)),
            })

    return AgentResult(
        answer="I couldn't reach a final answer within the allowed number of steps.",
        sql_used=sql_used,
        retries=sql_retry_count,
    )
