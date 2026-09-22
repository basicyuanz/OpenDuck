"""
memory/short_term.py - Short-term memory module.

This module manages in-memory conversation cache for the current day.
"""

import logging
from collections import deque
from datetime import datetime
from typing import List, Optional

from core.types import ChatMessage

logger = logging.getLogger(__name__)


class ShortTermMemory:
    """
    Short-term memory for current day's conversations.
    Not persisted - cleared on shutdown.
    """

    MAX_MESSAGES = 100

    def __init__(self):
        """Initialize short-term memory."""
        self._messages: deque = deque(maxlen=self.MAX_MESSAGES)
        self._current_date: Optional[datetime] = None

    def add_message(self, sender: str, content: str) -> ChatMessage:
        """
        Add a message to short-term memory.

        Args:
            sender: Message sender (user/agent/system)
            content: Message content

        Returns:
            Created ChatMessage
        """
        # Update current date
        self._current_date = datetime.now()

        message = ChatMessage(
            timestamp=datetime.now(),
            sender=sender,
            content=content
        )

        self._messages.append(message)
        logger.debug(f"Added message to short-term memory: {sender}")

        return message

    def get_recent_messages(self, count: int = 10) -> List[ChatMessage]:
        """
        Get recent messages.

        Args:
            count: Number of messages to retrieve

        Returns:
            List of recent messages
        """
        messages = list(self._messages)
        return messages[-count:]

    def get_today_messages(self) -> List[ChatMessage]:
        """
        Get all messages from today.

        Returns:
            List of today's messages
        """
        if not self._current_date:
            return []

        today = datetime.now().date()

        return [
            msg for msg in self._messages
            if msg.timestamp.date() == today
        ]

    def get_messages_since(self, timestamp: datetime) -> List[ChatMessage]:
        """
        Get messages since a specific timestamp.

        Args:
            timestamp: Get messages after this time

        Returns:
            List of messages
        """
        return [
            msg for msg in self._messages
            if msg.timestamp >= timestamp
        ]

    def search_messages(self, keyword: str) -> List[ChatMessage]:
        """
        Search messages containing keyword.

        Args:
            keyword: Keyword to search for

        Returns:
            List of matching messages
        """
        keyword_lower = keyword.lower()
        return [
            msg for msg in self._messages
            if keyword_lower in msg.content.lower()
        ]

    def get_conversation_count(self) -> int:
        """
        Get total message count.

        Returns:
            Number of messages in memory
        """
        return len(self._messages)

    def clear(self) -> None:
        """Clear all messages from short-term memory."""
        self._messages.clear()
        self._current_date = None
        logger.info("Short-term memory cleared")

    def discard_last_message(self, message: ChatMessage) -> None:
        """Roll back a newly added message when persistence fails."""
        if self._messages and self._messages[-1] is message:
            self._messages.pop()
            if not self._messages:
                self._current_date = None

    def is_new_day(self) -> bool:
        """
        Check if it's a new day since last message.

        Returns:
            True if new day
        """
        if not self._current_date:
            return True

        return datetime.now().date() > self._current_date.date()

    def get_context_for_llm(self, max_messages: int = 10) -> str:
        """
        Get formatted context for LLM.

        Args:
            max_messages: Maximum messages to include

        Returns:
            Formatted string
        """
        recent = self.get_recent_messages(max_messages)

        if not recent:
            return "No recent conversation."

        lines = []
        for msg in recent:
            lines.append(f"[{msg.sender}]: {msg.content}")

        return "\n".join(lines)
