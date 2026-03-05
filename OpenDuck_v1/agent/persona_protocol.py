"""
agent/persona_protocol.py - Protocol definitions for LLM output.

This file contains ONLY structural protocol rules - no personality text.
"""

from typing import Dict, List, Set


# Valid intent classifications
VALID_INTENTS: Set[str] = {
    "chat",
    "schedule_query",
    "schedule_add",
    "schedule_update",
    "schedule_delete",
    "reflection",
    "question",
    "task_request",
    "unknown"
}

# Valid schedule action types
VALID_SCHEDULE_ACTIONS: Set[str] = {"add", "update", "delete"}

# Valid schedule statuses
VALID_SCHEDULE_STATUSES: Set[str] = {"pending", "notified", "completed", "missed"}

# Agent mode definitions
AGENT_MODES: Set[str] = {"idle", "conversational", "scheduling", "reflection"}

# Confidence thresholds
HIGH_CONFIDENCE = 0.8
MEDIUM_CONFIDENCE = 0.5
LOW_CONFIDENCE = 0.3

# Mode transition rules
MODE_TRANSITIONS: Dict[str, Set[str]] = {
    "idle": {"conversational", "scheduling"},
    "conversational": {"idle", "scheduling"},
    "scheduling": {"idle", "conversational"},
    "reflection": {"idle"}
}

# JSON Response Schema - This text is appended to system prompt
RESPONSE_SCHEMA_TEXT: str = """
## OUTPUT PROTOCOL (MANDATORY)

You MUST respond with valid JSON only. No Markdown, no explanations.

Response schema:
{
    "intent": "one of: chat, schedule_query, schedule_add, schedule_update, schedule_delete, reflection, question, task_request, unknown",
    "confidence": 0.0_to_1.0,
    "response": "your response text to the user",
    "memory_updates": {"key": "value"} or {},
    "schedule_updates": [
        {
            "action": "add|update|delete",
            "task_id": "uuid_or_new",
            "task_time": "YYYY-MM-DDTHH:MM:SS",
            "description": "task description"
        }
    ] or [],
    "agent_state_updates": {"field": "value"} or {},
    "reflection_required": true_or_false
}

RULES:
1. intent must be one of the valid intents listed above
2. confidence must be a number between 0.0 and 1.0
3. response must be a string (your message to the user)
4. memory_updates must be an object or empty {}
5. schedule_updates must be an array or empty []
6. agent_state_updates must be an object or empty {}
7. reflection_required must be a boolean
8. NEVER return anything except valid JSON
9. NEVER return Markdown code blocks
10. NEVER return natural language explanations

Example valid response:
{"intent":"chat","confidence":0.9,"response":"Hello! How can I help you today?","memory_updates":{},"schedule_updates":[],"agent_state_updates":{},"reflection_required":false}
"""


def is_valid_intent(intent: str) -> bool:
    """Check if intent is valid."""
    return intent in VALID_INTENTS


def is_valid_schedule_action(action: str) -> bool:
    """Check if schedule action is valid."""
    return action in VALID_SCHEDULE_ACTIONS


def is_valid_schedule_status(status: str) -> bool:
    """Check if schedule status is valid."""
    return status in VALID_SCHEDULE_STATUSES


def is_valid_mode(mode: str) -> bool:
    """Check if agent mode is valid."""
    return mode in AGENT_MODES


def can_transition_mode(from_mode: str, to_mode: str) -> bool:
    """Check if mode transition is allowed."""
    if from_mode not in MODE_TRANSITIONS:
        return True
    return to_mode in MODE_TRANSITIONS.get(from_mode, set())


def get_confidence_level(confidence: float) -> str:
    """Get confidence level label."""
    if confidence >= HIGH_CONFIDENCE:
        return "high"
    elif confidence >= MEDIUM_CONFIDENCE:
        return "medium"
    else:
        return "low"
