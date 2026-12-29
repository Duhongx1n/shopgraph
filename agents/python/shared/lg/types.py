"""Core LangGraph message, content, streaming, session, and middleware types."""

from __future__ import annotations

import inspect
import json
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable, Iterable, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, TypedDict, TypeVar

T = TypeVar("T")


class Role(StrEnum):
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


class UsageDetails(TypedDict, total=False):
    input_token_count: int
    output_token_count: int
    total_token_count: int


class MiddlewareTermination(Exception):  # noqa: N818
    """Raised by middleware to short-circuit execution with an optional result."""

    def __init__(self, message: str = "", *, result: Any = None) -> None:
        super().__init__(message)
        self.result = result


class Content:
    """Polymorphic message content item (text, function_call, function_result, approval)."""

    def __init__(
        self,
        type: str = "text",
        *,
        text: str | None = None,
        call_id: str | None = None,
        name: str | None = None,
        arguments: str | dict[str, Any] | None = None,
        result: Any = None,
        items: list[Content] | None = None,
        function_call: Content | None = None,
        id: str | None = None,
        hosted: bool = False,
        exception: str | None = None,
        usage_details: dict[str, Any] | None = None,
        additional_properties: dict[str, Any] | None = None,
        **extra: Any,
    ) -> None:
        self.type = type
        self.text = text
        self.call_id = call_id
        self.name = name
        self.arguments = arguments
        self.result = result
        self.items = items
        self.function_call = function_call
        self.id = id
        self.hosted = hosted
        self.exception = exception
        self.usage_details: dict[str, Any] | None = dict(usage_details) if usage_details is not None else None
        self.additional_properties: dict[str, Any] = dict(additional_properties or {})
        if extra:
            self.additional_properties.update(extra)

    @classmethod
    def from_text(cls, text: str, **kwargs: Any) -> Content:
        return cls("text", text=text, **kwargs)

    @classmethod
    def from_usage(cls, usage_details: dict[str, Any]) -> Content:
        return cls("usage", usage_details=dict(usage_details))

    @classmethod
    def from_function_call(
        cls,
        call_id: str,
        name: str,
        arguments: str | dict[str, Any] | None = None,
        *,
        id: str | None = None,
        hosted: bool = False,
        **kwargs: Any,
    ) -> Content:
        return cls(
            "function_call",
            call_id=call_id,
            name=name,
            arguments=arguments if arguments is not None else "{}",
            id=id,
            hosted=hosted,
            **kwargs,
        )

    @classmethod
    def from_function_result(
        cls,
        call_id: str,
        result: Any,
        *,
        id: str | None = None,
        items: list[Content] | None = None,
        **kwargs: Any,
    ) -> Content:
        if items is None and isinstance(result, str):
            items = [cls.from_text(result)]
        return cls("function_result", call_id=call_id, result=result, items=items, id=id, **kwargs)

    @classmethod
    def from_function_approval_request(
        cls,
        id: str,
        function_call: Content,
        **kwargs: Any,
    ) -> Content:
        return cls("function_approval_request", id=id, function_call=function_call, **kwargs)

    def parse_arguments(self) -> dict[str, Any]:
        if isinstance(self.arguments, dict):
            return dict(self.arguments)
        if not self.arguments:
            return {}
        parsed = json.loads(self.arguments)
        return parsed if isinstance(parsed, dict) else {"value": parsed}

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "additional_properties": dict(self.additional_properties),
            "type": self.type,
        }
        if self.type == "text":
            out["text"] = self.text if self.text is not None else ""
        elif self.type == "function_call":
            args = self.arguments
            if isinstance(args, dict):
                args = json.dumps(args, separators=(",", ":"))
            out["arguments"] = args if args is not None else "{}"
            out["call_id"] = self.call_id or ""
            out["hosted"] = bool(self.hosted)
            out["name"] = self.name or ""
            if self.id is not None:
                out["id"] = self.id
        elif self.type == "function_result":
            out["call_id"] = self.call_id or ""
            if self.exception is not None:
                out["exception"] = self.exception
            if self.items is not None:
                out["items"] = [it.to_dict() for it in self.items]
            out["result"] = self.result
            if self.id is not None:
                out["id"] = self.id
        elif self.type == "function_approval_request":
            out["id"] = self.id or ""
            if self.function_call is not None:
                out["function_call"] = self.function_call.to_dict()
        elif self.type == "usage":
            if self.usage_details is not None:
                out["usage_details"] = dict(self.usage_details)
        else:
            if self.text is not None:
                out["text"] = self.text
            if self.call_id is not None:
                out["call_id"] = self.call_id
            if self.name is not None:
                out["name"] = self.name
            if self.result is not None:
                out["result"] = self.result
        return out

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Content:
        ctype = str(data.get("type", "text"))
        extra_props = dict(data.get("additional_properties") or {})
        if ctype == "text":
            return cls("text", text=data.get("text", ""), additional_properties=extra_props)
        if ctype == "function_call":
            return cls(
                "function_call",
                call_id=data.get("call_id"),
                name=data.get("name"),
                arguments=data.get("arguments"),
                id=data.get("id"),
                hosted=bool(data.get("hosted", False)),
                additional_properties=extra_props,
            )
        if ctype == "function_result":
            raw_items = data.get("items")
            items = [cls.from_dict(it) for it in raw_items] if isinstance(raw_items, list) else None
            return cls(
                "function_result",
                call_id=data.get("call_id"),
                result=data.get("result"),
                items=items,
                id=data.get("id"),
                exception=data.get("exception"),
                additional_properties=extra_props,
            )
        if ctype == "function_approval_request":
            fc_raw = data.get("function_call")
            fc = cls.from_dict(fc_raw) if isinstance(fc_raw, dict) else None
            return cls(
                "function_approval_request",
                id=data.get("id"),
                function_call=fc,
                additional_properties=extra_props,
            )
        if ctype == "usage":
            return cls(
                "usage",
                usage_details=dict(data.get("usage_details") or {}),
                additional_properties=extra_props,
            )
        return cls(
            ctype,
            text=data.get("text"),
            call_id=data.get("call_id"),
            name=data.get("name"),
            arguments=data.get("arguments"),
            result=data.get("result"),
            id=data.get("id"),
            additional_properties=extra_props,
        )

    def __repr__(self) -> str:
        return f"Content(type={self.type!r}, text={self.text!r}, name={self.name!r})"


