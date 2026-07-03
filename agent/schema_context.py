"""Turn a dbt manifest.json into compact, LLM-friendly schema context.

Only mart models (models under a `marts/` path) are surfaced — that's the
documented, tested, analyst-facing layer, so it gives the LLM the best
grounding for SQL generation.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class ColumnInfo:
    name: str
    description: str


@dataclass
class ModelInfo:
    name: str
    description: str
    columns: list[ColumnInfo] = field(default_factory=list)


def load_manifest(path: str) -> dict:
    manifest_path = Path(path)
    if not manifest_path.exists():
        raise FileNotFoundError(
            f"dbt manifest not found at {path}. Run `dbt docs generate` "
            "inside dbt_project/ first."
        )
    with open(manifest_path) as f:
        return json.load(f)


def extract_model_metadata(manifest: dict) -> list[ModelInfo]:
    models = []
    for node in manifest.get("nodes", {}).values():
        if node.get("resource_type") != "model":
            continue
        if "marts/" not in node.get("path", ""):
            continue
        columns = [
            ColumnInfo(name=col_name, description=col.get("description", ""))
            for col_name, col in node.get("columns", {}).items()
        ]
        models.append(
            ModelInfo(
                name=node.get("alias", node["name"]),
                description=node.get("description", ""),
                columns=columns,
            )
        )
    return sorted(models, key=lambda m: m.name)


def format_schema_for_prompt(models: list[ModelInfo]) -> str:
    lines = []
    for model in models:
        lines.append(f"## {model.name}")
        if model.description:
            lines.append(model.description)
        for col in model.columns:
            if col.description:
                lines.append(f"- {col.name}: {col.description}")
            else:
                lines.append(f"- {col.name}")
        lines.append("")
    return "\n".join(lines).strip()


def get_model(models: list[ModelInfo], table_name: str) -> ModelInfo | None:
    for model in models:
        if model.name == table_name:
            return model
    return None
