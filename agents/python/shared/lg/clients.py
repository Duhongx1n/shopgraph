"""LLM chat clients (OpenAI Responses, OpenAI Chat Completions, Anthropic) and LangChain BaseChatModel adapter."""

from __future__ import annotations

import inspect
import json
import logging
from collections.abc import AsyncIterator, Mapping, Sequence
from typing import Any

import openai
from langchain_core.callbacks import AsyncCallbackManagerForLLMRun, CallbackManagerForLLMRun
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from shared.lg.types import (
    ChatResponse,
    ChatResponseUpdate,
    Content,
    Message,
    ResponseStream,
    coerce_messages,
)

logger = logging.getLogger(__name__)


class BaseChatClient:
    """Common interface for provider clients and ``ReplayChatClient``."""

    OTEL_PROVIDER_NAME: str = "openai"

    def __init__(self, *, model: str = "", **kwargs: Any) -> None:
        self.model = model
        self.model_id = model
        self._extra = kwargs

    def _inner_get_response(
        self,
        *,
        messages: Sequence[Message],
        stream: bool,
        options: Mapping[str, Any] | None = None,
        **kwargs: Any,
    ) -> Any:
        raise NotImplementedError

    def _build_response_stream(self, stream: AsyncIterator[ChatResponseUpdate]) -> ResponseStream[ChatResponse]:
        return ResponseStream(stream)

    def get_response(
        self,
        messages: Any,
        *,
        stream: bool = False,
        options: Mapping[str, Any] | None = None,
        **kwargs: Any,
    ) -> Any:
        normalized = coerce_messages(messages)
        return self._inner_get_response(
            messages=normalized,
            stream=stream,
            options=dict(options or {}),
            **kwargs,
        )


class FunctionInvocationLayer:
    """Mixin enabling standalone tool-calling loops when a client is called directly."""

    def get_response(
        self,
        messages: Any,
        *,
        stream: bool = False,
        options: Mapping[str, Any] | None = None,
        **kwargs: Any,
    ) -> Any:
        normalized = coerce_messages(messages)
        opts = dict(options or {})
        tools = list(opts.get("tools") or [])
        if not tools or stream:
            return self._inner_get_response(messages=normalized, stream=stream, options=opts, **kwargs)  # type: ignore[attr-defined]

        tool_map = {getattr(t, "name", ""): t for t in tools if hasattr(t, "invoke") or callable(t)}
        if not tool_map:
            return self._inner_get_response(messages=normalized, stream=False, options=opts, **kwargs)  # type: ignore[attr-defined]

        async def _loop() -> ChatResponse:
            convo = list(normalized)
            max_rounds = int(opts.get("max_tool_rounds", 10))
            last_resp = ChatResponse()
            for _ in range(max_rounds):
                resp: ChatResponse = await self._inner_get_response(  # type: ignore[attr-defined]
                    messages=convo, stream=False, options=opts, **kwargs
                )
                last_resp = resp
                calls = [
                    c
                    for m in resp.messages
                    for c in m.contents
                    if c.type == "function_call" and c.name in tool_map
                ]
                if not calls:
                    return resp
                convo.extend(resp.messages)
                tool_results: list[Content] = []
                for call in calls:
                    fn = tool_map[call.name or ""]
                    if getattr(fn, "approval_mode", None) == "always_require":
                        approval = Content.from_function_approval_request(
                            id=call.call_id or "approval",
                            function_call=call,
                        )
                        return ChatResponse(
                            messages=[Message(role="assistant", contents=[approval])],
                            model_id=resp.model_id,
                            usage_details=resp.usage_details,
                            additional_properties=resp.additional_properties,
                        )
                    args = call.parse_arguments()
                    res = fn.invoke(args) if hasattr(fn, "invoke") else fn(**args)
                    if inspect.isawaitable(res):
                        res = await res
                    text_res = res if isinstance(res, str) else json.dumps(res, default=str)
                    tool_results.append(Content.from_function_result(call_id=call.call_id or "", result=text_res))
                convo.append(Message(role="tool", contents=tool_results))
            return last_resp

        return _loop()


def _tools_to_openai_chat(tools: Sequence[Any]) -> list[dict[str, Any]]:
    specs: list[dict[str, Any]] = []
    for t in tools:
        if hasattr(t, "to_json_schema_spec"):
            specs.append(t.to_json_schema_spec())
        elif isinstance(t, dict):
            specs.append(t)
    return specs


