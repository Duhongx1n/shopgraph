"""Verify dataclass payloads survive LangGraph checkpoint encoding and fresh-workflow resume."""

from dataclasses import dataclass, field

import pytest

from shared.checkpoint_storage import PostgresCheckpointStorage
from shared.lg import InMemoryCheckpointStorage, WorkflowCheckpoint, decode_checkpoint_value, encode_checkpoint_value
from shared.policy import PolicyDecision
from workflows.return_replace import (
    ReturnAndReplaceWorkflow,
    ReturnDecision,
    WorkflowState,
)


@dataclass
class _State:
    order_id: str
    replacement_products: list = field(default_factory=list)
    errors: list = field(default_factory=list)


@dataclass
class _Request:
    state: _State
    route: str = "support"


@dataclass
class _Decision:
    decision: str = "approve"
    resolution: str = "refund"
    amount: float | None = None
    note: str = ""
    decided_by: str = ""
    approval_id: str = ""


def test_dataclass_codec_round_trips_nested_state_and_decision() -> None:
    req = _Request(state=_State("o1", [{"id": "p1"}]))
    dec = _Decision("approve", "store_credit", 42.5, decided_by="staff", approval_id="a1")
    restored_req = decode_checkpoint_value(encode_checkpoint_value(req))
    restored_dec = decode_checkpoint_value(encode_checkpoint_value(dec))
    assert type(restored_req).__name__ == "_Request"
    assert type(restored_req.state).__name__ == "_State"
    assert type(restored_dec).__name__ == "_Decision"
    assert restored_dec.amount == 42.5
    assert restored_req.state.replacement_products == [{"id": "p1"}]


@pytest.mark.asyncio
async def test_return_workflow_interrupt_and_resume_with_fresh_instance_in_memory() -> None:
    async def _check(**_):
        return {"eligible": True}

    async def _init(**_):
        return {"return_id": "ret-1", "refund_amount": 100.0}

    async def _adjust(return_id, amount):
        return {"success": True, "amount": amount}

    async def _policy(_state):
        return PolicyDecision(route="support", reasons=("needs review",), evidence={}, version="v1")

    tools = {
        "check_return_eligibility": _check,
        "initiate_return": _init,
        "adjust_return_amount": _adjust,
    }
    storage = InMemoryCheckpointStorage()

    request_id = None
    wf1 = ReturnAndReplaceWorkflow(tools, policy_fn=_policy)._build_langgraph_workflow()
    initial = WorkflowState(user_email="a@b.com", order_id="o1", order_total=100.0)
    async for event in wf1.run(initial, stream=True, checkpoint_storage=storage):
        if getattr(event, "type", None) == "request_info":
            request_id = event.request_id
    assert request_id is not None
    checkpoint_id = (await storage.list_checkpoint_ids(workflow_name="return-and-replace"))[0]

    outputs = []
    decision = ReturnDecision("approve", "store_credit", 42.5, decided_by="staff", approval_id="a1")
    wf2 = ReturnAndReplaceWorkflow(tools, policy_fn=_policy)._build_langgraph_workflow()
    async for event in wf2.run(
        responses={request_id: decision},
        checkpoint_id=checkpoint_id,
        checkpoint_storage=storage,
        stream=True,
    ):
        if getattr(event, "type", None) == "output":
            outputs.append(event.data)

    assert outputs
    final = outputs[-1]
    assert isinstance(final, WorkflowState)
    assert final.hitl_approved is True
    assert final.refund_amount == 42.5
    assert "finalize" in final.completed_steps


@pytest.mark.asyncio
@pytest.mark.integration
async def test_dataclass_decision_round_trips_through_postgres_checkpoint_storage(clean_db) -> None:
    storage = PostgresCheckpointStorage(clean_db)
    cp = WorkflowCheckpoint(
        workflow_name="spike",
        state={"req": _Request(state=_State("o1", [{"id": "p1"}]))},
    )
    cid = await storage.save(cp)
    loaded = await storage.load(cid)
    req = loaded.state["req"]
    assert type(req).__name__ == "_Request"
    assert type(req.state).__name__ == "_State"
    assert req.state.replacement_products == [{"id": "p1"}]
