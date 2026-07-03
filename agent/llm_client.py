"""Thin wrapper around the Groq chat-completions API (OpenAI-compatible tool calling)."""
from groq import Groq

from agent import config

TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "list_tables",
            "description": "List the available analytics tables (dbt marts) with a one-line description of each.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_schema",
            "description": "Get the column names and descriptions for one table.",
            "parameters": {
                "type": "object",
                "properties": {
                    "table_name": {
                        "type": "string",
                        "description": "The exact table name, as returned by list_tables.",
                    }
                },
                "required": ["table_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_sql",
            "description": (
                "Run a read-only SQL SELECT query against the DuckDB warehouse and "
                "return the results. Only SELECT/WITH statements are permitted; "
                "results are automatically capped to a maximum row count."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "A single SQL SELECT statement.",
                    }
                },
                "required": ["query"],
            },
        },
    },
]


def get_client() -> Groq:
    if not config.GROQ_API_KEY:
        raise RuntimeError(
            "GROQ_API_KEY is not set. Copy .env.example to .env and add a free "
            "API key from https://console.groq.com/keys"
        )
    return Groq(api_key=config.GROQ_API_KEY)


def chat_completion(client: Groq, messages: list[dict], tools=TOOL_SCHEMAS, tool_choice="auto"):
    return client.chat.completions.create(
        model=config.GROQ_MODEL,
        messages=messages,
        tools=tools,
        tool_choice=tool_choice,
    )
