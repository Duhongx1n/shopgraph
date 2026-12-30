"""``LangGraphAgent`` — StateGraph-backed ReAct agent with 7-layer middleware & HITL approval gating."""

from __future__ import annotations

import inspect
import json
import logging
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from opentelemetry import trace

from shared.lg.tools import FunctionTool, MCPStreamableHTTPTool
from shared.lg.types import (
    AgentContext,
    AgentMiddleware,
    AgentResponse,
    AgentResponseUpdate,
    AgentSession,
    ChatContext,
    ChatMiddleware,
    ChatResponse,
    Content,
    ContextProvider,
    FunctionInvocationContext,
    FunctionMiddleware,
    Message,
    MiddlewareTermination,
    ResponseStream,
    SessionContext,
    coerce_messages,
)

logger = logging.getLogger(__name__)
_tracer = trace.get_tracer("ecommerce.langgraph")


class _AgentGraphState(TypedDict, total=False):
    messages: list[Message]
    instructions: str
    options: dict[str, Any]
    tools: list[FunctionTool]
    last_response: ChatResponse | None
    usage: dict[str, int]
    model_id: str | None
    additional_properties: dict[str, Any]
    user_input_requests: list[Content]
    tool_round: int
    max_rounds: int
    terminated: bool
    stream: bool
    stream_updates: list[AgentResponseUpdate]


async def _run_middleware_chain(
    middlewares: Sequence[Any],
    context: Any,
    inner: Callable[[], Awaitable[None]],
) -> None:
    """Execute a middleware chain in registration order around ``inner``."""
    idx = 0
    total = len(middlewares)

    async def _next() -> None:
        nonlocal idx
        if context.terminate:
            return
        if idx < total:
            mw = middlewares[idx]
            idx += 1
            await mw.process(context, _next)
        else:
            await inner()

    try:
        await _next()
    except MiddlewareTermination as term:
        context.terminate = True
        if term.result is not None:
            context.result = term.result


def _merge_usage(acc: dict[str, int], delta: dict[str, Any] | None) -> dict[str, int]:
    out = dict(acc)
    if not delta:
        return out
    for key, val in delta.items():
        if isinstance(val, (int, float)):
            out[key] = out.get(key, 0) + int(val)
    return out


