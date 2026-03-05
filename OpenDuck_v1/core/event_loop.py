"""
core/event_loop.py - Event loop for the Personal Agent system.

This module implements the main event processing loop with serial event handling.
"""

import logging
import queue
import threading
import time
from datetime import datetime
from typing import Callable, Dict, List, Optional

from core.types import Event, EventType

logger = logging.getLogger(__name__)


class EventLoop:
    """
    Main event loop for processing events serially.

    All events are processed in order to prevent race conditions and ensure
    consistent state management.
    """

    def __init__(self):
        """Initialize the event loop."""
        self._event_queue: queue.Queue = queue.Queue()
        self._handlers: Dict[EventType, List[Callable]] = {}
        self._running = False
        self._processing_thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self._event_count = 0

    def register_handler(self, event_type: EventType, handler: Callable[[Event], None]) -> None:
        """
        Register an event handler for a specific event type.

        Args:
            event_type: The type of event to handle
            handler: Callback function that processes the event
        """
        with self._lock:
            if event_type not in self._handlers:
                self._handlers[event_type] = []
            self._handlers[event_type].append(handler)
        logger.info(f"Registered handler for {event_type.value}")

    def unregister_handler(self, event_type: EventType, handler: Callable[[Event], None]) -> None:
        """
        Unregister an event handler.

        Args:
            event_type: The type of event
            handler: The handler to remove
        """
        with self._lock:
            if event_type in self._handlers:
                try:
                    self._handlers[event_type].remove(handler)
                    logger.info(f"Unregistered handler for {event_type.value}")
                except ValueError:
                    logger.warning(f"Handler not found for {event_type.value}")

    def enqueue_event(self, event: Event) -> None:
        """
        Add an event to the processing queue.

        Args:
            event: The event to process
        """
        self._event_queue.put(event)
        self._event_count += 1
        logger.debug(f"Enqueued event: {event.type.value} (total: {self._event_count})")

    def start(self) -> None:
        """
        Start the event loop in a background thread.
        """
        if self._running:
            logger.warning("Event loop is already running")
            return

        self._running = True
        self._processing_thread = threading.Thread(target=self._process_events, daemon=True)
        self._processing_thread.start()
        logger.info("Event loop started")

    def stop(self, timeout: float = 5.0) -> None:
        """
        Stop the event loop gracefully.

        Args:
            timeout: Maximum time to wait for processing to complete
        """
        if not self._running:
            logger.warning("Event loop is not running")
            return

        logger.info("Stopping event loop...")
        self._running = False

        # Add a sentinel event to unblock the queue
        self._event_queue.put(None)

        if self._processing_thread and self._processing_thread.is_alive():
            self._processing_thread.join(timeout=timeout)

        logger.info("Event loop stopped")

    def _process_events(self) -> None:
        """
        Main event processing loop (runs in background thread).

        Events are processed serially to maintain consistency.
        """
        while self._running:
            try:
                event = self._event_queue.get(timeout=1.0)

                if event is None:
                    # Sentinel event, exit gracefully
                    if not self._running:
                        break
                    continue

                self._handle_event(event)

            except queue.Empty:
                continue
            except Exception as e:
                logger.error(f"Error in event loop: {e}", exc_info=True)

    def _handle_event(self, event: Event) -> None:
        """
        Handle a single event by dispatching to registered handlers.

        Args:
            event: The event to process
        """
        logger.info(f"Processing event: {event.type.value} (id: {event.event_id})")

        handlers = []
        with self._lock:
            handlers = self._handlers.get(event.type, []).copy()

        if not handlers:
            logger.warning(f"No handlers registered for event type: {event.type.value}")
            return

        for handler in handlers:
            try:
                handler(event)
            except Exception as e:
                logger.error(f"Error in event handler for {event.type.value}: {e}", exc_info=True)

    def get_queue_size(self) -> int:
        """
        Get the current number of events in the queue.

        Returns:
            Number of events waiting to be processed
        """
        return self._event_queue.qsize()

    def is_running(self) -> bool:
        """
        Check if the event loop is running.

        Returns:
            True if running, False otherwise
        """
        return self._running

    def get_event_count(self) -> int:
        """
        Get the total number of events processed.

        Returns:
            Total event count
        """
        return self._event_count

    def clear_queue(self) -> None:
        """
        Clear all pending events from the queue.
        """
        while not self._event_queue.empty():
            try:
                self._event_queue.get_nowait()
            except queue.Empty:
                break
        logger.info("Event queue cleared")
