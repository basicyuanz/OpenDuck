"""
memory/memory_manager.py - Memory manager.

This module provides unified interface to both short-term and long-term memory.
"""

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.types import ChatMessage

logger = logging.getLogger(__name__)


class MemoryManager:
    """
    Unified memory manager for short-term and long-term memory.
    """

    def __init__(self, storage_path: str, short_term, long_term):
        """
        Initialize memory manager.

        Args:
            storage_path: Path to storage directory
            short_term: Short-term memory instance
            long_term: Long-term memory instance
        """
        self.storage_path = Path(storage_path)
        self.short_term = short_term
        self.long_term = long_term

        # Chat history file
        self.chat_history_file = self.storage_path / "chat_history.jsonl"

        # Ensure storage exists
        self.storage_path.mkdir(parents=True, exist_ok=True)

    def add_message(self, sender: str, content: str) -> ChatMessage:
        """
        Add a message to memory.

        Args:
            sender: Message sender (user/agent/system)
            content: Message content

        Returns:
            Created ChatMessage
        """
        # Add to short-term memory
        message = self.short_term.add_message(sender, content)

        # Persist to chat history
        try:
            self._append_to_chat_history(message)
        except Exception:
            self.short_term.discard_last_message(message)
            raise

        return message

    def get_recent_messages(self, count: int = 10) -> List[ChatMessage]:
        """
        Get recent messages from short-term memory.

        Args:
            count: Number of messages to retrieve

        Returns:
            List of recent messages
        """
        return self.short_term.get_recent_messages(count)

    def get_today_messages(self) -> List[Dict]:
        """
        Get today's messages for reflection.

        Returns:
            List of today's messages as dictionaries
        """
        messages = self.short_term.get_today_messages()
        return [msg.to_dict() for msg in messages]

    def get_messages_for_date(self, target_date) -> List[Dict]:
        """Read a complete calendar day's messages from persisted history."""
        date_text = target_date.isoformat() if hasattr(target_date, "isoformat") else str(target_date)
        messages = []
        try:
            with open(self.chat_history_file, 'r', encoding='utf-8') as history:
                for line_number, line in enumerate(history, 1):
                    try:
                        message = json.loads(line)
                        if isinstance(message, dict) and message.get("timestamp", "")[:10] == date_text:
                            messages.append(message)
                    except json.JSONDecodeError:
                        logger.warning("Skipping malformed chat history line %s", line_number)
        except FileNotFoundError:
            pass
        return messages

    def search_chat_history(self, keyword: str, limit: int = 50) -> List[Dict]:
        """
        Search chat history for keyword.

        Args:
            keyword: Keyword to search for
            limit: Maximum results to return

        Returns:
            List of matching messages
        """
        results = []

        try:
            with open(self.chat_history_file, 'r', encoding='utf-8') as f:
                for line in f:
                    try:
                        msg = json.loads(line)
                        if keyword.lower() in msg.get("content", "").lower():
                            results.append(msg)
                            if len(results) >= limit:
                                break
                    except json.JSONDecodeError:
                        continue

        except FileNotFoundError:
            logger.warning("Chat history file not found")
        except Exception as e:
            logger.error(f"Error searching chat history: {e}")

        return results

    def update_memory(self, updates: Dict[str, Any]) -> bool:
        """
        Update long-term memory with new information.

        Args:
            updates: Dictionary of key-value pairs to remember

        Returns:
            True if successful
        """
        return self.long_term.update_memory(updates)

    def save_to_long_memory(self, key: str, value: Any, importance: float = 0.5) -> bool:
        """Persist one long-term memory through the shared schema."""
        return self.long_term.add_memory(key, value, importance)

    def recall(self, key: str) -> Optional[Any]:
        """
        Recall information from long-term memory.

        Args:
            key: Memory key

        Returns:
            Memory value or None
        """
        return self.long_term.get_memory(key)

    def get_chat_history(
        self,
        limit: int = 100,
        offset: int = 0
    ) -> List[Dict]:
        """
        Get chat history.

        Args:
            limit: Maximum messages to return
            offset: Number of messages to skip

        Returns:
            List of chat messages
        """
        messages = []

        try:
            with open(self.chat_history_file, 'r', encoding='utf-8') as f:
                lines = f.readlines()

            start = max(0, len(lines) - limit - offset)
            end = len(lines) - offset

            for line in lines[start:end]:
                try:
                    messages.append(json.loads(line))
                except json.JSONDecodeError:
                    continue

        except FileNotFoundError:
            logger.warning("Chat history file not found")
        except Exception as e:
            logger.error(f"Error reading chat history: {e}")

        return messages

    def clear_short_term(self) -> None:
        """Clear short-term memory (called on shutdown)."""
        message_count = self.short_term.get_conversation_count()
        self.short_term.clear()
        logger.info(f"Cleared short-term memory ({message_count} messages)")

    def get_conversation_stats(self) -> Dict[str, Any]:
        """
        Get conversation statistics.

        Returns:
            Statistics dictionary
        """
        stats = {
            "short_term_count": self.short_term.get_conversation_count(),
            "long_term_count": len(self.long_term.get_all_memories()),
            "chat_history_lines": 0
        }

        try:
            if self.chat_history_file.exists():
                with open(self.chat_history_file, 'r', encoding='utf-8') as f:
                    stats["chat_history_lines"] = sum(1 for _ in f)
        except Exception as e:
            logger.error(f"Error getting stats: {e}")

        return stats

    def _append_to_chat_history(self, message: ChatMessage) -> None:
        """
        Append message to chat history file.

        Args:
            message: ChatMessage to append
        """
        with open(self.chat_history_file, 'a', encoding='utf-8') as f:
            f.write(json.dumps(message.to_dict(), ensure_ascii=False) + "\n")
