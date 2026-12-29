"""Group-chat / round-table debate workflow — LangGraph ``StateGraph`` sequential pattern.

Panelists take turns over a shared transcript (each sees what earlier panelists
said), followed by a moderator node that synthesizes the final verdict.
"""

from __future__ import annotations

import inspect
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from shared.lg import WorkflowEvent
from shared.replay_client import ReplayFixtureMissingError

logger = logging.getLogger(__name__)

Responder = Callable[[str, list[dict[str, str]]], "str | Awaitable[str]"]


@dataclass
class GroupChatState:
    """Shared state threaded through the round-table."""

    question: str
    transcript: list[dict[str, str]] = field(default_factory=list)
    verdict: str = ""
    completed_steps: list[str] = field(default_factory=list)


class _LGGroupChatState(TypedDict):
    chat_state: GroupChatState


def _default_synthesis(state: GroupChatState) -> str:
    turns = "\n\n".join(f"**{turn['speaker'].capitalize()}:** {turn['text']}" for turn in state.transcript)
    return f"Round-table on: {state.question}\n\n{turns}"


class _LangGraphGroupChatRunner:
    """Compiled LangGraph ``StateGraph`` runner exposing ``.run(state, stream=True)``."""

    def __init__(self, compiled_graph: Any, node_order: list[str]) -> None:
        self._graph = compiled_graph
        self._node_order = node_order

    def run(self, initial: GroupChatState, *, stream: bool = True, **_: Any) -> Any:
        async def _stream() -> AsyncIterator[WorkflowEvent]:
            final_state = initial
            async for chunk in self._graph.astream({"chat_state": initial}, stream_mode="updates"):
                for node_name, update in chunk.items():
                    yield WorkflowEvent(type="executor_invoked", executor_id=node_name)
                    if isinstance(update, dict) and isinstance(update.get("chat_state"), GroupChatState):
                        final_state = update["chat_state"]
                    yield WorkflowEvent(type="executor_completed", executor_id=node_name)
            yield WorkflowEvent(type="output", data=final_state, executor_id="moderator")

        if stream:
            return _stream()

        async def _collect() -> GroupChatState:
            out = initial
            async for ev in _stream():
                if ev.type == "output" and isinstance(ev.data, GroupChatState):
                    out = ev.data
            return out

        return _collect()


@dataclass
class GroupChatWorkflow:
    """A sequential round-table of panelists followed by a moderator, compiled on LangGraph."""

    panelists: list[tuple[str, Responder]]
    synthesizer: Callable[[GroupChatState], str] | None = None

    def _build(self) -> _LangGraphGroupChatRunner:
        if not self.panelists:
            raise ValueError("group chat needs at least one panelist")

        graph = StateGraph(_LGGroupChatState)
        node_names: list[str] = []

        for name, responder in self.panelists:
            node_id = f"panelist-{name}"
            node_names.append(node_id)

            async def _panelist_node(
                lg_state: _LGGroupChatState,
                _name: str = name,
                _responder: Responder = responder,
            ) -> dict[str, Any]:
                st = lg_state["chat_state"]
                try:
                    result = _responder(st.question, list(st.transcript))
                    text = await result if inspect.isawaitable(result) else result
                except ReplayFixtureMissingError:
                    raise
                except Exception as exc:  # pragma: no cover - defensive
                    text = f"({_name} could not respond: {exc})"
                    logger.exception("group_chat.panelist_failed name=%s", _name)
                st.transcript.append({"speaker": _name, "text": text})
                st.completed_steps.append(_name)
                return {"chat_state": st}

            graph.add_node(node_id, _panelist_node)

        synth = self.synthesizer or _default_synthesis

        async def _moderator_node(lg_state: _LGGroupChatState) -> dict[str, Any]:
            st = lg_state["chat_state"]
            st.verdict = synth(st)
            st.completed_steps.append("moderator")
            return {"chat_state": st}

        graph.add_node("moderator", _moderator_node)

        graph.add_edge(START, node_names[0])
        for upstream, downstream in zip(node_names, node_names[1:]):
            graph.add_edge(upstream, downstream)
        graph.add_edge(node_names[-1], "moderator")
        graph.add_edge("moderator", END)

        return _LangGraphGroupChatRunner(graph.compile(), [*node_names, "moderator"])

    async def execute(self, question: str) -> GroupChatState:
        """Run the round-table and return the final populated state."""
        workflow = self._build()
        final = GroupChatState(question=question)
        async for event in workflow.run(final, stream=True):
            if getattr(event, "type", None) == "output":
                data = getattr(event, "data", None)
                if isinstance(data, GroupChatState):
                    final = data
        return final
