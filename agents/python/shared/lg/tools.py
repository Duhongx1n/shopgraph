"""Tool definitions (``@tool``, ``FunctionTool``) and MCP 2.x Streamable HTTP client tool."""

from __future__ import annotations

import inspect
import json
import logging
from collections.abc import Callable
from typing import Annotated, Any, get_args, get_origin, get_type_hints

from pydantic import BaseModel, Field, create_model

logger = logging.getLogger(__name__)


def _build_input_model(fn: Callable[..., Any], tool_name: str) -> type[BaseModel]:
    """Build a Pydantic model from ``fn``'s signature, matching OpenAI/MAF JSON schema."""
    sig = inspect.signature(fn)
    try:
        hints = get_type_hints(fn, include_extras=True)
    except Exception:
        hints = {}

    fields: dict[str, Any] = {}
    for param_name, param in sig.parameters.items():
        if param_name in ("self", "cls"):
            continue
        annotation = hints.get(param_name, param.annotation)
        if annotation is inspect.Parameter.empty:
            annotation = Any

        description: str | None = None
        if get_origin(annotation) is Annotated:
            args = get_args(annotation)
            base_type = args[0]
            for meta in args[1:]:
                if isinstance(meta, str):
                    description = meta
                elif hasattr(meta, "description") and meta.description:
                    description = str(meta.description)
            annotation = base_type

        default = ... if param.default is inspect.Parameter.empty else param.default
        if description is not None:
            fields[param_name] = (annotation, Field(default=default, description=description))
        else:
            fields[param_name] = (annotation, default)

    return create_model(f"{tool_name}_input", **fields)


class _ParametersAccessor:
    """Callable JSON-schema accessor whose ``repr`` includes the schema."""

    def __init__(self, tool: FunctionTool) -> None:
        self._tool = tool

    def __call__(self) -> dict[str, Any]:
        return self._tool.input_model.model_json_schema()

    def __repr__(self) -> str:
        return repr(self())


class FunctionTool:
    """Callable tool wrapper with JSON schema generation and approval metadata."""

    def __init__(
        self,
        func: Callable[..., Any],
        *,
        name: str | None = None,
        description: str | None = None,
        approval_mode: str | None = None,
        input_model: type[BaseModel] | None = None,
    ) -> None:
        self.func = func
        self.name = name or getattr(func, "__name__", "tool")
        raw_doc = description if description is not None else (inspect.getdoc(func) or "")
        self.description = raw_doc.strip()
        self.approval_mode = approval_mode if approval_mode is not None else "never_require"
        self.input_model = input_model or _build_input_model(func, self.name)
        self.__name__ = self.name
        self.__doc__ = self.description
        self.parameters = _ParametersAccessor(self)

    def to_json_schema_spec(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters(),
            },
        }

    def invoke(self, arguments: dict[str, Any] | BaseModel | None = None, **kwargs: Any) -> Any:
        if isinstance(arguments, BaseModel):
            call_kwargs = arguments.model_dump()
        elif isinstance(arguments, dict):
            call_kwargs = dict(arguments)
        else:
            call_kwargs = {}
        call_kwargs.update(kwargs)
        validated = self.input_model(**call_kwargs)
        # Pass only fields present in the function signature
        sig_params = set(inspect.signature(self.func).parameters)
        bound = {k: getattr(validated, k) for k in self.input_model.model_fields if k in sig_params}
        return self.func(**bound)

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        return self.func(*args, **kwargs)

    def __repr__(self) -> str:
        return f"FunctionTool(name={self.name!r}, approval_mode={self.approval_mode!r})"


def tool(
    func: Callable[..., Any] | None = None,
    *,
    name: str | None = None,
    description: str | None = None,
    approval_mode: str | None = None,
) -> Any:
    """Decorator turning a sync/async Python function into a :class:`FunctionTool`."""

    def _wrap(fn: Callable[..., Any]) -> FunctionTool:
        return FunctionTool(
            fn,
            name=name,
            description=description,
            approval_mode=approval_mode,
        )

    if func is not None:
        return _wrap(func)
    return _wrap


