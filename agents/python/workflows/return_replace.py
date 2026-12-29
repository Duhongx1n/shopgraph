"""Return and Replace Workflow — LangGraph Sequential ``StateGraph`` with native ``interrupt()`` HITL.

Step chain:
    check-eligibility -> policy-gate -> initiate-return -> search-replacements -> apply-discount -> finalize

With ``RETURN_LIFECYCLE_ENABLED``:
    ... -> apply-discount -> await-carrier-scan -> await-inspection -> finalize

Each human / external wait uses LangGraph's native ``interrupt(payload)`` and
resumes via ``Command(resume=decision)``, persisted through a LangGraph
checkpointer and bridged to ``CheckpointStorage`` so a brand-new workflow
instance (even after process restart) resumes cleanly from its saved checkpoint.
"""

import logging
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from shared.config import settings
from shared.lg import WorkflowCheckpoint, WorkflowEvent
from shared.policy import PolicyDecision

logger = logging.getLogger(__name__)

RESOLUTIONS = ("refund", "store_credit", "replacement")
_REFUND_METHOD = {"refund": "original_payment", "store_credit": "store_credit", "replacement": "store_credit"}


@dataclass
class WorkflowState:
    """Carries the in-flight workflow state from node to node."""

    user_email: str
    order_id: str
    order_total: float = 0.0
    reason: str = ""

    return_eligible: bool = False
    return_id: "str | None" = None
    refund_amount: float = 0.0
    replacement_products: list = field(default_factory=list)
    applied_discount: "dict | None" = None

    hitl_requested: bool = False
    hitl_approved: "bool | None" = None
    resolution: str = "store_credit"
    amount_override: "float | None" = None
    approval_id: "str | None" = None
    decided_by: "str | None" = None

    label_url: "str | None" = None
    awaiting: "str | None" = None  # None | "carrier_scan" | "inspection"
    scan: "dict | None" = None
    inspection: "dict | None" = None

    completed_steps: list = field(default_factory=list)
    errors: list = field(default_factory=list)


@dataclass
class ReturnApprovalRequest:
    order_id: str
    order_total: float
    refund_amount: float
    replacement_count: int
    state: WorkflowState
    route: str = "support"
    reasons: list = field(default_factory=list)
    evidence: dict = field(default_factory=dict)
    policy_version: str = ""


@dataclass
class ReturnDecision:
    decision: str = "reject"
    resolution: str = "store_credit"
    amount: "float | None" = None
    note: str = ""
    decided_by: str = ""
    approval_id: str = ""


@dataclass
class AwaitCarrierScan:
    return_id: str
    order_id: str
    label_url: "str | None"
    state: WorkflowState
    timeout_days: int = 14


@dataclass
class ScanEvent:
    received: bool = True
    carrier: str = ""
    tracking: str = ""
    scanned_at: str = ""
    note: str = ""


@dataclass
class AwaitInspection:
    return_id: str
    order_id: str
    refund_amount: float
    state: WorkflowState
    timeout_days: int = 7


@dataclass
class InspectionResult:
    outcome: str = "reject"
    resolution: str = "refund"
    amount: "float | None" = None
    condition: str = ""
    note: str = ""
    inspected_by: str = ""
    approval_id: str = ""


PolicyFn = Callable[[WorkflowState], Awaitable[PolicyDecision | None]]


def _policy_unavailable_decision() -> PolicyDecision:
    return PolicyDecision(
        route="manager",
        reasons=("Approval policy unavailable: routed to a manager review",),
        evidence={"fallback": "policy_unavailable"},
        version="",
    )


async def default_return_policy(state: WorkflowState) -> PolicyDecision | None:
    from shared.policy import PolicyError, evaluate, get_policy
    from shared.policy.facts import gather_facts

    try:
        get_policy()
    except Exception:
        logger.exception("return policy file could not be loaded; routing the return to a manager")
        return _policy_unavailable_decision()

    try:
        facts = await gather_facts(state.order_id, amount=state.order_total)
        return evaluate("return_approval", facts)
    except PolicyError:
        logger.exception("return policy has no usable return_approval kind; routing the return to a manager")
        return _policy_unavailable_decision()
    except Exception as exc:
        logger.warning("return policy could not decide (%s); using the threshold fallback", type(exc).__name__)
        return None


