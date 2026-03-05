"""
agent/planner.py - Planning module.

This module handles action planning and execution.
"""

import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


class Planner:
    """
    Planning module for action sequences and scheduling.
    """

    def __init__(self, scheduler_engine):
        """
        Initialize planner.

        Args:
            scheduler_engine: Scheduler engine instance
        """
        self.scheduler_engine = scheduler_engine
        self.planned_actions: List[Dict] = []

    def plan_actions(
        self,
        intent: str,
        context: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """
        Plan actions based on intent and context.

        Args:
            intent: Classified intent
            context: Current context

        Returns:
            List of planned actions
        """
        actions = []

        if intent == "schedule_add":
            actions = self._plan_schedule_creation(context)
        elif intent == "schedule_query":
            actions = self._plan_schedule_query(context)
        elif intent == "reflection":
            actions = self._plan_reflection(context)
        elif intent == "chat":
            actions = [{"type": "respond", "response": None}]

        return actions

    def _plan_schedule_creation(self, context: Dict[str, Any]) -> List[Dict]:
        """Plan schedule creation action."""
        return [
            {
                "type": "extract_time",
                "source": "message"
            },
            {
                "type": "confirm_schedule",
                "prompt": "Shall I add this to your schedule?"
            }
        ]

    def _plan_schedule_query(self, context: Dict[str, Any]) -> List[Dict]:
        """Plan schedule query action."""
        return [
            {
                "type": "get_schedule",
                "scope": context.get("query_scope", "today")
            },
            {
                "type": "format_response"
            }
        ]

    def _plan_reflection(self, context: Dict[str, Any]) -> List[Dict]:
        """Plan reflection action."""
        return [
            {
                "type": "generate_summary"
            },
            {
                "type": "update_memory"
            },
            {
                "type": "generate_insight"
            }
        ]

    def validate_plan(self, actions: List[Dict]) -> bool:
        """
        Validate a plan before execution.

        Args:
            actions: List of planned actions

        Returns:
            True if valid
        """
        if not actions:
            return False

        required_fields = ['type']
        for action in actions:
            if not all(field in action for field in required_fields):
                logger.warning(f"Invalid action: {action}")
                return False

        return True

    def create_schedule_task(
        self,
        description: str,
        task_time: datetime,
        notify_window: int = 30
    ) -> Dict[str, Any]:
        """
        Create a new schedule task.

        Args:
            description: Task description
            task_time: Scheduled time
            notify_window: Notification window in minutes

        Returns:
            Task creation dictionary
        """
        import uuid

        return {
            "action": "add",
            "task_id": str(uuid.uuid4()),
            "task_time": task_time.isoformat(),
            "description": description,
            "notify_window_minutes": notify_window
        }

    def estimate_task_duration(
        self,
        description: str
    ) -> Optional[int]:
        """
        Estimate task duration in minutes.

        Args:
            description: Task description

        Returns:
            Estimated duration in minutes or None
        """
        # Simple heuristic-based estimation
        description_lower = description.lower()

        # Meeting patterns
        if "meeting" in description_lower or "call" in description_lower:
            return 30

        # Break patterns
        if "break" in description_lower or "lunch" in description_lower:
            return 60

        # Work patterns
        if "work" in description_lower or "focus" in description_lower:
            return 120

        # Default
        return 60
