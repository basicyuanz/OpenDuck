"""
main.py - Main entry point for the Personal Agent system.

This is the main application file that initializes and runs the agent.
"""

import json
import logging
import sys
import time
from pathlib import Path
from typing import Any, Dict, Optional

import yaml

# Add current directory to path
sys.path.insert(0, str(Path(__file__).parent))

from agent.brain import Brain
from agent.cognition import Cognition
from agent.guardian import Guardian
from agent.persona import Persona
from agent.planner import Planner
from agent.reflection import Reflection
from core.context_builder import ContextBuilder
from core.daily_memory_manager import DailyMemoryManager
from core.event_loop import EventLoop
from core.event_router import EventRouter
from core.proactive_greeting import ProactiveGreetingEngine
from core.scheduler_engine import SchedulerEngine
from core.system_lifecycle import SystemLifecycle
from core.types import AgentState, Event, EventType, LLMResponse, RuntimeState
from llm.client import LLMClient
from llm.prompt_loader import PromptLoader
from llm.schema_validator import SchemaValidator
from memory.long_term import LongTermMemory
from memory.memory_manager import MemoryManager
from memory.short_term import ShortTermMemory
from memory.summarizer import Summarizer
from transport.message_formatter import MessageFormatter
from transport.telegram_bot import TelegramBot, TelegramBotHandler


