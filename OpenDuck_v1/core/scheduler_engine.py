"""
core/scheduler_engine.py - Scheduler engine for time-based task triggering.

This module implements the 15-minute scheduling check with time window model.
"""

import json
import logging
import os
import threading
import time
import tempfile
from copy import deepcopy
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional
from zoneinfo import ZoneInfo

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
        self.timezone = ZoneInfo(scheduler_config.get("timezone", "Asia/Shanghai"))
        self.schedule_file = self.storage_path / "schedule.json"
        self._running = False
        self._scheduler_thread: Optional[threading.Thread] = None
        self._lock = threading.RLock()
        self._tasks: Dict[str, ScheduleTask] = {}

        # Ensure storage directory exists
        self.storage_path.mkdir(parents=True, exist_ok=True)

        # Initialize schedule file if it doesn't exist
        self._initialize_schedule_file()

    def _initialize_schedule_file(self) -> None:
        """Initialize the schedule.json file if it doesn't exist."""
        if not self.schedule_file.exists():
            if not self._save_tasks({}):
                raise OSError(f"Could not initialize schedule file: {self.schedule_file}")
            logger.info(f"Created schedule file: {self.schedule_file}")

    def load_tasks(self) -> None:
        """Load tasks from the schedule file."""
        with self._lock:
            with open(self.schedule_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                if not isinstance(data, dict):
                    raise ValueError("schedule.json must contain an object")
                self._tasks = {
                    task_id: self._normalize_task(ScheduleTask.from_dict(task_data))
                    for task_id, task_data in data.items()
                }
            # An interrupted process may have saved a dispatch before delivery.
            # Retry it after restart; the later SQLite outbox will provide stronger deduplication.
            recovering = False
            for task in self._tasks.values():
                if task.status == "dispatching":
                    task.status = "pending"
                    recovering = True
            if recovering and not self._save_tasks(self._tasks):
                raise OSError("Could not persist recovered schedule tasks")
        logger.info(f"Loaded {len(self._tasks)} schedule tasks")

    def _normalize_task(self, task: ScheduleTask) -> ScheduleTask:
        task = deepcopy(task)
        if not isinstance(task.task_time, datetime):
            raise ValueError("task_time must be a datetime")
        if task.task_time.tzinfo is None:
            task.task_time = task.task_time.replace(tzinfo=self.timezone)
        else:
            task.task_time = task.task_time.astimezone(self.timezone)
        if not isinstance(task.notify_window_minutes, int) or isinstance(task.notify_window_minutes, bool) or task.notify_window_minutes < 0:
            raise ValueError("notify_window_minutes must be a nonnegative integer")
        if not isinstance(task.description, str) or not task.description.strip():
            raise ValueError("description is required")
        return task

    def _save_tasks(self, tasks: Dict[str, ScheduleTask]) -> bool:
        """
        Save tasks to the schedule file.

        Args:
            tasks: Dictionary of tasks to save
        """
        temporary_path = None
        try:
            data = {
                task_id: task.to_dict()
                for task_id, task in tasks.items()
            }
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=self.storage_path, prefix='.schedule-', suffix='.tmp', delete=False) as f:
                temporary_path = Path(f.name)
                json.dump(data, f, indent=2, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temporary_path, self.schedule_file)
            return True
        except Exception as e:
            logger.error(f"Failed to save schedule: {e}", exc_info=True)
            return False
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)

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

            try:
                task = self._normalize_task(task)
            except (ValueError, TypeError) as e:
                logger.warning("Invalid schedule task: %s", e)
                return False
            updated_tasks = {**self._tasks, task.id: task}
            if not self._save_tasks(updated_tasks):
                return False
            self._tasks = updated_tasks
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

            task = deepcopy(self._tasks[task_id])
            if set(updates) - {"task_time", "description", "status", "notify_window_minutes"}:
                return False
            for key, value in updates.items():
                if key == "task_time" and isinstance(value, str):
                    try:
                        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
                    except ValueError:
                        return False
                setattr(task, key, value)
            if task.status not in {"pending", "notified", "completed", "missed"}:
                return False
            try:
                task = self._normalize_task(task)
            except (ValueError, TypeError):
                return False
            task.updated_at = datetime.now(self.timezone)

            updated_tasks = {**self._tasks, task_id: task}
            if not self._save_tasks(updated_tasks):
                return False
            self._tasks = updated_tasks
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

            updated_tasks = {key: value for key, value in self._tasks.items() if key != task_id}
            if not self._save_tasks(updated_tasks):
                return False
            self._tasks = updated_tasks
            logger.info(f"Deleted task: {task_id}")
            return True

    def get_tasks(self) -> List[ScheduleTask]:
        """
        Get all schedule tasks.

        Returns:
            List of all tasks
        """
        with self._lock:
            return deepcopy(list(self._tasks.values()))

    def get_pending_tasks(self) -> List[ScheduleTask]:
        """
        Get all pending tasks.

        Returns:
            List of pending tasks
        """
        with self._lock:
            return deepcopy([task for task in self._tasks.values() if task.status == "pending"])

    def get_task_by_id(self, task_id: str) -> Optional[ScheduleTask]:
        """
        Get a task by ID.

        Args:
            task_id: The task ID

        Returns:
            The task or None if not found
        """
        with self._lock:
            return deepcopy(self._tasks.get(task_id))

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
        now = datetime.now(self.timezone)
        logger.debug(f"Checking schedules at {now}")
        with self._lock:
            for task_id, current in list(self._tasks.items()):
                if current.status != "pending":
                    continue
                task = deepcopy(current)
                window_start = task.task_time - timedelta(minutes=task.notify_window_minutes)
                if now < window_start:
                    continue
                # Keep trying an overdue reminder for 24 hours, including after a restart.
                if now > task.task_time + timedelta(hours=24):
                    task.status = "missed"
                    task.updated_at = now
                    updated_tasks = {**self._tasks, task_id: task}
                    if self._save_tasks(updated_tasks):
                        self._tasks = updated_tasks
                    continue

                event = Event(
                    type=EventType.SCHEDULE_TRIGGER,
                    timestamp=now,
                    payload={
                        "task_id": task_id,
                        "description": task.description,
                        "task_time": task.task_time.isoformat()
                    }
                )
                task.status = "dispatching"
                task.updated_at = now
                task.notification_history.append({
                    "event_id": event.event_id,
                    "queued_at": now.isoformat(),
                    "delivery_status": "pending"
                })
                updated_tasks = {**self._tasks, task_id: task}
                if not self._save_tasks(updated_tasks):
                    continue
                self._tasks = updated_tasks
                try:
                    self.event_loop.enqueue_event(event)
                except Exception:
                    logger.exception("Could not enqueue schedule notification")
                    self.record_delivery(task_id, event.event_id, False)

    def record_delivery(self, task_id: str, event_id: str, delivered: bool) -> bool:
        """Acknowledge a dispatched reminder after the transport returns."""
        with self._lock:
            current = self._tasks.get(task_id)
            if current is None or current.status != "dispatching":
                return False
            task = deepcopy(current)
            if not task.notification_history or task.notification_history[-1].get("event_id") != event_id:
                return False
            task.status = "notified" if delivered else "pending"
            task.updated_at = datetime.now(self.timezone)
            task.notification_history[-1]["delivery_status"] = "delivered" if delivered else "failed"
            task.notification_history[-1]["acknowledged_at"] = task.updated_at.isoformat()
            updated_tasks = {**self._tasks, task_id: task}
            saved = self._save_tasks(updated_tasks)
            self._tasks = updated_tasks
            return saved

    def force_check(self) -> None:
        """Force an immediate schedule check."""
        self._check_schedules()
