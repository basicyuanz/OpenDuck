"""
agent/persona_loader.py - Persona prompt loader.

This module loads and assembles persona prompts from markdown files.
"""

import logging
from pathlib import Path
from typing import Dict, List, Optional

from agent.persona_protocol import RESPONSE_SCHEMA_TEXT

logger = logging.getLogger(__name__)


# Fixed load order - must be maintained
PROMPT_LOAD_ORDER: List[str] = [
    "base_persona.md",
    "communication_style.md",
    "schedule_policy.md",
    "memory_policy.md",
    "guardian_rules.md"
]


class PersonaLoader:
    """
    Loads persona prompts from markdown files and assembles system prompt.
    """

    def __init__(self, prompts_dir: Optional[str] = None):
        """
        Initialize persona loader.

        Args:
            prompts_dir: Directory containing prompt markdown files
        """
        if prompts_dir:
            self.prompts_dir = Path(prompts_dir)
        else:
            # Default to project_root/prompts
            self.prompts_dir = Path(__file__).parent.parent / "prompts"

        self.prompts_dir.mkdir(parents=True, exist_ok=True)

        # Initialize missing prompt files with empty templates
        self._initialize_missing_files()

    def _initialize_missing_files(self) -> None:
        """Create empty template files if they don't exist."""
        templates = {
            "base_persona.md": "# Base Persona\n\n# Your persona description here.",
            "communication_style.md": "# Communication Style\n\n# Your communication guidelines here.",
            "schedule_policy.md": "# Schedule Policy\n\n# Your schedule handling rules here.",
            "memory_policy.md": "# Memory Policy\n\n# Your memory usage guidelines here.",
            "user_profile.md": "# User Profile\n\n# User information will be updated dynamically.",
            "guardian_rules.md": "# Guardian Rules\n\n# Security and validation rules here."
        }

        for filename, template in templates.items():
            filepath = self.prompts_dir / filename
            if not filepath.exists():
                with open(filepath, 'w', encoding='utf-8') as f:
                    f.write(template)
                logger.info(f"Created template file: {filepath}")

    def load_prompt_file(self, filename: str) -> str:
        """
        Load a single prompt file.

        Args:
            filename: Name of the prompt file

        Returns:
            File contents as string
        """
        private_path = self.prompts_dir / "private" / filename
        filepath = private_path if private_path.is_file() else self.prompts_dir / filename

        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                content = f.read().strip()
            return content
        except FileNotFoundError:
            logger.warning(f"Prompt file not found: {filepath}")
            return ""
        except Exception as e:
            logger.error(f"Error loading prompt file {filepath}: {e}")
            return ""

    def get_system_prompt(self) -> str:
        """
        Get complete system prompt by loading and concatenating all files.

        The concatenation order is fixed:
        1. base_persona.md
        2. communication_style.md
        3. schedule_policy.md
        4. memory_policy.md
        5. guardian_rules.md
        6. protocol schema (always last)

        Returns:
            Complete assembled system prompt
        """
        prompt_parts: List[str] = []

        # Load files in fixed order
        for filename in PROMPT_LOAD_ORDER:
            content = self.load_prompt_file(filename)
            if content:
                prompt_parts.append(content)
                logger.debug(f"Loaded prompt file: {filename}")

        # Append protocol schema (always last)
        prompt_parts.append(RESPONSE_SCHEMA_TEXT)

        # Join all parts
        system_prompt = "\n\n".join(prompt_parts)

        logger.info(f"Assembled system prompt ({len(system_prompt)} chars)")
        return system_prompt

    def get_prompt_by_name(self, name: str) -> str:
        """
        Get a specific prompt file by name (with or without .md extension).

        Args:
            name: Prompt name (e.g., "base_persona" or "base_persona.md")

        Returns:
            Prompt content
        """
        if not name.endswith(".md"):
            name = f"{name}.md"

        return self.load_prompt_file(name)

    def update_prompt_file(self, filename: str, content: str) -> bool:
        """
        Update a prompt file with new content.

        Args:
            filename: Name of the prompt file
            content: New content

        Returns:
            True if successful
        """
        filepath = self.prompts_dir / "private" / filename

        try:
            filepath.parent.mkdir(parents=True, exist_ok=True)
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(content)
            logger.info(f"Updated prompt file: {filepath}")
            return True
        except Exception as e:
            logger.error(f"Error updating prompt file {filepath}: {e}")
            return False

    def list_available_prompts(self) -> List[str]:
        """
        List all available prompt files.

        Returns:
            List of prompt filenames
        """
        return [f.name for f in self.prompts_dir.glob("*.md")]

    def reload(self) -> str:
        """
        Reload and return the complete system prompt.

        Returns:
            Reloaded system prompt
        """
        return self.get_system_prompt()
