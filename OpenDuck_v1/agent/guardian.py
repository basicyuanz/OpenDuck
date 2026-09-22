"""
agent/guardian.py - Guardian rule enforcement layer.

This module validates LLM outputs and protects against invalid operations.
"""

import json
import logging
import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from agent.persona import PersonaConfig

logger = logging.getLogger(__name__)


class Guardian:
    """
    Guardian layer that validates LLM outputs and enforces rules.
    """

    def __init__(self):
        """Initialize the guardian."""
        self.validation_errors: List[str] = []
        self.rejected_operations: List[Dict] = []

    def validate_llm_response(self, response: Dict[str, Any]) -> Tuple[bool, Optional[Dict]]:
        """
        Validate LLM response structure and content.

        Args:
            response: The LLM response to validate

        Returns:
            Tuple of (is_valid, corrected_response or None)
        """
        self.validation_errors = []

        # Check required fields
        required_fields = ['intent', 'confidence', 'response']
        for field in required_fields:
            if field not in response:
                self.validation_errors.append(f"Missing required field: {field}")

        if self.validation_errors:
            logger.warning(f"Validation errors: {self.validation_errors}")
            return False, None

        # Validate intent
        if not PersonaConfig.is_valid_intent(response.get('intent', '')):
            self.validation_errors.append(f"Invalid intent: {response.get('intent')}")
            # Try to correct
            response['intent'] = 'unknown'

        # Validate confidence
        confidence = response.get('confidence', 0.0)
        if not isinstance(confidence, (int, float)) or not (0.0 <= confidence <= 1.0):
            self.validation_errors.append(f"Invalid confidence: {confidence}")
            response['confidence'] = 0.5

        # Validate schedule updates
        if 'schedule_updates' in response:
            is_valid, corrected = self.validate_schedule_updates(
                response['schedule_updates']
            )
            response['schedule_updates'] = corrected or []

        # Validate agent state updates
        if 'agent_state_updates' in response:
            is_valid = self.validate_agent_state_updates(
                response['agent_state_updates']
            )
            if not is_valid:
                response['agent_state_updates'] = {}

        # Validate memory updates
        if 'memory_updates' in response:
            is_valid = self.validate_memory_updates(response['memory_updates'])
            if not is_valid:
                response['memory_updates'] = {}

        # Log validation result
        if self.validation_errors:
            logger.warning(f"Guardian corrected response: {self.validation_errors}")
            return True, response  # Return corrected response

        logger.info("Guardian validation passed")
        return True, response

    def validate_schedule_updates(self, updates: List[Dict]) -> Tuple[bool, Optional[List[Dict]]]:
        """
        Validate schedule updates.

        Args:
            updates: List of schedule updates

        Returns:
            Tuple of (is_valid, corrected_updates or None)
        """
        if not isinstance(updates, list):
            self.validation_errors.append("schedule_updates must be a list")
            return False, None

        corrected_updates = []

        for update in updates:
            if not isinstance(update, dict):
                self.validation_errors.append("Each schedule update must be an object")
                continue

            # Validate action
            action = update.get('action', '')
            if not PersonaConfig.is_valid_schedule_action(action):
                self.validation_errors.append(f"Invalid schedule action: {action}")
                continue

            if action == 'add' and ('task_time' not in update or not isinstance(update.get('description'), str) or not update['description'].strip()):
                self.validation_errors.append("Add requires task_time and description")
                continue
            if action in {'update', 'delete'} and not (update.get('task_id') or update.get('description')):
                self.validation_errors.append("Update/delete requires task_id or description")
                continue

            # Validate task_time format if present
            if 'task_time' in update:
                if not self._is_valid_datetime_format(update['task_time']):
                    self.validation_errors.append(f"Invalid datetime format: {update['task_time']}")
                    continue

            # Validate description
            if 'description' in update and (not isinstance(update['description'], str) or not update['description'].strip()):
                self.validation_errors.append("Invalid schedule description")
                continue
            if 'notify_window_minutes' in update and (
                not isinstance(update['notify_window_minutes'], int)
                or isinstance(update['notify_window_minutes'], bool)
                or update['notify_window_minutes'] < 0
            ):
                self.validation_errors.append("Invalid notification window")
                continue
            if 'status' in update and update['status'] not in {'pending', 'completed', 'missed'}:
                self.validation_errors.append("Invalid schedule status")
                continue

            corrected_updates.append(update)

        # Check for destructive operations
        if self._contains_destructive_operation(corrected_updates):
            # Check if this would delete ALL schedules
            if self._would_delete_all_schedules(corrected_updates):
                self.validation_errors.append("Guardian blocked: Cannot delete all schedules at once")
                return False, None

        return len(corrected_updates) > 0, corrected_updates if corrected_updates else None

    def validate_agent_state_updates(self, updates: Dict[str, Any]) -> bool:
        """
        Validate agent state updates.

        Args:
            updates: Agent state updates

        Returns:
            True if valid, False otherwise
        """
        if not isinstance(updates, dict):
            self.validation_errors.append("agent_state_updates must be an object")
            return False

        # Validate mode transitions if present
        if 'current_mode' in updates:
            # This will be validated by PersonaConfig during application
            pass

        # Validate other fields are reasonable
        allowed_fields = {
            'current_mode': str,
            'daily_task_asked': bool,
            'reflection_count': int,
            'consecutive_empty_count': int,
            'pending_schedule_asks': list
        }

        for field, expected_type in allowed_fields.items():
            if field in updates and not isinstance(updates[field], expected_type):
                self.validation_errors.append(
                    f"Invalid type for {field}: expected {expected_type.__name__}"
                )
                return False

        return True

    def validate_memory_updates(self, updates: Dict[str, Any]) -> bool:
        """
        Validate memory updates.

        Args:
            updates: Memory updates

        Returns:
            True if valid, False otherwise
        """
        if not isinstance(updates, dict):
            self.validation_errors.append("memory_updates must be an object")
            return False

        # Memory updates should be simple key-value pairs
        for key, value in updates.items():
            if not isinstance(key, str) or not key:
                self.validation_errors.append("Memory key must be a non-empty string")
                return False

            # Values should be strings or simple types
            if not isinstance(value, (str, int, float, bool, type(None))):
                self.validation_errors.append(f"Memory value for {key} must be a simple type")
                return False

        return True

    def _is_valid_datetime_format(self, dt_str: str) -> bool:
        """
        Check if datetime string is in valid ISO format.

        Args:
            dt_str: Datetime string to check

        Returns:
            True if valid, False otherwise
        """
        try:
            datetime.fromisoformat(dt_str.replace('Z', '+00:00'))
            return True
        except (ValueError, AttributeError):
            return False

    def _contains_destructive_operation(self, updates: List[Dict]) -> bool:
        """
        Check if updates contain destructive operations.

        Args:
            updates: List of updates

        Returns:
            True if destructive operation detected
        """
        return any(update.get('action') == 'delete' for update in updates)

    def _would_delete_all_schedules(self, updates: List[Dict]) -> bool:
        """
        Check if updates would delete all schedules.

        Args:
            updates: List of updates

        Returns:
            True if would delete all
        """
        # This is a simplified check - in reality, we'd need to know
        # the current schedule state
        delete_count = sum(1 for u in updates if u.get('action') == 'delete')

        # If there are multiple deletes, be cautious
        return delete_count >= 3

    def enforce_rate_limit(self, operation: str, user_id: str) -> bool:
        """
        Check if operation should be rate limited (placeholder).

        Args:
            operation: The operation to check
            user_id: User identifier

        Returns:
            True if allowed, False otherwise
        """
        # Note: The user specifically said not to implement rate limiting
        # This is a placeholder for future extension if needed
        return True

    def log_rejection(self, operation: Dict, reason: str) -> None:
        """
        Log a rejected operation.

        Args:
            operation: The rejected operation
            reason: Reason for rejection
        """
        rejection = {
            "operation": operation,
            "reason": reason,
            "timestamp": datetime.now().isoformat()
        }
        self.rejected_operations.append(rejection)
        logger.warning(f"Guardian rejected operation: {reason}")

    def get_validation_errors(self) -> List[str]:
        """
        Get list of validation errors.

        Returns:
            List of error messages
        """
        return self.validation_errors.copy()

    def get_rejected_operations(self) -> List[Dict]:
        """
        Get list of rejected operations.

        Returns:
            List of rejected operations
        """
        return self.rejected_operations.copy()
