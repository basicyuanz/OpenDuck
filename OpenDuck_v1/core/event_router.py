"""
core/event_router.py - Event router for dispatching events to handlers.

This module handles event routing and handler management.
"""

import logging
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from core.types import Event, EventType

logger = logging.getLogger(__name__)


class EventRouter:
    """
    Routes events to appropriate handlers based on event type and conditions.
    """

    def __init__(self, event_loop):
        """
        Initialize the event router.

        Args:
            event_loop: The main event loop instance
        """
        self.event_loop = event_loop
        self._event_handlers: Dict[EventType, List[Callable]] = {}
        self._middleware: List[Callable[[Event], Optional[Event]]] = []
        self._router_initialized = False

    def initialize(self) -> None:
        """Initialize and register all event handlers."""
        if self._router_initialized:
            logger.warning("Event router already initialized")
            return

        # Register default handlers
        self._register_default_handlers()
        self._router_initialized = True
        logger.info("Event router initialized")

    def _register_default_handlers(self) -> None:
        """Register default event handlers to the event loop."""

        # User message handler
        self.event_loop.register_handler(
            EventType.USER_MESSAGE,
            self._handle_user_message
        )

        # System resume handler
        self.event_loop.register_handler(
            EventType.SYSTEM_RESUME,
            self._handle_system_resume
        )

        # System shutdown handler
        self.event_loop.register_handler(
            EventType.SYSTEM_SHUTDOWN,
            self._handle_system_shutdown
        )

        # Schedule trigger handler
        self.event_loop.register_handler(
            EventType.SCHEDULE_TRIGGER,
            self._handle_schedule_trigger
        )

        # Daily reflection handler
        self.event_loop.register_handler(
            EventType.DAILY_REFLECTION,
            self._handle_daily_reflection
        )

        # Weekly reflection handler
        self.event_loop.register_handler(
            EventType.WEEKLY_REFLECTION,
            self._handle_weekly_reflection
        )

    def add_middleware(self, middleware: Callable[[Event], Optional[Event]]) -> None:
        """
        Add middleware to process events before handlers.

        Args:
            middleware: Function that processes and optionally modifies an event
        """
        self._middleware.append(middleware)
        logger.info("Middleware added to event router")

    def _apply_middleware(self, event: Event) -> Optional[Event]:
        """
        Apply all middleware to an event.

        Args:
            event: The event to process

        Returns:
            Modified event or None if event should be dropped
        """
        for middleware in self._middleware:
            try:
                event = middleware(event)
                if event is None:
                    logger.debug("Event dropped by middleware")
                    return None
            except Exception as e:
                logger.error(f"Error in middleware: {e}", exc_info=True)
                return None
        return event

    def route_event(self, event: Event) -> bool:
        """
        Route an event through middleware and into the event loop.

        Args:
            event: The event to route

        Returns:
            True if event was routed successfully, False otherwise
        """
        try:
            # Apply middleware
            processed_event = self._apply_middleware(event)
            if processed_event is None:
                return False

            # Enqueue for processing
            self.event_loop.enqueue_event(processed_event)
            logger.info(f"Event routed: {event.type.value}")
            return True

        except Exception as e:
            logger.error(f"Error routing event: {e}", exc_info=True)
            return False

    def _handle_user_message(self, event: Event) -> None:
        """
        Handle user message events.

        Args:
            event: The user message event
        """
        logger.info(f"Handling user message: {event.payload.get('message', '')[:50]}...")
        # This will be connected to the agent brain later

    def _handle_system_resume(self, event: Event) -> None:
        """
        Handle system resume events.

        Args:
            event: The system resume event
        """
        logger.info("Handling system resume")
        # This will trigger system lifecycle resume logic

    def _handle_system_shutdown(self, event: Event) -> None:
        """
        Handle system shutdown events.

        Args:
            event: The system shutdown event
        """
        logger.info("Handling system shutdown")
        # This will trigger system lifecycle shutdown logic

    def _handle_schedule_trigger(self, event: Event) -> None:
        """
        Handle schedule trigger events.

        Args:
            event: The schedule trigger event
        """
        task_id = event.payload.get("task_id", "unknown")
        logger.info(f"Handling schedule trigger for task: {task_id}")
        # This will trigger schedule notification

    def _handle_daily_reflection(self, event: Event) -> None:
        """
        Handle daily reflection events.

        Args:
            event: The daily reflection event
        """
        logger.info("Handling daily reflection")
        # This will trigger daily summary generation

    def _handle_weekly_reflection(self, event: Event) -> None:
        """
        Handle weekly reflection events.

        Args:
            event: The weekly reflection event
        """
        logger.info("Handling weekly reflection")
        # This will trigger weekly summary generation

    def get_registered_handlers(self) -> Dict[str, int]:
        """
        Get a summary of registered handlers.

        Returns:
            Dictionary mapping event type names to handler counts
        """
        return {
            event_type.value: len(handlers)
            for event_type, handlers in self._event_handlers.items()
        }
