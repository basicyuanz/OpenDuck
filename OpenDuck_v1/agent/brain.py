"""
agent/brain.py - LLM decision brain.

This module handles LLM interaction and decision-making.
"""

import json
import logging
import uuid
from datetime import datetime
from typing import Any, Dict, Optional, Tuple

from agent.guardian import Guardian
from core.types import AgentState, Event, LLMResponse, RuntimeState, ScheduleTask

logger = logging.getLogger(__name__)


class Brain:
    """
    Main decision-making brain using LLM.
    """

    def __init__(
        self,
        llm_client,
        context_builder,
        guardian: Guardian,
        scheduler_engine,
        memory_manager
    ):
        """
        Initialize the brain.

        Args:
            llm_client: LLM client instance
            context_builder: Context builder instance
            guardian: Guardian instance
            scheduler_engine: Scheduler engine instance
            memory_manager: Memory manager instance
        """
        self.llm_client = llm_client
        self.context_builder = context_builder
        self.guardian = guardian
        self.scheduler_engine = scheduler_engine
        self.memory_manager = memory_manager
        self._conversation_count = 0

    def process_event(
        self,
        event: Event,
        agent_state: AgentState,
        runtime_state: RuntimeState
    ) -> Optional[LLMResponse]:
        """
        Process an event and generate a response.

        Args:
            event: The event to process
            agent_state: Current agent state
            runtime_state: Current runtime state

        Returns:
            LLM response or None
        """
        logger.info(f"Brain processing event: {event.type.value}")

        try:
            # Build context
            context = self.context_builder.build_context(
                event, agent_state, runtime_state
            )

            # Get user message if present
            user_message = event.payload.get('message', '')

            if not user_message:
                logger.warning("No user message in event")
                return None

            # Get system prompt with context
            system_prompt = self.context_builder.build_system_prompt_with_context(
                event, agent_state, runtime_state
            )

            # Build user prompt
            user_prompt = self._build_user_prompt(user_message, context)

            # Call LLM
            llm_response = self.llm_client.chat(
                system_prompt=system_prompt,
                user_prompt=user_prompt
            )

            if not llm_response:
                logger.error("LLM returned no response")
                return None

            # Parse and validate response
            parsed_response = self._parse_llm_response(llm_response)

            if not parsed_response:
                logger.error("Failed to parse LLM response")
                return None

            # Guardian validation
            is_valid, corrected = self.guardian.validate_llm_response(
                parsed_response.to_dict()
            )

            if not is_valid:
                logger.warning("LLM response failed validation")

            if corrected:
                parsed_response = LLMResponse.from_dict(corrected)

            # Execute valid decisions
            self._execute_decisions(parsed_response, event)

            self._conversation_count += 1
            return parsed_response

        except Exception as e:
            logger.error(f"Error in brain processing: {e}", exc_info=True)
            return None

    def _build_user_prompt(self, message: str, context: Dict[str, Any]) -> str:
        """
        Build user prompt with context.

        Args:
            message: User message
            context: Context dictionary

        Returns:
            Formatted user prompt
        """
        recent_messages = context.get('recent_messages', [])
        today_schedule = context.get('today_schedule', [])

        prompt = f"""User message: {message}

"""

        # Add recent conversation history
        if recent_messages:
            prompt += "Recent conversation:\n"
            for msg in recent_messages[-5:]:
                prompt += f"[{msg['sender']}]: {msg['content']}\n"
            prompt += "\n"

        # Add today's schedule
        if today_schedule:
            prompt += "Today's schedule:\n"
            for task in today_schedule:
                time_str = task.get('task_time', '')[11:16]
                prompt += f"- {time_str}: {task.get('description', '')} ({task.get('status', '')})\n"
            prompt += "\n"

        prompt += """
Provide your response in JSON format as specified in the system prompt.
"""

        return prompt

    def _parse_llm_response(self, response_text: str) -> Optional[LLMResponse]:
        """
        Parse LLM response text into structured response.

        Args:
            response_text: Raw LLM response

        Returns:
            Parsed LLMResponse or None
        """
        try:
            # Try to find JSON in response
            json_str = self._extract_json(response_text)

            if not json_str:
                logger.error("No JSON found in LLM response")
                return None

            # Parse JSON
            data = json.loads(json_str)

            return LLMResponse.from_dict(data)

        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse JSON: {e}")
            logger.debug(f"Response text: {response_text[:500]}")
            return None
        except Exception as e:
            logger.error(f"Error parsing LLM response: {e}", exc_info=True)
            return None

    def _extract_json(self, text: str) -> Optional[str]:
        """
        Extract JSON from text that may contain extra content.

        Args:
            text: Text containing JSON

        Returns:
            Extracted JSON string or None
        """
        # Try direct parsing first
        try:
            json.loads(text)
            return text
        except json.JSONDecodeError:
            pass

        # Try finding JSON in code blocks
        import re
        code_block_match = re.search(r'```(?:json)?\s*([\s\S]*?)\s*```', text)
        if code_block_match:
            return code_block_match.group(1).strip()

        # Try finding first { to last }
        start = text.find('{')
        end = text.rfind('}')

        if start != -1 and end != -1 and end > start:
            return text[start:end+1]

        return None

    def _execute_decisions(self, response: LLMResponse, event: Event) -> None:
        """
        Execute the decisions from LLM response.

        Args:
            response: Validated LLM response
            event: Original event
        """
        # Execute schedule updates
        for update in response.schedule_updates:
            self._execute_schedule_update(update)

        # Execute memory updates
        if response.memory_updates:
            self.memory_manager.update_memory(response.memory_updates)

        # Execute agent state updates
        if response.agent_state_updates:
            # This will be handled by the system lifecycle manager
            pass

    def _execute_schedule_update(self, update: Dict[str, Any]) -> bool:
        """
        Execute a schedule update.

        Args:
            update: Schedule update dictionary

        Returns:
            True if successful
        """
        action = update.get('action')
        task_id = update.get('task_id', '')
        task_time_str = update.get('task_time')
        description = update.get('description', '')

        try:
            if action == 'add':
                from datetime import datetime

                # Always generate a new UUID for new schedules
                task_id = str(uuid.uuid4())

                task_time = datetime.fromisoformat(task_time_str.replace('Z', '+00:00'))

                task = ScheduleTask(
                    id=task_id,
                    task_time=task_time,
                    description=description,
                    notify_window_minutes=update.get('notify_window_minutes', 30)
                )

                success = self.scheduler_engine.add_task(task)
                if success:
                    logger.info(f"Added schedule: {description}")
                return success

            elif action == 'update':
                # If task_id is empty, try to find by description
                if not task_id:
                    task_id = self._find_task_by_description(description)

                if not task_id:
                    logger.warning(f"Cannot update: task not found for description: {description}")
                    return False

                updates = {
                    'task_time': task_time_str,
                    'description': description,
                    'status': update.get('status', 'pending')
                }
                success = self.scheduler_engine.update_task(task_id, updates)
                if success:
                    logger.info(f"Updated schedule: {task_id}")
                return success

            elif action == 'delete':
                # If task_id is empty, try to find by description
                if not task_id:
                    task_id = self._find_task_by_description(description)

                if not task_id:
                    logger.warning(f"Cannot delete: task not found for description: {description}")
                    return False

                success = self.scheduler_engine.delete_task(task_id)
                if success:
                    logger.info(f"Deleted schedule: {task_id}")
                return success

        except Exception as e:
            logger.error(f"Failed to execute schedule update: {e}", exc_info=True)
            return False

        return False

    def _find_task_by_description(self, description: str) -> Optional[str]:
        """
        Find task ID by description (partial match).

        Args:
            description: Task description to search for

        Returns:
            Task ID if found, None otherwise
        """
        if not description:
            return None

        try:
            tasks = self.scheduler_engine.get_tasks()
            description_lower = description.lower()

            # Try exact match first
            for task in tasks:
                if task.description.lower() == description_lower:
                    return task.id

            # Try partial match
            for task in tasks:
                if description_lower in task.description.lower():
                    return task.id

            return None

        except Exception as e:
            logger.error(f"Error finding task by description: {e}")
            return None

    def get_conversation_count(self) -> int:
        """
        Get the number of conversations processed.

        Returns:
            Conversation count
        """
        return self._conversation_count
