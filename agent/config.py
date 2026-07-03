import os

from dotenv import load_dotenv

load_dotenv()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

DUCKDB_PATH = os.getenv("DUCKDB_PATH", "./warehouse/analytics.duckdb")
DBT_MANIFEST_PATH = os.getenv("DBT_MANIFEST_PATH", "./dbt_project/target/manifest.json")

MAX_RETRIES = int(os.getenv("MAX_RETRIES", "2"))
MAX_ROWS = int(os.getenv("MAX_ROWS", "200"))