class LangGraphAgent:
    """ReAct agent compiled onto ``langgraph.graph.StateGraph``.

    Graph topology::

        START -> model_node --(has tool calls)--> tool_node -> model_node
                            --(approval needed / done)--> END

    All 7 middleware layers run inside the graph lifecycle:
      - ``AgentMiddleware`` wraps the full graph invocation.
      - ``ChatMiddleware`` wraps ``model_node``.
      - ``FunctionMiddleware`` wraps each tool call inside ``tool_node``.
    """

    def __init__(
        self,
        *,
        client: Any = None,
        chat_client: Any = None,
        name: str = "agent",
        description: str = "",
        instructions: str = "",
        tools: Sequence[Any] | None = None,
        default_options: dict[str, Any] | None = None,
        context_providers: Sequence[ContextProvider] | None = None,
        middleware: Sequence[Any] | None = None,
        checkpointer: Any = None,
        max_tool_rounds: int = 12,
        **extra: Any,
    ) -> None:
        self.client = client or chat_client
        self.chat_client = self.client
        self.name = name
        self.description = description
        self.instructions = instructions
        self.tools: list[Any] = list(tools or [])
        self.default_options: dict[str, Any] = dict(default_options or {})
        self.mcp_tools: list[Any] = [t for t in self.tools if isinstance(t, MCPStreamableHTTPTool)]
        fn_tools = [t for t in self.tools if not isinstance(t, MCPStreamableHTTPTool)]
        if fn_tools and "tools" not in self.default_options:
            self.default_options["tools"] = list(fn_tools)
        if self.instructions and "instructions" not in self.default_options:
            self.default_options["instructions"] = self.instructions
        self.context_providers: list[ContextProvider] = list(context_providers or [])
        self.middleware: list[Any] = list(middleware or [])
        self.checkpointer = checkpointer
        self.max_tool_rounds = max_tool_rounds
        self._extra = extra

        self._agent_middlewares = [m for m in self.middleware if isinstance(m, AgentMiddleware)]
        self._chat_middlewares = [m for m in self.middleware if isinstance(m, ChatMiddleware)]
        self._function_middlewares = [m for m in self.middleware if isinstance(m, FunctionMiddleware)]
        self._graph = self._compile_graph()

    def _compile_graph(self) -> Any:
        graph = StateGraph(_AgentGraphState)
        graph.add_node("model", self._model_node)
        graph.add_node("tools", self._tool_node)
        graph.add_edge(START, "model")
        graph.add_conditional_edges(
            "model",
            self._route_after_model,
            {"tools": "tools", "end": END},
        )
        graph.add_conditional_edges(
            "tools",
            self._route_after_tools,
            {"model": "model", "end": END},
        )
        return graph.compile(checkpointer=self.checkpointer)

    @staticmethod
    def _route_after_tools(state: _AgentGraphState) -> str:
        return "end" if state.get("terminated") else "model"

    async def _resolve_tools(self) -> list[FunctionTool]:
        resolved: list[FunctionTool] = []
        seen: set[str] = set()
        for t in self.tools:
            if isinstance(t, MCPStreamableHTTPTool):
                for ft in await t.load_tools():
                    if ft.name in seen:
                        raise ValueError(f"Duplicate tool name: {ft.name}")
                    seen.add(ft.name)
                    resolved.append(ft)
            elif isinstance(t, FunctionTool):
                if t.name in seen:
                    raise ValueError(f"Duplicate tool name: {t.name}")
                seen.add(t.name)
                resolved.append(t)
            elif callable(t):
                ft = FunctionTool(t)
                if ft.name in seen:
                    raise ValueError(f"Duplicate tool name: {ft.name}")
                seen.add(ft.name)
                resolved.append(ft)
        return resolved

    @staticmethod
    def _resolve_locale_instruction() -> str | None:
        from shared.config import settings
        from shared.context import current_locale, locale_system_instruction

        return locale_system_instruction(current_locale.get(""), settings.LLM_PROVIDER)

    async def _model_node(self, state: _AgentGraphState) -> dict[str, Any]:
        messages = list(state.get("messages") or [])
        opts = dict(state.get("options") or {})
        if state.get("instructions"):
            opts["instructions"] = state["instructions"]
        tools = list(state.get("tools") or [])
        if tools:
            opts["tools"] = tools

        is_stream = bool(state.get("stream"))
        chat_ctx = ChatContext(client=self.client, messages=messages, options=opts, stream=is_stream)

        async def _call_client() -> None:
            if hasattr(self.client, "_inner_get_response"):
                raw = self.client._inner_get_response(
                    messages=chat_ctx.messages,
                    stream=is_stream,
                    options=chat_ctx.options,
                )
            else:
                raw = self.client.get_response(
                    chat_ctx.messages,
                    stream=is_stream,
                    options=chat_ctx.options,
                )
            chat_ctx.result = await raw if inspect.isawaitable(raw) else raw

        await _run_middleware_chain(self._chat_middlewares, chat_ctx, _call_client)

        stream_updates: list[AgentResponseUpdate] = list(state.get("stream_updates") or [])
        if isinstance(chat_ctx.result, ResponseStream):
            round_updates: list[AgentResponseUpdate] = []
            async for chunk in chat_ctx.result:
                u_contents = list(getattr(chunk, "contents", None) or [])
                u_usage = getattr(chunk, "usage_details", None)
                round_updates.append(
                    AgentResponseUpdate(
                        contents=u_contents,
                        role=getattr(chunk, "role", "assistant"),
                        author_name=getattr(chunk, "author_name", None) or self.name,
                        model_id=getattr(chunk, "model_id", None),
                        usage_details=u_usage,
                        additional_properties=getattr(chunk, "additional_properties", None),
                    )
                )
            resp = await chat_ctx.result.get_final_response()
            if not isinstance(resp, ChatResponse):
                resp = ChatResponse()
            stream_updates.extend(round_updates)
        else:
            resp = chat_ctx.result if isinstance(chat_ctx.result, ChatResponse) else ChatResponse()
            if is_stream:
                for msg in resp.messages:
                    stream_updates.append(
                        AgentResponseUpdate(
                            contents=list(msg.contents),
                            role=msg.role,
                            author_name=msg.author_name or self.name,
                            model_id=resp.model_id,
                            usage_details=resp.usage_details,
                            additional_properties=resp.additional_properties,
                        )
                    )

        usage = _merge_usage(state.get("usage") or {}, resp.usage_details)
        if not resp.usage_details:
            for m in resp.messages:
                for c in m.contents:
                    if c.type == "usage" and isinstance(c.usage_details, dict):
                        usage = _merge_usage(usage, c.usage_details)
        model_id = resp.model_id or state.get("model_id")
        additional = dict(state.get("additional_properties") or {})
        additional.update(resp.additional_properties or {})

        new_messages = list(messages)
        new_messages.extend(resp.messages)

        return {
            "messages": new_messages,
            "last_response": resp,
            "usage": usage,
            "model_id": model_id,
            "additional_properties": additional,
            "terminated": chat_ctx.terminate,
            "stream_updates": stream_updates,
        }

    def _route_after_model(self, state: _AgentGraphState) -> str:
        if state.get("terminated"):
            return "end"
        if state.get("tool_round", 0) >= state.get("max_rounds", self.max_tool_rounds):
            return "end"
        resp = state.get("last_response")
        if resp is None:
            return "end"
        tools_by_name = {t.name: t for t in (state.get("tools") or [])}
        has_calls = any(
            c.type == "function_call" and c.name in tools_by_name
            for m in resp.messages
            for c in m.contents
        )
        return "tools" if has_calls else "end"

    async def _tool_node(self, state: _AgentGraphState) -> dict[str, Any]:
        resp = state.get("last_response")
        if resp is None:
            return {"terminated": True}

        tools_by_name = {t.name: t for t in (state.get("tools") or [])}
        calls = [
            c
            for m in resp.messages
            for c in m.contents
            if c.type == "function_call" and c.name in tools_by_name
        ]

        # Approval-gated calls stop BEFORE FunctionMiddleware and emit user_input_requests
        approval_requests: list[Content] = []
        for call in calls:
            fn = tools_by_name[call.name or ""]
            if fn.approval_mode == "always_require":
                approval_requests.append(
                    Content.from_function_approval_request(
                        id=call.call_id or str(uuid.uuid4()),
                        function_call=call,
                    )
                )
        if approval_requests:
            approval_msg = Message(role="assistant", contents=approval_requests, author_name=self.name)
            return {
                "messages": [*list(state.get("messages") or []), approval_msg],
                "last_response": ChatResponse(
                    messages=[approval_msg],
                    model_id=state.get("model_id"),
                    usage_details=state.get("usage") or None,
                    additional_properties=state.get("additional_properties") or {},
                ),
                "user_input_requests": approval_requests,
                "terminated": True,
            }

        tool_results: list[Content] = []
        for call in calls:
            fn = tools_by_name[call.name or ""]
            args = call.parse_arguments()
            fn_ctx = FunctionInvocationContext(function=fn, arguments=args)

            async def _invoke_tool(f: FunctionTool = fn, c: FunctionInvocationContext = fn_ctx) -> None:
                res = f.invoke(c.arguments)
                if inspect.isawaitable(res):
                    res = await res
                c.result = res

            await _run_middleware_chain(self._function_middlewares, fn_ctx, _invoke_tool)
            if fn_ctx.terminate:
                return {"terminated": True}
            raw_res = fn_ctx.result
            text_res = raw_res if isinstance(raw_res, str) else json.dumps(raw_res, default=str)
            tool_results.append(Content.from_function_result(call_id=call.call_id or "", result=text_res))

        tool_msg = Message(role="tool", contents=tool_results)
        return {
            "messages": [*list(state.get("messages") or []), tool_msg],
            "tool_round": state.get("tool_round", 0) + 1,
        }

    async def _execute(
        self,
        messages: list[Message],
        *,
        session: AgentSession | None = None,
        options: dict[str, Any] | None = None,
        stream_mode: bool = False,
        out_updates: list[AgentResponseUpdate] | None = None,
        **kwargs: Any,
    ) -> AgentResponse:
        merged_options = {**self.default_options, **(options or {})}
        agent_ctx = AgentContext(
            agent=self,
            messages=list(messages),
            session=session,
            options=merged_options,
            stream=False,
            kwargs=dict(kwargs),
        )

        async def _run_graph() -> None:
            session_ctx = SessionContext(
                session_id=session.session_id if session else None,
                input_messages=list(agent_ctx.messages),
            )
            state_bag = session.state if session is not None else {}

            for provider in self.context_providers:
                await provider.before_run(
                    agent=self,
                    session=session,
                    context=session_ctx,
                    state=state_bag.setdefault(provider.source_id, {}),
                )

            # Assemble instructions: agent instructions + provider instructions + locale directive
            instr_parts = [p for p in [self.instructions, *session_ctx.instructions] if p]
            locale_instr = self._resolve_locale_instruction()
            if locale_instr:
                instr_parts.append(locale_instr)
            full_instructions = "\n\n".join(instr_parts) if locale_instr else "\n".join(instr_parts)

            # Assemble messages: history messages from providers + current input messages
            run_messages: list[Message] = []
            for hist_msgs in session_ctx.context_messages.values():
                run_messages.extend(hist_msgs)
            run_messages.extend(agent_ctx.messages)

            resolved_tools = await self._resolve_tools()
            initial: _AgentGraphState = {
                "messages": run_messages,
                "instructions": full_instructions,
                "options": dict(agent_ctx.options),
                "tools": resolved_tools,
                "last_response": None,
                "usage": {},
                "model_id": None,
                "additional_properties": {},
                "user_input_requests": [],
                "tool_round": 0,
                "max_rounds": self.max_tool_rounds,
                "terminated": False,
                "stream": stream_mode,
                "stream_updates": [],
            }

            config: dict[str, Any] = {}
            if self.checkpointer is not None:
                thread_id = session.session_id if session else str(uuid.uuid4())
                config = {"configurable": {"thread_id": thread_id}}

            with _tracer.start_as_current_span(
                "langgraph.agent.run",
                attributes={"langgraph.agent.name": self.name, "langgraph.stream": stream_mode},
            ):
                final_state = await self._graph.ainvoke(initial, config=config)
            if out_updates is not None:
                out_updates.extend(final_state.get("stream_updates") or [])
            last_resp: ChatResponse | None = final_state.get("last_response")
            user_input_reqs: list[Content] = list(final_state.get("user_input_requests") or [])
            final_msgs = list(last_resp.messages) if last_resp else []
            for m in final_msgs:
                if not m.author_name:
                    m.author_name = self.name

            agent_resp = AgentResponse(
                messages=final_msgs,
                model_id=final_state.get("model_id"),
                usage_details=final_state.get("usage") or None,
                additional_properties=dict(final_state.get("additional_properties") or {}),
                user_input_requests=user_input_reqs or None,
            )
            agent_ctx.result = agent_resp
            session_ctx.response = agent_resp

            for provider in self.context_providers:
                await provider.after_run(
                    agent=self,
                    session=session,
                    context=session_ctx,
                    state=state_bag.setdefault(provider.source_id, {}),
                )

        await _run_middleware_chain(self._agent_middlewares, agent_ctx, _run_graph)

        if isinstance(agent_ctx.result, AgentResponse):
            return agent_ctx.result
        if isinstance(agent_ctx.result, ChatResponse):
            return AgentResponse(
                messages=agent_ctx.result.messages,
                model_id=agent_ctx.result.model_id,
                usage_details=agent_ctx.result.usage_details,
                additional_properties=agent_ctx.result.additional_properties,
            )
        return AgentResponse()

    def run(
        self,
        messages: Any,
        *,
        stream: bool = False,
        session: AgentSession | None = None,
        options: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> Any:
        normalized = coerce_messages(messages)
        if not stream:
            return self._execute(normalized, session=session, options=options, **kwargs)

        captured: list[AgentResponse] = []

        async def _stream_gen() -> AsyncIterator[AgentResponseUpdate]:
            collected_updates: list[AgentResponseUpdate] = []
            resp = await self._execute(
                normalized,
                session=session,
                options=options,
                stream_mode=True,
                out_updates=collected_updates,
                **kwargs,
            )
            captured.append(resp)
            if collected_updates:
                for u in collected_updates:
                    yield u
                if resp.user_input_requests:
                    yield AgentResponseUpdate(
                        contents=list(resp.user_input_requests),
                        role="assistant",
                        author_name=self.name,
                        model_id=resp.model_id,
                    )
            else:
                for msg in resp.messages:
                    yield AgentResponseUpdate(
                        contents=msg.contents,
                        role=msg.role,
                        author_name=msg.author_name or self.name,
                        model_id=resp.model_id,
                        usage_details=resp.usage_details,
                        additional_properties=resp.additional_properties,
                    )

        def _finalize(_updates: list[Any]) -> AgentResponse:
            return captured[-1] if captured else AgentResponse()

        return ResponseStream(_stream_gen(), finalizer=_finalize)


# Alias so existing call sites (`Agent(...)`) instantiate LangGraphAgent directly.
Agent = LangGraphAgent
