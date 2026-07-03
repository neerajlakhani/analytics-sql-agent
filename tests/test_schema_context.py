from agent.schema_context import extract_model_metadata, format_schema_for_prompt, get_model


def test_extract_model_metadata_includes_only_marts(fake_manifest):
    models = extract_model_metadata(fake_manifest)
    names = [m.name for m in models]

    assert "fct_orders" in names
    assert "dim_customers" in names
    assert "stg_orders" not in names
    assert "customers" not in names


def test_extract_model_metadata_captures_columns_and_descriptions(fake_manifest):
    models = extract_model_metadata(fake_manifest)
    fct_orders = get_model(models, "fct_orders")

    assert fct_orders is not None
    assert fct_orders.description == "One row per order."
    col_names = [c.name for c in fct_orders.columns]
    assert col_names == ["order_id", "revenue"]
    assert fct_orders.columns[0].description == "Primary key of the order."


def test_get_model_returns_none_for_unknown_table(fake_manifest):
    models = extract_model_metadata(fake_manifest)
    assert get_model(models, "does_not_exist") is None


def test_format_schema_for_prompt_contains_table_and_column_text(fake_manifest):
    models = extract_model_metadata(fake_manifest)
    text = format_schema_for_prompt(models)

    assert "fct_orders" in text
    assert "Primary key of the order." in text
    assert "dim_customers" in text
    assert "stg_orders" not in text
