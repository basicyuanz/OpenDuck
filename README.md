# OpenDuck - Personal AI Agent 🦆

OpenDuck is a **Telegram-based personal AI agent** designed to be more than just a chatbot.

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

### 🦆 Telegram Chat Interface
Interact with your AI assistant directly through Telegram.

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
├── transport/              # Communication layer (Telegram)
├── prompts/                # Prompt templates
├── config/                 # Configuration files
│
└── main.py                 # Application entry point
```

---

# Requirements

- Python **3.8+**
- Telegram account
- LLM API (OpenAI / OpenRouter / custom endpoint)

---

# Quick Start (Run in 5 Minutes)

### 1 Install dependencies

```bash
pip install PyYAML python-telegram-bot
```

---

### 2 Create a Telegram Bot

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

### 3 Get your Chat ID

Search for:

```
@userinfobot
```

Send a message and you will receive your:

```
chat_id
```

---

### 4 Configure settings.yaml

Edit:

```
config/settings.yaml
```

Example configuration:

```yaml
telegram:
  bot_token: "YOUR BOT TOKEN"
  chat_id: "YOUR CHAT ID"

llm:
  api_key: "YOUR API KEY"
  api_base: "YOUR API BASE"
  model: "YOUR MODEL NAME"

storage:
  base_path: "./memory/storage"
```

---

### 5 Start OpenDuck

```
python main.py
```

After startup, you can chat with OpenDuck directly in Telegram.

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

MIT License

Contributions are welcome.

Feel free to:

- open Issues
- submit Pull Requests
- fork the project

Let's explore the future of **personal AI agents** together 🦆