def _normalize_contents(contents: Any) -> list[Content]:
    if contents is None:
        return []
    if isinstance(contents, str):
        return [Content.from_text(contents)]
    if isinstance(contents, Content):
        return [contents]
    out: list[Content] = []
    for item in contents:
        if isinstance(item, Content):
            out.append(item)
        elif isinstance(item, str):
            out.append(Content.from_text(item))
        elif isinstance(item, dict):
            out.append(Content.from_dict(item))
        else:
            out.append(Content.from_text(str(item)))
    return out


class Message:
    """Canonical conversation message shared across LangGraph nodes and A2A/replay."""

    def __init__(
        self,
        role: str | Role = "user",
        contents: Any = None,
        *,
        text: str | None = None,
        author_name: str | None = None,
        message_id: str | None = None,
        additional_properties: dict[str, Any] | None = None,
    ) -> None:
        self.role: str = role.value if isinstance(role, Role) else str(role)
        if contents is not None:
            self.contents: list[Content] = _normalize_contents(contents)
        elif text is not None:
            self.contents = [Content.from_text(text)]
        else:
            self.contents = []
        self.author_name = author_name
        self.message_id = message_id
        self.additional_properties: dict[str, Any] = dict(additional_properties or {})

    @property
    def text(self) -> str:
        parts = [c.text for c in self.contents if c.type == "text" and isinstance(c.text, str)]
        return "".join(parts)

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "additional_properties": dict(self.additional_properties),
            "contents": [c.to_dict() for c in self.contents],
            "role": self.role,
            "type": "message",
        }
        if self.author_name is not None:
            out["author_name"] = self.author_name
        if self.message_id is not None:
            out["message_id"] = self.message_id
        return out

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Message:
        if not isinstance(data, dict) or not data.get("role"):
            raise ValueError("Invalid Message dict: missing required 'role'")
        raw_contents = data.get("contents")
        if raw_contents is None and "text" in data:
            contents = [Content.from_text(str(data["text"]))]
        else:
            contents = [
                Content.from_dict(c) if isinstance(c, dict) else Content.from_text(str(c))
                for c in (raw_contents or [])
            ]
        return cls(
            role=data["role"],
            contents=contents,
            author_name=data.get("author_name"),
            message_id=data.get("message_id"),
            additional_properties=dict(data.get("additional_properties") or {}),
        )

    def __repr__(self) -> str:
        return f"Message(role={self.role!r}, text={self.text!r})"


