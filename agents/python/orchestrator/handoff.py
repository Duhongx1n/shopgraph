"""LangGraph Handoff Mesh workflow for the orchestrator -> specialist mesh.

Uses a multi-node ``langgraph.graph.StateGraph`` with ``Command(goto=...)`` to
transfer control between the triage orchestrator node and each A2A specialist
node, with built-in ``MemorySaver`` / ``AsyncPostgresSaver`` checkpointing.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import AsyncIterator
from typing import Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Command

from shared.agent_factory import agent_default_options, create_chat_client
from shared.config import settings
from shared.context import current_user_role
from shared.factory import active_agent_registry
from shared.lg import Agent, AgentResponseUpdate, Content, FunctionTool, Message, WorkflowEvent, coerce_messages
from shared.prompt_loader import load_prompt
from shared.remote_agent import make_remote_specialist_agent

logger = logging.getLogger(__name__)


def _load_registry() -> dict[str, str]:
    """Specialists for the handoff mesh, from the validated registry."""
    return active_agent_registry(settings.AGENT_REGISTRY)


def create_handoff_triage_agent() -> Agent:
    """The start agent for the handoff mesh — deliberately tool-free."""
    return Agent(
        client=create_chat_client("handoff-triage"),
        default_options=agent_default_options("handoff-triage"),
        name="orchestrator",
        description="Triage agent that routes the conversation to a specialist.",
        instructions=load_prompt("handoff-triage", current_user_role.get() or "customer"),
    )


def build_remote_specialist_agents(registry: dict[str, str] | None = None) -> list[Agent]:
    """Turn the AGENT_REGISTRY map into a list of Handoff-compatible Agents."""
    reg = registry if registry is not None else _load_registry()
    return [make_remote_specialist_agent(name, url) for name, url in reg.items()]


def _make_handoff_tool(target_name: str, description: str) -> FunctionTool:
    def _handoff() -> str:
        return f"Handoff to {target_name}"

    return FunctionTool(
        _handoff,
        name=f"handoff_to_{target_name}",
        description=description or f"Handoff to {target_name}.",
    )


class _HandoffGraphState(TypedDict, total=False):
    messages: list[Message]
    active_speaker: str
    triage_turns: int
    max_turns: int
    autonomous_mode: bool
    last_update: AgentResponseUpdate | None
    last_executor: str
    handoff_target: str | None


class LangGraphHandoffWorkflow:
    """Compiled LangGraph ``StateGraph`` mesh exposing ``.run(input, stream=True)``."""

    def __init__(
        self,
        *,
        compiled_graph: Any,
        orchestrator: Agent,
        specialists: list[Agent],
        handoff_tools: list[FunctionTool],
        autonomous_mode: bool,
        max_turns: int,
    ) -> None:
        self._graph = compiled_graph
        self.orchestrator = orchestrator
        self.specialists = specialists
        self.handoff_tools = handoff_tools
        self.autonomous_mode = autonomous_mode
        self.max_turns = max_turns
        self.name = "orchestrator-handoff"

        class _TriageExecView:
            def __init__(self, agent: Agent, tools: list[FunctionTool]) -> None:
                self.id = agent.name
                self.agent = agent
                self._handoff_tools = tools
                self._agent = agent

        # Mirror tools onto orchestrator.default_options so fixture_drift sees handoff_to_* tools
        self.orchestrator.default_options = {**self.orchestrator.default_options, "tools": list(handoff_tools)}
        self.executors: dict[str, Any] = {
            orchestrator.name: _TriageExecView(orchestrator, handoff_tools),
            **{sp.name: _TriageExecView(sp, []) for sp in specialists},
        }

    def get_executors_list(self) -> list[Any]:
        return list(self.executors.values())

    @property
    def participants(self) -> list[Agent]:
        return [self.orchestrator, *self.specialists]

    def run(
        self,
        user_input: Any,
        *,
        stream: bool = True,
        thread_id: str | None = None,
        **_: Any,
    ) -> Any:
        messages = coerce_messages(user_input)
        config = {"configurable": {"thread_id": thread_id or str(uuid.uuid4())}}

        async def _stream() -> AsyncIterator[WorkflowEvent]:
            initial: _HandoffGraphState = {
                "messages": messages,
                "active_speaker": self.orchestrator.name,
                "triage_turns": 0,
                "max_turns": self.max_turns,
                "autonomous_mode": self.autonomous_mode,
                "last_update": None,
                "last_executor": self.orchestrator.name,
                "handoff_target": None,
            }
            async for chunk in self._graph.astream(initial, config=config, stream_mode="updates"):
                for node_name, update in chunk.items():
                    yield WorkflowEvent(type="executor_invoked", executor_id=node_name)
                    if isinstance(update, dict) and update.get("handoff_target"):
                        yield WorkflowEvent(
                            type="handoff_sent",
                            data={"source": node_name, "target": update["handoff_target"]},
                            executor_id=node_name,
                        )
                    if isinstance(update, dict) and update.get("last_update") is not None:
                        yield WorkflowEvent(
                            type="output",
                            data=update["last_update"],
                            executor_id=node_name,
                        )
                    yield WorkflowEvent(type="executor_completed", executor_id=node_name)

        if stream:
            return _stream()

        async def _collect() -> list[WorkflowEvent]:
            return [ev async for ev in _stream()]

        return _collect()


def build_orchestrator_handoff_workflow(
    *,
    orchestrator: Agent | None = None,
    specialists: list[Agent] | None = None,
    autonomous_mode: bool | None = None,
    checkpointer: Any = None,
) -> LangGraphHandoffWorkflow:
    """Build a LangGraph ``StateGraph`` handoff mesh with ``Command(goto=...)``."""
    orchestrator = orchestrator or create_handoff_triage_agent()
    specialists = specialists if specialists is not None else build_remote_specialist_agents()
    auto = settings.HANDOFF_AUTONOMOUS_MODE if autonomous_mode is None else autonomous_mode
    max_turns = int(getattr(settings, "HANDOFF_MAX_TURNS", 3) or 3)

    handoff_tools = sorted(
        [_make_handoff_tool(sp.name, sp.description) for sp in specialists],
        key=lambda t: t.name,
    )
    tool_to_target: dict[str, str] = {}
    for sp in specialists:
        tool_to_target[f"handoff_to_{sp.name}"] = sp.name
        tool_to_target[f"handoff_to_{sp.name.replace('-', '_')}"] = sp.name

    async def _triage_node(state: _HandoffGraphState) -> Command[Any]:
        convo = list(state.get("messages") or [])
        turns = int(state.get("triage_turns", 0))
        opts = dict(orchestrator.default_options or {})
        if orchestrator.instructions:
            opts["instructions"] = orchestrator.instructions
        if handoff_tools:
            opts["tools"] = handoff_tools

        if hasattr(orchestrator.client, "_inner_get_response"):
            resp = await orchestrator.client._inner_get_response(messages=convo, stream=False, options=opts)
        else:
            resp = await orchestrator.client.get_response(convo, stream=False, options=opts)

        # Check if triage requested a handoff to a specialist
        target: str | None = None
        handoff_call: Content | None = None
        for m in resp.messages:
            for c in m.contents:
                if c.type == "function_call" and c.name in tool_to_target:
                    target = tool_to_target[c.name]
                    handoff_call = c
                    break
            if target:
                break

        update = AgentResponseUpdate(
            contents=[c for m in resp.messages for c in m.contents],
            role="assistant",
            author_name=orchestrator.name,
            model_id=resp.model_id,
            usage_details=resp.usage_details,
        )
        new_msgs = [*convo, *resp.messages]
        if target and handoff_call is not None:
            new_msgs.append(
                Message(
                    role="tool",
                    contents=[
                        Content.from_function_result(
                            call_id=handoff_call.call_id or "",
                            result=f"Transferred to {target}",
                        )
                    ],
                )
            )
            return Command(
                goto=target,
                update={
                    "messages": new_msgs,
                    "active_speaker": target,
                    "triage_turns": turns + 1,
                    "last_update": update,
                    "last_executor": orchestrator.name,
                    "handoff_target": target,
                },
            )

        return Command(
            goto=END,
            update={
                "messages": new_msgs,
                "active_speaker": orchestrator.name,
                "triage_turns": turns + 1,
                "last_update": update,
                "last_executor": orchestrator.name,
            },
        )

    graph = StateGraph(_HandoffGraphState)
    graph.add_node(orchestrator.name, _triage_node)

    for sp in specialists:
        async def _specialist_node(
            state: _HandoffGraphState,
            _sp: Agent = sp,
        ) -> Command[Literal["__end__"] | Any]:
            convo = list(state.get("messages") or [])
            resp = await _sp.run(convo, stream=False)
            update = AgentResponseUpdate(
                contents=[c for m in resp.messages for c in m.contents],
                role="assistant",
                author_name=_sp.name,
                model_id=resp.model_id,
                usage_details=resp.usage_details,
            )
            new_msgs = [*convo, *resp.messages]
            return Command(
                goto=END,
                update={
                    "messages": new_msgs,
                    "active_speaker": _sp.name,
                    "last_update": update,
                    "last_executor": _sp.name,
                    "handoff_target": None,
                },
            )

        graph.add_node(sp.name, _specialist_node)

    graph.add_edge(START, orchestrator.name)
    compiled = graph.compile(checkpointer=checkpointer)

    return LangGraphHandoffWorkflow(
        compiled_graph=compiled,
        orchestrator=orchestrator,
        specialists=specialists,
        handoff_tools=handoff_tools,
        autonomous_mode=auto,
        max_turns=max_turns,
    )
