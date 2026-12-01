"""
Unit tests for backend/grounding.py.
Validates the debate topic, grounding facts, and system instruction formatting.
"""

import grounding


def test_debate_topic_is_defined():
    """Verify the clinical hepatology debate motion is non-empty."""
    assert isinstance(grounding.DEBATE_TOPIC, str)
    assert "Hepatologist" in grounding.DEBATE_TOPIC


def test_grounding_facts_cover_core_sections():
    """Verify grounding facts contain all expected evidence domains."""
    facts = grounding.GROUNDING_FACTS
    assert "DIAGNOSTIC SUPERIORITY" in facts
    assert "MEDICAL KNOWLEDGE" in facts
    assert "SCALE, ACCESS & WORKFORCE ARITHMETIC" in facts
    assert "TRANSPLANT ALLOCATION" in facts
    assert "COMMON COUNTERARGUMENTS & REBUTTALS" in facts


def test_system_instruction_embeds_topic_facts_and_style_rules():
    """Verify SYSTEM_INSTRUCTION interpolates topic, facts, and spoken-debate rules."""
    instruction = grounding.SYSTEM_INSTRUCTION
    assert grounding.DEBATE_TOPIC in instruction
    assert grounding.GROUNDING_FACTS.strip() in instruction
    assert "Argus" in instruction
    assert "FOR the motion" in instruction
    assert "Never use markdown" in instruction
