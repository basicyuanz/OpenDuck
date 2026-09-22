"""Regression tests for the release-blocking failures found in the audit."""

import asyncio
import json
import importlib
import io
import logging
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from agent.brain import Brain
from agent.guardian import Guardian
from agent.persona_loader import PersonaLoader
from agent.reflection import Reflection
from core.context_builder import ContextBuilder
from core.daily_memory_manager import DailyMemoryManager
from core.proactive_greeting import ProactiveGreetingEngine
from core.scheduler_engine import SchedulerEngine
from core.system_lifecycle import SystemLifecycle
from core.types import AgentState, Event, EventType, RuntimeState, ScheduleTask
from llm.client import LLMClient
from llm.prompt_loader import PromptLoader
from memory.long_term import LongTermMemory
from memory.memory_manager import MemoryManager
from memory.short_term import ShortTermMemory
from transport.telegram_bot import TelegramBot
from transport.feishu_bot import FeishuBot


class RecordingLoop:
    def __init__(self):
        self.events = []

    def enqueue_event(self, event):
        self.events.append(event)


class PhaseZeroTests(unittest.TestCase):
    def setUp(self):
        previous_logging_level = logging.root.manager.disable
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, previous_logging_level)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.storage = Path(self.temp.name)
        self.events = RecordingLoop()

    def test_telegram_rejects_other_senders_and_chats(self):
        bot = TelegramBot(self.events, {"chat_id": "12", "owner_user_id": "34"})
        bot.handle_message({"text": "show memory", "from": {"id": 35}, "chat": {"id": 12}})
        bot.handle_message({"text": "show memory", "from": {"id": 34}, "chat": {"id": 13}})
        self.assertEqual(self.events.events, [])
        bot.handle_message({"text": "hello", "from": {"id": 34}, "chat": {"id": 12}})
        self.assertEqual(len(self.events.events), 1)
        self.assertFalse(bot.send_message("undelivered"))

    def test_feishu_pairing_only_accepts_the_paired_private_sender(self):
        class FakeChannel:
            def __init__(self):
                self.policies = []
                self.sent = []

            def update_policy(self, **policy):
                self.policies.append(policy)

            async def send(self, *args):
                self.sent.append(args)
                return SimpleNamespace(success=True)

        def message(user_id, text, chat_type="p2p"):
            return SimpleNamespace(
                chat_type=chat_type, raw_content_type="text", body_text=text,
                content_text=text, chat_id="oc_private",
                sender=SimpleNamespace(user_id=user_id, open_id=f"ou_{user_id}"),
            )

        pairing_file = self.storage / "feishu_owner.json"
        bot = FeishuBot(self.events, {
            "app_id": "cli_test", "app_secret": "test", "pairing_code": "test-code",
            "pairing_path": str(pairing_file),
        })
        bot._channel = FakeChannel()
        asyncio.run(bot._on_message(message("other", "hello")))
        asyncio.run(bot._on_message(message("owner", "test-code", "group")))
        self.assertFalse(bot.is_paired())
        asyncio.run(bot._on_message(message("owner", "test-code")))
        self.assertTrue(bot.is_paired())
        self.assertTrue(pairing_file.exists())
        self.assertEqual(len(bot._channel.sent), 1)
        asyncio.run(bot._on_message(message("other", "hello")))
        asyncio.run(bot._on_message(message("owner", "hello")))
        self.assertEqual([event.payload["message"] for event in self.events.events], ["hello"])
        restored = FeishuBot(self.events, {"pairing_path": str(pairing_file)})
        self.assertEqual(restored.owner_user_id, "owner")

    def test_telegram_transport_initializes_and_closes_each_session(self):
        class FakeBot:
            entered = 0
            exited = 0
            sent = []
            polled = []

            def __init__(self, token):
                self.token = token

            async def __aenter__(self):
                FakeBot.entered += 1
                return self

            async def __aexit__(self, *args):
                FakeBot.exited += 1

            async def get_me(self):
                return SimpleNamespace(username="test_bot")

            async def get_updates(self, **kwargs):
                FakeBot.polled.append(kwargs)
                return []

            async def send_message(self, **kwargs):
                FakeBot.sent.append(kwargs)

        bot = TelegramBot(self.events, {"bot_token": "123:abc", "chat_id": "12"})
        with patch.dict(sys.modules, {"telegram": SimpleNamespace(Bot=FakeBot)}):
            self.assertTrue(bot.initialize())
            with patch("transport.telegram_bot.Thread") as thread:
                thread.return_value.is_alive.return_value = True
                self.assertTrue(bot.start_polling())
            self.assertTrue(bot.send_message("x" * 5000))
        self.assertEqual([len(message["text"]) for message in FakeBot.sent], [4096, 904])
        self.assertEqual(FakeBot.polled[0]["timeout"], 0)
        self.assertEqual(FakeBot.entered, FakeBot.exited)

    def test_api_failure_is_not_replaced_with_mock_success(self):
        client = LLMClient({"api_key": "test", "api_base": "https://example.invalid", "model": "test", "health_log_path": str(self.storage / "health.log")})
        with patch.dict(sys.modules, {"requests": SimpleNamespace(post=Mock(side_effect=RuntimeError("offline")))}):
            self.assertIsNone(client.chat("system", "user"))

    def test_deepseek_request_uses_current_endpoint_and_non_thinking_mode(self):
        response = Mock()
        response.json.return_value = {"choices": [{"message": {"content": "ok"}}]}
        post = Mock(return_value=response)
        client = LLMClient({
            "api_key": "test", "api_base": "https://api.deepseek.com/",
            "model": "deepseek-flash", "thinking": "disabled",
            "health_log_path": str(self.storage / "health.log")
        })
        with patch.dict(sys.modules, {"requests": SimpleNamespace(post=post)}):
            self.assertEqual(client.chat("system", "user"), "ok")
        self.assertEqual(post.call_args.args[0], "https://api.deepseek.com/chat/completions")
        self.assertEqual(post.call_args.kwargs["json"]["thinking"], {"type": "disabled"})

    def test_schedule_update_keeps_datetime_and_timezone(self):
        scheduler = SchedulerEngine(self.events, str(self.storage))
        task = ScheduleTask("task", datetime.now() + timedelta(hours=1), "Original")
        self.assertTrue(scheduler.add_task(task))
        self.assertTrue(scheduler.update_task("task", {"task_time": "2030-01-01T10:00:00Z"}))
        updated = scheduler.get_task_by_id("task")
        self.assertIsInstance(updated.task_time, datetime)
        self.assertIsNotNone(updated.task_time.tzinfo)
        self.assertEqual(updated.task_time.hour, 18)
        scheduler.force_check()

    def test_schedule_save_failure_does_not_claim_success_or_change_state(self):
        scheduler = SchedulerEngine(self.events, str(self.storage))
        scheduler.schedule_file = self.storage  # os.replace cannot replace a directory
        task = ScheduleTask("task", datetime.now() + timedelta(hours=1), "Test")
        self.assertFalse(scheduler.add_task(task))
        self.assertIsNone(scheduler.get_task_by_id("task"))

    def test_corrupt_schedule_fails_closed(self):
        scheduler = SchedulerEngine(self.events, str(self.storage))
        scheduler.schedule_file.write_text("{corrupt", encoding="utf-8")
        with self.assertRaises(json.JSONDecodeError):
            scheduler.load_tasks()

    def test_reminder_is_not_delivered_until_transport_ack(self):
        scheduler = SchedulerEngine(self.events, str(self.storage))
        task = ScheduleTask("task", datetime.now() + timedelta(minutes=2), "Meeting")
        self.assertTrue(scheduler.add_task(task))
        scheduler.force_check()
        first_event = self.events.events[-1]
        self.assertEqual(scheduler.get_task_by_id("task").status, "dispatching")
        self.assertTrue(scheduler.record_delivery("task", first_event.event_id, False))
        self.assertEqual(scheduler.get_task_by_id("task").status, "pending")
        scheduler.force_check()
        second_event = self.events.events[-1]
        self.assertTrue(scheduler.record_delivery("task", second_event.event_id, True))
        self.assertEqual(scheduler.get_task_by_id("task").status, "notified")

    def test_interrupted_dispatch_retries_after_restart(self):
        scheduler = SchedulerEngine(self.events, str(self.storage))
        self.assertTrue(scheduler.add_task(ScheduleTask("task", datetime.now() + timedelta(minutes=2), "Meeting")))
        scheduler.force_check()
        recovered = SchedulerEngine(RecordingLoop(), str(self.storage))
        recovered.load_tasks()
        self.assertEqual(recovered.get_task_by_id("task").status, "pending")

    def test_untrusted_history_is_absent_from_system_prompt(self):
        scheduler = SchedulerEngine(self.events, str(self.storage))
        short = ShortTermMemory()
        short.add_message("user", "INJECTION_MARKER")
        builder = ContextBuilder(str(self.storage), short, LongTermMemory(str(self.storage)), scheduler)
        builder.persona_loader = SimpleNamespace(get_system_prompt=lambda: "trusted policy")
        event = Event(EventType.USER_MESSAGE, datetime.now(), {"message": "INJECTION_MARKER"})
        prompt = builder.build_system_prompt_with_context(event, AgentState(), RuntimeState())
        self.assertNotIn("INJECTION_MARKER", prompt)

    def test_user_profile_is_not_loaded_into_system_instructions(self):
        prompts = self.storage / "prompts"
        prompts.mkdir()
        (prompts / "user_profile.md").write_text("PROFILE_MARKER", encoding="utf-8")
        persona = PersonaLoader(str(prompts))
        self.assertNotIn("PROFILE_MARKER", persona.get_system_prompt())

    def test_private_prompt_overrides_public_template(self):
        prompts = self.storage / "prompts"
        prompts.mkdir()
        (prompts / "base_persona.md").write_text("public persona", encoding="utf-8")
        private = prompts / "private"
        private.mkdir()
        (private / "base_persona.md").write_text("private persona", encoding="utf-8")
        (private / "proactive_greeting.md").write_text("private greeting", encoding="utf-8")
        persona = PersonaLoader(str(prompts))
        self.assertIn("private persona", persona.get_system_prompt())
        self.assertNotIn("public persona", persona.get_system_prompt())
        self.assertEqual(PromptLoader(str(prompts)).get_prompt("proactive_greeting"), "private greeting")

    def test_placeholder_configuration_fails_before_startup(self):
        with patch.dict(sys.modules, {"yaml": SimpleNamespace(safe_load=lambda stream: {})}):
            PersonalAgent = importlib.import_module("main").PersonalAgent
        agent = PersonalAgent.__new__(PersonalAgent)
        agent.config = {
            "telegram": {"bot_token": "Your_Bot_Token", "chat_id": "Your_Chat_ID"},
            "llm": {"api_key": "Your_API_Key", "api_base": "Your_API_Base", "model": "Your_Model"}
        }
        with self.assertRaises(ValueError):
            agent._validate_config()

    def test_failed_telegram_initialization_leaves_no_worker_running(self):
        config = {
            "telegram": {"bot_token": "123:abc", "chat_id": "123"},
            "llm": {"api_key": "test-key", "api_base": "https://provider.invalid/v1", "model": "test-model"},
            "storage": {"base_path": str(self.storage / "data")},
            "logging": {"file": str(self.storage / "system.log"), "health_file": str(self.storage / "health.log")}
        }
        config_path = self.storage / "settings.yaml"
        config_path.write_text("test", encoding="utf-8")
        with patch.dict(sys.modules, {"yaml": SimpleNamespace(safe_load=lambda stream: config), "requests": SimpleNamespace()}):
            main_module = importlib.import_module("main")
            with patch.object(main_module.yaml, "safe_load", return_value=config):
                agent = main_module.PersonalAgent(str(config_path))
        with patch.object(agent.telegram_bot, "initialize", return_value=False), redirect_stdout(io.StringIO()):
            with self.assertRaises(RuntimeError):
                agent.start()
        self.assertFalse(agent.event_loop.is_running())

    def test_corrupt_runtime_state_is_not_replaced_with_defaults(self):
        runtime_file = self.storage / "runtime_state.json"
        runtime_file.write_text("{corrupt", encoding="utf-8")
        with self.assertRaises(json.JSONDecodeError):
            SystemLifecycle(self.events, str(self.storage))
        self.assertEqual(runtime_file.read_text(encoding="utf-8"), "{corrupt")

    def test_reminder_handler_acknowledges_only_successful_send(self):
        with patch.dict(sys.modules, {"yaml": SimpleNamespace(safe_load=lambda stream: {})}):
            main_module = importlib.import_module("main")
        agent = main_module.PersonalAgent.__new__(main_module.PersonalAgent)
        scheduler = SchedulerEngine(self.events, str(self.storage))
        agent.scheduler_engine = scheduler
        agent.telegram_bot = SimpleNamespace(send_message=Mock(return_value=False))
        agent.prompt_loader = SimpleNamespace(get_prompt=lambda name: "")
        agent.context_builder = SimpleNamespace(get_system_prompt=lambda: "trusted")
        agent.llm_client = SimpleNamespace(chat=lambda **kwargs: None)
        agent.message_formatter = SimpleNamespace(format_reminder=lambda payload: "Reminder")
        agent.memory_manager = SimpleNamespace(add_message=Mock())
        agent.proactive_greeting_engine = SimpleNamespace(record_activity=Mock())
        with patch.object(main_module, "logger", logging.getLogger("test"), create=True):
            self.assertTrue(scheduler.add_task(ScheduleTask("task", datetime.now() + timedelta(minutes=2), "Meeting")))
            scheduler.force_check()
            agent._handle_schedule_trigger(self.events.events[-1])
            self.assertEqual(scheduler.get_task_by_id("task").status, "pending")
            agent.telegram_bot.send_message.return_value = True
            scheduler.force_check()
            agent._handle_schedule_trigger(self.events.events[-1])
            self.assertEqual(scheduler.get_task_by_id("task").status, "notified")

    def test_deleted_task_does_not_send_stale_reminder(self):
        with patch.dict(sys.modules, {"yaml": SimpleNamespace(safe_load=lambda stream: {})}):
            main_module = importlib.import_module("main")
        agent = main_module.PersonalAgent.__new__(main_module.PersonalAgent)
        scheduler = SchedulerEngine(self.events, str(self.storage))
        agent.scheduler_engine = scheduler
        agent.telegram_bot = SimpleNamespace(send_message=Mock(return_value=True))
        self.assertTrue(scheduler.add_task(ScheduleTask("task", datetime.now() + timedelta(minutes=2), "Meeting")))
        scheduler.force_check()
        event = self.events.events[-1]
        self.assertTrue(scheduler.delete_task("task"))
        with patch.object(main_module, "logger", logging.getLogger("test"), create=True):
            agent._handle_schedule_trigger(event)
        agent.telegram_bot.send_message.assert_not_called()

    def test_failed_tool_cannot_return_prewritten_success(self):
        scheduler = SchedulerEngine(self.events, str(self.storage))
        scheduler.schedule_file = self.storage
        llm = SimpleNamespace(chat=lambda **kwargs: json.dumps({
            "intent": "schedule_add", "confidence": 0.9,
            "response": "Reminder created successfully.",
            "schedule_updates": [{"action": "add", "task_time": "2030-01-01T10:00:00+08:00", "description": "Meeting"}]
        }))
        context = SimpleNamespace(
            build_context=lambda *args: {},
            build_system_prompt_with_context=lambda *args: "trusted"
        )
        brain = Brain(llm, context, Guardian(), scheduler, SimpleNamespace(update_memory=lambda data: True))
        event = Event(EventType.USER_MESSAGE, datetime.now(), {"message": "remind me"})
        response = brain.process_event(event, AgentState(), RuntimeState())
        self.assertIsNotNone(response)
        self.assertIn("失败", response.response)
        self.assertNotIn("successfully", response.response)

    def test_successful_tool_receipt_contains_persisted_task_id(self):
        scheduler = SchedulerEngine(self.events, str(self.storage))
        llm = SimpleNamespace(chat=lambda **kwargs: json.dumps({
            "intent": "schedule_add", "confidence": 0.9,
            "response": "I created the reminder.",
            "schedule_updates": [{"action": "add", "task_time": "2030-01-01T10:00:00+08:00", "description": "Meeting"}]
        }))
        context = SimpleNamespace(build_context=lambda *args: {}, build_system_prompt_with_context=lambda *args: "trusted")
        brain = Brain(llm, context, Guardian(), scheduler, SimpleNamespace(update_memory=lambda data: True))
        event = Event(EventType.USER_MESSAGE, datetime.now(), {"message": "remind me"})
        response = brain.process_event(event, AgentState(), RuntimeState())
        saved_task = scheduler.get_tasks()[0]
        self.assertIn(saved_task.id, response.response)
        self.assertIn("成功", response.response)
        self.assertNotIn("I created", response.response)

    def test_daily_archive_reads_history_and_shared_memory_schema(self):
        short = ShortTermMemory()
        long = LongTermMemory(str(self.storage))
        memory = MemoryManager(str(self.storage), short, long)
        memory.chat_history_file.write_text("{malformed}\n", encoding="utf-8")
        memory.add_message("user", "今天讨论项目")
        short.clear()  # Simulate a restart before archiving.
        manager = DailyMemoryManager(self.events, memory, SimpleNamespace(), {})
        self.assertTrue(manager.force_archive(datetime.now().date()))
        saved = long.get_memory(f"daily_summary_{datetime.now().date()}")
        self.assertIsInstance(saved, dict)
        self.assertEqual(saved["total_messages"], 1)

    def test_chat_history_write_failure_rolls_back_short_term_message(self):
        short = ShortTermMemory()
        memory = MemoryManager(str(self.storage), short, LongTermMemory(str(self.storage)))
        memory.chat_history_file = self.storage  # A directory cannot be appended to.
        with self.assertRaises(OSError):
            memory.add_message("user", "do something")
        self.assertEqual(short.get_conversation_count(), 0)

    def test_daily_reflection_event_is_queued_once(self):
        memory = MemoryManager(str(self.storage), ShortTermMemory(), LongTermMemory(str(self.storage)))
        lifecycle = SimpleNamespace(get_runtime_state=lambda: RuntimeState())
        manager = DailyMemoryManager(self.events, memory, lifecycle, {"system": {"daily_reflection_time": "00:00"}})
        manager._check_reflection_due()
        manager._check_reflection_due()
        self.assertEqual(len(self.events.events), 1)
        self.assertEqual(self.events.events[0].type, EventType.DAILY_REFLECTION)

    def test_reflection_writes_common_long_memory_schema(self):
        (self.storage / "daily_summaries.json").write_text("{}", encoding="utf-8")
        (self.storage / "weekly_summaries.json").write_text("{}", encoding="utf-8")
        (self.storage / "long_memory.json").write_text("{}", encoding="utf-8")
        memory = MemoryManager(str(self.storage), ShortTermMemory(), LongTermMemory(str(self.storage)))
        memory.add_message("user", "今天讨论项目")
        scheduler = SchedulerEngine(self.events, str(self.storage))
        llm = SimpleNamespace(chat=lambda **kwargs: json.dumps({"summary": "Discussed a project", "key_topics": ["project"], "completed": [], "missed": [], "mood": None}))
        reflection = Reflection(str(self.storage), memory, llm, scheduler)
        summary = reflection.generate_daily_reflection({})
        self.assertIsNotNone(summary)
        self.assertEqual(memory.recall(f"daily_topic_{summary.date}_project"), "Discussed a project")
        self.assertIsInstance(json.loads((self.storage / "daily_summaries.json").read_text()), list)

    def test_invalid_long_memory_schema_is_preserved(self):
        memory_file = self.storage / "long_memory.json"
        memory_file.write_text('{"unexpected": "data"}', encoding="utf-8")
        memory = LongTermMemory(str(self.storage))
        self.assertFalse(memory.add_memory("new", "value"))
        self.assertEqual(memory_file.read_text(encoding="utf-8"), '{"unexpected": "data"}')

    def test_memory_batch_failure_does_not_partially_apply(self):
        memory = LongTermMemory(str(self.storage))
        self.assertTrue(memory.update_memory({"first": "old"}))
        with patch.object(memory, "_save_memory", side_effect=OSError("disk full")):
            self.assertFalse(memory.update_memory({"first": "new", "second": "new"}))
        self.assertEqual(memory.get_memory("first"), "old")
        self.assertIsNone(memory.get_memory("second"))

    def test_new_memory_survives_equal_importance_capacity_limit(self):
        memory = LongTermMemory(str(self.storage))
        with patch.object(memory, "MAX_ITEMS", 2):
            self.assertTrue(memory.add_memory("first", "a"))
            self.assertTrue(memory.add_memory("second", "b"))
            self.assertTrue(memory.add_memory("third", "c"))
        self.assertEqual(memory.get_memory("third"), "c")
        self.assertIsNone(memory.get_memory("first"))

    def test_quiet_hours_only_schedule_one_timer(self):
        engine = ProactiveGreetingEngine(self.events, {"proactive_greeting": {"inactivity_minutes": 1}})
        engine._last_user_message_time = datetime.now() - timedelta(minutes=10)
        with patch.object(engine, "_is_in_quiet_hours", return_value=True), patch("core.proactive_greeting.threading.Timer") as timer:
            engine._check_inactivity()
            engine._check_inactivity()
            self.assertEqual(timer.call_count, 1)
            self.assertTrue(engine._greeting_pending)


if __name__ == "__main__":
    unittest.main()
