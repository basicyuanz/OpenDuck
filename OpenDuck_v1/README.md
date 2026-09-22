# OpenDuck V3.1 — Personal AI Agent 🦆

V3.1 adds a Feishu private-chat channel alongside Telegram, supports current DeepSeek API settings, and includes security and reliability fixes for message authorization, scheduling, and startup failures. This public edition ships with generic prompts and example configuration only; it contains no personal profile, chat history, API key, app secret, or private persona.

OpenDuck is a **Telegram or Feishu personal AI agent** designed to be more than just a chatbot.

Instead of a simple question–answer bot, OpenDuck aims to become a **long-term personal AI companion** that can remember conversations, manage schedules, initiate interactions, and reflect on daily conversations.

The design philosophy is simple:

- Easy to deploy
- Lightweight to run
- Persistent memory
- Long-term interaction
- Highly extensible

If you want an **AI assistant that feels personal and persistent**, OpenDuck is built for that purpose.

---

# Features

### 🦆 Telegram or Feishu Chat Interface
Interact with your AI assistant directly through either messenger.

### 📅 Smart Scheduling
Set reminders and OpenDuck will notify you before the scheduled time.

### 💬 Proactive Conversation
OpenDuck can initiate conversations based on your activity patterns.

### 🧠 Memory System
Supports **short-term and long-term memory**, allowing the AI to gradually learn about the user.

### 📘 Daily Reflection
Automatically generates a summary of daily conversations.

### ⚙ System Lifecycle
Tracks startup/shutdown time and gracefully handles interruptions.

---

# Project Structure

```
OpenDuck_v1/

├── agent/                  # AI agent core modules
│   ├── brain.py
│   ├── cognition.py
│   ├── guardian.py
│   ├── planner.py
│   └── reflection.py
│
├── core/                   # Core runtime system
│   ├── event_loop.py
│   ├── event_router.py
│   ├── scheduler_engine.py
│
├── llm/                    # LLM client
├── memory/                 # Memory system
├── transport/              # Communication layer (Telegram / Feishu)
├── prompts/                # Prompt templates
├── config/                 # Configuration files
│
└── main.py                 # Application entry point
```

---

# Requirements

- Python **3.10+**
- Telegram bot or Feishu custom app
- LLM API (DeepSeek or another OpenAI-compatible endpoint)

---

# Quick Start

### 1 Install dependencies

```bash
python -m pip install -r requirements.txt
```

---

### 2 Create a Telegram Bot (Telegram setup)

Open Telegram and search for:

```
@BotFather
```

Then run:

```
/start
/newbot
```

You will receive a:

```
BOT TOKEN
```

---

### 3 Get your Chat ID (Telegram setup)

Search for:

```
@userinfobot
```

Send a message and you will receive your:

```
chat_id
```

---

### 4 Configure credentials

Copy the example into a local-only configuration file, then fill in the values:

```bash
cp config/local.example.yaml config/local.yaml
```

Use a private chat ID. If the bot sends to a group, set `owner_user_id` to your personal numeric Telegram user ID. Only that user in the configured chat can trigger the agent. You can also use `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `TELEGRAM_OWNER_USER_ID`, and `DEEPSEEK_API_KEY` (or `OPENAI_API_KEY` / `MINIMAX_API_KEY`) environment variables.

Example local configuration:

```yaml
telegram:
  bot_token: "YOUR BOT TOKEN"
  chat_id: "YOUR CHAT ID"
  owner_user_id: "YOUR NUMERIC USER ID"

llm:
  api_key: "YOUR API KEY"
  api_base: "https://api.deepseek.com"
  model: "deepseek-flash"
  thinking: "disabled"
```

---

### 5 Start OpenDuck

```
python main.py
```

After startup, you can chat with OpenDuck directly in Telegram.

### Feishu alternative

To use Feishu instead, create a custom app with bot capability. In the Feishu developer console, enable the `im.message.receive_v1` event using **WebSocket long connection**, grant the bot message receive/send permissions, and publish the app version. Put the app credentials and a random pairing code in the ignored `config/local.yaml`:

```yaml
channel: "feishu"
feishu:
  app_id: "cli_YOUR_APP_ID"
  app_secret: "YOUR_APP_SECRET"
  pairing_code: "YOUR_RANDOM_ONE_TIME_CODE"
llm:
  api_key: "YOUR_DEEPSEEK_API_KEY"
```

Start with `python main.py`, then send the pairing code to the bot in a Feishu private chat. The bot stores that sender's Feishu identity locally and only accepts subsequent private messages from that identity. Group messages are disabled. Do not use a Telegram ID as a Feishu user ID. If Python's OpenSSL trust store is unavailable on macOS, the Feishu transport uses the `certifi` CA bundle; TLS verification remains enabled. `FEISHU_APP_ID`, `FEISHU_APP_SECRET`, and `FEISHU_OWNER_USER_ID` can also be supplied as environment variables.

### Private persona and data

The checked-in Markdown prompts are generic defaults. For a private persona, copy any prompt from `prompts/` into `prompts/private/` with the same filename and edit the private copy. The private directory overrides public prompts and is ignored by Git. `prompts/user_profile.md`, `config/local.yaml`, `memory/storage/`, and `logs/` are also ignored. Never put real keys, personal names, chat exports, or private prompts in tracked files. If a secret was previously pushed, deleting it in a new commit does not remove old copies from Git history; rotate it and clean the repository history.

The application stops at startup when credentials are missing, invalid, or the Telegram connection fails. Runtime chat history, schedules, the local profile, logs, and `config/local.yaml` are ignored by Git. Existing tracked copies must be removed from Git separately before publishing.

Run the Phase 0 regression tests with `python -m unittest discover -s tests -v`. This version uses JSON files and may resend a reminder if the process crashes after Telegram accepted it but before the delivery acknowledgement was saved. The planned SQLite outbox will address this delivery gap.

---

# Dependencies

## Python Standard Library

| Module | Purpose |
|------|------|
| asyncio | asynchronous runtime |
| json | JSON handling |
| logging | logging system |
| os / sys | system operations |
| threading / queue | concurrency |
| datetime / time / uuid | time and ID |
| dataclasses / typing | type system |
| pathlib | file paths |
| re / random | regex / random |

---

## Third-party Packages

| Package | Version | Purpose |
|------|------|------|
| PyYAML | ≥ 6.0.3 | configuration parsing |
| python-telegram-bot | ≥ 22.6 | Telegram bot API |
| requests | ≥ 2.32.5 | LLM HTTP calls |
| lark-channel-sdk | ≥ 1.4.0 | Feishu WebSocket and messaging |

---

# Project Vision

OpenDuck aims to explore what a **personal AI agent** could look like.

Not a complex framework, but a **simple, persistent AI companion** that can grow with the user.

Future ideas include:

- improved long-term memory
- multi-platform support (Discord / WeChat)
- plugin system
- web interface
- smarter proactive interaction

---

# License

A license file has not yet been added. Confirm the intended license before publishing the project.

Contributions are welcome.

Feel free to:

- open Issues
- submit Pull Requests
- fork the project

Let's explore the future of **personal AI agents** together 🦆
