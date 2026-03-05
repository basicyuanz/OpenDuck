"""
agent/persona.py - Persona configuration and references.

This file is now a compatibility wrapper - actual prompts are in prompts/ directory.
All personality content has been moved to markdown files.
Use persona_loader to get the system prompt.
"""

from typing import Dict

# Import from persona_protocol for backward compatibility
from agent.persona_protocol import (
    VALID_INTENTS,
    VALID_SCHEDULE_ACTIONS,
    VALID_SCHEDULE_STATUSES,
    AGENT_MODES,
    HIGH_CONFIDENCE,
    MEDIUM_CONFIDENCE,
    LOW_CONFIDENCE,
    MODE_TRANSITIONS,
    RESPONSE_SCHEMA_TEXT,
    is_valid_intent,
    is_valid_schedule_action,
    is_valid_schedule_status,
    is_valid_mode,
    can_transition_mode,
    get_confidence_level
)


class PersonaConfig:
    """Configuration for persona behavior - delegates to persona_protocol."""

    # Intent classifications
    VALID_INTENTS = VALID_INTENTS

    # Schedule action types
    VALID_SCHEDULE_ACTIONS = VALID_SCHEDULE_ACTIONS

    # Confidence thresholds
    HIGH_CONFIDENCE = HIGH_CONFIDENCE
    MEDIUM_CONFIDENCE = MEDIUM_CONFIDENCE
    LOW_CONFIDENCE = LOW_CONFIDENCE

    # Agent mode transitions
    MODE_TRANSITIONS = MODE_TRANSITIONS

    @classmethod
    def is_valid_intent(cls, intent: str) -> bool:
        """Check if intent is valid."""
        return is_valid_intent(intent)

    @classmethod
    def is_valid_schedule_action(cls, action: str) -> bool:
        """Check if schedule action is valid."""
        return is_valid_schedule_action(action)

    @classmethod
    def can_transition_mode(cls, from_mode: str, to_mode: str) -> bool:
        """Check if mode transition is allowed."""
        return can_transition_mode(from_mode, to_mode)


class Persona:
    """
    Deprecated: Use PersonaLoader instead.
    This class is kept for backward compatibility.
    """

    @classmethod
    def get_system_prompt(cls) -> str:
        """
        DEPRECATED: Use PersonaLoader instead.

        Returns:
            System prompt from loader
        """
        from agent.persona_loader import PersonaLoader
        loader = PersonaLoader()
        return loader.get_system_prompt()

    @classmethod
    def get_system_prompt_with_context(cls, context: Dict) -> str:
        """
        DEPRECATED: Use PersonaLoader + context_builder instead.

        Args:
            context: Context dictionary (ignored)

        Returns:
            System prompt from loader
        """
        return cls.get_system_prompt()
