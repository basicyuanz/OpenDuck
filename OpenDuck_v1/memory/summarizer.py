"""
memory/summarizer.py - Summarizer module.

This module generates summaries from conversations.
"""

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


class Summarizer:
    """
    Generates summaries from conversation data.
    """

    def __init__(self, storage_path: str, llm_client=None):
        """
        Initialize summarizer.

        Args:
            storage_path: Path to storage directory
            llm_client: Optional LLM client for advanced summarization
        """
        self.storage_path = Path(storage_path)
        self.llm_client = llm_client

        # File paths
        self.daily_summaries_file = self.storage_path / "daily_summaries.json"
        self.long_memory_file = self.storage_path / "long_memory.json"

        # Ensure storage exists
        self.storage_path.mkdir(parents=True, exist_ok=True)

    def summarize_messages(self, messages: List[Dict]) -> str:
        """
        Summarize a list of messages.

        Args:
            messages: List of message dictionaries

        Returns:
            Summary string
        """
        if not messages:
            return "No messages to summarize."

        # Use LLM if available
        if self.llm_client:
            return self._llm_summarize(messages)

        # Simple template-based summary
        return self._template_summarize(messages)

    def _llm_summarize(self, messages: List[Dict]) -> str:
        """
        Use LLM to summarize messages.

        Args:
            messages: List of messages

        Returns:
            LLM-generated summary
        """
        try:
            # Build message content
            content_lines = []
            for msg in messages[-20:]:  # Last 20 messages
                sender = msg.get("sender", "unknown")
                content = msg.get("content", "")
                if len(content) > 200:
                    content = content[:200] + "..."
                content_lines.append(f"[{sender}]: {content}")

            prompt = f"""Please summarize the following conversation in 2-3 sentences:

{chr(10).join(content_lines)}

Summary:"""

            response = self.llm_client.chat(
                system_prompt="You are a helpful assistant that summarizes conversations.",
                user_prompt=prompt
            )

            if response:
                # Extract summary from response
                return response.strip()

            return self._template_summary(messages)

        except Exception as e:
            logger.error(f"Error in LLM summarization: {e}")
            return self._template_summarize(messages)

    def _template_summarize(self, messages: List[Dict]) -> str:
        """
        Template-based summarization.

        Args:
            messages: List of messages

        Returns:
            Summary string
        """
        user_messages = [m for m in messages if m.get("sender") == "user"]
        agent_messages = [m for m in messages if m.get("sender") == "agent"]

        count = len(user_messages)
        if count == 0:
            return "No user messages in this period."

        if count == 1:
            return f"1 message exchanged. Topics: {self._extract_topics(user_messages[0])}"

        return f"{count} messages exchanged. Key topics: {self._extract_topics_list(user_messages)}"

    def _extract_topics(self, message: Dict) -> str:
        """
        Extract topic from a single message.

        Args:
            message: Message dictionary

        Returns:
            Topic string
        """
        content = message.get("content", "").lower()

        # Simple keyword detection
        if any(word in content for word in ["schedule", "meeting", "appointment"]):
            return "schedule"
        elif any(word in content for word in ["task", "todo", "reminder"]):
            return "tasks"
        elif any(word in content for word in ["how", "what", "why", "when"]):
            return "questions"
        else:
            return "general"

    def _extract_topics_list(self, messages: List[Dict]) -> str:
        """
        Extract topics from multiple messages.

        Args:
            messages: List of messages

        Returns:
            Topics string
        """
        topics = set()

        for msg in messages:
            topic = self._extract_topics(msg)
            topics.add(topic)

        return ", ".join(topics) if topics else "general"

    def extract_key_points(self, messages: List[Dict]) -> List[str]:
        """
        Extract key points from messages.

        Args:
            messages: List of messages

        Returns:
            List of key points
        """
        key_points = []

        # Use LLM if available
        if self.llm_client:
            try:
                content_lines = []
                for msg in messages[-30:]:
                    sender = msg.get("sender", "unknown")
                    content = msg.get("content", "")
                    content_lines.append(f"[{sender}]: {content}")

                prompt = f"""Extract 3-5 key points from this conversation as a JSON list:

{chr(10).join(content_lines)}

Key points:"""

                response = self.llm_client.chat(
                    system_prompt="You are a helpful assistant.",
                    user_prompt=prompt
                )

                if response:
                    # Try to parse JSON
                    try:
                        import re
                        match = re.search(r'\[.*\]', response)
                        if match:
                            key_points = json.loads(match.group())
                            return key_points
                    except (json.JSONDecodeError, AttributeError):
                        pass

            except Exception as e:
                logger.error(f"Error extracting key points with LLM: {e}")

        # Fallback: simple extraction
        for msg in messages:
            content = msg.get("content", "")
            if len(content) > 20 and len(content) < 150:
                key_points.append(content)

        return key_points[:5]

    def generate_daily_summary(
        self,
        messages: List[Dict],
        schedule_info: Optional[Dict] = None
    ) -> Dict[str, Any]:
        """
        Generate a daily summary.

        Args:
            messages: List of today's messages
            schedule_info: Optional schedule information

        Returns:
            Summary dictionary
        """
        summary = {
            "date": datetime.now().date().isoformat(),
            "message_count": len(messages),
            "summary": self.summarize_messages(messages),
            "key_points": self.extract_key_points(messages)
        }

        if schedule_info:
            summary["schedule_completed"] = schedule_info.get("completed", [])
            summary["schedule_missed"] = schedule_info.get("missed", [])

        return summary
