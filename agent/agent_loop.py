"""The agentic orchestration loop: system prompt, tool dispatch, bounded retries."""
from __future__ import annotations

import datetime
import decimal
import json
import re
from dataclasses import dataclass, field

import groq

from agent.llm_client import chat_completion
from agent.tools import AgentTools

MAX_ROUND_TRIPS = 6

# Llama-3.3-70b (via Groq) occasionally emits a pseudo tool-call as plain text
# instead of a structured tool_calls entry. Observed shapes include
# `<function.run_sql>{...}`, `<function/run_sql>{...}</function>`,
# `<function=run_sql,{...}>`, `<function="run_sql"{...}>`, and
# `<function(run_sql){...}>` -- essentially any separator punctuation between
# "function" and the name (some of which Groq's server even rejects outright
# with a 400). Rather than enumerate every punctuation combination seen so far,
# match any run of non-word characters as the separator.
_PSEUDO_CALL_NAME_RE = re.compile(r"<function[^A-Za-z0-9_]*([A-Za-z_][A-Za-z0-9_]*)")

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


def _extract_pseudo_tool_calls(text: str) -> list[tuple[str, dict]]:
    """Best-effort recovery of tool calls the model wrote as text instead of
    using the structured tool-calling mechanism. Returns [] if none found or
    if the JSON arguments can't be parsed."""
    calls = []
    pos = 0
    while True:
        name_match = _PSEUDO_CALL_NAME_RE.search(text, pos)
        if not name_match:
            break
        brace_idx = text.find("{", name_match.end())
        if brace_idx == -1:
            break
        try:
            args, end_idx = json.JSONDecoder().raw_decode(text, brace_idx)
        except json.JSONDecodeError:
            pos = name_match.end()
            continue
        calls.append((name_match.group(1), args))
        pos = end_idx
    return calls


def _dispatch_tool_call(tools: AgentTools, name: str, args: dict) -> dict:
    handler = TOOL_DISPATCH.get(name)
    if handler is None:
        return {"success": False, "error": f"Unknown tool {name!r}"}
    return handler(tools, args)


def _record_tool_result(name: str, args: dict, result: dict, sql_used: list, sql_retry_count: int) -> int:
    if name == "run_sql":
        sql_used.append(args.get("query", ""))
        if isinstance(result, dict) and result.get("success") is False:
            sql_retry_count += 1
    return sql_retry_count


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
        # Force a plain-text answer once we're out of SQL retries, or on the
        # final allowed round trip -- better to summarize whatever's been
        # gathered so far than to abruptly give up with no answer at all.
        force_final = sql_retry_count > max_retries or round_trip == MAX_ROUND_TRIPS - 1

        try:
            response = chat_completion(
                client, history, tool_choice="none" if force_final else "auto"
            )
        except groq.BadRequestError as e:
            # The model produced a malformed tool call the API rejected outright
            # (e.g. `<function=run_sql,{...}>`). Recover using the raw generation
            # the API still reports back, rather than surfacing an exception.
            failed_generation = ((e.body or {}).get("error") or {}).get("failed_generation", "")
            history.append({"role": "assistant", "content": failed_generation})
            pseudo_calls = _extract_pseudo_tool_calls(failed_generation)
            if not pseudo_calls:
                # Couldn't parse a recoverable tool call out of it -- nudge the
                # model to retry with a valid tool call rather than crashing the
                # whole turn over one malformed generation.
                history.append({
                    "role": "user",
                    "content": (
                        "[system note] Your previous tool call was rejected as malformed "
                        "and could not be recovered. Please retry using the proper "
                        "structured tool-calling mechanism."
                    ),
                })
                continue
            for name, args in pseudo_calls:
                result = _dispatch_tool_call(tools, name, args)
                sql_retry_count = _record_tool_result(name, args, result, sql_used, sql_retry_count)
                history.append({
                    "role": "user",
                    "content": (
                        f"[system note] Your previous tool call for '{name}' used an invalid "
                        f"format and was rejected. Here are the results anyway: "
                        f"{json.dumps(_json_safe(result))}. Please use the proper structured "
                        "tool-calling mechanism from now on."
                    ),
                })
            continue

        message = response.choices[0].message
        history.append(message.model_dump(exclude_none=True))

        if message.tool_calls:
            for call in message.tool_calls:
                args = json.loads(call.function.arguments or "{}")
                result = _dispatch_tool_call(tools, call.function.name, args)
                sql_retry_count = _record_tool_result(
                    call.function.name, args, result, sql_used, sql_retry_count
                )
                history.append({
                    "role": "tool",
                    "tool_call_id": call.id,
                    "name": call.function.name,
                    "content": json.dumps(_json_safe(result)),
                })
            continue

        pseudo_calls = _extract_pseudo_tool_calls(message.content or "")
        if pseudo_calls:
            for name, args in pseudo_calls:
                result = _dispatch_tool_call(tools, name, args)
                sql_retry_count = _record_tool_result(name, args, result, sql_used, sql_retry_count)
                history.append({
                    "role": "user",
                    "content": (
                        f"[system note] Your previous response wrote the '{name}' tool call as "
                        f"plain text instead of a proper tool call. Here are the results anyway: "
                        f"{json.dumps(_json_safe(result))}. Please use the proper structured "
                        "tool-calling mechanism from now on."
                    ),
                })
            continue

        return AgentResult(
            answer=message.content or "",
            sql_used=sql_used,
            retries=sql_retry_count,
        )

    return AgentResult(
        answer="I couldn't reach a final answer within the allowed number of steps.",
        sql_used=sql_used,
        retries=sql_retry_count,
    )