class MCPStreamableHTTPTool:
    """MCP 2.x Streamable HTTP client toolset.

    Connects lazily to an MCP Streamable HTTP server (``/mcp``), discovers its
    tools via ``list_tools()``, and exposes them as :class:`FunctionTool`
    instances that invoke ``call_tool()`` over the configured ``http_client``.
    """

    def __init__(
        self,
        *,
        name: str,
        url: str,
        description: str = "",
        http_client: Any = None,
        headers: dict[str, str] | None = None,
        approval_mode: str | None = None,
    ) -> None:
        self.name = name
        self.url = url
        self.description = description
        self.http_client = http_client
        self.headers = dict(headers or {})
        self.approval_mode = approval_mode
        self._functions: list[FunctionTool] = []
        self._connected = False

    @property
    def functions(self) -> list[FunctionTool]:
        return list(self._functions)

    async def load_tools(self) -> list[FunctionTool]:
        """Connect to the MCP server and materialize its tools as FunctionTools."""
        if self._connected and self._functions:
            return list(self._functions)

        from mcp import ClientSession
        from mcp.client.streamable_http import streamable_http_client

        async with streamable_http_client(self.url, http_client=self.http_client) as streams:
            read_stream, write_stream = streams[0], streams[1]
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                listed = await session.list_tools()

        discovered: list[FunctionTool] = []
        for mcp_tool in getattr(listed, "tools", listed):
            t_name = mcp_tool.name
            t_desc = getattr(mcp_tool, "description", "") or ""
            t_schema = getattr(mcp_tool, "inputSchema", None) or {"type": "object", "properties": {}}
            discovered.append(self._make_remote_tool(t_name, t_desc, t_schema))

        self._functions = discovered
        self._connected = True
        return list(self._functions)

    async def call_tool(self, tool_name: str, **kwargs: Any) -> list[Any]:
        """Invoke a discovered MCP tool by name and return Content blocks."""
        from shared.lg.types import Content

        if not self._connected:
            await self.load_tools()
        for fn in self._functions:
            if fn.name == tool_name:
                res = fn.invoke(kwargs)
                if inspect.isawaitable(res):
                    res = await res
                if isinstance(res, list):
                    return res
                return [Content.from_text(str(res))]
        raise KeyError(f"MCP tool not found: {tool_name}")

    def _make_remote_tool(self, tool_name: str, description: str, schema: dict[str, Any]) -> FunctionTool:
        url = self.url
        http_client = self.http_client

        async def _call_mcp(**kwargs: Any) -> Any:
            from mcp import ClientSession
            from mcp.client.streamable_http import streamable_http_client

            async with streamable_http_client(url, http_client=http_client) as streams:
                read_stream, write_stream = streams[0], streams[1]
                async with ClientSession(read_stream, write_stream) as session:
                    await session.initialize()
                    result = await session.call_tool(tool_name, arguments=kwargs)
            structured = getattr(result, "structured_content", None)
            if structured is None:
                structured = getattr(result, "structuredContent", None)
            if structured is not None:
                return json.dumps(structured)
            texts = [
                getattr(c, "text", str(c))
                for c in (getattr(result, "content", None) or [])
                if getattr(c, "type", "text") == "text"
            ]
            combined = "\n".join(texts)
            try:
                return json.loads(combined)
            except Exception:
                return combined

        ft = FunctionTool(_call_mcp, name=tool_name, description=description, approval_mode=self.approval_mode)
        # Preserve the exact JSON schema published by the MCP server
        ft.parameters = lambda s=schema: dict(s)  # type: ignore[method-assign]
        ft.invoke = lambda arguments=None, **kw: _call_mcp(**(arguments or {}), **kw)  # type: ignore[method-assign]
        return ft

    async def __aenter__(self) -> MCPStreamableHTTPTool:
        await self.load_tools()
        return self

    async def __aexit__(self, *_: Any) -> None:
        return None
