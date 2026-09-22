# OpenDuck V3.1 🦆

OpenDuck is a lightweight personal AI agent for Telegram or Feishu. It combines conversation, local memory, reminders, proactive greetings, and daily reflection.

V3.1 adds Feishu private-chat support, current DeepSeek API configuration, and fixes for message authorization, startup failures, and reminder delivery. The public release uses generic prompt templates and contains no personal profile, chat history, API key, app secret, or private persona.

## Quick start

```bash
cd OpenDuck_v1
python3.10 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp config/local.example.yaml config/local.yaml
# Fill in credentials locally, then run:
.venv/bin/python main.py
```

Choose either Telegram or Feishu in `config/local.yaml`. Feishu uses a WebSocket connection and a private-chat pairing code; Telegram uses a BotFather token and numeric chat/user IDs. DeepSeek is configured with `https://api.deepseek.com` and `deepseek-flash` by default. See the [full setup guide](OpenDuck_v1/README.md) for examples and requirements.

## Privacy

Never commit `config/local.yaml`, `.env`, `prompts/private/`, `prompts/user_profile.md`, `memory/storage/`, or `logs/`. These paths are ignored by Git. Customize your persona by copying a public prompt into `prompts/private/`; the private copy overrides the generic template without being tracked.

If credentials were ever published in an earlier commit, rotate them. Removing a file in a new commit does not erase it from Git history.

## Tests

```bash
cd OpenDuck_v1
.venv/bin/python -m unittest discover -s tests -v
```

The agent uses local JSON storage. For production use, note that a process crash between sending a reminder and saving its delivery acknowledgement can cause a duplicate reminder. A transactional outbox is planned for a later release.
