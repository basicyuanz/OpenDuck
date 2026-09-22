"""
llm/client.py - LLM client for API calls.

This module handles communication with LLM APIs.
"""

import logging
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import urlparse

logger = logging.getLogger(__name__)


class LLMClient:
    """
    Client for LLM API communication.
    """

    def __init__(self, config: Dict[str, Any]):
        """
        Initialize LLM client.

        Args:
            config: Configuration dictionary with API settings
        """
        self.config = config
        self.api_key = config.get("api_key", "")
        self.api_base = config.get("api_base", "https://api.openai.com/v1")
        self.model = config.get("model", "gpt-4")
        self.temperature = config.get("temperature", 0.7)
        self.max_tokens = config.get("max_tokens", 2000)
        self.thinking = config.get("thinking")

        # Stats
        self.total_calls = 0
        self.total_tokens = 0
        self.total_time_ms = 0

        # Health log
        self.health_log_path = Path(config.get("health_log_path", Path(__file__).parent.parent / "logs/health.log"))
        self.health_log_path.parent.mkdir(parents=True, exist_ok=True)

    def chat(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None
    ) -> Optional[str]:
        """
        Send a chat request to the LLM.

        Args:
            system_prompt: System prompt
            user_prompt: User prompt
            temperature: Optional temperature override
            max_tokens: Optional max tokens override

        Returns:
            LLM response text or None on error
        """
        start_time = time.time()

        try:
            # Build messages
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ]

            # Use OpenAI-compatible API
            response = self._make_request(messages, temperature, max_tokens)

            if response:
                elapsed_ms = (time.time() - start_time) * 1000
                self._log_health(elapsed_ms, response)
                return response

            return None

        except Exception as e:
            logger.error(f"Error in LLM chat: {e}", exc_info=True)
            return None

    def _make_request(
        self,
        messages: list,
        temperature: Optional[float],
        max_tokens: Optional[int]
    ) -> Optional[str]:
        """
        Make the actual API request.

        Args:
            messages: List of message dictionaries
            temperature: Temperature setting
            max_tokens: Max tokens setting

        Returns:
            Response text or None
        """
        try:
            import requests

            # Determine URL based on API base
            # MiniMax uses different endpoint format
            if "minimax" in self.api_base.lower():
                # MiniMax API format: api.minimax.chat/v1/text/chatcompletion_v2
                url = f"{self.api_base}/v1/text/chatcompletion_v2"
                headers = {
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {self.api_key}"
                }
                payload = {
                    "model": self.model,
                    "messages": messages,
                    "temperature": temperature if temperature is not None else self.temperature,
                    "max_tokens": max_tokens if max_tokens is not None else self.max_tokens
                }
            else:
                # OpenAI-compatible format
                url = f"{self.api_base.rstrip('/')}/chat/completions"
                headers = {
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {self.api_key}"
                }
                payload = {
                    "model": self.model,
                    "messages": messages,
                    "temperature": temperature if temperature is not None else self.temperature,
                    "max_tokens": max_tokens if max_tokens is not None else self.max_tokens
                }
                if urlparse(self.api_base).hostname == "api.deepseek.com" and self.thinking in ("enabled", "disabled"):
                    payload["thinking"] = {"type": self.thinking}

            response = requests.post(
                url,
                headers=headers,
                json=payload,
                timeout=60
            )

            response.raise_for_status()

            data = response.json()

            # Extract response text - handle both OpenAI and MiniMax formats
            content = None

            # OpenAI format
            if "choices" in data and len(data["choices"]) > 0:
                content = data["choices"][0].get("message", {}).get("content", "")

            # MiniMax format
            if not content and "choices" in data and len(data.get("choices", [])) > 0:
                choice = data["choices"][0]
                # MiniMax may use "delta" for streaming or "message" for non-streaming
                content = choice.get("message", {}).get("content", "") or choice.get("delta", {}).get("content", "")

            if content:
                self.total_calls += 1

                # Track tokens if available
                if "usage" in data:
                    usage = data["usage"]
                    tokens = usage.get("total_tokens", 0)
                    self.total_tokens += tokens

                return content

            # Log the full response for debugging
            logger.error("Unexpected LLM response format")
            return None

        except ImportError:
            logger.error("requests library is required for LLM calls")
            return None

        except Exception as e:
            logger.error(f"API request failed: {e}", exc_info=True)
            return None

    def _log_health(self, elapsed_ms: float, response: str) -> None:
        """
        Log health metrics to file.

        Args:
            elapsed_ms: Request time in milliseconds
            response: Response text
        """
        try:
            timestamp = datetime.now().isoformat()
            token_count = len(response.split())  # Approximate

            log_line = (
                f"{timestamp} | "
                f"model={self.model} | "
                f"time_ms={elapsed_ms:.2f} | "
                f"tokens={token_count}\n"
            )

            with open(self.health_log_path, 'a', encoding='utf-8') as f:
                f.write(log_line)

        except Exception as e:
            logger.error(f"Error logging health: {e}")

    def get_stats(self) -> Dict[str, Any]:
        """
        Get client statistics.

        Returns:
            Statistics dictionary
        """
        return {
            "total_calls": self.total_calls,
            "total_tokens": self.total_tokens,
            "total_time_ms": self.total_time_ms,
            "avg_time_ms": self.total_time_ms / self.total_calls if self.total_calls > 0 else 0
        }

    def reset_stats(self) -> None:
        """Reset statistics."""
        self.total_calls = 0
        self.total_tokens = 0
        self.total_time_ms = 0
