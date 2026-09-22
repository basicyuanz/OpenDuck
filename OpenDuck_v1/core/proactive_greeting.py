"""
core/proactive_greeting.py - Proactive greeting engine for user engagement.

This module manages the timing and content generation for proactive greetings
that are sent when the user has been inactive for a certain period.
"""

import logging
import random
import threading
import time
from datetime import datetime, timedelta
from typing import Dict, Optional

from core.types import Event, EventType

logger = logging.getLogger(__name__)


class ProactiveGreetingEngine:
    """
    Manages proactive greeting functionality.

    Features:
    - Waits for user inactivity (default 5 minutes)
    - Sends greeting after random delay (30 minutes to 2 hours)
    - Quiet hours: no greetings between 0:00-8:00
    - Context-aware greeting based on time of day
    """

    # Default configuration
    DEFAULT_INACTIVITY_MINUTES = 5
    DEFAULT_GREETING_DELAY_MIN_MINUTES = 30
    DEFAULT_GREETING_DELAY_MAX_MINUTES = 120
    DEFAULT_QUIET_HOURS_START = 0
    DEFAULT_QUIET_HOURS_END = 8

    def __init__(
        self,
        event_loop,
        config: Optional[Dict] = None
    ):
        """
        Initialize the proactive greeting engine.

        Args:
            event_loop: The main event loop for dispatching events
            config: Optional configuration dictionary
        """
        self.event_loop = event_loop

        # Load configuration
        greeting_config = config.get("proactive_greeting", {}) if config else {}

        self.INACTIVITY_MINUTES = greeting_config.get(
            "inactivity_minutes",
            self.DEFAULT_INACTIVITY_MINUTES
        )
        self.GREETING_DELAY_MIN = greeting_config.get(
            "greeting_delay_min_minutes",
            self.DEFAULT_GREETING_DELAY_MIN_MINUTES
        )
        self.GREETING_DELAY_MAX = greeting_config.get(
            "greeting_delay_max_minutes",
            self.DEFAULT_GREETING_DELAY_MAX_MINUTES
        )
        self.QUIET_HOURS_START = greeting_config.get(
            "quiet_hours_start",
            self.DEFAULT_QUIET_HOURS_START
        )
        self.QUIET_HOURS_END = greeting_config.get(
            "quiet_hours_end",
            self.DEFAULT_QUIET_HOURS_END
        )
        self.enabled = greeting_config.get("enabled", True)

        # State tracking
        self._running = False
        self._monitor_thread: Optional[threading.Thread] = None
        self._last_user_message_time: Optional[datetime] = None
        self._greeting_timer: Optional[threading.Timer] = None
        self._greeting_pending = False
        self._lock = threading.Lock()

        logger.info(
            f"Proactive greeting engine initialized: "
            f"inactivity={self.INACTIVITY_MINUTES}min, "
            f"delay={self.GREETING_DELAY_MIN}-{self.GREETING_DELAY_MAX}min, "
            f"quiet_hours={self.QUIET_HOURS_START}:00-{self.QUIET_HOURS_END}:00, "
            f"enabled={self.enabled}"
        )

    def start(self) -> None:
        """Start the proactive greeting engine."""
        if self._running:
            logger.warning("Proactive greeting engine is already running")
            return

        if not self.enabled:
            logger.info("Proactive greeting is disabled in config")
            return

        self._running = True
        self._monitor_thread = threading.Thread(target=self._run_monitor, daemon=True)
        self._monitor_thread.start()
        logger.info("Proactive greeting engine started")

    def stop(self, timeout: float = 5.0) -> None:
        """
        Stop the proactive greeting engine.

        Args:
            timeout: Maximum time to wait for threads
        """
        if not self._running:
            logger.warning("Proactive greeting engine is not running")
            return

        logger.info("Stopping proactive greeting engine...")
        self._running = False

        # Cancel any pending greeting
        self._cancel_greeting_timer()
        self._greeting_pending = False

        if self._monitor_thread and self._monitor_thread.is_alive():
            self._monitor_thread.join(timeout=timeout)

        logger.info("Proactive greeting engine stopped")

    def record_activity(self) -> None:
        """Record any chat activity (user or agent message), resetting the inactivity timer.

        This resets the timer whenever there's any conversation activity,
        so the agent won't proactively greet right after sending a message.
        """
        with self._lock:
            self._last_user_message_time = datetime.now()
            # Cancel any pending greeting when there's chat activity
            self._cancel_greeting_timer()
            self._greeting_pending = False
            logger.debug("Chat activity reset proactive greeting timer")

    # Alias for backward compatibility
    def record_user_message(self) -> None:
        """Deprecated: Use record_activity() instead."""
        self.record_activity()

    def _run_monitor(self) -> None:
        """Main monitoring loop that checks for inactivity."""
        while self._running:
            try:
                self._check_inactivity()
            except Exception as e:
                logger.error(f"Error in proactive greeting monitor: {e}", exc_info=True)

            # Check every 30 seconds
            for _ in range(30):
                if not self._running:
                    break
                time.sleep(1)

    def _check_inactivity(self) -> None:
        """Check if user has been inactive long enough to trigger greeting."""
        with self._lock:
            if self._greeting_pending:
                return  # Already pending a greeting

            if self._last_user_message_time is None:
                return  # No messages yet

            now = datetime.now()
            inactive_minutes = (now - self._last_user_message_time).total_seconds() / 60

            logger.debug("Inactivity: %.1f minutes", inactive_minutes)

            if inactive_minutes >= self.INACTIVITY_MINUTES:
                # User has been inactive long enough
                # Check quiet hours
                if self._is_in_quiet_hours(now):
                    logger.debug("Quiet hours; deferring proactive greeting")
                    # Schedule a check for when quiet hours end
                    self._schedule_quiet_hours_check(now)
                else:
                    logger.info("Scheduling proactive greeting after inactivity")
                    # Schedule greeting with random delay
                    self._schedule_greeting()

    def _is_in_quiet_hours(self, dt: datetime) -> bool:
        """Check if the given datetime falls within quiet hours."""
        hour = dt.hour
        if self.QUIET_HOURS_START < self.QUIET_HOURS_END:
            # Normal case: e.g., 0:00-8:00
            return self.QUIET_HOURS_START <= hour < self.QUIET_HOURS_END
        else:
            # Overnight case: e.g., 22:00-6:00
            return hour >= self.QUIET_HOURS_START or hour < self.QUIET_HOURS_END

    def _get_next_greeting_delay_minutes(self) -> float:
        """Get random delay before next greeting."""
        return random.uniform(self.GREETING_DELAY_MIN, self.GREETING_DELAY_MAX)

    def _schedule_greeting(self) -> None:
        """Schedule a greeting to be sent after random delay.

        Note: This method is called from _check_inactivity which already holds the lock.
        """
        if self._greeting_pending:
            return

        delay_minutes = self._get_next_greeting_delay_minutes()
        delay_seconds = delay_minutes * 60

        logger.info(f"Scheduling proactive greeting in {delay_minutes:.1f} minutes")

        # Note: Do NOT acquire lock here - it's already held by caller
        self._greeting_pending = True
        self._greeting_timer = threading.Timer(
            delay_seconds,
            self._trigger_greeting
        )
        self._greeting_timer.daemon = True
        self._greeting_timer.start()

    def _schedule_quiet_hours_check(self, now: datetime) -> None:
        """Schedule a check for when quiet hours end.

        Note: This method is called from _check_inactivity which already holds the lock.
        """
        if self._greeting_pending:
            return
        # Calculate seconds until quiet hours end.
        next_8am = now.replace(hour=self.QUIET_HOURS_END, minute=0, second=0, microsecond=0)
        if now.hour >= self.QUIET_HOURS_END:
            # After 8am today, check tomorrow
            next_8am += timedelta(days=1)

        delay_seconds = (next_8am - now).total_seconds()

        logger.debug(f"Scheduling quiet hours check in {delay_seconds/60:.1f} minutes")

        # Note: Do NOT acquire lock here - it's already held by caller
        self._greeting_pending = True
        self._greeting_timer = threading.Timer(
            delay_seconds,
            self._quiet_hours_ended
        )
        self._greeting_timer.daemon = True
        self._greeting_timer.start()

    def _quiet_hours_ended(self) -> None:
        """Called when quiet hours have ended."""
        with self._lock:
            self._greeting_pending = False
            self._greeting_timer = None

        # Check again (will schedule greeting if appropriate)
        self._check_inactivity()

    def _trigger_greeting(self) -> None:
        """Trigger a proactive greeting event."""
        with self._lock:
            self._greeting_pending = False
            self._greeting_timer = None

        now = datetime.now()
        logger.debug("Checking proactive greeting trigger")

        # Final quiet hours check before sending
        if self._is_in_quiet_hours(now):
            logger.debug("Quiet hours; greeting deferred")
            with self._lock:
                self._schedule_quiet_hours_check(now)
            return

        logger.info("Queueing proactive greeting")
        logger.info("Triggering proactive greeting")

        # Create the greeting event
        event = Event(
            type=EventType.PROACTIVE_GREETING,
            timestamp=now,
            payload={
                "trigger_time": now.isoformat(),
                "current_hour": now.hour,
                "current_minute": now.minute
            }
        )

        self.event_loop.enqueue_event(event)

    def _cancel_greeting_timer(self) -> None:
        """Cancel any pending greeting timer."""
        if self._greeting_timer:
            self._greeting_timer.cancel()
            self._greeting_timer = None

    def get_status(self) -> Dict:
        """Get current status of the proactive greeting engine."""
        with self._lock:
            return {
                "enabled": self.enabled,
                "running": self._running,
                "last_user_message_time": self._last_user_message_time.isoformat()
                    if self._last_user_message_time else None,
                "greeting_pending": self._greeting_pending,
                "inactivity_minutes": self.INACTIVITY_MINUTES,
                "quiet_hours": f"{self.QUIET_HOURS_START}:00-{self.QUIET_HOURS_END}:00"
            }
