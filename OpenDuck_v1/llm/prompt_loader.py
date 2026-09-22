"""
llm/prompt_loader.py - Prompt loader module.

This module handles loading and managing prompts.
"""

import logging
from pathlib import Path
from typing import Dict, Optional

logger = logging.getLogger(__name__)


class PromptLoader:
    """
    Loads and manages prompts for the LLM.
    """

    DEFAULT_PROMPTS = {
        "system": """You are a thoughtful, helpful, and friendly personal assistant.
You are patient, attentive, and genuinely care about helping the user.
Keep responses concise and focused.""",

        "schedule_extraction": """Extract schedule information from the user's message.
Return a JSON object with:
- task_time: ISO format datetime or null
- description: task description or null
- action: "add", "update", "delete", or "none"
- confidence: 0-1 confidence score""",

        "reflection": """Generate a reflection on the day's conversations.
Focus on:
- Key topics discussed
- User's mood or tone
- Important tasks or appointments mentioned
- Any patterns or insights""",

        "greeting": """Generate a friendly greeting.
Consider:
- Time of day
- Previous conversation context
- User's typical schedule"""
    }

    def __init__(self, prompts_dir: Optional[str] = None):
        """
        Initialize prompt loader.

        Args:
            prompts_dir: Optional directory for custom prompts
        """
        self.prompts_dir = Path(prompts_dir) if prompts_dir else None
        self._loaded_prompts = {}

        if self.prompts_dir and self.prompts_dir.exists():
            self._load_prompts_from_dir()

    def _load_prompts_from_dir(self) -> None:
        """Load prompts from directory."""
        if not self.prompts_dir:
            return

        try:
            for prompt_file in self.prompts_dir.glob("*.md"):
                prompt_name = prompt_file.stem
                with open(prompt_file, 'r', encoding='utf-8') as f:
                    self._loaded_prompts[prompt_name] = f.read()

            private_dir = self.prompts_dir / "private"
            if private_dir.is_dir():
                for prompt_file in private_dir.glob("*.md"):
                    with open(prompt_file, 'r', encoding='utf-8') as f:
                        self._loaded_prompts[prompt_file.stem] = f.read()

            logger.info(f"Loaded {len(self._loaded_prompts)} prompts from {self.prompts_dir}")

        except Exception as e:
            logger.error(f"Error loading prompts: {e}")

    def get_prompt(self, name: str) -> str:
        """
        Get a prompt by name.

        Args:
            name: Prompt name

        Returns:
            Prompt text
        """
        if name in self._loaded_prompts:
            return self._loaded_prompts[name]

        if name in self.DEFAULT_PROMPTS:
            return self.DEFAULT_PROMPTS[name]

        logger.warning(f"Prompt '{name}' not found, using empty string")
        return ""

    def set_prompt(self, name: str, content: str) -> None:
        """
        Set or update a prompt.

        Args:
            name: Prompt name
            content: Prompt content
        """
        self._loaded_prompts[name] = content
        logger.info(f"Updated prompt: {name}")

    def save_prompt(self, name: str) -> bool:
        """
        Save a prompt to file.

        Args:
            name: Prompt name

        Returns:
            True if successful
        """
        if not self.prompts_dir or name not in self._loaded_prompts:
            return False

        try:
            prompt_file = self.prompts_dir / "private" / f"{name}.md"
            prompt_file.parent.mkdir(parents=True, exist_ok=True)
            with open(prompt_file, 'w', encoding='utf-8') as f:
                f.write(self._loaded_prompts[name])
            logger.info(f"Saved prompt to {prompt_file}")
            return True

        except Exception as e:
            logger.error(f"Error saving prompt: {e}")
            return False

    def list_prompts(self) -> Dict[str, str]:
        """
        List all available prompts.

        Returns:
            Dictionary of prompt names and sources
        """
        prompts = {}

        # Default prompts
        for name in self.DEFAULT_PROMPTS:
            prompts[name] = "default"

        # Loaded prompts (override defaults)
        for name in self._loaded_prompts:
            prompts[name] = "custom"

        return prompts