class ChatResponseUpdate:
    """Single streaming chunk emitted by a chat client."""

    def __init__(
        self,
        contents: Any = None,
        *,
        text: str | None = None,
        role: str | Role = "assistant",
        author_name: str | None = None,
        model_id: str | None = None,
        finish_reason: str | None = None,
        usage_details: UsageDetails | dict[str, Any] | None = None,
        additional_properties: dict[str, Any] | None = None,
        **_: Any,
    ) -> None:
        self.role: str = role.value if isinstance(role, Role) else str(role)
        if contents is not None:
            self.contents: list[Content] = _normalize_contents(contents)
        elif text is not None:
            self.contents = [Content.from_text(text)]
        else:
            self.contents = []
        self.author_name = author_name
        self.model_id = model_id
        self.finish_reason = finish_reason
        self.usage_details = dict(usage_details) if usage_details else None
        self.additional_properties: dict[str, Any] = dict(additional_properties or {})

    @property
    def text(self) -> str:
        return "".join(c.text for c in self.contents if c.type == "text" and isinstance(c.text, str))


class ChatResponse:
    """Complete response from a chat client turn."""

    def __init__(
        self,
        messages: Sequence[Message] | Message | None = None,
        *,
        text: str | None = None,
        model_id: str | None = None,
        finish_reason: str | None = None,
        usage_details: UsageDetails | dict[str, Any] | None = None,
        response_id: str | None = None,
        additional_properties: dict[str, Any] | None = None,
        **_: Any,
    ) -> None:
        if isinstance(messages, Message):
            self.messages: list[Message] = [messages]
        elif messages is not None:
            self.messages = list(messages)
        elif text is not None:
            self.messages = [Message(role="assistant", contents=[Content.from_text(text)])]
        else:
            self.messages = []
        self.model_id = model_id
        self.finish_reason = finish_reason
        self.usage_details: dict[str, Any] | None = dict(usage_details) if usage_details else None
        self.response_id = response_id
        self.additional_properties: dict[str, Any] = dict(additional_properties or {})

    @property
    def text(self) -> str:
        return "".join(m.text for m in self.messages if m.text)

    def __str__(self) -> str:
        return self.text

    @property
    def user_input_requests(self) -> list[Content]:
        out: list[Content] = []
        for m in self.messages:
            for c in m.contents:
                if c.type == "function_approval_request":
                    out.append(c)
        return out

    @classmethod
    def from_updates(cls, updates: Sequence[Any]) -> ChatResponse:
        return _default_finalize_updates(list(updates))

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "additional_properties": dict(self.additional_properties),
            "messages": [m.to_dict() for m in self.messages],
            "type": "chat_response",
        }
        if self.model_id is not None:
            out["model_id"] = self.model_id
        if self.finish_reason is not None:
            out["finish_reason"] = self.finish_reason
        if self.usage_details is not None:
            out["usage_details"] = dict(self.usage_details)
        if self.response_id is not None:
            out["response_id"] = self.response_id
        return out

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ChatResponse:
        if not isinstance(data, dict) or not isinstance(data.get("messages"), list):
            raise ValueError("Invalid ChatResponse dict: expected mapping with 'messages' list")
        msgs = [Message.from_dict(m) for m in data["messages"]]
        return cls(
            messages=msgs,
            model_id=data.get("model_id"),
            finish_reason=data.get("finish_reason"),
            usage_details=data.get("usage_details"),
            response_id=data.get("response_id"),
            additional_properties=dict(data.get("additional_properties") or {}),
        )


class AgentResponseUpdate(ChatResponseUpdate):
    """Streaming update emitted by a LangGraphAgent."""

    @property
    def user_input_requests(self) -> list[Content]:
        return [c for c in self.contents if c.type == "function_approval_request"]


class AgentResponse(ChatResponse):
    """Final response returned by a LangGraphAgent."""

    def __init__(
        self,
        messages: Sequence[Message] | Message | None = None,
        *,
        text: str | None = None,
        model_id: str | None = None,
        usage_details: UsageDetails | dict[str, Any] | None = None,
        response_id: str | None = None,
        additional_properties: dict[str, Any] | None = None,
        user_input_requests: list[Content] | None = None,
    ) -> None:
        super().__init__(
            messages=messages,
            text=text,
            model_id=model_id,
            usage_details=usage_details,
            response_id=response_id,
            additional_properties=additional_properties,
        )
        self._explicit_user_input_requests = list(user_input_requests) if user_input_requests is not None else None

    @property
    def user_input_requests(self) -> list[Content]:
        if self._explicit_user_input_requests is not None:
            return self._explicit_user_input_requests
        return super().user_input_requests