def _restore_state(raw: Any) -> WorkflowState:
    if isinstance(raw, WorkflowState):
        return raw
    return WorkflowState(**dict(raw))


class _LGReturnState(TypedDict, total=False):
    wf: WorkflowState
    halt: bool
    resume_from: "str | None"
    resume_payload: Any


class Workflow:
    """Compiled LangGraph ``StateGraph`` runner with native ``interrupt()`` and durable checkpoint resume."""

    def __init__(self, compiled_graph: Any, *, lifecycle_enabled: bool) -> None:
        from types import SimpleNamespace

        self._graph = compiled_graph
        self._lifecycle_enabled = lifecycle_enabled
        self.name = "return-and-replace"
        self._pending_interrupts: dict[str, tuple[WorkflowState, str | None]] = {}
        self.executors: dict[str, Any] = {
            n: SimpleNamespace(id=n) for n in compiled_graph.get_graph().nodes if not str(n).startswith("__")
        }
        seq_edges = [
            ("check-eligibility", "policy-gate"),
            ("policy-gate", "initiate-return"),
            ("initiate-return", "search-replacements"),
            ("search-replacements", "apply-discount"),
            ("apply-discount", "finalize"),
        ]
        self.edge_groups: list[Any] = [
            SimpleNamespace(edges=[SimpleNamespace(source_id=s, target_id=t) for s, t in seq_edges])
        ]

    def get_executors_list(self) -> list[Any]:
        return list(self.executors.values())

    def run(
        self,
        initial: "WorkflowState | None" = None,
        *,
        stream: bool = True,
        checkpoint_storage: Any = None,
        checkpoint_id: "str | None" = None,
        responses: "dict[str, Any] | None" = None,
        **_: Any,
    ) -> Any:
        async def _stream() -> AsyncIterator[WorkflowEvent]:
            yield WorkflowEvent(type="started")
            yield WorkflowEvent(type="status", data="running")
            thread_id = str(uuid.uuid4())
            config = {"configurable": {"thread_id": thread_id}}
            step_idx = 0

            if checkpoint_id is not None and checkpoint_storage is not None:
                loaded = await checkpoint_storage.load(checkpoint_id)
                saved_wf = _restore_state(loaded.state["wf"])
                pending = loaded.pending_request_info_events or {}
                resume_node = loaded.state.get("interrupted_node")
                resume_value = None
                if responses:
                    for req_id, val in responses.items():
                        if req_id in pending or len(responses) == 1:
                            resume_value = val
                            break
                graph_input: Any = {
                    "wf": saved_wf,
                    "halt": False,
                    "resume_from": resume_node,
                    "resume_payload": resume_value,
                }
                final_state = saved_wf
            elif responses and self._pending_interrupts:
                resume_node = None
                resume_value = None
                saved_wf = None
                for req_id, val in responses.items():
                    if req_id in self._pending_interrupts:
                        saved_wf, resume_node = self._pending_interrupts.pop(req_id)
                        resume_value = val
                        break
                if saved_wf is None:
                    req_id, val = next(iter(responses.items()))
                    _, (saved_wf, resume_node) = self._pending_interrupts.popitem()
                    resume_value = val
                graph_input = {
                    "wf": saved_wf,
                    "halt": False,
                    "resume_from": resume_node,
                    "resume_payload": resume_value,
                }
                final_state = saved_wf
            elif initial is not None:
                graph_input = {"wf": initial, "halt": False, "resume_from": None, "resume_payload": None}
                final_state = initial
            else:
                raise ValueError("Either initial WorkflowState or checkpoint_id + checkpoint_storage is required")

            interrupted_payload: Any = None
            interrupted_node: str | None = None

            async for chunk in self._graph.astream(graph_input, config=config, stream_mode="updates"):
                if "__interrupt__" in chunk:
                    intr_tuple = chunk["__interrupt__"]
                    if intr_tuple:
                        raw_val = getattr(intr_tuple[0], "value", intr_tuple[0])
                        if isinstance(raw_val, dict) and "payload" in raw_val:
                            interrupted_payload = raw_val["payload"]
                            interrupted_node = raw_val.get("node")
                        else:
                            interrupted_payload = raw_val
                    continue

                for node_name, update in chunk.items():
                    if node_name == "__router__":
                        continue
                    yield WorkflowEvent(type="executor_invoked", executor_id=node_name)
                    if isinstance(update, dict) and isinstance(update.get("wf"), WorkflowState):
                        final_state = update["wf"]
                    step_idx += 1
                    if checkpoint_storage is not None:
                        cp = WorkflowCheckpoint(
                            workflow_name=self.name,
                            iteration_count=step_idx,
                            state={"wf": final_state, "interrupted_node": None},
                        )
                        await checkpoint_storage.save(cp)
                    yield WorkflowEvent(type="executor_completed", executor_id=node_name)

            if interrupted_payload is not None:
                req_id = str(uuid.uuid4())
                if hasattr(interrupted_payload, "state") and isinstance(interrupted_payload.state, WorkflowState):
                    final_state = interrupted_payload.state
                self._pending_interrupts[req_id] = (final_state, interrupted_node)
                if checkpoint_storage is not None:
                    cp = WorkflowCheckpoint(
                        workflow_name=self.name,
                        iteration_count=step_idx + 1,
                        state={"wf": final_state, "interrupted_node": interrupted_node},
                        pending_request_info_events={req_id: interrupted_payload},
                    )
                    await checkpoint_storage.save(cp)
                yield WorkflowEvent(type="output", data=final_state, executor_id=interrupted_node)
                _resp_type_map = {
                    "policy-gate": ReturnDecision,
                    "await-carrier-scan": ScanEvent,
                    "await-inspection": InspectionResult,
                }
                yield WorkflowEvent(
                    type="request_info",
                    data=interrupted_payload,
                    executor_id=interrupted_node,
                    source_executor_id=interrupted_node or "policy-gate",
                    request_id=req_id,
                    request_type=type(interrupted_payload),
                    response_type=_resp_type_map.get(interrupted_node or "policy-gate", ReturnDecision),
                )
            else:
                yield WorkflowEvent(type="output", data=final_state, executor_id="finalize")

        if stream:
            return _stream()

        async def _collect() -> WorkflowState:
            out = initial or WorkflowState(user_email="", order_id="")
            async for ev in _stream():
                if ev.type == "output" and isinstance(ev.data, WorkflowState):
                    out = ev.data
            return out

        return _collect()


