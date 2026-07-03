# Analytics SQL Agent

An agentic text-to-SQL analytics assistant grounded in real dbt metadata — ask
questions in plain English, get SQL-backed answers from a DuckDB warehouse.
Built to run entirely on free tooling: Groq's free LLM API, a local DuckDB
file, and a small dbt project — **zero cost to run.**

## Why this project

This isn't a thin wrapper around an LLM. It's built the way an analytics
engineer would build it: a documented, tested dbt semantic layer underneath,
and an agent on top that's grounded in that layer's real metadata rather than
hardcoded table names. The agent writes SQL, executes it, reads the actual
error if it fails, and retries — a real multi-step tool-using loop, not a
single prompt-and-response.

## Architecture

```
User
 │
 ▼
CLI (agent/cli.py)
 │
 ▼
Agent loop (agent/agent_loop.py) ──▶ Groq LLM (Llama 3.3 70B, tool-calling)
 │
 ├─▶ list_tables / get_schema  ──▶ dbt manifest.json (schema_context.py)
 │
 └─▶ run_sql (guardrailed)     ──▶ read-only DuckDB connection
                                        │
                                        ▼
                          dbt marts (staging → marts)
                                        │
                                        ▼
                          seeded synthetic e-commerce data
```

## What makes it "agentic"

- **Multi-step tool use** — the LLM doesn't just generate SQL once; it can call
  `list_tables`, `get_schema`, and `run_sql` in sequence, reading each result
  before deciding the next step.
- **Real metadata grounding** — the schema context the LLM sees is parsed live
  from dbt's `manifest.json`, not hand-typed into a prompt. Change a dbt model's
  docs and the agent's knowledge changes with it.
- **Bounded self-correction** — if `run_sql` returns an error, the error text is
  fed back to the model, which retries with a corrected query (capped retries,
  so it can't loop forever).
- **Recovery from a real, live-discovered failure mode** — Llama-3.3-70B on
  Groq occasionally emits a tool call as plain text (e.g.
  `<function.run_sql>{"query": "..."}` ) instead of a structured tool call, and
  one variant is rejected outright by Groq's API with an HTTP 400. The agent
  loop detects and recovers from this rather than surfacing the raw pseudo-syntax
  as the answer or crashing (see `agent/agent_loop.py`, `_extract_pseudo_tool_calls`).
- **Guardrails enforced in code, not just prompted** — the system prompt tells
  the model to only use `SELECT`, but that's not what actually stops a write.
  `run_sql` validates the query text (reject non-SELECT, reject multi-statement,
  reject forbidden keywords) *and* executes over a read-only DuckDB connection,
  so a prompt-injection or model mistake still can't mutate data.

## Tech stack

| Piece | Choice | Why |
|---|---|---|
| LLM | Groq free API, `llama-3.3-70b-versatile` | Free tier, fast, reliable tool-calling |
| Warehouse | DuckDB | Zero-setup, file-based, real SQL engine |
| Transformation/docs | dbt (`dbt-duckdb`) | Documented, tested semantic layer; generates the metadata the agent reads |
| Language | Python 3.9+ | `duckdb`, `groq`, `python-dotenv`, `pytest` |

## Setup

```bash
git clone <this-repo>
cd analytics-sql-agent
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

cp .env.example .env
# add a free API key from https://console.groq.com/keys into .env

cd dbt_project
export DBT_PROFILES_DIR=$(pwd)
dbt seed && dbt run && dbt test && dbt docs generate
cd ..

python -m agent.cli
```

`dbt test` should show `PASS=36`. `dbt docs generate` produces
`dbt_project/target/manifest.json`, which the agent reads at startup — this
step is required before the agent will run.

## Example session

```
$ python -m agent.cli
Analytics SQL Agent — connected to ./warehouse/analytics.duckdb (4 mart tables, powered by dbt)
Model: llama-3.3-70b-versatile (Groq)

You> What were the top 5 customers by total revenue?

[sql] SELECT c.customer_name, SUM(o.revenue) AS total_revenue FROM dim_customers c
      JOIN fct_orders o ON c.customer_id = o.customer_id
      GROUP BY c.customer_name ORDER BY total_revenue DESC LIMIT 5;

Agent> The top 5 customers by total revenue are:
1. Joshua Washington with $28,227.72
2. Brittney Hayes with $24,983.78
3. Eric Alexander with $24,719.82
4. Caleb Russell with $24,304.21
5. Steven Baxter with $23,215.56

You> What is the refund rate by country, and which product category
     has the highest average order value?

[sql] WITH completed_orders AS (...), refunded_orders AS (...) SELECT ...
[sql] SELECT category, AVG(line_total) ... FROM fct_order_items ...

Agent> The refund rate by country ranges from ~15.6% (Spain) to ~19.5%
(Switzerland). The product category with the highest average order
value is Electronics, at $2,162.27.

You> \q
```

## Data model

Synthetic e-commerce dataset (`customers`, `products`, `orders`, `order_items`,
fixed random seed for reproducibility), transformed through dbt:

- **staging** (`stg_*`, views): 1:1 with the raw seeds, light cleaning/casting.
- **marts** (`dim_customers`, `dim_products`, `fct_orders`, `fct_order_items`,
  tables): the documented, tested, analyst-facing layer. The agent only ever
  reads from here — never staging or raw seeds directly.

Run `dbt docs generate && dbt docs serve` inside `dbt_project/` for the full
interactive lineage graph and column-level documentation.

## Guardrails & limitations

- `run_sql` validates that the query is a single read-only `SELECT`/`WITH`
  statement via keyword/pattern checks, then executes over a **read-only**
  DuckDB connection as a second, structural layer — so even a gap in the text
  validator can't mutate data.
- The validator is regex/keyword-based, not a full SQL parser. That's an
  intentional, tested tradeoff for this project's scope — the read-only
  connection is the real backstop.
- Results are capped (`MAX_ROWS`, default 200) by wrapping every query in an
  outer `LIMIT`, rather than editing the query text.
- Groq's free tier has a hard daily token cap (100K tokens/day at time of
  writing) — no billing risk, but the agent will hit `RateLimitError` if you
  exhaust it in one sitting; the CLI catches this and prints a clear message
  instead of crashing.

## Testing

```bash
pytest -v
```

31 tests, no network calls (the LLM is mocked in `test_agent_loop.py`),
covering: guardrail SQL validation, dbt manifest parsing, tool execution
against a real temporary DuckDB, and the full agentic loop including retry-on-
SQL-error and the malformed-tool-call recovery path described above.

## Roadmap

- Streamlit UI wrapping the same `agent_loop`
- Ollama fallback for a fully offline mode (same `llm_client` interface)
- Chart rendering for time-series/top-N results

## License

MIT
