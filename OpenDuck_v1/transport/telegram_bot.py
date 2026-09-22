"""
transport/telegram_bot.py - Telegram bot module.

This module handles Telegram bot communication.
"""

import asyncio
import logging
from datetime import datetime
from typing import Any, Dict, Optional
from threading import Thread

from core.types import Event, EventType

logger = logging.getLogger(__name__)


class TelegramBot:
    """
    Telegram bot for receiving and sending messages.
    """

    def __init__(self, event_loop, config: Dict[str, Any]):
        """
        Initialize Telegram bot.

        Args:
            event_loop: Event loop for dispatching events
            config: Bot configuration
        """
        self.event_loop = event_loop
        self.config = config
        self.bot_token = config.get("bot_token", "")
        self.chat_id = config.get("chat_id", "")
        self.owner_user_id = str(config.get("owner_user_id") or self.chat_id)
        self._running = False
        self._polling_thread = None
        self._last_update_id = 0

    def initialize(self) -> bool:
        """
        Initialize the bot.

        Returns:
            True if successful
        """
        if not isinstance(self.bot_token, str) or not self.bot_token.strip() or self.bot_token.startswith(("Your_", "REPLACE_WITH")):
            logger.error("A Telegram bot token is required")
            return False
        if not str(self.chat_id).lstrip("-").isdigit() or not self.owner_user_id.isdigit():
            logger.error("Numeric chat_id and owner_user_id are required")
            return False

        try:
            # Test connection
            asyncio.run(self._test_connection())

            self._running = True
            logger.info("Telegram bot initialized")
            return True

        except ImportError:
            logger.warning("python-telegram-bot not installed")
            return False
        except Exception as e:
            logger.error(f"Error initializing bot: {e}")
            return False

    async def _test_connection(self) -> None:
        """Test bot connection."""
        from telegram import Bot
        async with Bot(token=self.bot_token) as bot:
            me = await bot.get_me()
        logger.info(f"Bot connected: @{me.username}")

    def start_polling(self) -> bool:
        """Start polling for messages in background thread."""
        if not self._running:
            logger.warning("Bot not initialized")
            return False

        try:
            # A short poll detects webhook conflicts and permission failures now.
            asyncio.run(self._fetch_updates(timeout=0))
        except Exception as e:
            logger.error("Telegram polling preflight failed: %s", e)
            return False

        logger.info("Starting message polling...")

        # Start polling in background thread
        self._polling_thread = Thread(target=self._polling_loop, daemon=True)
        self._polling_thread.start()
        return self._polling_thread.is_alive()

    def _polling_loop(self) -> None:
        """Polling loop to receive messages."""
        import time

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

        while self._running:
            try:
                loop.run_until_complete(self._fetch_updates())
            except Exception as e:
                logger.warning("Telegram polling failed: %s", e)

            time.sleep(1)

        loop.close()

    async def _fetch_updates(self, timeout: int = 10) -> None:
        """Fetch updates from Telegram."""
        from telegram import Bot
        async with Bot(token=self.bot_token) as bot:
            updates = await bot.get_updates(
                timeout=timeout,
                offset=self._last_update_id + 1
            )

            for update in updates:
                if update.message and update.message.text:
                    self.handle_message({
                        "text": update.message.text,
                        "from": {"id": update.message.from_user.id if update.message.from_user else 0},
                        "chat": {"id": update.message.chat.id}
                    })

                self._last_update_id = update.update_id

    def handle_message(self, message_data: Dict[str, Any]) -> None:
        """
        Handle incoming message.

        Args:
            message_data: Message data from Telegram
        """
        try:
            # Extract message info
            message_text = message_data.get("text", "")
            user_id = message_data.get("from", {}).get("id", "unknown")
            chat_id = message_data.get("chat", {}).get("id", "unknown")

            if str(user_id) != self.owner_user_id or str(chat_id) != str(self.chat_id):
                logger.warning("Rejected Telegram message from unauthorized sender/chat")
                return
            if not isinstance(message_text, str) or not message_text.strip() or len(message_text) > 4096:
                logger.warning("Rejected empty or oversized Telegram message")
                return

            logger.info("Received authorized Telegram message")

            # Create event
            event = Event(
                type=EventType.USER_MESSAGE,
                timestamp=datetime.now(),
                payload={
                    "message": message_text,
                    "user_id": str(user_id),
                    "chat_id": str(chat_id)
                }
            )

            # Enqueue event
            self.event_loop.enqueue_event(event)

        except Exception as e:
            logger.error(f"Error handling message: {e}", exc_info=True)

    def send_message(self, text: str, chat_id: Optional[str] = None) -> bool:
        """
        Send a message to the user.

        Args:
            text: Message text
            chat_id: Optional chat ID override

        Returns:
            True if sent successfully
        """
        target_chat_id = chat_id or self.chat_id

        if not target_chat_id:
            logger.warning("No chat ID configured")
            return False
        if not isinstance(text, str) or not text:
            logger.warning("Cannot send an empty Telegram message")
            return False

        try:
            if self._running:
                # Run async send in sync context
                asyncio.run(self._async_send_message(target_chat_id, text))
                logger.info(f"Sent message to {target_chat_id}")
                return True
            else:
                logger.error("Telegram bot is not initialized; message was not sent")
                return False

        except Exception as e:
            logger.error(f"Error sending message: {e}", exc_info=True)
            return False

    async def _async_send_message(self, chat_id: str, text: str) -> None:
        """Async helper to send message."""
        from telegram import Bot
        async with Bot(token=self.bot_token) as bot:
            # Plain text avoids Telegram Markdown parse failures on model output.
            for start in range(0, len(text), 4096):
                await bot.send_message(chat_id=chat_id, text=text[start:start + 4096])

    def stop(self) -> None:
        """Stop the bot."""
        self._running = False
        logger.info("Telegram bot stopped")

    def is_running(self) -> bool:
        """
        Check if bot is running.

        Returns:
            True if running
        """
        return self._running


class TelegramBotHandler:
    """
    Handler for telegram updates (webhook compatible).
    """

    def __init__(self, telegram_bot: TelegramBot):
        """
        Initialize handler.

        Args:
            telegram_bot: Telegram bot instance
        """
        self.bot = telegram_bot

    def handle_update(self, update: Dict[str, Any]) -> None:
        """
        Handle a Telegram update.

        Args:
            update: Telegram update dictionary
        """
        if "message" in update:
            self.bot.handle_message(update["message"])
        elif "edited_message" in update:
            logger.debug("Ignoring edited message")
        elif "callback_query" in update:
            self._handle_callback(update["callback_query"])

    def _handle_callback(self, callback: Dict[str, Any]) -> None:
        """
        Handle callback query.

        Args:
            callback: Callback query data
        """
        callback_data = callback.get("data", "")
        logger.info(f"Received callback: {callback_data}")
