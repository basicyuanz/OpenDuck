"""Feishu private-chat transport for the personal agent."""

import asyncio
import json
import logging
import os
import tempfile
from datetime import datetime
from pathlib import Path
from threading import Event as ThreadEvent, Thread, current_thread
from typing import Any, Dict, Optional

from core.types import Event, EventType

logger = logging.getLogger(__name__)


class FeishuBot:
    """Receive one owner's private messages through Feishu's WebSocket channel."""

    def __init__(self, event_loop, config: Dict[str, Any]):
        self.event_loop = event_loop
        self.app_id = config.get("app_id", "")
        self.app_secret = config.get("app_secret", "")
        self.owner_user_id = str(config.get("owner_user_id", ""))
        self.owner_open_id = str(config.get("owner_open_id", ""))
        self.pairing_code = str(config.get("pairing_code", ""))
        self.pairing_path = Path(config["pairing_path"]) if config.get("pairing_path") else None
        self._load_pairing()
        self._loop = None
        self._channel = None
        self._thread = None
        self._ready = ThreadEvent()
        self._stop_requested = ThreadEvent()
        self._startup_error = None
        self._running = False

    def initialize(self) -> bool:
        if not isinstance(self.app_id, str) or not self.app_id.startswith("cli_"):
            logger.error("A Feishu app ID is required")
            return False
        if not isinstance(self.app_secret, str) or not self.app_secret.strip():
            logger.error("A Feishu app secret is required")
            return False
        if not (self.owner_user_id or self.owner_open_id or self.pairing_code):
            logger.error("A Feishu owner ID or pairing code is required")
            return False
        try:
            import lark_channel  # noqa: F401
            import certifi
        except ImportError:
            logger.error("Install lark-channel-sdk to use Feishu")
            return False
        # macOS Python installations may lack a usable OpenSSL CA bundle.
        # Use the trusted bundle already used by requests; never disable TLS.
        os.environ.setdefault("SSL_CERT_FILE", certifi.where())
        return True

    def _load_pairing(self) -> None:
        if not self.pairing_path or not self.pairing_path.exists():
            return
        data = json.loads(self.pairing_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Feishu pairing state must be an object")
        user_id = data.get("user_id", "")
        open_id = data.get("open_id", "")
        if not isinstance(user_id, str) or not isinstance(open_id, str) or not (user_id or open_id):
            raise ValueError("Invalid Feishu pairing state")
        self.owner_user_id = user_id
        self.owner_open_id = open_id

    def _save_pairing(self, user_id: str, open_id: str) -> None:
        if not self.pairing_path:
            return
        self.pairing_path.parent.mkdir(parents=True, exist_ok=True)
        file_descriptor, temporary_path = tempfile.mkstemp(prefix=".feishu-owner-", dir=self.pairing_path.parent)
        try:
            with os.fdopen(file_descriptor, "w", encoding="utf-8") as output:
                json.dump({"user_id": user_id, "open_id": open_id}, output)
                output.flush()
                os.fsync(output.fileno())
            os.replace(temporary_path, self.pairing_path)
        finally:
            if os.path.exists(temporary_path):
                os.unlink(temporary_path)

    def is_paired(self) -> bool:
        return bool(self.owner_user_id or self.owner_open_id)

    def start_polling(self) -> bool:
        """Start a long-lived WebSocket connection; name matches the transport interface."""
        if self._thread and self._thread.is_alive():
            return self._running
        self._ready.clear()
        self._stop_requested.clear()
        self._startup_error = None
        self._thread = Thread(target=self._thread_main, name="feishu-channel", daemon=True)
        self._thread.start()
        if not self._ready.wait(timeout=40):
            logger.error("Feishu connection did not become ready")
            self.stop()
            return False
        if self._startup_error:
            logger.error("Feishu connection failed: %s", self._startup_error)
            return False
        return self._running

    def _thread_main(self) -> None:
        loop = asyncio.new_event_loop()
        self._loop = loop
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self._run_channel())
        except Exception as exc:
            self._startup_error = exc
            logger.error("Feishu channel stopped: %s", exc, exc_info=True)
        finally:
            self._running = False
            self._ready.set()
            self._channel = None
            self._loop = None
            loop.close()

    async def _run_channel(self) -> None:
        from lark_channel import FeishuChannel, LogLevel, PolicyConfig, TransportConfig

        owner_ids = [value for value in (self.owner_user_id, self.owner_open_id) if value]

        channel = FeishuChannel(
            app_id=self.app_id,
            app_secret=self.app_secret,
            log_level=LogLevel.WARNING,
            policy=PolicyConfig(
                dm_policy="allowlist" if owner_ids else "open",
                group_policy="disabled",
                allow_from=owner_ids or None,
                sender_identity_fields=["user_id", "open_id"],
            ),
            transport=TransportConfig(trust_env_proxy=True),
        )
        channel.on("message", self._on_message)
        channel.on("error", self._on_error)
        self._channel = channel
        try:
            await channel.connect_until_ready(timeout=30)
            self._running = True
            self._ready.set()
            while not self._stop_requested.is_set():
                await asyncio.sleep(0.2)
        finally:
            await channel.disconnect()

    async def _on_message(self, message) -> None:
        """Only accepted private text messages can enter the agent's event queue."""
        if message.chat_type != "p2p":
            logger.warning("Rejected Feishu message from unauthorized sender/chat")
            return
        if message.raw_content_type != "text":
            logger.info("Ignoring non-text Feishu message")
            return
        text = message.body_text or message.content_text
        if not isinstance(text, str) or not text.strip() or len(text) > 4096:
            logger.warning("Rejected empty or oversized Feishu message")
            return
        if not self.is_paired():
            if not self.pairing_code or text.strip() != self.pairing_code:
                logger.info("Ignoring Feishu message before owner pairing")
                return
            user_id = message.sender.user_id or ""
            open_id = message.sender.open_id or ""
            if not (user_id or open_id):
                logger.error("Cannot pair Feishu sender without an identity")
                return
            self._save_pairing(user_id, open_id)
            self.owner_user_id = user_id
            self.owner_open_id = open_id
            self._channel.update_policy(
                dm_policy="allowlist",
                allow_from=[value for value in (user_id, open_id) if value],
            )
            await self._channel.send(message.chat_id, {"text": "配对成功！现在可以直接和 OpenDuck 聊天了。"}, {"receive_id_type": "chat_id"})
            logger.info("Feishu owner paired successfully")
            return
        if message.sender.user_id != self.owner_user_id and message.sender.open_id != self.owner_open_id:
            logger.warning("Rejected Feishu message from unauthorized sender")
            return
        self.event_loop.enqueue_event(Event(
            type=EventType.USER_MESSAGE,
            timestamp=datetime.now(),
            payload={
                "message": text,
                "user_id": self.owner_user_id or self.owner_open_id,
                "chat_id": message.chat_id,
            },
        ))

    async def _on_error(self, error) -> None:
        logger.error("Feishu channel error: %s", error)

    def send_message(self, text: str, chat_id: Optional[str] = None) -> bool:
        if not self._running or not self._loop or not self._channel:
            logger.error("Feishu channel is not connected")
            return False
        if not isinstance(text, str) or not text:
            return False
        target = chat_id or self.owner_open_id or self.owner_user_id
        receive_id_type = "chat_id" if chat_id else ("open_id" if self.owner_open_id else "user_id")
        if not target:
            logger.info("Feishu owner has not paired yet")
            return False
        try:
            future = asyncio.run_coroutine_threadsafe(
                self._channel.send(target, {"text": text}, {"receive_id_type": receive_id_type}),
                self._loop,
            )
            result = future.result(timeout=30)
            if not result.success:
                logger.error("Feishu message was not delivered: %s", result.error)
            return bool(result.success)
        except Exception as exc:
            logger.error("Could not send Feishu message: %s", exc, exc_info=True)
            return False

    def stop(self) -> None:
        self._stop_requested.set()
        thread = self._thread
        if thread and thread.is_alive() and thread is not current_thread():
            thread.join(timeout=10)
        self._running = False

    def is_running(self) -> bool:
        return self._running and bool(self._thread and self._thread.is_alive())
