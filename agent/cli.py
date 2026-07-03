"""Chat loop entrypoint: `python -m agent.cli`"""
import sys

import groq

from agent import config
from agent.agent_loop import build_system_prompt, run_agent_turn
from agent.llm_client import get_client
from agent.schema_context import extract_model_metadata, format_schema_for_prompt, load_manifest
from agent.tools import AgentTools

DIM = "\033[2m"
BOLD = "\033[1m"
RESET = "\033[0m"


def main():
    try:
        client = get_client()
        manifest = load_manifest(config.DBT_MANIFEST_PATH)
    except (RuntimeError, FileNotFoundError) as e:
        print(f"Setup error: {e}")
        sys.exit(1)

    models = extract_model_metadata(manifest)
    schema_text = format_schema_for_prompt(models)
    tools = AgentTools(db_path=config.DUCKDB_PATH, models=models, max_rows=config.MAX_ROWS)

    history = [{"role": "system", "content": build_system_prompt(schema_text)}]

    print(f"Analytics SQL Agent — connected to {config.DUCKDB_PATH} ({len(models)} mart tables, powered by dbt)")
    print(f"Model: {config.GROQ_MODEL} (Groq)")
    print("Type your question, \\schema to see available tables, or \\q to quit.\n")

    while True:
        try:
            question = input("You> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if not question:
            continue
        if question in ("\\q", "exit", "quit"):
            break
        if question == "\\schema":
            print(schema_text)
            continue

        try:
            result = run_agent_turn(
                question, history, client, tools, max_retries=config.MAX_RETRIES
            )
        except groq.RateLimitError:
            print(
                f"{DIM}[Groq free-tier rate limit reached — wait a bit and try again, "
                f"or see https://console.groq.com/settings/billing]{RESET}\n"
            )
            history.pop()  # drop the unanswered question so the next turn starts clean
            continue
        except groq.APIError as e:
            print(f"{DIM}[LLM request failed: {e}]{RESET}\n")
            history.pop()
            continue

        for query in result.sql_used:
            print(f"{DIM}[sql] {query}{RESET}")
        if result.retries:
            print(f"{DIM}[self-corrected after {result.retries} SQL error(s)]{RESET}")

        print(f"\n{BOLD}Agent>{RESET} {result.answer}\n")


if __name__ == "__main__":
    main()
