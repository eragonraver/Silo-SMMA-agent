"""BaseAgent — core agentic loop that all sub-agents inherit from."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import anthropic
from jinja2 import Environment, FileSystemLoader
from sqlalchemy.ext.asyncio import AsyncSession

from silo.tools.registry import ToolRegistry, tool_registry as default_registry
from silo.utils.config import settings
from silo.utils.logging import get_logger
from silo.utils.retry import anthropic_retry

logger = get_logger(__name__)

PROMPTS_DIR = Path(__file__).parent.parent / "prompts"


@dataclass
class AgentTask:
    """Input to an agent's run() method."""
    prompt: str
    client_id: Optional[str] = None
    context: dict = field(default_factory=dict)
    max_iterations: int = 20


@dataclass
class AgentResult:
    """Output from an agent's run() method."""
    output: str
    tool_calls_made: list[str] = field(default_factory=list)
    context: dict = field(default_factory=dict)
    success: bool = True
    error: Optional[str] = None


class BaseAgent:
    """
    Wraps the Anthropic messages API with an agentic tool-use loop.

    Subclasses must set:
      - prompt_name: str   — filename (without .md) in silo/prompts/
      - tool_names: list[str]  — which tools from tool_registry this agent uses
      - model: str (optional) — override the default model
    """

    prompt_name: str = "orchestrator"
    tool_names: list[str] = []
    model: str = ""  # Falls back to settings.default_model

    def __init__(
        self,
        db: AsyncSession,
        client: Optional[anthropic.AsyncAnthropic] = None,
        registry: Optional[ToolRegistry] = None,
    ) -> None:
        self.db = db
        self.client = client or anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
        self.registry = registry or default_registry
        self._model = self.model or settings.default_model
        self._system_prompt: Optional[str] = None

        # Jinja2 environment for prompt rendering
        self._jinja_env = Environment(
            loader=FileSystemLoader(str(PROMPTS_DIR)),
            autoescape=False,
        )

    # ── System prompt ─────────────────────────────────────────────────────────

    def _load_system_prompt(self, context: dict | None = None) -> str:
        """Load and optionally render the system prompt with Jinja2."""
        template_file = f"{self.prompt_name}.md"
        try:
            template = self._jinja_env.get_template(template_file)
            return template.render(**(context or {}))
        except Exception as exc:
            logger.warning("prompt_load_failed", file=template_file, error=str(exc))
            return f"You are a helpful agency operations AI assistant. Role: {self.prompt_name}."

    # ── Tool definitions ──────────────────────────────────────────────────────

    def _get_tool_definitions(self) -> list[dict]:
        if not self.tool_names:
            return []
        return self.registry.get_definitions(self.tool_names)

    # ── Core agentic loop ─────────────────────────────────────────────────────

    async def run(self, task: AgentTask) -> AgentResult:
        """
        Main agentic loop:
          1. Send user prompt + system prompt to Claude
          2. If stop_reason == "tool_use", execute tools and continue
          3. If stop_reason == "end_turn", return the final text response
        """
        system_prompt = self._load_system_prompt(task.context)
        tool_definitions = self._get_tool_definitions()
        messages: list[dict] = [{"role": "user", "content": task.prompt}]
        tool_calls_made: list[str] = []
        iteration = 0

        logger.info(
            "agent_start",
            agent=self.__class__.__name__,
            model=self._model,
            client_id=task.client_id,
        )

        while iteration < task.max_iterations:
            iteration += 1

            response = await self._call_claude(
                messages=messages,
                system=system_prompt,
                tools=tool_definitions,
            )

            logger.debug(
                "agent_response",
                agent=self.__class__.__name__,
                iteration=iteration,
                stop_reason=response.stop_reason,
            )

            # Append assistant turn
            messages.append({"role": "assistant", "content": response.content})

            if response.stop_reason == "end_turn":
                output_text = self._extract_text(response.content)
                logger.info(
                    "agent_done",
                    agent=self.__class__.__name__,
                    iterations=iteration,
                    tool_calls=tool_calls_made,
                )
                return AgentResult(
                    output=output_text,
                    tool_calls_made=tool_calls_made,
                    success=True,
                )

            if response.stop_reason == "tool_use":
                tool_results = await self._execute_tool_blocks(response.content)
                tool_calls_made.extend(
                    block["type"] == "tool_use" and block["name"]
                    for block in response.content
                    if isinstance(block, dict) and block.get("type") == "tool_use"
                )
                # Filter actual tool names (not booleans)
                tool_calls_made = [t for t in tool_calls_made if isinstance(t, str)]
                messages.append({"role": "user", "content": tool_results})
                continue

            # Unexpected stop reason
            logger.warning(
                "unexpected_stop_reason",
                stop_reason=response.stop_reason,
            )
            break

        return AgentResult(
            output="",
            tool_calls_made=tool_calls_made,
            success=False,
            error=f"Exceeded max iterations ({task.max_iterations})",
        )

    # ── Internal helpers ──────────────────────────────────────────────────────

    @anthropic_retry
    async def _call_claude(
        self,
        messages: list[dict],
        system: str,
        tools: list[dict],
    ) -> anthropic.types.Message:
        kwargs: dict[str, Any] = {
            "model": self._model,
            "max_tokens": 8096,
            "system": system,
            "messages": messages,
        }
        if tools:
            kwargs["tools"] = tools
        return await self.client.messages.create(**kwargs)

    async def _execute_tool_blocks(
        self, content_blocks: list
    ) -> list[dict]:
        """Execute all tool_use blocks and return tool_result blocks."""
        results = []
        for block in content_blocks:
            # Handle both dict and object forms of content blocks
            if hasattr(block, "type"):
                block_type = block.type
                tool_name = getattr(block, "name", None)
                tool_input = getattr(block, "input", {})
                tool_use_id = getattr(block, "id", "")
            else:
                block_type = block.get("type")
                tool_name = block.get("name")
                tool_input = block.get("input", {})
                tool_use_id = block.get("id", "")

            if block_type != "tool_use":
                continue

            logger.info("tool_call", tool=tool_name, input_keys=list(tool_input.keys()))

            try:
                result = await self.registry.execute(
                    tool_name,
                    tool_input,
                    db=self.db,
                )
                content = json.dumps(result) if not isinstance(result, str) else result
                is_error = False
            except Exception as exc:
                logger.error("tool_error", tool=tool_name, error=str(exc))
                content = f"Error executing tool '{tool_name}': {exc}"
                is_error = True

            results.append({
                "type": "tool_result",
                "tool_use_id": tool_use_id,
                "content": content,
                "is_error": is_error,
            })

        return results

    @staticmethod
    def _extract_text(content_blocks: list) -> str:
        """Pull all text blocks from the response into a single string."""
        parts = []
        for block in content_blocks:
            if hasattr(block, "type") and block.type == "text":
                parts.append(block.text)
            elif isinstance(block, dict) and block.get("type") == "text":
                parts.append(block.get("text", ""))
        return "\n".join(parts).strip()