class PersonalAgent:
    """
    Main Personal Agent application.
    """

    def __init__(self, config_path: str = "config/settings.yaml"):
        """
        Initialize the Personal Agent.

        Args:
            config_path: Path to configuration file
        """
        # Setup basic logging first
        self._setup_logging()

        # Load configuration (after logging is set up)
        self.config = self._load_config(config_path)

        # Re-setup logging with config
        self._setup_logging()

        # Initialize storage path
        self.storage_path = Path(self.config.get("storage", {}).get("base_path", "./memory/storage"))
        self.storage_path.mkdir(parents=True, exist_ok=True)

        # Initialize storage files
        self._initialize_storage_files()

        # Initialize core components
        self.event_loop = EventLoop()
        self.event_router = EventRouter(self.event_loop)
        self.scheduler_engine = SchedulerEngine(
            self.event_loop,
            str(self.storage_path),
            self.config
        )

        # Initialize proactive greeting engine
        self.proactive_greeting_engine = ProactiveGreetingEngine(
            self.event_loop,
            self.config
        )

        # Initialize daily memory manager (after memory_manager is created)
        # We'll initialize it after system_lifecycle is created

        # Initialize memory
        self.short_term_memory = ShortTermMemory()
        self.long_term_memory = LongTermMemory(str(self.storage_path))
        self.memory_manager = MemoryManager(
            str(self.storage_path),
            self.short_term_memory,
            self.long_term_memory
        )

        # Initialize LLM
        llm_config = self.config.get("llm", {})
        self.llm_client = LLMClient(llm_config)

        # Initialize other modules
        self.prompt_loader = PromptLoader("prompts")
        self.schema_validator = SchemaValidator()
        self.message_formatter = MessageFormatter()

        # Initialize agent components
        self.guardian = Guardian()
        self.cognition = Cognition()
        self.planner = Planner(self.scheduler_engine)

        # Initialize system lifecycle
        self.system_lifecycle = SystemLifecycle(
            self.event_loop,
            str(self.storage_path)
        )

        # Initialize daily memory manager (after system_lifecycle is created)
        self.daily_memory_manager = DailyMemoryManager(
            self.event_loop,
            self.memory_manager,
            self.system_lifecycle,
            self.config
        )

        # Initialize context builder
        self.context_builder = ContextBuilder(
            str(self.storage_path),
            self.short_term_memory,
            self.long_term_memory,
            self.scheduler_engine
        )

        # Initialize brain
        self.brain = Brain(
            self.llm_client,
            self.context_builder,
            self.guardian,
            self.scheduler_engine,
            self.memory_manager
        )

        # Initialize reflection
        self.reflection = Reflection(
            str(self.storage_path),
            self.memory_manager,
            self.llm_client
        )

        # Initialize summarizer
        self.summarizer = Summarizer(
            str(self.storage_path),
            self.llm_client
        )

        # Initialize Telegram bot
        telegram_config = self.config.get("telegram", {})
        self.telegram_bot = TelegramBot(self.event_loop, telegram_config)

        # Setup event handlers
        self._setup_event_handlers()

        # Runtime state
        self._running = False

        logger.info("Personal Agent initialized")

    def _load_config(self, config_path: str) -> Dict[str, Any]:
        """Load configuration from YAML files and environment variables."""
        import os

        # Load base config
        config = {}
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                config = yaml.safe_load(f) or {}
            logger.info(f"Loaded configuration from {config_path}")
        except FileNotFoundError:
            logger.warning(f"Config file not found: {config_path}, using defaults")
            config = self._get_default_config()
        except Exception as e:
            logger.error(f"Error loading config: {e}")
            config = self._get_default_config()

        # Try to load local config (contains sensitive values)
        local_config_path = str(Path(config_path).parent / "local.yaml")
        try:
            with open(local_config_path, 'r', encoding='utf-8') as f:
                local_config = yaml.safe_load(f) or {}
                # Merge local config into base config
                for key in ['telegram', 'llm']:
                    if key in local_config and key in config:
                        config[key].update(local_config[key])
                logger.info(f"Loaded local configuration from {local_config_path}")
        except FileNotFoundError:
            pass  # No local config, that's fine
        except Exception as e:
            logger.warning(f"Error loading local config: {e}")

        # Override with environment variables if present
        if os.getenv("TELEGRAM_BOT_TOKEN"):
            config.setdefault("telegram", {})["bot_token"] = os.getenv("TELEGRAM_BOT_TOKEN")
        if os.getenv("TELEGRAM_CHAT_ID"):
            config.setdefault("telegram", {})["chat_id"] = os.getenv("TELEGRAM_CHAT_ID")
        if os.getenv("MINIMAX_API_KEY"):
            config.setdefault("llm", {})["api_key"] = os.getenv("MINIMAX_API_KEY")

        return config

    def _get_default_config(self) -> Dict[str, Any]:
        """Get default configuration (no sensitive values)."""
        return {
            "telegram": {
                "bot_token": "",
                "chat_id": ""
            },
            "llm": {
                "api_key": "",
                "api_base": "",
                "model": "",
                "temperature": 0.7,
                "max_tokens": 2000
            },
            "storage": {
                "base_path": "./memory/storage"
            },
            "scheduler": {
                "check_interval_minutes": 15,
                "default_notify_window_minutes": 30
            },
            "logging": {
                "level": "INFO",
                "file": "./logs/system.log"
            }
        }

    def _setup_logging(self) -> None:
        """Setup logging configuration."""
        if hasattr(self, 'config') and self.config:
            log_config = self.config.get("logging", {})
            log_level = log_config.get("level", "INFO")
            log_file = log_config.get("file", "./logs/system.log")
        else:
            log_level = "WARNING"
            log_file = "./logs/system.log"

        # Create logs directory
        Path(log_file).parent.mkdir(parents=True, exist_ok=True)

        # Configure logging
        logging.basicConfig(
            level=getattr(logging, log_level),
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler(log_file, encoding='utf-8'),
                logging.StreamHandler()
            ]
        )

        # Suppress verbose third-party library logs
        logging.getLogger("httpx").setLevel(logging.WARNING)
        logging.getLogger("telegram").setLevel(logging.WARNING)
        logging.getLogger("httpcore").setLevel(logging.WARNING)
        logging.getLogger("urllib3").setLevel(logging.WARNING)

        global logger
        logger = logging.getLogger(__name__)

    def _initialize_storage_files(self) -> None:
        """Initialize storage files if they don't exist."""
        files = [
            "chat_history.jsonl",
            "daily_summaries.json",
            "weekly_summaries.json",
            "long_memory.json",
            "runtime_state.json",
            "agent_state.json",
            "schedule.json"
        ]

        for filename in files:
            filepath = self.storage_path / filename
            if not filepath.exists():
                if filename.endswith(".json"):
                    with open(filepath, 'w', encoding='utf-8') as f:
                        json.dump({}, f)
                elif filename.endswith(".jsonl"):
                    filepath.touch()
                logger.info(f"Created storage file: {filepath}")

    def _setup_event_handlers(self) -> None:
        """Setup event handlers."""
        # Register handlers
        self.event_loop.register_handler(
            EventType.USER_MESSAGE,
            self._handle_user_message
        )

        self.event_loop.register_handler(
            EventType.SCHEDULE_TRIGGER,
            self._handle_schedule_trigger
        )

        self.event_loop.register_handler(
            EventType.DAILY_REFLECTION,
            self._handle_daily_reflection
        )

        self.event_loop.register_handler(
            EventType.SYSTEM_RESUME,
            self._handle_system_resume
        )

        self.event_loop.register_handler(
            EventType.SYSTEM_SHUTDOWN,
            self._handle_system_shutdown
        )

        self.event_loop.register_handler(
            EventType.PROACTIVE_GREETING,
            self._handle_proactive_greeting
        )

    def start(self) -> None:
        """Start the Personal Agent."""
        print("=" * 50)
        print("Personal Agent 启动中...")
        print("=" * 50)

        # Start event loop
        self.event_loop.start()
        print("[✓] 事件循环已启动")

        # Start scheduler
        self.scheduler_engine.start()
        print("[✓] 调度引擎已启动")

        # Start proactive greeting engine
        self.proactive_greeting_engine.start()
        print("[✓] 主动问候引擎已启动")

        # Start daily memory manager (handles midnight archiving)
        self.daily_memory_manager.start()
        print("[✓] 每日记忆管理器已启动")

        # Start system (resume logic)
        self.system_lifecycle.start_system()

        # Initialize telegram bot
        self.telegram_bot.initialize()
        self.telegram_bot.start_polling()
        print("[✓] Telegram Bot 已启动")

        self._running = True

        # Send startup message
        startup_info = self.system_lifecycle.get_runtime_state()
        greeting = self.config.get("system", {}).get("startup_greeting", "嘎嘎，我又回来啦！")
        self.telegram_bot.send_message(greeting)

        if startup_info.startup_count > 1:
            if startup_info.last_shutdown_time:
                last_time = startup_info.last_shutdown_time.strftime("%Y-%m-%d %H:%M")
                self.telegram_bot.send_message(f"Welcome back! Last session ended at {last_time}")

        print("=" * 50)
        print(" Personal Agent 运行中 (按 Ctrl+C 停止)")
        print("=" * 50)

    def stop(self) -> None:
        """Stop the Personal Agent."""
        logger.info("Stopping Personal Agent...")

        # Shutdown system
        self.system_lifecycle.shutdown_system()

        # Process remaining events
        time.sleep(1)

        # Stop components
        self.event_loop.stop()
        self.scheduler_engine.stop()
        self.proactive_greeting_engine.stop()
        self.daily_memory_manager.stop()
        self.telegram_bot.stop()

        # Clear short-term memory
        self.memory_manager.clear_short_term()

        self._running = False
        logger.info("Personal Agent stopped")

    def run_interactive(self) -> None:
        """Run in interactive mode (for testing)."""
        self.start()

        print("\nPersonal Agent is running...")
        print("Type 'end' to quit\n")

        try:
            while self._running:
                user_input = input("You: ").strip()

                if user_input.lower() == "end":
                    break

                if not user_input:
                    continue

                # Create event
                from datetime import datetime
                event = Event(
                    type=EventType.USER_MESSAGE,
                    timestamp=datetime.now(),
                    payload={
                        "message": user_input,
                        "user_id": "interactive",
                        "chat_id": "interactive"
                    }
                )

                # Process through event loop
                self.event_loop.enqueue_event(event)

                # Wait for processing
                time.sleep(0.5)

        except KeyboardInterrupt:
            print("\nInterrupted...")

        finally:
            self.stop()

    def _handle_user_message(self, event: Event) -> None:
        """
        Handle user message event.

        Args:
            event: User message event
        """
        try:
            message = event.payload.get("message", "")
            chat_id = event.payload.get("chat_id")

            logger.info(f"Processing user message: {message[:50]}...")

            # Add to memory
            self.memory_manager.add_message("user", message)

            # Record user message for proactive greeting timer reset
            self.proactive_greeting_engine.record_user_message()

            # Get current states
            agent_state = self.system_lifecycle.get_agent_state()
            runtime_state = self.system_lifecycle.get_runtime_state()

            # Process through brain
            response = self.brain.process_event(event, agent_state, runtime_state)

            if response:
                # Add response to memory
                self.memory_manager.add_message("agent", response.response)

                # Send response to user
                self.telegram_bot.send_message(response.response, chat_id)

                # Update conversation count
                self.system_lifecycle.increment_conversation_count()

                # Update agent state if needed
                if response.agent_state_updates:
                    self.system_lifecycle.update_agent_state(response.agent_state_updates)

            else:
                # Send fallback message
                fallback = "I'm sorry, I couldn't process that. Could you try again?"
                self.telegram_bot.send_message(fallback, chat_id)

        except Exception as e:
            logger.error(f"Error handling user message: {e}", exc_info=True)

    def _handle_schedule_trigger(self, event: Event) -> None:
        """
        Handle schedule trigger event.

        Args:
            event: Schedule trigger event
        """
        try:
            from datetime import datetime

            task_id = event.payload.get("task_id")
            description = event.payload.get("description", "")
            task_time_str = event.payload.get("task_time", "")

            # Get current time
            now = datetime.now()

            logger.info(f"Schedule triggered: {description} (current time: {now.strftime('%H:%M')})")

            # Get schedule reminder prompt template
            reminder_prompt_template = self.prompt_loader.get_prompt("schedule_reminder")

            # Build user prompt asking LLM to generate reminder
            user_prompt = f"""A scheduled task is in its notification window:

Task: {description}
Task Scheduled Time: {task_time_str}
Current Time: {now.strftime('%Y-%m-%d %H:%M:%S')}

IMPORTANT: The task is scheduled for {task_time_str}, but since this is in the notification window (30 minutes before), you are reminding the user NOW at {now.strftime('%H:%M')}.

{reminder_prompt_template}
"""

            # Get base system prompt
            system_prompt = self.context_builder.get_system_prompt()

            # Call LLM to generate reminder
            llm_response = self.llm_client.chat(
                system_prompt=system_prompt,
                user_prompt=user_prompt
            )

            reminder_message = None
            if llm_response:
                # Try to parse the LLM response
                try:
                    import json
                    # Extract JSON from response
                    start = llm_response.find('{')
                    end = llm_response.rfind('}')
                    if start != -1 and end != -1:
                        json_str = llm_response[start:end+1]
                        response_data = json.loads(json_str)
                        reminder_message = response_data.get("response")
                except Exception as e:
                    logger.warning(f"Failed to parse LLM reminder response: {e}")

            # Fallback to simple reminder if LLM parsing fails
            if not reminder_message:
                reminder_message = self.message_formatter.format_reminder(event.payload)

            # Add to memory
            self.memory_manager.add_message("agent", reminder_message)

            # Send reminder
            self.telegram_bot.send_message(reminder_message)

            # Reset inactivity timer after sending message
            self.proactive_greeting_engine.record_activity()

        except Exception as e:
            logger.error(f"Error handling schedule trigger: {e}", exc_info=True)

    def _handle_daily_reflection(self, event: Event) -> None:
        """
        Handle daily reflection event.

        Args:
            event: Daily reflection event
        """
        try:
            logger.info("Generating daily reflection...")

            # Generate reflection
            context = {
                "messages": self.memory_manager.get_today_messages()
            }
            summary = self.reflection.generate_daily_reflection(context)

            if summary:
                # Format and send summary
                summary_text = self.message_formatter.format_daily_summary(summary.to_dict())
                self.telegram_bot.send_message(summary_text)

                # Record that summary was generated
                self.system_lifecycle.record_daily_summary()

        except Exception as e:
            logger.error(f"Error handling daily reflection: {e}", exc_info=True)

    def _handle_system_resume(self, event: Event) -> None:
        """
        Handle system resume event.

        Args:
            event: System resume event
        """
        try:
            payload = event.payload

            if payload.get("missed_daily_summary"):
                logger.info("Daily summary was missed, generating now...")
                self._handle_daily_reflection(event)

            logger.info(f"System resume completed: startup #{payload.get('startup_count')}")

        except Exception as e:
            logger.error(f"Error handling system resume: {e}", exc_info=True)

    def _handle_system_shutdown(self, event: Event) -> None:
        """
        Handle system shutdown event.

        Args:
            event: System shutdown event
        """
        try:
            logger.info("Processing system shutdown...")

            # Clear short-term memory
            self.memory_manager.clear_short_term()

            logger.info("System shutdown complete")

        except Exception as e:
            logger.error(f"Error handling system shutdown: {e}", exc_info=True)

    def _handle_proactive_greeting(self, event: Event) -> None:
        """
        Handle proactive greeting event.

        Args:
            event: Proactive greeting event
        """
        try:
            from datetime import datetime

            now = datetime.now()
            current_hour = event.payload.get("current_hour", now.hour)
            current_minute = event.payload.get("current_minute", now.minute)

            logger.info(f"Proactive greeting triggered at {current_hour}:{current_minute:02d}")

            # Get current states for context
            agent_state = self.system_lifecycle.get_agent_state()
            runtime_state = self.system_lifecycle.get_runtime_state()

            # Build full system prompt with context (includes today's chat history, long memory, etc.)
            system_prompt = self.context_builder.build_system_prompt_with_context(
                event, agent_state, runtime_state
            )

            # Get proactive greeting prompt template
            greeting_prompt_template = self.prompt_loader.get_prompt("proactive_greeting")

            # Build user prompt for context-aware greeting
            user_prompt = f"""Current Time: {now.strftime('%Y-%m-%d %H:%M')}
Hour: {current_hour}
Minute: {current_minute}

{greeting_prompt_template}
"""

            # Call LLM to generate greeting
            llm_response = self.llm_client.chat(
                system_prompt=system_prompt,
                user_prompt=user_prompt
            )

            greeting_message = None
            if llm_response:
                # Extract the greeting (could be plain text or JSON)
                try:
                    import json
                    # Try to find JSON first
                    start = llm_response.find('{')
                    end = llm_response.rfind('}')
                    if start != -1 and end != -1:
                        json_str = llm_response[start:end+1]
                        response_data = json.loads(json_str)
                        greeting_message = response_data.get("response")
                    else:
                        # Plain text response
                        greeting_message = llm_response.strip()
                except Exception as e:
                    logger.warning(f"Failed to parse LLM greeting response: {e}")
                    greeting_message = llm_response.strip()

            # Fallback greeting if LLM fails
            if not greeting_message:
                hour = current_hour
                if 8 <= hour < 12:
                    greeting_message = "嘎嘎，早上好呀！今天过得怎么样？"
                elif 12 <= hour < 14:
                    greeting_message = "嘎嘎，午饭时间到！吃了吗？"
                elif 14 <= hour < 18:
                    greeting_message = "嘎嘎，下午好！工作/学习进展如何？"
                elif 18 <= hour < 21:
                    greeting_message = "嘎嘎，晚上好！一天辛苦了~"
                else:
                    greeting_message = "嘎嘎，还没睡呢？"

            # Add to memory
            self.memory_manager.add_message("agent", greeting_message)

            # Send greeting to user
            self.telegram_bot.send_message(greeting_message)

            # Reset inactivity timer after sending message
            self.proactive_greeting_engine.record_activity()

        except Exception as e:
            logger.error(f"Error handling proactive greeting: {e}", exc_info=True)


def main():
    """Main entry point."""
    project_dir = Path(__file__).parent

    # Determine config path
    config_path = project_dir / "config/settings.yaml"
    if len(sys.argv) > 1:
        config_path = Path(sys.argv[1])
        if not config_path.is_absolute():
            config_path = project_dir / config_path

    # Create and start agent
    agent = PersonalAgent(str(config_path))

    # Check if running in interactive mode
    if len(sys.argv) > 2 and sys.argv[2] == "--interactive":
        agent.run_interactive()
    else:
        agent.start()

        # Keep running
        try:
            while agent._running:
                time.sleep(1)
        except KeyboardInterrupt:
            agent.stop()


if __name__ == "__main__":
    main()
