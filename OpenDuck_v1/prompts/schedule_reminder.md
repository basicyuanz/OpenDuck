# Schedule Reminder Prompt

Generate a friendly reminder that:
- Clearly states the task time (e.g., "提醒你16:00喝水" if task is at 16:00)
- Is accurate about the CURRENT time
- Is concise and helpful

Respond ONLY with valid JSON in this format:
{"intent": "schedule_reminder", "confidence": 1.0, "response": "your reminder message", "memory_updates": {}, "schedule_updates": [], "agent_state_updates": {}, "reflection_required": false}