class ResponseStream[T]:
    """Async iterable stream with ``await stream.get_final_response()``."""

    def __init__(
        self,
        stream: AsyncIterator[Any],
        *,
        finalizer: Callable[[list[Any]], T] | None = None,
    ) -> None:
        self._stream = stream
        self._finalizer = finalizer
        self._collected: list[Any] = []
        self._final: T | None = None
        self._exhausted = False
        self._result_hooks: list[Callable[[T], Any]] = []
        self._hooks_fired = False

    def with_result_hook(self, hook: Callable[[T], Any]) -> ResponseStream[T]:
        self._result_hooks.append(hook)
        return self

    async def _finalize_and_run_hooks(self) -> T:
        if self._final is None:
            if self._finalizer is not None:
                self._final = self._finalizer(self._collected)
            else:
                self._final = _default_finalize_updates(self._collected)  # type: ignore[assignment]
        if not self._hooks_fired:
            self._hooks_fired = True
            for hook in self._result_hooks:
                res = hook(self._final)
                if inspect.isawaitable(res):
                    res = await res
                if res is not None:
                    self._final = res
        return self._final

    def __aiter__(self) -> AsyncIterator[Any]:
        return self._iterate()

    async def _iterate(self) -> AsyncIterator[Any]:
        if self._exhausted:
            for item in self._collected:
                yield item
            return
        async for item in self._stream:
            self._collected.append(item)
            yield item
        self._exhausted = True
        await self._finalize_and_run_hooks()

    async def get_final_response(self) -> T:
        if not self._exhausted:
            async for _ in self:
                pass
        return await self._finalize_and_run_hooks()


def _default_finalize_updates(updates: list[Any]) -> ChatResponse:
    contents: list[Content] = []
    usage: dict[str, Any] = {}
    model_id: str | None = None
    additional: dict[str, Any] = {}
    author: str | None = None
    for u in updates:
        if getattr(u, "model_id", None):
            model_id = u.model_id
        if getattr(u, "author_name", None):
            author = u.author_name
        if getattr(u, "usage_details", None):
            for k, v in u.usage_details.items():
                if isinstance(v, (int, float)):
                    usage[k] = usage.get(k, 0) + v
        if getattr(u, "additional_properties", None):
            additional.update(u.additional_properties)
        contents.extend(getattr(u, "contents", None) or [])
    # Extract usage from Content(type="usage") blocks as well as update.usage_details
    merged: list[Content] = []
    for c in contents:
        if c.type == "usage" and isinstance(c.usage_details, dict):
            for k, v in c.usage_details.items():
                if isinstance(v, (int, float)):
                    usage[k] = usage.get(k, 0) + v
            continue
        if c.type == "text" and merged and merged[-1].type == "text":
            merged[-1] = Content.from_text((merged[-1].text or "") + (c.text or ""))
        else:
            merged.append(c)
    msg = Message(role="assistant", contents=merged, author_name=author)
    return ChatResponse(
        messages=[msg] if merged else [],
        model_id=model_id,
        usage_details=usage or None,
        additional_properties=additional,
    )


# ─────────────────────── Sessions & Context Providers ───────────────────────


@dataclass
class AgentSession:
    """Lightweight session holder bound to a conversation / thread id."""

    session_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    state: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"session_id": self.session_id, "state": dict(self.state)}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AgentSession:
        return cls(session_id=str(data.get("session_id") or uuid.uuid4()), state=dict(data.get("state") or {}))


@dataclass
class SessionContext:
    """Mutable per-run context passed to ContextProviders."""

    session_id: str | None = None
    input_messages: list[Message] = field(default_factory=list)
    response: Any = None
    instructions: list[str] = field(default_factory=list)
    context_messages: dict[str, list[Message]] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)

    def extend_instructions(self, source_id: str, instructions: str | Sequence[str]) -> None:
        if isinstance(instructions, str):
            if instructions:
                self.instructions.append(instructions)
        else:
            for item in instructions:
                if item:
                    self.instructions.append(str(item))

    def extend_messages(self, source_id: str, messages: Sequence[Message]) -> None:
        bucket = self.context_messages.setdefault(source_id, [])
        bucket.extend(messages)


