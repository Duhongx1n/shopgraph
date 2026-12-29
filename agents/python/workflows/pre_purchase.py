"""Pre-Purchase Research Workflow — LangGraph parallel Fan-out / Fan-in ``StateGraph``.

Uses ``langgraph.types.Send`` to dispatch three parallel data-gathering nodes
(``reviews``, ``stock``, ``price-history``), fans their results into a
sequential ``merge-and-ship`` node, then synthesizes a final recommendation.
"""

from __future__ import annotations

import logging
import operator
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from shared.lg import WorkflowEvent
from shared.log_safe import log_safe

logger = logging.getLogger(__name__)

_READABLE = {"reviews": "reviews", "stock": "stock", "price_history": "price history", "shipping": "shipping"}


@dataclass
class ResearchState:
    """Carries the in-flight workflow state across LangGraph nodes."""

    product_id: str
    user_region: str = "east"

    reviews: dict = field(default_factory=dict)
    stock: dict = field(default_factory=dict)
    price_history: dict = field(default_factory=dict)
    shipping: dict = field(default_factory=dict)

    recommendation: str = ""
    completed_steps: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


class _LGPrePurchaseState(TypedDict, total=False):
    product_id: str
    user_region: str
    partials: Annotated[list[ResearchState], operator.add]
    merged: ResearchState | None


def _merge_states(inputs: list[ResearchState]) -> ResearchState:
    merged = ResearchState(product_id=inputs[0].product_id, user_region=inputs[0].user_region)
    for partial in inputs:
        if partial.reviews:
            merged.reviews = partial.reviews
        if partial.stock:
            merged.stock = partial.stock
        if partial.price_history:
            merged.price_history = partial.price_history
        for step in partial.completed_steps:
            if step not in merged.completed_steps:
                merged.completed_steps.append(step)
        merged.errors.extend(e for e in partial.errors if e not in merged.errors)
    return merged


def _build_recommendation(state: ResearchState) -> str:
    parts: list[str] = []

    if state.reviews.get("overall_sentiment"):
        rating = state.reviews.get("average_rating")
        detail = f" ({rating}/5 avg)" if rating else ""
        parts.append(f"Reviews: {state.reviews['overall_sentiment']}{detail}")

    if state.stock.get("in_stock"):
        parts.append(f"Stock: {state.stock.get('total_quantity', 0)} units available")
    else:
        parts.append("Stock: Currently out of stock")

    if state.price_history.get("is_good_deal"):
        parts.append(f"Price: Good deal (below {state.price_history.get('average_price', 0):.0f} avg)")
    elif state.price_history.get("trend"):
        parts.append(f"Price trend: {state.price_history['trend']}")

    if state.shipping.get("shipping_options"):
        cheapest = min(
            state.shipping["shipping_options"],
            key=lambda o: o.get("price", float("inf")),
        )
        window = cheapest.get("delivery_window", "timing unknown")
        parts.append(f"Shipping: from ${cheapest.get('price', 0):.2f}, {window}")

    if not parts:
        return "Insufficient data for recommendation"

    recommendation = "\n".join(f"- {part}" for part in parts)

    contributed = {
        "reviews": bool(state.reviews.get("overall_sentiment")),
        "stock": bool(state.stock),
        "price_history": bool(state.price_history.get("trend") or state.price_history.get("is_good_deal")),
        "shipping": bool(state.shipping.get("shipping_options")),
    }
    missing = [_READABLE.get(name, name) for name, ok in contributed.items() if not ok]
    if missing:
        recommendation += f"\n- I could not check: {', '.join(missing)}"

    return recommendation


class Workflow:
    """Compiled LangGraph ``StateGraph`` runner exposing ``.run(state, stream=True, ...)``."""

    def __init__(self, compiled_graph: Any) -> None:
        from types import SimpleNamespace

        self._graph = compiled_graph
        self.name = "pre-purchase"
        self.executors: dict[str, Any] = {
            n: SimpleNamespace(id=n) for n in compiled_graph.get_graph().nodes if not str(n).startswith("__")
        }

    def get_executors_list(self) -> list[Any]:
        return list(self.executors.values())

    def run(
        self,
        state: ResearchState,
        *,
        stream: bool = True,
        checkpoint_storage: Any = None,
        **_: Any,
    ) -> Any:
        async def _stream() -> AsyncIterator[WorkflowEvent]:
            yield WorkflowEvent(type="started")
            initial: _LGPrePurchaseState = {
                "product_id": state.product_id,
                "user_region": state.user_region,
                "partials": [],
                "merged": None,
            }
            final_state = state
            step_idx = 0
            async for chunk in self._graph.astream(initial, stream_mode="updates"):
                for node_name, update in chunk.items():
                    yield WorkflowEvent(type="executor_invoked", executor_id=node_name)
                    if isinstance(update, dict) and isinstance(update.get("merged"), ResearchState):
                        final_state = update["merged"]
                    step_idx += 1
                    yield WorkflowEvent(type="executor_completed", executor_id=node_name)
            yield WorkflowEvent(type="output", data=final_state, executor_id="synthesis")

        if stream:
            return _stream()

        async def _collect() -> ResearchState:
            out = state
            async for ev in _stream():
                if ev.type == "output" and isinstance(ev.data, ResearchState):
                    out = ev.data
            return out

        return _collect()