def _tools_to_openai_responses(tools: Sequence[Any]) -> list[dict[str, Any]]:
    specs: list[dict[str, Any]] = []
    for t in tools:
        if hasattr(t, "to_json_schema_spec"):
            raw = t.to_json_schema_spec()
            fn = raw.get("function", raw)
            specs.append(
                {
                    "type": "function",
                    "name": fn.get("name", ""),
                    "description": fn.get("description", ""),
                    "parameters": fn.get("parameters", {"type": "object", "properties": {}}),
                }
            )
        elif isinstance(t, dict):
            specs.append(t)
    return specs


def _messages_to_openai_chat(messages: Sequence[Message], instructions: str | None = None) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if instructions:
        out.append({"role": "system", "content": instructions})
    for m in messages:
        if m.role == "tool":
            for c in m.contents:
                if c.type == "function_result":
                    res_text = c.result if isinstance(c.result, str) else json.dumps(c.result, default=str)
                    out.append({"role": "tool", "tool_call_id": c.call_id or "", "content": res_text})
        elif m.role == "assistant":
            tool_calls = [
                {
                    "id": c.call_id or "",
                    "type": "function",
                    "function": {
                        "name": c.name or "",
                        "arguments": c.arguments if isinstance(c.arguments, str) else json.dumps(c.arguments or {}),
                    },
                }
                for c in m.contents
                if c.type == "function_call"
            ]
            entry: dict[str, Any] = {"role": "assistant", "content": m.text or (None if tool_calls else "")}
            if tool_calls:
                entry["tool_calls"] = tool_calls
            out.append(entry)
        else:
            out.append({"role": m.role, "content": m.text})
    return out


