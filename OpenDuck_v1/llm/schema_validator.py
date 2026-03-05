"""
llm/schema_validator.py - Schema validator for LLM outputs.

This module validates LLM output schemas.
"""

import json
import logging
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)


class SchemaValidator:
    """
    Validates LLM output against expected schemas.
    """

    # Response schema for brain output
    BRAIN_RESPONSE_SCHEMA = {
        "type": "object",
        "required": ["intent", "confidence", "response"],
        "properties": {
            "intent": {"type": "string"},
            "confidence": {"type": "number", "minimum": 0, "maximum": 1},
            "response": {"type": "string"},
            "memory_updates": {"type": "object"},
            "schedule_updates": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "action": {"type": "string", "enum": ["add", "update", "delete"]},
                        "task_id": {"type": "string"},
                        "task_time": {"type": "string"},
                        "description": {"type": "string"}
                    }
                }
            },
            "agent_state_updates": {"type": "object"},
            "reflection_required": {"type": "boolean"}
        }
    }

    # Schedule task schema
    SCHEDULE_TASK_SCHEMA = {
        "type": "object",
        "required": ["id", "task_time", "description"],
        "properties": {
            "id": {"type": "string"},
            "task_time": {"type": "string"},
            "description": {"type": "string"},
            "status": {"type": "string", "enum": ["pending", "notified", "completed", "missed"]},
            "notify_window_minutes": {"type": "integer", "minimum": 0}
        }
    }

    def __init__(self):
        """Initialize schema validator."""
        self.validation_errors: List[str] = []

    def validate_brain_response(self, data: Dict) -> Tuple[bool, Optional[Dict]]:
        """
        Validate brain response against schema.

        Args:
            data: Response data to validate

        Returns:
            Tuple of (is_valid, corrected_data)
        """
        self.validation_errors = []

        # Check required fields
        required = self.BRAIN_RESPONSE_SCHEMA.get("required", [])
        for field in required:
            if field not in data:
                self.validation_errors.append(f"Missing required field: {field}")

        if self.validation_errors:
            return False, None

        # Validate intent
        if "intent" in data:
            valid_intents = [
                "chat", "schedule_query", "schedule_add", "schedule_update",
                "schedule_delete", "reflection", "question", "task_request", "unknown"
            ]
            if data["intent"] not in valid_intents:
                self.validation_errors.append(f"Invalid intent: {data['intent']}")
                data["intent"] = "unknown"

        # Validate confidence
        if "confidence" in data:
            try:
                conf = float(data["confidence"])
                if conf < 0 or conf > 1:
                    self.validation_errors.append("Confidence out of range")
                    data["confidence"] = max(0, min(1, conf))
            except (ValueError, TypeError):
                self.validation_errors.append("Invalid confidence value")
                data["confidence"] = 0.5

        # Validate schedule updates
        if "schedule_updates" in data:
            data["schedule_updates"] = self._validate_schedule_updates(
                data["schedule_updates"]
            )

        # Validate memory updates
        if "memory_updates" in data:
            if not isinstance(data["memory_updates"], dict):
                self.validation_errors.append("memory_updates must be an object")
                data["memory_updates"] = {}

        # Validate agent state updates
        if "agent_state_updates" in data:
            if not isinstance(data["agent_state_updates"], dict):
                self.validation_errors.append("agent_state_updates must be an object")
                data["agent_state_updates"] = {}

        # Validate reflection_required
        if "reflection_required" in data:
            if not isinstance(data["reflection_required"], bool):
                self.validation_errors.append("reflection_required must be boolean")
                data["reflection_required"] = False

        if self.validation_errors:
            logger.warning(f"Schema validation errors: {self.validation_errors}")
            return True, data  # Return corrected data

        return True, data

    def _validate_schedule_updates(self, updates: List) -> List:
        """
        Validate schedule updates.

        Args:
            updates: List of schedule updates

        Returns:
            Validated updates
        """
        if not isinstance(updates, list):
            return []

        valid_updates = []
        for update in updates:
            if not isinstance(update, dict):
                continue

            # Validate action
            if "action" in update:
                if update["action"] not in ["add", "update", "delete"]:
                    continue

            # Validate task_id
            if "task_id" not in update or not update["task_id"]:
                continue

            # Validate description
            if "description" not in update or not update["description"]:
                continue

            valid_updates.append(update)

        return valid_updates

    def validate_schedule_task(self, data: Dict) -> Tuple[bool, Optional[Dict]]:
        """
        Validate schedule task against schema.

        Args:
            data: Task data to validate

        Returns:
            Tuple of (is_valid, corrected_data)
        """
        self.validation_errors = []

        # Check required fields
        required = self.SCHEDULE_TASK_SCHEMA.get("required", [])
        for field in required:
            if field not in data:
                self.validation_errors.append(f"Missing required field: {field}")

        if self.validation_errors:
            return False, None

        # Validate status
        if "status" in data:
            valid_statuses = ["pending", "notified", "completed", "missed"]
            if data["status"] not in valid_statuses:
                data["status"] = "pending"

        # Validate notify_window_minutes
        if "notify_window_minutes" in data:
            try:
                window = int(data["notify_window_minutes"])
                if window < 0:
                    data["notify_window_minutes"] = 30
            except (ValueError, TypeError):
                data["notify_window_minutes"] = 30

        return True, data

    def validate_json(self, json_str: str) -> Tuple[bool, Optional[Dict]]:
        """
        Validate JSON string.

        Args:
            json_str: JSON string to validate

        Returns:
            Tuple of (is_valid, parsed_data)
        """
        try:
            data = json.loads(json_str)
            return True, data
        except json.JSONDecodeError as e:
            self.validation_errors.append(f"JSON parse error: {e}")
            return False, None

    def get_errors(self) -> List[str]:
        """
        Get validation errors.

        Returns:
            List of error messages
        """
        return self.validation_errors.copy()