class ContextProvider:
    """Base class for per-turn context enrichment (system instructions / history)."""

    def __init__(self, source_id: str = "context") -> None:
        self.source_id = source_id

    async def before_run(
        self,
        *,
        agent: Any,
        session: AgentSession | None,
        context: SessionContext,
        state: dict[str, Any],
    ) -> None:
        return None

    async def after_run(
        self,
        *,
        agent: Any,
        session: AgentSession | None,
        context: SessionContext,
        state: dict[str, Any],
    ) -> None:
        return None


class HistoryProvider(ContextProvider):
    """Base class for pluggable conversation history persistence."""

    def __init__(
        self,
        source_id: str = "history",
        *,
        load_messages: bool = True,
        store_inputs: bool = True,
        store_outputs: bool = True,
    ) -> None:
        super().__init__(source_id)
        self.load_messages = load_messages
        self.store_inputs = store_inputs
        self.store_outputs = store_outputs

    async def get_messages(
        self,
        session_id: str | None,
        *,
        state: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> list[Message]:
        return []

    async def save_messages(
        self,
        session_id: str | None,
        messages: Sequence[Message],
        *,
        state: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None:
        return None

    async def before_run(
        self,
        *,
        agent: Any,
        session: AgentSession | None,
        context: SessionContext,
        state: dict[str, Any],
    ) -> None:
        if not self.load_messages or session is None:
            return
        history = await self.get_messages(session.session_id, state=state)
        if history:
            context.extend_messages(self.source_id, history)

    async def after_run(
        self,
        *,
        agent: Any,
        session: AgentSession | None,
        context: SessionContext,
        state: dict[str, Any],
    ) -> None:
        if session is None:
            return
        to_save: list[Message] = []
        if self.store_inputs and context.input_messages:
            to_save.extend(context.input_messages)
        if self.store_outputs and context.response is not None:
            to_save.extend(getattr(context.response, "messages", None) or [])
        if to_save:
            await self.save_messages(session.session_id, to_save, state=state)


# ─────────────────────── 7-Layer Middleware Primitives ───────────────────────


@dataclass
class AgentContext:
    agent: Any
    messages: list[Message]
    session: AgentSession | None = None
    options: dict[str, Any] = field(default_factory=dict)
    stream: bool = False
    result: Any = None
    metadata: dict[str, Any] = field(default_factory=dict)
    terminate: bool = False
    kwargs: dict[str, Any] = field(default_factory=dict)


@dataclass
class ChatContext:
    client: Any
    messages: list[Message]
    options: dict[str, Any] = field(default_factory=dict)
    stream: bool = False
    result: Any = None
    metadata: dict[str, Any] = field(default_factory=dict)
    terminate: bool = False
    kwargs: dict[str, Any] = field(default_factory=dict)
    stream_result_hooks: list[Any] = field(default_factory=list)


@dataclass
class FunctionInvocationContext:
    function: Any
    arguments: dict[str, Any]
    result: Any = None
    metadata: dict[str, Any] = field(default_factory=dict)
    terminate: bool = False
    kwargs: dict[str, Any] = field(default_factory=dict)


class AgentMiddleware:
    async def process(self, context: AgentContext, call_next: Callable[[], Awaitable[None]]) -> None:
        await call_next()


class ChatMiddleware:
    async def process(self, context: ChatContext, call_next: Callable[[], Awaitable[None]]) -> None:
        await call_next()


class FunctionMiddleware:
    async def process(self, context: FunctionInvocationContext, call_next: Callable[[], Awaitable[None]]) -> None:
        await call_next()


# ─────────────────────── Workflow Events ───────────────────────


@dataclass
class WorkflowEvent:
    """Normalized event emitted by LangGraph workflows during streaming."""

    type: str
    data: Any = None
    executor_id: str | None = None
    source_executor_id: str | None = None
    request_id: str | None = None
    request_type: Any = None
    response_type: Any = None
    checkpoint_id: str | None = None


def coerce_messages(messages: str | Message | Iterable[str | Message | dict[str, Any]] | None) -> list[Message]:
    if messages is None:
        return []
    if isinstance(messages, str):
        return [Message(role="user", contents=[Content.from_text(messages)])]
    if isinstance(messages, Message):
        return [messages]
    out: list[Message] = []
    for item in messages:
        if isinstance(item, Message):
            out.append(item)
        elif isinstance(item, str):
            out.append(Message(role="user", contents=[Content.from_text(item)]))
        elif isinstance(item, dict):
            out.append(Message.from_dict(item))
        else:
            out.append(Message(role="user", contents=[Content.from_text(str(item))]))
    return out