def _messages_to_openai_responses(messages: Sequence[Message]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for m in messages:
        if m.role == "tool":
            for c in m.contents:
                if c.type == "function_result":
                    res_text = c.result if isinstance(c.result, str) else json.dumps(c.result, default=str)
                    items.append(
                        {
                            "type": "function_call_output",
                            "call_id": c.call_id or "",
                            "output": res_text,
                        }
                    )
        elif m.role == "assistant":
            if m.text:
                items.append({"role": "assistant", "content": m.text})
            for c in m.contents:
                if c.type == "function_call":
                    items.append(
                        {
                            "type": "function_call",
                            "call_id": c.call_id or "",
                            "name": c.name or "",
                            "arguments": c.arguments if isinstance(c.arguments, str) else json.dumps(c.arguments or {}),
                        }
                    )
        else:
            items.append({"role": m.role, "content": m.text})
    return items


class OpenAIChatCompletionClient(FunctionInvocationLayer, BaseChatClient):
    """OpenAI / Azure / OpenAI-compatible client using ``POST /chat/completions``."""

    OTEL_PROVIDER_NAME = "openai"

    def __init__(
        self,
        *,
        model: str,
        api_key: str | None = None,
        base_url: str | None = None,
        azure_endpoint: str | None = None,
        api_version: str | None = None,
        credential: Any = None,
        async_client: Any = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(model=model, **kwargs)
        self.api_key = api_key
        self.base_url = base_url
        if async_client is not None:
            self.client = async_client
        elif azure_endpoint:
            azure_kwargs: dict[str, Any] = {
                "azure_endpoint": azure_endpoint,
                "api_version": api_version or "2024-10-21",
            }
            if credential is not None:
                from azure.identity import get_bearer_token_provider

                from shared.azure_auth import AZURE_OPENAI_SCOPE

                azure_kwargs["azure_ad_token_provider"] = get_bearer_token_provider(
                    credential, AZURE_OPENAI_SCOPE
                )
            else:
                azure_kwargs["api_key"] = api_key or "unused"
            self.client = openai.AsyncAzureOpenAI(**azure_kwargs)
        else:
            client_kwargs: dict[str, Any] = {"api_key": api_key or "unused"}
            if base_url:
                client_kwargs["base_url"] = base_url
            self.client = openai.AsyncOpenAI(**client_kwargs)

    def _build_kwargs(self, messages: Sequence[Message], options: Mapping[str, Any]) -> dict[str, Any]:
        instructions = options.get("instructions")
        kw: dict[str, Any] = {
            "model": options.get("model_id") or self.model,
            "messages": _messages_to_openai_chat(messages, instructions=instructions),
        }
        if options.get("temperature") is not None:
            kw["temperature"] = options["temperature"]
        if options.get("max_tokens") is not None:
            kw["max_tokens"] = options["max_tokens"]
        tools = options.get("tools")
        if tools:
            kw["tools"] = _tools_to_openai_chat(tools)
        response_format = options.get("response_format")
        if response_format is not None:
            if isinstance(response_format, type) and hasattr(response_format, "model_json_schema"):
                kw["response_format"] = {
                    "type": "json_schema",
                    "json_schema": {
                        "name": response_format.__name__,
                        "schema": response_format.model_json_schema(),
                    },
                }
            elif isinstance(response_format, dict):
                kw["response_format"] = response_format
        return kw

    def _inner_get_response(
        self,
        *,
        messages: Sequence[Message],
        stream: bool,
        options: Mapping[str, Any] | None = None,
        **kwargs: Any,
    ) -> Any:
        opts = dict(options or {})
        req_kwargs = self._build_kwargs(messages, opts)

        if not stream:
            async def _complete() -> ChatResponse:
                raw = await self.client.chat.completions.create(**req_kwargs)
                choice = raw.choices[0]
                msg_obj = choice.message
                contents: list[Content] = []
                if getattr(msg_obj, "content", None):
                    contents.append(Content.from_text(str(msg_obj.content)))
                for tc in getattr(msg_obj, "tool_calls", None) or []:
                    contents.append(
                        Content.from_function_call(
                            call_id=tc.id,
                            name=tc.function.name,
                            arguments=tc.function.arguments,
                        )
                    )
                usage = None
                if getattr(raw, "usage", None):
                    usage = {
                        "input_token_count": getattr(raw.usage, "prompt_tokens", 0) or 0,
                        "output_token_count": getattr(raw.usage, "completion_tokens", 0) or 0,
                        "total_token_count": getattr(raw.usage, "total_tokens", 0) or 0,
                    }
                return ChatResponse(
                    messages=[Message(role="assistant", contents=contents)],
                    model_id=getattr(raw, "model", None) or self.model,
                    usage_details=usage,
                    response_id=getattr(raw, "id", None),
                )

            return _complete()

        async def _stream_gen() -> AsyncIterator[ChatResponseUpdate]:
            req_kwargs["stream"] = True
            stream_resp = await self.client.chat.completions.create(**req_kwargs)
            tool_acc: dict[int, dict[str, str]] = {}
            model_id = self.model
            async for chunk in stream_resp:
                if getattr(chunk, "model", None):
                    model_id = chunk.model
                if not getattr(chunk, "choices", None):
                    continue
                delta = chunk.choices[0].delta
                if getattr(delta, "content", None):
                    yield ChatResponseUpdate(text=str(delta.content), model_id=model_id)
                for tc in getattr(delta, "tool_calls", None) or []:
                    slot = tool_acc.setdefault(tc.index, {"id": "", "name": "", "arguments": ""})
                    if tc.id:
                        slot["id"] = tc.id
                    if tc.function and tc.function.name:
                        slot["name"] += tc.function.name
                    if tc.function and tc.function.arguments:
                        slot["arguments"] += tc.function.arguments
            if tool_acc:
                calls = [
                    Content.from_function_call(call_id=v["id"], name=v["name"], arguments=v["arguments"])
                    for _, v in sorted(tool_acc.items())
                ]
                yield ChatResponseUpdate(contents=calls, model_id=model_id)

        return ResponseStream(_stream_gen())


class OpenAIChatClient(FunctionInvocationLayer, BaseChatClient):
    """OpenAI client using the Responses API (``POST /responses``)."""

    OTEL_PROVIDER_NAME = "openai"

    def __init__(
        self,
        *,
        model: str,
        api_key: str | None = None,
        base_url: str | None = None,
        async_client: Any = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(model=model, **kwargs)
        self.api_key = api_key
        self.base_url = base_url
        if async_client is not None:
            self.client = async_client
        else:
            client_kwargs: dict[str, Any] = {"api_key": api_key or "unused"}
            if base_url:
                client_kwargs["base_url"] = base_url
            self.client = openai.AsyncOpenAI(**client_kwargs)

    def _build_kwargs(self, messages: Sequence[Message], options: Mapping[str, Any]) -> dict[str, Any]:
        kw: dict[str, Any] = {
            "model": options.get("model_id") or self.model,
            "input": _messages_to_openai_responses(messages),
        }
        if options.get("instructions"):
            kw["instructions"] = options["instructions"]
        if options.get("temperature") is not None:
            kw["temperature"] = options["temperature"]
        if options.get("max_tokens") is not None:
            kw["max_output_tokens"] = options["max_tokens"]
        tools = options.get("tools")
        if tools:
            kw["tools"] = _tools_to_openai_responses(tools)
        return kw

    def _inner_get_response(
        self,
        *,
        messages: Sequence[Message],
        stream: bool,
        options: Mapping[str, Any] | None = None,
        **kwargs: Any,
    ) -> Any:
        opts = dict(options or {})
        req_kwargs = self._build_kwargs(messages, opts)

        if not stream:
            async def _complete() -> ChatResponse:
                raw = await self.client.responses.create(**req_kwargs)
                contents: list[Content] = []
                for item in getattr(raw, "output", None) or []:
                    itype = getattr(item, "type", None)
                    if itype == "message":
                        for part in getattr(item, "content", None) or []:
                            if getattr(part, "text", None):
                                contents.append(Content.from_text(str(part.text)))
                    elif itype == "function_call":
                        contents.append(
                            Content.from_function_call(
                                call_id=getattr(item, "call_id", "") or "",
                                name=getattr(item, "name", "") or "",
                                arguments=getattr(item, "arguments", "{}") or "{}",
                            )
                        )
                if not contents and getattr(raw, "output_text", None):
                    contents.append(Content.from_text(str(raw.output_text)))
                usage = None
                if getattr(raw, "usage", None):
                    usage = {
                        "input_token_count": getattr(raw.usage, "input_tokens", 0) or 0,
                        "output_token_count": getattr(raw.usage, "output_tokens", 0) or 0,
                        "total_token_count": getattr(raw.usage, "total_tokens", 0) or 0,
                    }
                return ChatResponse(
                    messages=[Message(role="assistant", contents=contents)],
                    model_id=getattr(raw, "model", None) or self.model,
                    usage_details=usage,
                    response_id=getattr(raw, "id", None),
                )

            return _complete()

        async def _stream_gen() -> AsyncIterator[ChatResponseUpdate]:
            resp = await self._inner_get_response(messages=messages, stream=False, options=opts, **kwargs)
            for msg in resp.messages:
                yield ChatResponseUpdate(
                    contents=msg.contents,
                    role=msg.role,
                    model_id=resp.model_id,
                    usage_details=resp.usage_details,
                )

        return ResponseStream(_stream_gen())


class AnthropicClient(FunctionInvocationLayer, BaseChatClient):
    """Anthropic Claude client using ``anthropic.AsyncAnthropic`` Messages API."""

    OTEL_PROVIDER_NAME = "anthropic"

    def __init__(
        self,
        *,
        model: str,
        api_key: str | None = None,
        anthropic_client: Any = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(model=model, **kwargs)
        self.api_key = api_key
        if anthropic_client is not None:
            self.client = anthropic_client
        else:
            import anthropic

            self.client = anthropic.AsyncAnthropic(api_key=api_key or "unused")

    def _prepare_options(
        self,
        messages: Sequence[Message],
        options: Mapping[str, Any],
        request_state: Any = None,
        /,
        **kwargs: Any,
    ) -> dict[str, Any]:
        anth_msgs: list[dict[str, Any]] = []
        for m in messages:
            if m.role == "system":
                continue
            if m.role == "tool":
                blocks = [
                    {
                        "type": "tool_result",
                        "tool_use_id": c.call_id or "",
                        "content": c.result if isinstance(c.result, str) else json.dumps(c.result, default=str),
                    }
                    for c in m.contents
                    if c.type == "function_result"
                ]
                if blocks:
                    anth_msgs.append({"role": "user", "content": blocks})
            elif m.role == "assistant":
                blocks = []
                for c in m.contents:
                    if c.type == "text" and c.text:
                        blocks.append({"type": "text", "text": c.text})
                    elif c.type == "function_call":
                        blocks.append(
                            {
                                "type": "tool_use",
                                "id": c.call_id or "",
                                "name": c.name or "",
                                "input": c.parse_arguments(),
                            }
                        )
                if blocks:
                    anth_msgs.append({"role": "assistant", "content": blocks})
            else:
                anth_msgs.append({"role": "user", "content": m.text})

        req: dict[str, Any] = {
            "model": options.get("model_id") or self.model,
            "messages": anth_msgs,
            "max_tokens": options.get("max_tokens") or kwargs.get("max_tokens") or 1024,
        }
        if options.get("instructions"):
            req["system"] = options["instructions"]
        if options.get("temperature") is not None:
            req["temperature"] = options["temperature"]
        tools = options.get("tools")
        if tools:
            req["tools"] = [
                {
                    "name": t.name,
                    "description": t.description,
                    "input_schema": t.parameters(),
                }
                for t in tools
                if hasattr(t, "parameters")
            ]
        return req

    def _inner_get_response(
        self,
        *,
        messages: Sequence[Message],
        stream: bool,
        options: Mapping[str, Any] | None = None,
        **kwargs: Any,
    ) -> Any:
        opts = dict(options or {})
        req = self._prepare_options(messages, opts, None, **kwargs)

        if not stream:
            async def _complete() -> ChatResponse:
                raw = await self.client.messages.create(**req)
                contents: list[Content] = []
                for block in getattr(raw, "content", None) or []:
                    btype = getattr(block, "type", None)
                    if btype == "text":
                        contents.append(Content.from_text(str(getattr(block, "text", ""))))
                    elif btype == "tool_use":
                        contents.append(
                            Content.from_function_call(
                                call_id=getattr(block, "id", ""),
                                name=getattr(block, "name", ""),
                                arguments=json.dumps(getattr(block, "input", {}) or {}),
                            )
                        )
                usage = None
                if getattr(raw, "usage", None):
                    in_tok = getattr(raw.usage, "input_tokens", 0) or 0
                    out_tok = getattr(raw.usage, "output_tokens", 0) or 0
                    usage = {
                        "input_token_count": in_tok,
                        "output_token_count": out_tok,
                        "total_token_count": in_tok + out_tok,
                    }
                return ChatResponse(
                    messages=[Message(role="assistant", contents=contents)],
                    model_id=getattr(raw, "model", None) or self.model,
                    usage_details=usage,
                    response_id=getattr(raw, "id", None),
                )

            return _complete()

        async def _stream_gen() -> AsyncIterator[ChatResponseUpdate]:
            async with self.client.messages.stream(**req) as stream:
                final_msg = await stream.get_final_message()
            contents: list[Content] = []
            for block in getattr(final_msg, "content", None) or []:
                btype = getattr(block, "type", None)
                if btype == "text":
                    contents.append(Content.from_text(str(getattr(block, "text", ""))))
                elif btype == "tool_use":
                    contents.append(
                        Content.from_function_call(
                            call_id=getattr(block, "id", ""),
                            name=getattr(block, "name", ""),
                            arguments=json.dumps(getattr(block, "input", {}) or {}),
                        )
                    )
            usage = None
            if getattr(final_msg, "usage", None):
                in_tok = getattr(final_msg.usage, "input_tokens", 0) or 0
                out_tok = getattr(final_msg.usage, "output_tokens", 0) or 0
                usage = {
                    "input_token_count": in_tok,
                    "output_token_count": out_tok,
                    "total_token_count": in_tok + out_tok,
                }
            yield ChatResponseUpdate(
                contents=contents,
                role="assistant",
                model_id=getattr(final_msg, "model", None) or self.model,
                usage_details=usage,
            )

        return ResponseStream(_stream_gen())


class LangChainChatModelAdapter(BaseChatModel):
    """Adapts any :class:`BaseChatClient` (including ``ReplayChatClient``) into a
    standard LangChain :class:`BaseChatModel` for direct LangGraph usage."""

    chat_client: Any
    model_name: str = "gpt-4.1"

    @property
    def _llm_type(self) -> str:
        return "ecommerce-langgraph-adapter"

    @staticmethod
    def _to_internal_messages(messages: list[BaseMessage]) -> tuple[str | None, list[Message]]:
        instructions: list[str] = []
        internal: list[Message] = []
        for m in messages:
            if isinstance(m, SystemMessage):
                instructions.append(str(m.content))
            elif isinstance(m, HumanMessage):
                internal.append(Message(role="user", text=str(m.content)))
            elif isinstance(m, AIMessage):
                contents: list[Content] = []
                if m.content:
                    contents.append(Content.from_text(str(m.content)))
                for tc in getattr(m, "tool_calls", None) or []:
                    contents.append(
                        Content.from_function_call(
                            call_id=str(tc.get("id", "")),
                            name=str(tc.get("name", "")),
                            arguments=json.dumps(tc.get("args", {})),
                        )
                    )
                internal.append(Message(role="assistant", contents=contents))
            elif isinstance(m, ToolMessage):
                internal.append(
                    Message(
                        role="tool",
                        contents=[Content.from_function_result(call_id=str(m.tool_call_id), result=str(m.content))],
                    )
                )
        return ("\n\n".join(instructions) if instructions else None), internal

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        raise NotImplementedError("Use async invocation (_agenerate / ainvoke) with LangChainChatModelAdapter")

    async def _agenerate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: AsyncCallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        instructions, internal = self._to_internal_messages(messages)
        opts: dict[str, Any] = dict(kwargs)
        if instructions:
            opts["instructions"] = instructions
        resp: ChatResponse = await self.chat_client._inner_get_response(messages=internal, stream=False, options=opts)
        tool_calls = [
            {"id": c.call_id or "", "name": c.name or "", "args": c.parse_arguments()}
            for m in resp.messages
            for c in m.contents
            if c.type == "function_call"
        ]
        ai = AIMessage(content=resp.text, tool_calls=tool_calls)
        return ChatResult(generations=[ChatGeneration(message=ai)])
