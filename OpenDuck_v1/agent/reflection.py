"""
agent/reflection.py - Reflection module.

This module handles daily and weekly reflection.
"""

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.types import DailySummary

logger = logging.getLogger(__name__)


class Reflection:
    """
    Reflection module for generating daily and weekly summaries.
    """

    def __init__(self, storage_path: str, memory_manager, llm_client, scheduler_engine=None):
        """
        Initialize reflection module.

        Args:
            storage_path: Path to storage directory
            memory_manager: Memory manager instance
            llm_client: LLM client for summarization
            scheduler_engine: Optional scheduler engine instance
        """
        self.storage_path = Path(storage_path)
        self.memory_manager = memory_manager
        self.llm_client = llm_client
        self.scheduler_engine = scheduler_engine

        # Ensure storage directory exists
        self.storage_path.mkdir(parents=True, exist_ok=True)

        # File paths
        self.daily_summaries_file = self.storage_path / "daily_summaries.json"
        self.weekly_summaries_file = self.storage_path / "weekly_summaries.json"

        # Initialize files if they don't exist
        self._initialize_files()

    def _initialize_files(self) -> None:
        """Initialize summary files if they don't exist."""
        if not self.daily_summaries_file.exists():
            self._save_daily_summaries([])

        if not self.weekly_summaries_file.exists():
            self._save_weekly_summaries([])

    def generate_daily_reflection(self, context: Dict[str, Any]) -> Optional[DailySummary]:
        """
        Generate daily reflection summary.

        Args:
            context: Context including today's messages and events

        Returns:
            Daily summary or None
        """
        logger.info("Generating daily reflection...")

        try:
            # Get today's chat history
            today_messages = self._get_today_messages()

            if not today_messages:
                logger.info("No messages today to reflect on")
                return None

            # Get today's schedule
            today_schedule = self._get_today_schedule()

            # Get pending tasks
            pending_tasks = self._get_pending_tasks()

            # Build prompt for LLM
            prompt = self._build_reflection_prompt(
                messages=today_messages,
                schedule=today_schedule,
                pending=pending_tasks
            )

            # Call LLM for summarization
            llm_response = self.llm_client.chat(
                system_prompt="You are a helpful assistant that summarizes daily activities.",
                user_prompt=prompt
            )

            if not llm_response:
                logger.error("LLM failed to generate reflection")
                return None

            # Parse response
            summary_data = self._parse_reflection_response(llm_response)

            if not summary_data:
                logger.error("Failed to parse reflection response")
                return None

            # Create summary
            today = datetime.now().date().isoformat()
            summary = DailySummary(
                date=today,
                summary=summary_data.get("summary", "No summary available"),
                key_topics=summary_data.get("key_topics", []),
                schedule_completed=summary_data.get("completed", []),
                schedule_missed=summary_data.get("missed", []),
                mood=summary_data.get("mood")
            )

            # Save summary
            self._save_daily_summary(summary)

            # Extract and save to long-term memory
            self._extract_long_term_memory(summary)

            logger.info(f"Daily reflection saved: {today}")
            return summary

        except Exception as e:
            logger.error(f"Error generating daily reflection: {e}", exc_info=True)
            return None

    def generate_weekly_reflection(self) -> Optional[Dict]:
        """
        Generate weekly reflection summary.

        Returns:
            Weekly summary or None
        """
        logger.info("Generating weekly reflection...")

        try:
            # Get daily summaries for the week
            daily_summaries = self._get_daily_summaries(7)

            if not daily_summaries:
                logger.info("No daily summaries for weekly reflection")
                return None

            # Build weekly summary
            weekly_data = {
                "week_start": daily_summaries[-1].get("date") if daily_summaries else None,
                "week_end": daily_summaries[0].get("date") if daily_summaries else None,
                "daily_count": len(daily_summaries),
                "all_topics": [],
                "completed_tasks": [],
                "missed_tasks": []
            }

            # Aggregate topics and tasks
            for summary in daily_summaries:
                if "key_topics" in summary:
                    weekly_data["all_topics"].extend(summary["key_topics"])
                if "schedule_completed" in summary:
                    weekly_data["completed_tasks"].extend(summary["schedule_completed"])
                if "schedule_missed" in summary:
                    weekly_data["missed_tasks"].extend(summary["schedule_missed"])

            # Deduplicate topics
            weekly_data["all_topics"] = list(set(weekly_data["all_topics"]))

            # Save weekly summary
            self._save_weekly_summary(weekly_data)

            logger.info("Weekly reflection completed")
            return weekly_data

        except Exception as e:
            logger.error(f"Error generating weekly reflection: {e}", exc_info=True)
            return None

    def _get_today_messages(self) -> List[Dict]:
        """Get today's messages from chat history."""
        return self.memory_manager.get_today_messages()

    def _get_today_schedule(self) -> List[Dict]:
        """Get today's schedule from scheduler."""
        tasks = self.scheduler_engine.get_tasks()
        today = datetime.now().date()

        return [
            task.to_dict()
            for task in tasks
            if task.task_time.date() == today
        ]

    def _get_pending_tasks(self) -> List[Dict]:
        """Get pending tasks from scheduler."""
        tasks = self.scheduler_engine.get_pending_tasks()
        return [task.to_dict() for task in tasks]

    def _build_reflection_prompt(
        self,
        messages: List[Dict],
        schedule: List[Dict],
        pending: List[Dict]
    ) -> str:
        """Build prompt for reflection generation."""
        prompt = """Please summarize my day based on the following information:

## Today's Messages
"""

        for msg in messages:
            sender = msg.get("sender", "unknown")
            content = msg.get("content", "")
            if len(content) > 200:
                content = content[:200] + "..."
            prompt += f"- [{sender}]: {content}\n"

        prompt += "\n## Today's Schedule\n"
        if schedule:
            for task in schedule:
                prompt += f"- {task.get('task_time', '')[11:16]}: {task.get('description', '')} ({task.get('status', '')})\n"
        else:
            prompt += "No scheduled tasks\n"

        prompt += "\n## Pending Tasks\n"
        if pending:
            for task in pending:
                prompt += f"- {task.get('description', '')}\n"
        else:
            prompt += "No pending tasks\n"

        prompt += """

Please provide a JSON response with:
{
    "summary": "A brief summary of the day (2-3 sentences)",
    "key_topics": ["topic1", "topic2", ...],
    "completed": ["completed task descriptions"],
    "missed": ["missed task descriptions"],
    "mood": "one word describing your mood today" or null
}
"""

        return prompt

    def _parse_reflection_response(self, response: str) -> Optional[Dict]:
        """Parse LLM response into summary data."""
        try:
            # Extract JSON
            start = response.find('{')
            end = response.rfind('}')

            if start != -1 and end != -1:
                json_str = response[start:end+1]
                return json.loads(json_str)

            return None
        except Exception as e:
            logger.error(f"Error parsing reflection response: {e}")
            return None

    def _save_daily_summary(self, summary: DailySummary) -> None:
        """Save daily summary to file."""
        summaries = self._load_daily_summaries()
        summaries.append(summary.to_dict())

        # Keep only last 30 days
        if len(summaries) > 30:
            summaries = summaries[-30:]

        self._save_daily_summaries(summaries)

    def _save_weekly_summary(self, summary: Dict) -> None:
        """Save weekly summary to file."""
        summaries = self._load_weekly_summaries()
        summaries.append(summary)

        # Keep only last 12 weeks
        if len(summaries) > 12:
            summaries = summaries[-12:]

        self._save_weekly_summaries(summaries)

    def _extract_long_term_memory(self, summary: DailySummary) -> None:
        """Extract important info for long-term memory."""
        if not summary.key_topics:
            return

        try:
            long_memory = []
            if self.storage_path.joinpath("long_memory.json").exists():
                with open(self.storage_path / "long_memory.json", 'r', encoding='utf-8') as f:
                    long_memory = json.load(f)

            # Add new memory items
            for topic in summary.key_topics[:3]:  # Take top 3 topics
                memory_item = {
                    "date": summary.date,
                    "topic": topic,
                    "context": summary.summary
                }
                long_memory.append(memory_item)

            # Keep only last 100 items
            if len(long_memory) > 100:
                long_memory = long_memory[-100:]

            with open(self.storage_path / "long_memory.json", 'w', encoding='utf-8') as f:
                json.dump(long_memory, f, indent=2, ensure_ascii=False)

        except Exception as e:
            logger.error(f"Error extracting long-term memory: {e}")

    def _load_daily_summaries(self) -> List[Dict]:
        """Load daily summaries from file."""
        try:
            with open(self.daily_summaries_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return []

    def _save_daily_summaries(self, summaries: List[Dict]) -> None:
        """Save daily summaries to file."""
        try:
            with open(self.daily_summaries_file, 'w', encoding='utf-8') as f:
                json.dump(summaries, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.error(f"Error saving daily summaries: {e}")

    def _load_weekly_summaries(self) -> List[Dict]:
        """Load weekly summaries from file."""
        try:
            with open(self.weekly_summaries_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return []

    def _save_weekly_summaries(self, summaries: List[Dict]) -> None:
        """Save weekly summaries to file."""
        try:
            with open(self.weekly_summaries_file, 'w', encoding='utf-8') as f:
                json.dump(summaries, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.error(f"Error saving weekly summaries: {e}")

    def _get_daily_summaries(self, days: int) -> List[Dict]:
        """Get recent daily summaries."""
        summaries = self._load_daily_summaries()
        return summaries[-days:]
