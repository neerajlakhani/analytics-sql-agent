import json

import pytest

from agent.agent_loop import MAX_ROUND_TRIPS, run_agent_turn
from agent.schema_context import ColumnInfo, ModelInfo
from agent.tools import AgentTools

import agent.agent_loop as agent_loop_module


class FakeFunction:
    def __init__(self, name, arguments):
        self.name = name
        self.arguments = arguments


class FakeToolCall:
    def __init__(self, call_id, name, arguments):
        self.id = call_id
        self.function = FakeFunction(name, json.dumps(arguments))


class FakeMessage:
    def __init__(self, content=None, tool_calls=None):
        self.content = content
        self.tool_calls = tool_calls or []

    def model_dump(self, exclude_none=True):
        d = {"role": "assistant", "content": self.content}
        if self.tool_calls:
            d["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                }
                for tc in self.tool_calls
            ]
        if exclude_none:
            d = {k: v for k, v in d.items() if v is not None}
        return d


class FakeChoice:
    def __init__(self, message):
        self.message = message


class FakeResponse:
    def __init__(self, message):
        self.choices = [FakeChoice(message)]


@pytest.fixture
def models():
    return [
        ModelInfo(
            name="fct_orders",
            description="One row per order.",
            columns=[
                ColumnInfo(name="order_id", description="Primary key."),
                ColumnInfo(name="revenue", description="Revenue."),
            ],
        )
    ]


@pytest.fixture
def tools(tmp_duckdb, models):
    return AgentTools(db_path=tmp_duckdb, models=models, max_rows=50)


def test_agent_loop_retries_on_sql_error_then_succeeds(monkeypatch, tools):
    responses = [
        FakeResponse(FakeMessage(tool_calls=[
            FakeToolCall("call_1", "run_sql", {"query": "SELECT nonexistent_column FROM fct_orders"}),
        ])),
        FakeResponse(FakeMessage(tool_calls=[
            FakeToolCall("call_2", "run_sql", {"query": "SELECT * FROM fct_orders"}),
        ])),
        FakeResponse(FakeMessage(content="There are 3 orders totaling $150.")),
    ]
    call_count = {"n": 0}

    def fake_chat_completion(client, messages, tools=None, tool_choice="auto"):
        resp = responses[call_count["n"]]
        call_count["n"] += 1
        return resp

    monkeypatch.setattr(agent_loop_module, "chat_completion", fake_chat_completion)

    history = []
    result = run_agent_turn("How many orders are there?", history, client=None, tools=tools, max_retries=2)

    assert call_count["n"] == 3
    assert result.answer == "There are 3 orders totaling $150."
    assert result.retries == 1
    assert len(result.sql_used) == 2

    tool_messages = [m for m in history if m.get("role") == "tool"]
    assert len(tool_messages) == 2
    assert tool_messages[0]["tool_call_id"] == "call_1"
    assert tool_messages[1]["tool_call_id"] == "call_2"
    first_tool_result = json.loads(tool_messages[0]["content"])
    assert first_tool_result["success"] is False
    second_tool_result = json.loads(tool_messages[1]["content"])
    assert second_tool_result["success"] is True


def test_agent_loop_is_bounded_when_llm_always_calls_bad_sql(monkeypatch, tools):
    call_count = {"n": 0}

    def fake_chat_completion(client, messages, tools=None, tool_choice="auto"):
        call_count["n"] += 1
        return FakeResponse(FakeMessage(tool_calls=[
            FakeToolCall(f"call_{call_count['n']}", "run_sql", {"query": "SELECT broken FROM fct_orders"}),
        ]))

    monkeypatch.setattr(agent_loop_module, "chat_completion", fake_chat_completion)

    history = []
    result = run_agent_turn("Always fails", history, client=None, tools=tools, max_retries=2)

    assert call_count["n"] == MAX_ROUND_TRIPS
    assert "couldn't reach a final answer" in result.answer
