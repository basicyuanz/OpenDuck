"""
core/types.py - Type definitions for the Personal Agent system.

This module defines all core data structures including events, states, and schedules.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
import uuid


class EventType(Enum):
    """Enumeration of all event types in the system."""
    USER_MESSAGE = "user_message"
    SYSTEM_RESUME = "system_resume"
    SYSTEM_SHUTDOWN = "system_shutdown"
    SCHEDULE_TRIGGER = "schedule_trigger"
    DAILY_REFLECTION = "daily_reflection"
    WEEKLY_REFLECTION = "weekly_reflection"
    PROACTIVE_GREETING = "proactive_greeting"


class IntentType(Enum):
    """User intent types for classification."""
    CHAT = "chat"
    SCHEDULE_QUERY = "schedule_query"
    SCHEDULE_ADD = "schedule_add"
    SCHEDULE_DELETE = "schedule_delete"
    SCHEDULE_UPDATE = "schedule_update"
    REFLECTION = "reflection"
    UNKNOWN = "unknown"


@dataclass
class Event:
    """Unified event data structure."""
    type: EventType
    timestamp: datetime
    payload: Dict[str, Any] = field(default_factory=dict)
    event_id: str = field(default_factory=lambda: str(uuid.uuid4()))

    def to_dict(self) -> Dict[str, Any]:
        """Convert event to dictionary."""
        return {
            "type": self.type.value,
            "timestamp": self.timestamp.isoformat(),
            "payload": self.payload,
            "event_id": self.event_id
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Event":
        """Create event from dictionary."""
        return cls(
            type=EventType(data["type"]),
            timestamp=datetime.fromisoformat(data["timestamp"]),
            payload=data.get("payload", {}),
            event_id=data.get("event_id", str(uuid.uuid4()))
        )


@dataclass
class ScheduleTask:
    """Schedule task data structure."""
    id: str
    task_time: datetime
    description: str
    status: str = "pending"  # pending, notified, completed, missed
    notify_window_minutes: int = 30
    notification_history: List[Dict[str, Any]] = field(default_factory=list)
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    def __post_init__(self):
        if self.created_at is None:
            self.created_at = datetime.now()
        if self.updated_at is None:
            self.updated_at = datetime.now()

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "id": self.id,
            "task_time": self.task_time.isoformat(),
            "description": self.description,
            "status": self.status,
            "notify_window_minutes": self.notify_window_minutes,
            "notification_history": self.notification_history,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ScheduleTask":
        """Create from dictionary."""
        return cls(
            id=data["id"],
            task_time=datetime.fromisoformat(data["task_time"]),
            description=data["description"],
            status=data.get("status", "pending"),
            notify_window_minutes=data.get("notify_window_minutes", 30),
            notification_history=data.get("notification_history", []),
            created_at=datetime.fromisoformat(data["created_at"]) if data.get("created_at") else None,
            updated_at=datetime.fromisoformat(data["updated_at"]) if data.get("updated_at") else None
        )


@dataclass
class AgentState:
    """Agent runtime state."""
    current_mode: str = "idle"  # idle, conversational, scheduling, reflection
    last_interaction: Optional[datetime] = None
    pending_schedule_asks: List[str] = field(default_factory=list)
    daily_task_asked: bool = False
    reflection_count: int = 0
    consecutive_empty_count: int = 0

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "current_mode": self.current_mode,
            "last_interaction": self.last_interaction.isoformat() if self.last_interaction else None,
            "pending_schedule_asks": self.pending_schedule_asks,
            "daily_task_asked": self.daily_task_asked,
            "reflection_count": self.reflection_count,
            "consecutive_empty_count": self.consecutive_empty_count
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "AgentState":
        """Create from dictionary."""
        return cls(
            current_mode=data.get("current_mode", "idle"),
            last_interaction=datetime.fromisoformat(data["last_interaction"]) if data.get("last_interaction") else None,
            pending_schedule_asks=data.get("pending_schedule_asks", []),
            daily_task_asked=data.get("daily_task_asked", False),
            reflection_count=data.get("reflection_count", 0),
            consecutive_empty_count=data.get("consecutive_empty_count", 0)
        )


@dataclass
class RuntimeState:
    """Runtime state for persistence."""
    last_shutdown_time: Optional[datetime] = None
    last_daily_summary_time: Optional[datetime] = None
    last_weekly_summary_time: Optional[datetime] = None
    startup_count: int = 0
    total_conversations: int = 0

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "last_shutdown_time": self.last_shutdown_time.isoformat() if self.last_shutdown_time else None,
            "last_daily_summary_time": self.last_daily_summary_time.isoformat() if self.last_daily_summary_time else None,
            "last_weekly_summary_time": self.last_weekly_summary_time.isoformat() if self.last_weekly_summary_time else None,
            "startup_count": self.startup_count,
            "total_conversations": self.total_conversations
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "RuntimeState":
        """Create from dictionary."""
        return cls(
            last_shutdown_time=datetime.fromisoformat(data["last_shutdown_time"]) if data.get("last_shutdown_time") else None,
            last_daily_summary_time=datetime.fromisoformat(data["last_daily_summary_time"]) if data.get("last_daily_summary_time") else None,
            last_weekly_summary_time=datetime.fromisoformat(data["last_weekly_summary_time"]) if data.get("last_weekly_summary_time") else None,
            startup_count=data.get("startup_count", 0),
            total_conversations=data.get("total_conversations", 0)
        )


@dataclass
class ChatMessage:
    """Chat message structure for history."""
    timestamp: datetime
    sender: str  # user, agent, system
    content: str

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "timestamp": self.timestamp.isoformat(),
            "sender": self.sender,
            "content": self.content
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ChatMessage":
        """Create from dictionary."""
        return cls(
            timestamp=datetime.fromisoformat(data["timestamp"]),
            sender=data["sender"],
            content=data["content"]
        )


@dataclass
class DailySummary:
    """Daily summary structure."""
    date: str
    summary: str
    key_topics: List[str] = field(default_factory=list)
    schedule_completed: List[str] = field(default_factory=list)
    schedule_missed: List[str] = field(default_factory=list)
    mood: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "date": self.date,
            "summary": self.summary,
            "key_topics": self.key_topics,
            "schedule_completed": self.schedule_completed,
            "schedule_missed": self.schedule_missed,
            "mood": self.mood
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "DailySummary":
        """Create from dictionary."""
        return cls(
            date=data["date"],
            summary=data["summary"],
            key_topics=data.get("key_topics", []),
            schedule_completed=data.get("schedule_completed", []),
            schedule_missed=data.get("schedule_missed", []),
            mood=data.get("mood")
        )


@dataclass
class LLMResponse:
    """Structured LLM response."""
    intent: str
    confidence: float
    response: str
    memory_updates: Dict[str, Any] = field(default_factory=dict)
    schedule_updates: List[Dict[str, Any]] = field(default_factory=list)
    agent_state_updates: Dict[str, Any] = field(default_factory=dict)
    reflection_required: bool = False

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "intent": self.intent,
            "confidence": self.confidence,
            "response": self.response,
            "memory_updates": self.memory_updates,
            "schedule_updates": self.schedule_updates,
            "agent_state_updates": self.agent_state_updates,
            "reflection_required": self.reflection_required
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "LLMResponse":
        """Create from dictionary."""
        return cls(
            intent=data.get("intent", "unknown"),
            confidence=data.get("confidence", 0.0),
            response=data.get("response", ""),
            memory_updates=data.get("memory_updates", {}),
            schedule_updates=data.get("schedule_updates", []),
            agent_state_updates=data.get("agent_state_updates", {}),
            reflection_required=data.get("reflection_required", False)
        )