class ReturnAndReplaceWorkflow:
    """LangGraph-backed sequential return workflow with native ``interrupt()`` HITL gates."""

    def __init__(self, tools: dict, policy_fn: PolicyFn = default_return_policy) -> None:
        self._tools = tools
        self._policy_fn = policy_fn

    def _build_langgraph_workflow(self) -> Workflow:
        tools = self._tools
        policy_fn = self._policy_fn
        threshold = float(settings.RETURN_HITL_THRESHOLD)
        lifecycle_enabled = bool(settings.RETURN_LIFECYCLE_ENABLED)
        scan_timeout_days = int(settings.RETURN_SCAN_TIMEOUT_DAYS)
        inspection_timeout_days = int(settings.RETURN_INSPECTION_TIMEOUT_DAYS)

        def _fallback(state: WorkflowState) -> PolicyDecision:
            over = state.order_total > threshold
            return PolicyDecision(
                route="support" if over else "auto",
                reasons=(
                    (f"Policy engine unavailable; order total is over the {threshold:.2f} manual-review threshold",)
                    if over
                    else ("Policy engine unavailable; order total is within the auto-approval threshold",)
                ),
                evidence={"fallback": "threshold", "threshold": threshold},
                version="",
            )

        def _entry_route(lg_state: _LGReturnState) -> str:
            target = lg_state.get("resume_from")
            if target in ("policy-gate", "await-carrier-scan", "await-inspection"):
                return target
            return "check-eligibility"

        async def _check_eligibility(lg_state: _LGReturnState) -> dict[str, Any]:
            state = lg_state["wf"]
            fn = tools.get("check_return_eligibility")
            if not fn:
                state.errors.append("check_return_eligibility tool not available")
                return {"wf": state, "halt": True}
            try:
                result = await fn(order_id=state.order_id)
            except Exception as exc:
                state.errors.append(f"check_eligibility: {exc}")
                return {"wf": state, "halt": True}

            state.return_eligible = bool(result.get("eligible"))
            state.completed_steps.append("check_eligibility")
            if not state.return_eligible:
                state.errors.append(result.get("reason", "Not eligible for return"))
                return {"wf": state, "halt": True}
            return {"wf": state, "halt": False}

        async def _policy_gate(lg_state: _LGReturnState) -> dict[str, Any]:
            state = lg_state["wf"]
            if lg_state.get("resume_from") == "policy-gate" and lg_state.get("resume_payload") is not None:
                response: ReturnDecision = lg_state["resume_payload"]
            else:
                state.completed_steps.append("policy_gate")
                decision = await policy_fn(state) or _fallback(state)
                if decision.route == "auto":
                    state.hitl_approved = True
                    return {"wf": state, "halt": False}

                state.hitl_requested = True
                state.refund_amount = state.order_total
                req = ReturnApprovalRequest(
                    order_id=state.order_id,
                    order_total=state.order_total,
                    refund_amount=state.order_total,
                    replacement_count=0,
                    state=state,
                    route=decision.route,
                    reasons=list(decision.reasons),
                    evidence=dict(decision.evidence),
                    policy_version=decision.version,
                )
                response = interrupt({"node": "policy-gate", "payload": req})

            state.hitl_requested = True
            state.approval_id = response.approval_id or None
            state.decided_by = response.decided_by or None
            if str(response.decision).lower() != "approve":
                state.hitl_approved = False
                state.errors.append("policy_gate: return rejected by reviewer")
                return {"wf": state, "halt": True, "resume_from": None, "resume_payload": None}
            state.hitl_approved = True
            if response.resolution in RESOLUTIONS:
                state.resolution = response.resolution
            if response.amount is not None:
                state.amount_override = float(response.amount)
            return {"wf": state, "halt": False, "resume_from": None, "resume_payload": None}

        async def _initiate_return(lg_state: _LGReturnState) -> dict[str, Any]:
            state = lg_state["wf"]
            fn = tools.get("initiate_return")
            if not fn:
                state.errors.append("initiate_return tool not available")
                return {"wf": state, "halt": True}
            try:
                result = await fn(
                    order_id=state.order_id,
                    reason=state.reason or "Customer requested replacement",
                    refund_method=_REFUND_METHOD.get(state.resolution, "store_credit"),
                )
            except Exception as exc:
                state.errors.append(f"initiate_return: {exc}")
                return {"wf": state, "halt": True}

            if "error" in result:
                state.errors.append(f"initiate_return: {result['error']}")
                return {"wf": state, "halt": True}

            state.return_id = result.get("return_id")
            state.label_url = result.get("return_label_url")
            state.refund_amount = float(result.get("refund_amount", 0.0))
            state.completed_steps.append("initiate_return")

            if state.amount_override is not None and state.amount_override != state.refund_amount:
                adjust = tools.get("adjust_return_amount")
                if adjust is None:
                    state.errors.append(
                        "initiate_return: cannot apply the reviewed amount (adjust_return_amount unavailable)"
                    )
                    return {"wf": state, "halt": True}
                try:
                    outcome = await adjust(return_id=state.return_id, amount=state.amount_override)
                except Exception as exc:
                    state.errors.append(f"adjust_return_amount: {exc}")
                    return {"wf": state, "halt": True}
                if not outcome.get("success"):
                    state.errors.append(f"adjust_return_amount: {outcome.get('error', 'not applied')}")
                    return {"wf": state, "halt": True}
                state.refund_amount = float(state.amount_override)
            return {"wf": state, "halt": False}

        async def _search_replacements(lg_state: _LGReturnState) -> dict[str, Any]:
            state = lg_state["wf"]
            fn = tools.get("search_products")
            if fn:
                try:
                    results = await fn(max_price=state.refund_amount * 1.2, min_rating=4.0, limit=5)
                    state.replacement_products = list(results) if isinstance(results, list) else []
                    state.completed_steps.append("search_replacements")
                except Exception as exc:
                    state.errors.append(f"search_replacements: {exc}")
            return {"wf": state, "halt": False}

        async def _apply_discount(lg_state: _LGReturnState) -> dict[str, Any]:
            state = lg_state["wf"]
            fn = tools.get("get_loyalty_tier")
            if fn:
                try:
                    result = await fn()
                    if float(result.get("discount_pct", 0)) > 0:
                        state.applied_discount = {
                            "tier": result.get("tier"),
                            "discount_pct": result.get("discount_pct"),
                        }
                    state.completed_steps.append("apply_discount")
                except Exception as exc:
                    state.errors.append(f"apply_discount: {exc}")
            else:
                state.completed_steps.append("apply_discount")
            return {"wf": state, "halt": False}

        async def _await_carrier_scan(lg_state: _LGReturnState) -> dict[str, Any]:
            state = lg_state["wf"]
            if not state.return_id:
                return {"wf": state, "halt": False}
            if lg_state.get("resume_from") == "await-carrier-scan" and lg_state.get("resume_payload") is not None:
                response: ScanEvent = lg_state["resume_payload"]
            else:
                state.awaiting = "carrier_scan"
                req = AwaitCarrierScan(
                    return_id=state.return_id,
                    order_id=state.order_id,
                    label_url=state.label_url,
                    state=state,
                    timeout_days=scan_timeout_days,
                )
                response = interrupt({"node": "await-carrier-scan", "payload": req})

            state.awaiting = None
            if not response.received:
                state.errors.append(f"carrier_scan: {response.note or 'no scan arrived before the return expired'}")
                return {"wf": state, "halt": True, "resume_from": None, "resume_payload": None}
            state.scan = {"carrier": response.carrier, "tracking": response.tracking, "scanned_at": response.scanned_at}
            state.completed_steps.append("carrier_scan")
            return {"wf": state, "halt": False, "resume_from": None, "resume_payload": None}

        async def _await_inspection(lg_state: _LGReturnState) -> dict[str, Any]:
            state = lg_state["wf"]
            if lg_state.get("resume_from") == "await-inspection" and lg_state.get("resume_payload") is not None:
                response: InspectionResult = lg_state["resume_payload"]
            else:
                state.awaiting = "inspection"
                req = AwaitInspection(
                    return_id=state.return_id or "",
                    order_id=state.order_id,
                    refund_amount=state.refund_amount,
                    state=state,
                    timeout_days=inspection_timeout_days,
                )
                response = interrupt({"node": "await-inspection", "payload": req})

            state.awaiting = None
            state.approval_id = response.approval_id or state.approval_id
            accepted = str(response.outcome).lower() == "accept"
            state.inspection = {
                "outcome": "accept" if accepted else "reject",
                "condition": response.condition,
                "note": response.note,
                "inspected_by": response.inspected_by,
            }
            resolve = tools.get("resolve_return")
            if resolve is None:
                state.errors.append("inspection: resolve_return tool not available")
                return {"wf": state, "halt": True, "resume_from": None, "resume_payload": None}
            try:
                result = await resolve(
                    state.return_id,
                    outcome=state.inspection["outcome"],
                    resolution=response.resolution if accepted else "",
                    amount=response.amount,
                    inspection=state.inspection,
                    approval_id=state.approval_id,
                )
            except Exception as exc:
                state.errors.append(f"inspection: {exc}")
                return {"wf": state, "halt": True, "resume_from": None, "resume_payload": None}
            if not result.get("success"):
                state.errors.append(f"inspection: {result.get('error', 'could not settle the return')}")
                return {"wf": state, "halt": True, "resume_from": None, "resume_payload": None}
            if not accepted:
                state.errors.append("inspection: return denied after inspection")
                return {"wf": state, "halt": True, "resume_from": None, "resume_payload": None}
            if response.resolution in RESOLUTIONS:
                state.resolution = response.resolution
            state.refund_amount = float(result.get("paid", state.refund_amount))
            state.completed_steps.append("inspection")
            return {"wf": state, "halt": False, "resume_from": None, "resume_payload": None}

        async def _finalize(lg_state: _LGReturnState) -> dict[str, Any]:
            state = lg_state["wf"]
            state.completed_steps.append("finalize")
            return {"wf": state, "halt": False}

        def _continue_or_end(next_node: str):
            def _cond(lg_state: _LGReturnState) -> str:
                return END if lg_state.get("halt") else next_node

            return _cond

        graph = StateGraph(_LGReturnState)
        graph.add_node("check-eligibility", _check_eligibility)
        graph.add_node("policy-gate", _policy_gate)
        graph.add_node("initiate-return", _initiate_return)
        graph.add_node("search-replacements", _search_replacements)
        graph.add_node("apply-discount", _apply_discount)
        graph.add_node("finalize", _finalize)

        entry_map = {"check-eligibility": "check-eligibility", "policy-gate": "policy-gate"}
        if lifecycle_enabled:
            graph.add_node("await-carrier-scan", _await_carrier_scan)
            graph.add_node("await-inspection", _await_inspection)
            entry_map["await-carrier-scan"] = "await-carrier-scan"
            entry_map["await-inspection"] = "await-inspection"

        graph.add_conditional_edges(START, _entry_route, entry_map)
        graph.add_conditional_edges(
            "check-eligibility",
            _continue_or_end("policy-gate"),
            {"policy-gate": "policy-gate", END: END},
        )
        graph.add_conditional_edges(
            "policy-gate",
            _continue_or_end("initiate-return"),
            {"initiate-return": "initiate-return", END: END},
        )
        graph.add_conditional_edges(
            "initiate-return",
            _continue_or_end("search-replacements"),
            {"search-replacements": "search-replacements", END: END},
        )
        graph.add_edge("search-replacements", "apply-discount")

        if lifecycle_enabled:
            graph.add_edge("apply-discount", "await-carrier-scan")
            graph.add_conditional_edges(
                "await-carrier-scan",
                _continue_or_end("await-inspection"),
                {"await-inspection": "await-inspection", END: END},
            )
            graph.add_conditional_edges(
                "await-inspection",
                _continue_or_end("finalize"),
                {"finalize": "finalize", END: END},
            )
        else:
            graph.add_edge("apply-discount", "finalize")

        graph.add_edge("finalize", END)

        compiled = graph.compile(checkpointer=MemorySaver())
        return Workflow(compiled, lifecycle_enabled=lifecycle_enabled)

    # Backwards-compatible alias for existing callers/tests
    _build_maf_workflow = _build_langgraph_workflow

    async def execute(self, state: WorkflowState) -> WorkflowState:
        workflow = self._build_langgraph_workflow()
        final_state = state
        async for event in workflow.run(state, stream=True):
            if getattr(event, "type", None) == "output":
                data = getattr(event, "data", None)
                if isinstance(data, WorkflowState):
                    final_state = data
        if not final_state.hitl_requested and final_state.hitl_approved is None:
            final_state.hitl_approved = True
        return final_state


__all__ = [
    "AwaitCarrierScan",
    "AwaitInspection",
    "Command",
    "InspectionResult",
    "PolicyFn",
    "RESOLUTIONS",
    "ReturnAndReplaceWorkflow",
    "ReturnApprovalRequest",
    "ReturnDecision",
    "ScanEvent",
    "WorkflowState",
    "default_return_policy",
]
