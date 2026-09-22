"""
core/daily_memory_manager.py - Daily memory management at midnight.

This module handles the automatic archiving of daily chat history
to long-term memory at midnight (00:00).
"""

import logging
import threading
import time
from datetime import datetime, timedelta
from typing import Optional

from core.types import Event, EventType

logger = logging.getLogger(__name__)


class DailyMemoryManager:
    """
    Manages daily memory operations at midnight.

    Functions:
    - Automatically archive daily chat history at 00:00
    - Check on startup if the day has changed since last run
    - Provide utilities for memory compression
    """

    def __init__(
        self,
        event_loop,
        memory_manager,
        system_lifecycle,
        config: Optional[dict] = None
    ):
        """
        Initialize the daily memory manager.

        Args:
            event_loop: The main event loop for dispatching events
            memory_manager: Memory manager instance
            system_lifecycle: System lifecycle instance
            config: Optional configuration dictionary
        """
        self.event_loop = event_loop
        self.memory_manager = memory_manager
        self.system_lifecycle = system_lifecycle

        self._running = False
        self._monitor_thread: Optional[threading.Thread] = None
        self._last_check_date: Optional[datetime] = None
        self._last_reflection_enqueue_at = None
        self._lock = threading.Lock()
        reflection_time = (config or {}).get("system", {}).get("daily_reflection_time", "18:00")
        try:
            self._reflection_hour, self._reflection_minute = map(int, reflection_time.split(":"))
            if not (0 <= self._reflection_hour < 24 and 0 <= self._reflection_minute < 60):
                raise ValueError
        except (ValueError, AttributeError):
            raise ValueError("system.daily_reflection_time must be HH:MM")

        logger.info("Daily memory manager initialized")

    def start(self) -> None:
        """Start the daily memory manager."""
        if self._running:
            logger.warning("Daily memory manager is already running")
            return

        # Check if day has changed since last run
        self._check_day_change_on_startup()
        self._last_check_date = datetime.now().date()

        self._running = True
        self._monitor_thread = threading.Thread(target=self._run_monitor, daemon=True)
        self._monitor_thread.start()
        logger.info("Daily memory manager started")

    def stop(self, timeout: float = 5.0) -> None:
        """Stop the daily memory manager."""
        if not self._running:
            return

        logger.info("Stopping daily memory manager...")
        self._running = False

        if self._monitor_thread and self._monitor_thread.is_alive():
            self._monitor_thread.join(timeout=timeout)

        logger.info("Daily memory manager stopped")

    def _check_day_change_on_startup(self) -> None:
        """Check if the day has changed since last run and archive if needed."""
        runtime_state = self.system_lifecycle.get_runtime_state()
        if runtime_state.last_shutdown_time:
            last_date = runtime_state.last_shutdown_time.date()
            current_date = datetime.now().date()
            if last_date != current_date:
                logger.info("Archiving chat history from %s before startup", last_date)
                if not self._archive_daily_memory(last_date):
                    raise RuntimeError(f"Could not archive chat history for {last_date}")

    def _run_monitor(self) -> None:
        """Main monitoring loop that checks for midnight (hourly)."""
        while self._running:
            try:
                self._check_midnight()
                self._check_reflection_due()
            except Exception as e:
                logger.error(f"Error in daily memory monitor: {e}", exc_info=True)

            # Check every minute (but only perform check at top of hour)
            for _ in range(60):
                if not self._running:
                    break
                time.sleep(1)

    def _check_midnight(self) -> None:
        """Check if it's midnight and archive if needed."""
        now = datetime.now()

        with self._lock:
            if self._last_check_date is None:
                self._last_check_date = now.date()
                return

            current_date = now.date()

            if current_date != self._last_check_date:
                # Day has changed! Archive yesterday's memory
                yesterday = self._last_check_date
                logger.info(f"Midnight reached! Archiving memory for {yesterday}")
                if self._archive_daily_memory(yesterday):
                    self._last_check_date = current_date

    def _check_reflection_due(self) -> None:
        """Queue one daily reflection at or after the configured local time."""
        now = datetime.now()
        if (now.hour, now.minute) < (self._reflection_hour, self._reflection_minute):
            return
        today = now.date()
        if self._last_reflection_enqueue_at and self._last_reflection_enqueue_at.date() == today and now - self._last_reflection_enqueue_at < timedelta(hours=1):
            return
        last_summary = self.system_lifecycle.get_runtime_state().last_daily_summary_time
        if last_summary and last_summary.date() == today:
            return
        self.event_loop.enqueue_event(Event(
            type=EventType.DAILY_REFLECTION,
            timestamp=now,
            payload={"trigger": "scheduled"}
        ))
        self._last_reflection_enqueue_at = now

    def _archive_daily_memory(self, date) -> bool:
        """
        Archive daily chat memory to long-term memory.

        Args:
            date: The date to archive (datetime.date object)

        Returns:
            True if successful
        """
        try:
            # Read the requested day from durable chat history, including after restart.
            today_messages = self.memory_manager.get_messages_for_date(date)

            if not today_messages:
                logger.info(f"No messages to archive for {date}")
                return True

            logger.info(f"Archiving {len(today_messages)} messages for {date}")

            # Generate summary for the day
            summary = self._generate_daily_summary(today_messages, date)

            # Save to long-term memory
            saved = self.memory_manager.save_to_long_memory(
                key=f"daily_summary_{date}",
                value=summary,
                importance=0.6
            )
            if not saved:
                return False

            logger.info(f"Daily memory archived successfully for {date}")
            return True

        except Exception as e:
            logger.error(f"Error archiving daily memory: {e}", exc_info=True)
            return False

    def _generate_daily_summary(self, messages, date) -> dict:
        """
        Generate a summary of the day's conversation.

        Args:
            messages: List of messages
            date: The date

        Returns:
            Summary dictionary
        """
        user_messages = [m for m in messages if m.get('sender') == 'user']
        agent_messages = [m for m in messages if m.get('sender') == 'agent']

        # Extract key topics (simple keyword extraction)
        all_text = ' '.join([m.get('content', '') for m in messages])
        key_topics = self._extract_topics(all_text)

        summary = {
            "date": date.isoformat() if hasattr(date, 'isoformat') else str(date),
            "total_messages": len(messages),
            "user_messages_count": len(user_messages),
            "agent_messages_count": len(agent_messages),
            "key_topics": key_topics,
            "summary": self._create_text_summary(messages),
            "archived_at": datetime.now().isoformat()
        }

        return summary

    def _extract_topics(self, text: str) -> list:
        """Extract key topics from text (simple implementation)."""
        # Common topic keywords
        topic_keywords = {
            "schedule": ["日程", "schedule", "安排", "会议", "meeting", "task", "任务"],
            "food": ["吃", "food", "meal", "lunch", "dinner", "breakfast", "午饭", "晚饭"],
            "work": ["工作", "work", "job", "project", "项目", "task"],
            "mood": ["心情", "mood", "情绪", "累", "困", "开心", "烦"],
            "health": ["健康", "health", "运动", "exercise", "sleep", "睡觉"]
        }

        found_topics = []
        text_lower = text.lower()

        for topic, keywords in topic_keywords.items():
            for keyword in keywords:
                if keyword in text_lower:
                    if topic not in found_topics:
                        found_topics.append(topic)
                    break

        return found_topics[:5]  # Limit to 5 topics

    def _create_text_summary(self, messages: list) -> str:
        """Create a text summary of the conversation."""
        if not messages:
            return "No conversation."

        # Get first and last message for context
        first_msg = messages[0].get('content', '')[:50] if messages else ''
        last_msg = messages[-1].get('content', '')[:50] if messages else ''

        summary = f"Conversation with {len(messages)} messages. "
        summary += f"Started with: {first_msg}... "
        summary += f"Ended with: {last_msg}..."

        return summary

    def force_archive(self, date: datetime = None) -> bool:
        """
        Force archive memory for a specific date.

        Args:
            date: Date to archive (defaults to yesterday)

        Returns:
            True if successful
        """
        if date is None:
            date = (datetime.now() - timedelta(days=1)).date()

        return self._archive_daily_memory(date)