class PrePurchaseWorkflow:
    """LangGraph-backed parallel pre-purchase research workflow."""

    def __init__(self, tools: dict[str, Any]) -> None:
        self._tools = tools

    def _build_langgraph_workflow(self) -> Workflow:
        tools = self._tools

        async def _fan_out_node(state: _LGPrePurchaseState) -> dict[str, Any]:
            return {}

        def _dispatch_branches(state: _LGPrePurchaseState) -> list[Send]:
            payload = {"product_id": state["product_id"], "user_region": state["user_region"]}
            return [
                Send("reviews", payload),
                Send("stock", payload),
                Send("price-history", payload),
            ]

        async def _reviews_node(state: _LGPrePurchaseState) -> dict[str, Any]:
            partial = ResearchState(product_id=state["product_id"], user_region=state["user_region"])
            fn = tools.get("analyze_sentiment")
            if fn is None:
                partial.errors.append("reviews: tool 'analyze_sentiment' is not registered")
                logger.warning("pre_purchase.tool_missing name=analyze_sentiment")
            else:
                try:
                    partial.reviews = await fn(product_id=partial.product_id)
                    partial.completed_steps.append("reviews")
                except Exception as exc:
                    partial.errors.append(f"reviews: {exc}")
                    logger.warning("pre_purchase.step_failed name=reviews error=%s", log_safe(exc))
            return {"partials": [partial]}

        async def _stock_node(state: _LGPrePurchaseState) -> dict[str, Any]:
            partial = ResearchState(product_id=state["product_id"], user_region=state["user_region"])
            fn = tools.get("check_stock")
            if fn is None:
                partial.errors.append("stock: tool 'check_stock' is not registered")
                logger.warning("pre_purchase.tool_missing name=check_stock")
            else:
                try:
                    partial.stock = await fn(product_id=partial.product_id)
                    partial.completed_steps.append("stock")
                except Exception as exc:
                    partial.errors.append(f"stock: {exc}")
                    logger.warning("pre_purchase.step_failed name=stock error=%s", log_safe(exc))
            return {"partials": [partial]}

        async def _price_history_node(state: _LGPrePurchaseState) -> dict[str, Any]:
            partial = ResearchState(product_id=state["product_id"], user_region=state["user_region"])
            fn = tools.get("get_price_history")
            if fn is None:
                partial.errors.append("price_history: tool 'get_price_history' is not registered")
                logger.warning("pre_purchase.tool_missing name=get_price_history")
            else:
                try:
                    partial.price_history = await fn(product_id=partial.product_id, days=90)
                    partial.completed_steps.append("price_history")
                except Exception as exc:
                    partial.errors.append(f"price_history: {exc}")
                    logger.warning("pre_purchase.step_failed name=price_history error=%s", log_safe(exc))
            return {"partials": [partial]}

        async def _merge_and_ship_node(state: _LGPrePurchaseState) -> dict[str, Any]:
            partials = list(state.get("partials") or [])
            merged = (
                _merge_states(partials)
                if partials
                else ResearchState(product_id=state["product_id"], user_region=state["user_region"])
            )
            if not merged.stock.get("in_stock"):
                merged.errors.append("shipping: skipped, product is out of stock")
            else:
                fn = tools.get("estimate_shipping")
                if fn is None:
                    merged.errors.append("shipping: tool 'estimate_shipping' is not registered")
                    logger.warning("pre_purchase.tool_missing name=estimate_shipping")
                else:
                    try:
                        merged.shipping = await fn(
                            product_id=merged.product_id,
                            destination_region=merged.user_region,
                        )
                        merged.completed_steps.append("shipping")
                    except Exception as exc:
                        merged.errors.append(f"shipping: {exc}")
                        logger.warning("pre_purchase.step_failed name=shipping error=%s", log_safe(exc))
            return {"merged": merged}

        async def _synthesis_node(state: _LGPrePurchaseState) -> dict[str, Any]:
            merged = state["merged"]
            assert merged is not None
            merged.recommendation = _build_recommendation(merged)
            return {"merged": merged}

        graph = StateGraph(_LGPrePurchaseState)
        graph.add_node("fan-out", _fan_out_node)
        graph.add_node("reviews", _reviews_node)
        graph.add_node("stock", _stock_node)
        graph.add_node("price-history", _price_history_node)
        graph.add_node("merge-and-ship", _merge_and_ship_node)
        graph.add_node("synthesis", _synthesis_node)

        graph.add_edge(START, "fan-out")
        graph.add_conditional_edges("fan-out", _dispatch_branches, ["reviews", "stock", "price-history"])
        graph.add_edge("reviews", "merge-and-ship")
        graph.add_edge("stock", "merge-and-ship")
        graph.add_edge("price-history", "merge-and-ship")
        graph.add_edge("merge-and-ship", "synthesis")
        graph.add_edge("synthesis", END)

        return Workflow(graph.compile())

    # Backwards-compatible alias for existing callers/tests
    _build_maf_workflow = _build_langgraph_workflow

    async def execute(self, state: ResearchState) -> ResearchState:
        """Run the workflow and return the final populated state."""
        workflow = self._build_langgraph_workflow()
        final_state = state
        async for event in workflow.run(state, stream=True):
            if getattr(event, "type", None) == "output":
                data = getattr(event, "data", None)
                if isinstance(data, ResearchState):
                    final_state = data
        return final_state
