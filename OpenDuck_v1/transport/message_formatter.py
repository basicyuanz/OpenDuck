"""
transport/message_formatter.py - Message formatter module.

This module formats messages for Telegram display.
"""

import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


class MessageFormatter:
    """
    Formats messages for Telegram display.
    """

    # Telegram Markdown formatting
    BOLD = "*"
    ITALIC = "_"
    CODE = "`"
    CODE_BLOCK = "```"

    def __init__(self):
        """Initialize message formatter."""
        pass

    def format_response(self, response: str) -> str:
        """
        Format agent response for display.

        Args:
            response: Raw response text

        Returns:
            Formatted message
        """
        return response

    def format_schedule(self, tasks: List[Dict]) -> str:
        """
        Format schedule for display.

        Args:
            tasks: List of schedule tasks

        Returns:
            Formatted schedule message
        """
        if not tasks:
            return "No upcoming tasks."

        lines = ["Your schedule:"]

        for task in tasks:
            time_str = ""
            if "task_time" in task:
                # Extract time portion
                task_time = task["task_time"]
                if "T" in task_time:
                    time_str = task_time.split("T")[1][:5]
                else:
                    time_str = task_time[:5]

            status = task.get("status", "")
            description = task.get("description", "No description")

            if status == "completed":
                line = f"- {time_str} - {description} (completed)"
            elif status == "missed":
                line = f"- {time_str} - {description} (missed)"
            elif status == "notified":
                line = f"- {time_str} - {description} (reminded)"
            else:
                line = f"- {time_str} - {description}"

            lines.append(line)

        return "\n".join(lines)

    def format_daily_summary(self, summary: Dict) -> str:
        """
        Format daily summary for display.

        Args:
            summary: Summary dictionary

        Returns:
            Formatted summary message
        """
        lines = ["Daily Summary:"]

        date = summary.get("date", "")
        if date:
            lines.append(f"Date: {date}")

        if "summary" in summary:
            lines.append("")
            lines.append(summary["summary"])

        if "key_topics" in summary and summary["key_topics"]:
            lines.append("")
            lines.append("Key Topics:")
            for topic in summary["key_topics"]:
                lines.append(f"- {topic}")

        if "schedule_completed" in summary and summary["schedule_completed"]:
            lines.append("")
            lines.append("Completed:")
            for task in summary["schedule_completed"]:
                lines.append(f"- {task}")

        if "schedule_missed" in summary and summary["schedule_missed"]:
            lines.append("")
            lines.append("Missed:")
            for task in summary["schedule_missed"]:
                lines.append(f"- {task}")

        return "\n".join(lines)

    def format_reminder(self, task: Dict) -> str:
        """
        Format reminder message.

        Args:
            task: Task dictionary

        Returns:
            Formatted reminder
        """
        description = task.get("description", "Upcoming task")
        task_time = task.get("task_time", "")

        time_str = ""
        if task_time:
            if "T" in task_time:
                time_str = task_time.split("T")[1][:5]
            else:
                time_str = task_time[:5]

        return f"Reminder: {description} at {time_str}"

    def format_error(self, error_message: str) -> str:
        """
        Format error message.

        Args:
            error_message: Error message

        Returns:
            Formatted error
        """
        return f"Sorry, something went wrong: {error_message}"

    def format_help(self) -> str:
        """
        Format help message.

        Returns:
            Help text
        """
        return """Available commands:
- Just chat with me naturally
- Tell me about your schedule
- Ask me to remind you about something

Commands:
/start - Start the bot
/help - Show this help
/schedule - Show today's schedule
/end - End the session"""

    def bold(self, text: str) -> str:
        """Make text bold."""
        return f"{self.BOLD}{text}{self.BOLD}"

    def italic(self, text: str) -> str:
        """Make text italic."""
        return f"{self.ITALIC}{text}{self.ITALIC}"

    def code(self, text: str) -> str:
        """Format text as code."""
        return f"{self.CODE}{text}{self.CODE}"

    def code_block(self, text: str) -> str:
        """Format text as code block."""
        return f"{self.CODE_BLOCK}{text}{self.CODE_BLOCK}"
