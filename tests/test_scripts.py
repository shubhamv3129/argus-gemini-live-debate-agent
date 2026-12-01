"""
Unit tests for scripts.py.
Validates the multilingual state-machine definitions, static script extraction,
classification prompt builder, and strict JSON schema response format builder.
"""

import scripts


def test_all_static_lines_deduplicates_and_covers_all_sections():
    """Verify all_static_lines returns unique non-empty lines for each language."""
    for lang in scripts.SUPPORTED_LANGUAGES:
        lines = scripts.all_static_lines(lang)
        assert len(lines) > 0
        assert len(lines) == len(set(lines))
        assert scripts.SCRIPTS[lang]["greeting"] in lines
        assert scripts.SCRIPTS[lang]["closed"] in lines
        assert scripts.SCRIPTS[lang]["escalation"] in lines


def test_build_classification_prompt_includes_state_context_and_intents():
    """Verify build_classification_prompt scopes prompt to valid state intents."""
    prompt = scripts.build_classification_prompt("ask_payment_date")
    assert scripts.FLOW["ask_payment_date"]["context"] in prompt
    for intent in scripts.FLOW["ask_payment_date"]["intents"]:
        assert f"- {intent}:" in prompt
    assert "- unclear:" in prompt


def test_build_response_format_schema_enum_matches_flow_state():
    """Verify build_response_format constructs a strict JSON schema for the state."""
    schema_wrapper = scripts.build_response_format("confirm_ptp")
    assert schema_wrapper["type"] == "json_schema"
    inner = schema_wrapper["json_schema"]["schema"]
    expected_enum = list(scripts.FLOW["confirm_ptp"]["intents"].keys()) + ["unclear"]
    assert inner["properties"]["intent"]["enum"] == expected_enum
    assert inner["required"] == ["intent", "details", "requires_human_review"]
    assert inner["additionalProperties"] is False
