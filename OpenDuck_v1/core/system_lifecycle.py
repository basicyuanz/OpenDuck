"""
core/system_lifecycle.py - System lifecycle management.

This module handles system startup, resume, and shutdown operations.
"""

import json
import logging
import os
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Optional

from core.types import AgentState, Event, EventType, RuntimeState, ScheduleTask

logger = logging.getLogger(__name__)


class SystemLifecycle:
    """
    Manages system lifecycle: startup, resume, and shutdown.

    Handles state persistence and recovery.
    """

    def __init__(self, event_loop, storage_path: str):
        """
        Initialize the system lifecycle manager.

        Args:
            event_loop: The main event loop
            storage_path: Path to the storage directory
        """
        self.event_loop = event_loop
        self.storage_path = Path(storage_path)
        self.runtime_file = self.storage_path / "runtime_state.json"
        self.agent_state_file = self.storage_path / "agent_state.json"

        # Ensure storage directory exists
        self.storage_path.mkdir(parents=True, exist_ok=True)

        # Initialize state files
        self._initialize_state_files()

        # Load current states
        self.runtime_state: RuntimeState = self._load_runtime_state()
        self.agent_state: AgentState = self._load_agent_state()

    def _initialize_state_files(self) -> None:
        """Initialize state files if they don't exist."""
        if not self.runtime_file.exists():
            self._save_runtime_state(RuntimeState())
            logger.info(f"Created runtime state file: {self.runtime_file}")

        if not self.agent_state_file.exists():
            self._save_agent_state(AgentState())
            logger.info(f"Created agent state file: {self.agent_state_file}")

    def _load_runtime_state(self) -> RuntimeState:
        """Load runtime state from file."""
        with open(self.runtime_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("runtime_state.json must contain an object")
        return RuntimeState.from_dict(data)

    @staticmethod
    def _atomic_save(path: Path, data: Dict) -> None:
        temporary_path = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, prefix=f'.{path.stem}-', suffix='.tmp', delete=False) as f:
                temporary_path = Path(f.name)
                json.dump(data, f, indent=2, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temporary_path, path)
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)

    def _save_runtime_state(self, state: RuntimeState) -> None:
        """Save runtime state to file."""
        self._atomic_save(self.runtime_file, state.to_dict())

    def _load_agent_state(self) -> AgentState:
        """Load agent state from file."""
        with open(self.agent_state_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("agent_state.json must contain an object")
        return AgentState.from_dict(data)

    def _save_agent_state(self, state: AgentState) -> None:
        """Save agent state to file."""
        self._atomic_save(self.agent_state_file, state.to_dict())

    def start_system(self) -> Dict:
        """
        Start the system and handle resume logic.

        Returns:
            Dictionary with startup information
        """
        logger.info("Starting system...")

        # Increment startup count
        self.runtime_state.startup_count += 1

        # Check last shutdown time
        last_shutdown = self.runtime_state.last_shutdown_time
        downtime_seconds = None

        if last_shutdown:
            downtime = datetime.now() - last_shutdown
            downtime_seconds = downtime.total_seconds()
            logger.info(f"Time since last shutdown: {downtime}")
        else:
            logger.info("First system startup")

        # Check if daily summary was missed (system was down overnight)
        missed_daily_summary = False
        if last_shutdown and self.runtime_state.last_daily_summary_time:
            if last_shutdown.date() > self.runtime_state.last_daily_summary_time.date():
                missed_daily_summary = True

        # Create system resume event
        resume_event = Event(
            type=EventType.SYSTEM_RESUME,
            timestamp=datetime.now(),
            payload={
                "last_shutdown_time": last_shutdown.isoformat() if last_shutdown else None,
                "downtime_seconds": downtime_seconds,
                "missed_daily_summary": missed_daily_summary,
                "startup_count": self.runtime_state.startup_count
            }
        )

        # Save updated runtime state
        self._save_runtime_state(self.runtime_state)

        # Enqueue only after startup state is durable.
        self.event_loop.enqueue_event(resume_event)

        logger.info(f"System started (startup #{self.runtime_state.startup_count})")

        return {
            "last_shutdown": last_shutdown.isoformat() if last_shutdown else None,
            "downtime_seconds": downtime_seconds,
            "startup_count": self.runtime_state.startup_count,
            "missed_daily_summary": missed_daily_summary
        }

    def shutdown_system(self) -> bool:
        """
        Shutdown the system gracefully.

        Returns:
            True if shutdown was successful
        """
        logger.info("Shutting down system...")

        try:
            # Update runtime state
            self.runtime_state.last_shutdown_time = datetime.now()
            self._save_runtime_state(self.runtime_state)

            # Create system shutdown event
            shutdown_event = Event(
                type=EventType.SYSTEM_SHUTDOWN,
                timestamp=datetime.now(),
                payload={
                    "shutdown_time": datetime.now().isoformat(),
                    "total_conversations": self.runtime_state.total_conversations
                }
            )

            # Enqueue shutdown event
            self.event_loop.enqueue_event(shutdown_event)

            logger.info("System shutdown initiated")
            return True

        except Exception as e:
            logger.error(f"Error during shutdown: {e}", exc_info=True)
            return False

    def update_agent_state(self, updates: Dict) -> None:
        """
        Update agent state.

        Args:
            updates: Dictionary of state fields to update
        """
        for key, value in updates.items():
            if hasattr(self.agent_state, key):
                setattr(self.agent_state, key, value)

        self.agent_state.last_interaction = datetime.now()
        self._save_agent_state(self.agent_state)

    def get_agent_state(self) -> AgentState:
        """
        Get current agent state.

        Returns:
            Current agent state
        """
        return self.agent_state

    def get_runtime_state(self) -> RuntimeState:
        """
        Get current runtime state.

        Returns:
            Current runtime state
        """
        return self.runtime_state

    def increment_conversation_count(self) -> None:
        """Increment the total conversation count."""
        self.runtime_state.total_conversations += 1
        self._save_runtime_state(self.runtime_state)

    def record_daily_summary(self) -> None:
        """Record that daily summary was generated."""
        self.runtime_state.last_daily_summary_time = datetime.now()
        self._save_runtime_state(self.runtime_state)

    def record_weekly_summary(self) -> None:
        """Record that weekly summary was generated."""
        self.runtime_state.last_weekly_summary_time = datetime.now()
        self._save_runtime_state(self.runtime_state)

    def check_and_create_daily_reflection(self) -> bool:
        """
        Check if daily reflection is needed and create event if so.

        Returns:
            True if reflection event was created
        """
        now = datetime.now()
        last_summary = self.runtime_state.last_daily_summary_time

        # Create daily reflection if:
        # 1. Never done before, OR
        # 2. Last summary was yesterday or earlier
        should_reflect = False

        if last_summary is None:
            should_reflect = True
        elif last_summary.date() < now.date():
            # Check if it's late enough in the day (after 6 PM)
            if now.hour >= 18:
                should_reflect = True

        if should_reflect:
            event = Event(
                type=EventType.DAILY_REFLECTION,
                timestamp=now,
                payload={
                    "trigger": "scheduled" if now.hour >= 18 else "startup"
                }
            )
            self.event_loop.enqueue_event(event)
            return True

        return False
