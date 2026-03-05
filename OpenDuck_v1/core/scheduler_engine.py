"""
core/scheduler_engine.py - Scheduler engine for time-based task triggering.

This module implements the 15-minute scheduling check with time window model.
"""

import json
import logging
import os
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional

from core.types import Event, EventType, ScheduleTask

logger = logging.getLogger(__name__)


class SchedulerEngine:
    """
    Scheduler engine that checks for schedule triggers on a configurable interval.

    Uses a time window model where tasks are triggered when current time
    falls within [task_time - notify_window_minutes, task_time].
    """

    DEFAULT_CHECK_INTERVAL = 15

    def __init__(self, event_loop, storage_path: str, config: Optional[Dict] = None):
        """
        Initialize the scheduler engine.

        Args:
            event_loop: The main event loop for dispatching events
            storage_path: Path to the storage directory
            config: Optional configuration dictionary
        """
        self.event_loop = event_loop
        self.storage_path = Path(storage_path)

        # Load config
        scheduler_config = config.get("scheduler", {}) if config else {}
        self.CHECK_INTERVAL_MINUTES = scheduler_config.get(
            "check_interval_minutes",
            self.DEFAULT_CHECK_INTERVAL
        )
        self.DEFAULT_NOTIFY_WINDOW = scheduler_config.get(
            "default_notify_window_minutes",
            30
        )
        self.schedule_file = self.storage_path / "schedule.json"
        self._running = False
        self._scheduler_thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self._tasks: Dict[str, ScheduleTask] = {}

        # Ensure storage directory exists
        self.storage_path.mkdir(parents=True, exist_ok=True)

        # Initialize schedule file if it doesn't exist
        self._initialize_schedule_file()

    def _initialize_schedule_file(self) -> None:
        """Initialize the schedule.json file if it doesn't exist."""
        if not self.schedule_file.exists():
            self._save_tasks({})
            logger.info(f"Created schedule file: {self.schedule_file}")

    def load_tasks(self) -> None:
        """Load tasks from the schedule file."""
        try:
            with open(self.schedule_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                self._tasks = {
                    task_id: ScheduleTask.from_dict(task_data)
                    for task_id, task_data in data.items()
                }
            logger.info(f"Loaded {len(self._tasks)} schedule tasks")
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse schedule file: {e}")
            self._tasks = {}
        except Exception as e:
            logger.error(f"Failed to load schedule: {e}", exc_info=True)
            self._tasks = {}

    def _save_tasks(self, tasks: Dict[str, ScheduleTask]) -> None:
        """
        Save tasks to the schedule file.

        Args:
            tasks: Dictionary of tasks to save
        """
        try:
            data = {
                task_id: task.to_dict()
                for task_id, task in tasks.items()
            }
            with open(self.schedule_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.error(f"Failed to save schedule: {e}", exc_info=True)

    def add_task(self, task: ScheduleTask) -> bool:
        """
        Add a new schedule task.

        Args:
            task: The task to add

        Returns:
            True if added successfully, False otherwise
        """
        with self._lock:
            if task.id in self._tasks:
                logger.warning(f"Task {task.id} already exists")
                return False

            self._tasks[task.id] = task
            self._save_tasks(self._tasks)
            logger.info(f"Added task: {task.id} - {task.description}")
            return True

    def update_task(self, task_id: str, updates: Dict) -> bool:
        """
        Update an existing schedule task.

        Args:
            task_id: The ID of the task to update
            updates: Dictionary of fields to update

        Returns:
            True if updated successfully, False otherwise
        """
        with self._lock:
            if task_id not in self._tasks:
                logger.warning(f"Task {task_id} not found")
                return False

            task = self._tasks[task_id]
            for key, value in updates.items():
                if hasattr(task, key):
                    setattr(task, key, value)
            task.updated_at = datetime.now()

            self._tasks[task_id] = task
            self._save_tasks(self._tasks)
            logger.info(f"Updated task: {task_id}")
            return True

    def delete_task(self, task_id: str) -> bool:
        """
        Delete a schedule task.

        Args:
            task_id: The ID of the task to delete

        Returns:
            True if deleted successfully, False otherwise
        """
        with self._lock:
            if task_id not in self._tasks:
                logger.warning(f"Task {task_id} not found")
                return False

            del self._tasks[task_id]
            self._save_tasks(self._tasks)
            logger.info(f"Deleted task: {task_id}")
            return True

    def get_tasks(self) -> List[ScheduleTask]:
        """
        Get all schedule tasks.

        Returns:
            List of all tasks
        """
        return list(self._tasks.values())

    def get_pending_tasks(self) -> List[ScheduleTask]:
        """
        Get all pending tasks.

        Returns:
            List of pending tasks
        """
        return [task for task in self._tasks.values() if task.status == "pending"]

    def get_task_by_id(self, task_id: str) -> Optional[ScheduleTask]:
        """
        Get a task by ID.

        Args:
            task_id: The task ID

        Returns:
            The task or None if not found
        """
        return self._tasks.get(task_id)

    def start(self) -> None:
        """Start the scheduler engine."""
        if self._running:
            logger.warning("Scheduler engine is already running")
            return

        self.load_tasks()
        self._running = True
        self._scheduler_thread = threading.Thread(target=self._run_scheduler, daemon=True)
        self._scheduler_thread.start()
        logger.info("Scheduler engine started")

    def stop(self, timeout: float = 5.0) -> None:
        """
        Stop the scheduler engine.

        Args:
            timeout: Maximum time to wait for the scheduler thread
        """
        if not self._running:
            logger.warning("Scheduler engine is not running")
            return

        logger.info("Stopping scheduler engine...")
        self._running = False

        if self._scheduler_thread and self._scheduler_thread.is_alive():
            self._scheduler_thread.join(timeout=timeout)

        logger.info("Scheduler engine stopped")

    def _run_scheduler(self) -> None:
        """
        Main scheduler loop that runs every 15 minutes.
        """
        while self._running:
            try:
                self._check_schedules()
            except Exception as e:
                logger.error(f"Error in scheduler: {e}", exc_info=True)

            # Sleep for 15 minutes or until stopped
            for _ in range(self.CHECK_INTERVAL_MINUTES * 60):
                if not self._running:
                    break
                time.sleep(1)

    def _check_schedules(self) -> None:
        """Check for schedule triggers and dispatch events."""
        now = datetime.now()
        logger.debug(f"Checking schedules at {now}")

        with self._lock:
            tasks_to_check = [
                (task_id, task)
                for task_id, task in self._tasks.items()
                if task.status == "pending"
            ]

        triggered_count = 0
        for task_id, task in tasks_to_check:
            # Check if within notification window
            window_start = task.task_time - timedelta(minutes=task.notify_window_minutes)
            window_end = task.task_time

            if window_start <= now <= window_end:
                # Trigger the schedule event
                event = Event(
                    type=EventType.SCHEDULE_TRIGGER,
                    timestamp=now,
                    payload={
                        "task_id": task_id,
                        "description": task.description,
                        "task_time": task.task_time.isoformat()
                    }
                )
                self.event_loop.enqueue_event(event)

                # Update task status to notified
                task.status = "notified"
                task.notification_history.append({
                    "notified_at": now.isoformat(),
                    "event_id": event.event_id
                })
                task.updated_at = now
                self._tasks[task_id] = task

                triggered_count += 1
                logger.info(f"Triggered schedule: {task_id} - {task.description}")

        # Check for missed tasks
        missed_count = 0
        with self._lock:
            for task_id, task in self._tasks.items():
                if task.status == "pending" and now > task.task_time:
                    task.status = "missed"
                    task.updated_at = now
                    self._tasks[task_id] = task
                    missed_count += 1
                    logger.warning(f"Task missed: {task_id} - {task.description}")

        # Save if any changes
        if triggered_count > 0 or missed_count > 0:
            self._save_tasks(self._tasks)

        if triggered_count > 0:
            logger.info(f"Triggered {triggered_count} schedule tasks")
        if missed_count > 0:
            logger.warning(f"Marked {missed_count} tasks as missed")

    def force_check(self) -> None:
        """Force an immediate schedule check."""
        self._check_schedules()
