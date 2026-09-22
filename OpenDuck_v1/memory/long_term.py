"""
memory/long_term.py - Long-term memory module.

This module manages persistent long-term memory storage.
"""

import json
import logging
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


class LongTermMemory:
    """
    Long-term memory for persistent storage of important information.
    """

    MAX_ITEMS = 100

    def __init__(self, storage_path: str):
        """
        Initialize long-term memory.

        Args:
            storage_path: Path to storage directory
        """
        self.storage_path = Path(storage_path)
        self.memory_file = self.storage_path / "long_memory.json"

        # Ensure storage directory exists
        self.storage_path.mkdir(parents=True, exist_ok=True)

        # Initialize file if it doesn't exist
        self._initialize_file()

    def _initialize_file(self) -> None:
        """Initialize memory file if it doesn't exist."""
        if not self.memory_file.exists():
            self._save_memory([])

    def add_memory(
        self,
        key: str,
        value: Any,
        importance: float = 0.5
    ) -> bool:
        """
        Add a memory item.

        Args:
            key: Memory key
            value: Memory value
            importance: Importance score 0-1

        Returns:
            True if successful
        """
        try:
            memories = self._load_memory()

            # Check if key already exists
            for mem in memories:
                if mem.get("key") == key:
                    mem["value"] = value
                    mem["updated_at"] = datetime.now().isoformat()
                    break
            else:
                # Add new memory
                memories.append({
                    "key": key,
                    "value": value,
                    "importance": importance,
                    "created_at": datetime.now().isoformat(),
                    "updated_at": datetime.now().isoformat()
                })

            # Sort by importance and keep only top items
            memories = [item for _, item in sorted(
                enumerate(memories),
                key=lambda pair: (pair[1].get("importance", 0), pair[1].get("updated_at", ""), pair[0]),
                reverse=True
            )]
            if len(memories) > self.MAX_ITEMS:
                memories = memories[:self.MAX_ITEMS]

            if not any(mem.get("key") == key for mem in memories):
                logger.warning("Memory was not retained because the store is full: %s", key)
                return False

            self._save_memory(memories)
            logger.info(f"Added memory: {key}")
            return True

        except Exception as e:
            logger.error(f"Error adding memory: {e}", exc_info=True)
            return False

    def get_memory(self, key: str) -> Optional[Any]:
        """
        Get a memory by key.

        Args:
            key: Memory key

        Returns:
            Memory value or None
        """
        try:
            memories = self._load_memory()

            for mem in memories:
                if mem.get("key") == key:
                    return mem.get("value")

            return None

        except Exception as e:
            logger.error(f"Error getting memory: {e}", exc_info=True)
            return None

    def delete_memory(self, key: str) -> bool:
        """
        Delete a memory by key.

        Args:
            key: Memory key

        Returns:
            True if successful
        """
        try:
            memories = self._load_memory()
            original_count = len(memories)

            memories = [m for m in memories if m.get("key") != key]

            if len(memories) < original_count:
                self._save_memory(memories)
                logger.info(f"Deleted memory: {key}")
                return True

            return False

        except Exception as e:
            logger.error(f"Error deleting memory: {e}", exc_info=True)
            return False

    def search_memories(self, keyword: str) -> List[Dict]:
        """
        Search memories by keyword.

        Args:
            keyword: Keyword to search for

        Returns:
            List of matching memories
        """
        try:
            memories = self._load_memory()
            keyword_lower = keyword.lower()

            results = []
            for mem in memories:
                key = mem.get("key", "").lower()
                value = str(mem.get("value", "")).lower()

                if keyword_lower in key or keyword_lower in value:
                    results.append(mem)

            return results

        except Exception as e:
            logger.error(f"Error searching memories: {e}", exc_info=True)
            return []

    def get_all_memories(self) -> List[Dict]:
        """
        Get all memories.

        Returns:
            List of all memories
        """
        return self._load_memory()

    def update_memory(self, updates: Dict[str, Any]) -> bool:
        """
        Update multiple memories at once.

        Args:
            updates: Dictionary of key-value pairs to update

        Returns:
            True if successful
        """
        try:
            memories = self._load_memory()
            timestamp = datetime.now().isoformat()
            for key, value in updates.items():
                if not isinstance(key, str) or not key.strip():
                    return False
                existing = next((item for item in memories if item.get("key") == key), None)
                if existing:
                    existing["value"] = value
                    existing["updated_at"] = timestamp
                else:
                    memories.append({
                        "key": key,
                        "value": value,
                        "importance": 0.5,
                        "created_at": timestamp,
                        "updated_at": timestamp
                    })
            ranked = [item for _, item in sorted(
                enumerate(memories),
                key=lambda pair: (pair[1].get("importance", 0), pair[1].get("updated_at", ""), pair[0]),
                reverse=True
            )]
            retained = ranked[:self.MAX_ITEMS]
            if any(not any(item.get("key") == key for item in retained) for key in updates):
                return False
            self._save_memory(retained)
            return True

        except Exception as e:
            logger.error(f"Error updating memories: {e}", exc_info=True)
            return False

    def clear_low_importance(self, threshold: float = 0.3) -> int:
        """
        Clear memories below importance threshold.

        Args:
            threshold: Importance threshold

        Returns:
            Number of memories cleared
        """
        try:
            memories = self._load_memory()
            original_count = len(memories)

            memories = [m for m in memories if m.get("importance", 0) >= threshold]

            cleared = original_count - len(memories)
            if cleared > 0:
                self._save_memory(memories)
                logger.info(f"Cleared {cleared} low-importance memories")

            return cleared

        except Exception as e:
            logger.error(f"Error clearing memories: {e}", exc_info=True)
            return 0

    def _load_memory(self) -> List[Dict]:
        """Load memories from file."""
        try:
            with open(self.memory_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                # Defensive: ensure we always return a list
                if isinstance(data, list):
                    return data
                if data == {}:
                    return []  # Legacy empty initialization; no data to lose.
                raise ValueError("Long-term memory has an unexpected schema")
        except (json.JSONDecodeError, OSError) as e:
            raise ValueError("Could not read long-term memory safely") from e

    def _save_memory(self, memories: List[Dict]) -> None:
        """Save memories to file."""
        temporary_path = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=self.storage_path, prefix='.long-memory-', suffix='.tmp', delete=False) as f:
                temporary_path = Path(f.name)
                json.dump(memories, f, indent=2, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temporary_path, self.memory_file)
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
