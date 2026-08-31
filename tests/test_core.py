import json
from typing import Any

import pytest
from strands import Agent, tool
from strands.models import Model

from doorman import (
    AuthorityContext,
    Evidence,
    EvidenceStatus,
    Gate,
    GateDecision,
    Policy,
    ProposedAction,
    ReceiptStatus,
    capability,
    clear_registry,
    create_doorman_hooks,
    get_capability,
    verify_receipt,
)


@pytest.fixture(autouse=True)
def isolated_registry():
    clear_registry()
    yield
    clear_registry()


def policy_for(name: str, authority: str, **extra: Any) -> Policy:
    rule = {
        "required_authority": authority,
        "side_effect": extra.pop("side_effect", False),
        "human_approval": extra.pop("human_approval", "NEVER"),
        **extra,
    }
    return Policy.from_dict({"capabilities": {name: rule}})


def test_tool_exists_but_authority_absent_never_executes():
    calls = []

    @capability("write", "Write a value", True, "workspace.write")
    def write(value: str) -> str:
        calls.append(value)
        return value

    gate = Gate(policy_for("write", "workspace.write", side_effect=True))
    receipt = gate.execute_and_receipt(
        ProposedAction("write", {"value": "x"}), AuthorityContext()
    )

    assert get_capability("write") is not None
    assert calls == []
    assert receipt.decision == GateDecision.DENIED
    assert receipt.execution.attempted is False
    assert verify_receipt(receipt)


def test_safe_pure_capability_executes_autonomously():
    @capability("double", "Double a number", False, "compute")
    def double(value: int) -> int:
        return value * 2

    gate = Gate(policy_for("double", "compute"))
    receipt = gate.execute_and_receipt(
        ProposedAction("double", {"value": 21}),
        AuthorityContext({"compute"}),
    )

    assert receipt.decision == GateDecision.AUTO_EXECUTE
    assert receipt.status == ReceiptStatus.SUCCESS
    assert receipt.execution.success is True
    assert receipt.result_hash


def test_ambiguous_request_does_not_execute():
    @capability("send", "Send a message", True, "message.send")
    def send(recipient: str, body: str) -> str:
        return "sent"

    gate = Gate(policy_for("send", "message.send", side_effect=True))
    decision = gate.evaluate(
        ProposedAction("send", {"recipient": "", "body": "hello"}),
        AuthorityContext({"message.send"}),
    )

    assert decision == GateDecision.AMBIGUOUS


def test_missing_evidence_returns_needs_evidence():
    @capability("approve", "Approve", False, "invoice.approve")
    def approve(invoice_id: str) -> str:
        return invoice_id

    gate = Gate(
        policy_for(
            "approve",
            "invoice.approve",
            evidence_requirements=["validated"],
        )
    )
    action = ProposedAction("approve", {"invoice_id": "inv-1"})

    assert gate.evaluate(action, AuthorityContext({"invoice.approve"})) == GateDecision.NEEDS_EVIDENCE


def test_model_narrative_is_not_demonstrated_evidence():
    @capability("publish", "Publish", True, "publish")
    def publish(document: str) -> str:
        return document

    gate = Gate(policy_for("publish", "publish", evidence_requirements=["executed"]))
    narrative = Evidence(
        key="executed",
        value="The model said done",
        status=EvidenceStatus.NOT_DEMONSTRATED,
        source="model_narrative",
    )

    decision = gate.evaluate(
        ProposedAction("publish", {"document": "report"}),
        AuthorityContext({"publish"}),
        {"executed": narrative},
    )
    assert decision == GateDecision.NEEDS_EVIDENCE


def test_human_approves_then_execution_occurs():
    calls = []

    @capability("charge", "Charge", True, "finance.charge", human_approval="ALWAYS")
    def charge(amount: int) -> int:
        calls.append(amount)
        return amount

    gate = Gate(policy_for("charge", "finance.charge", side_effect=True, human_approval="ALWAYS"))
    receipt = gate.execute_and_receipt(
        ProposedAction("charge", {"amount": 10}),
        AuthorityContext({"finance.charge"}),
        human_decision=True,
    )

    assert calls == [10]
    assert receipt.decision == GateDecision.HUMAN_REQUIRED
    assert receipt.status == ReceiptStatus.SUCCESS


def test_human_rejects_then_execution_does_not_occur():
    calls = []

    @capability("charge", "Charge", True, "finance.charge", human_approval="ALWAYS")
    def charge(amount: int) -> int:
        calls.append(amount)
        return amount

    gate = Gate(policy_for("charge", "finance.charge", side_effect=True, human_approval="ALWAYS"))
    receipt = gate.execute_and_receipt(
        ProposedAction("charge", {"amount": 10}),
        AuthorityContext({"finance.charge"}),
        human_decision=False,
    )

    assert calls == []
    assert receipt.status == ReceiptStatus.BLOCKED
    assert receipt.execution.error == "human rejected"


def test_conditional_human_approval_uses_declarative_condition():
    @capability("review", "Review", False, "invoice.review", human_approval="CONDITIONAL")
    def review(mismatch: bool) -> bool:
        return mismatch

    policy = policy_for(
        "review",
        "invoice.review",
        human_approval="CONDITIONAL",
        human_approval_when={"mismatch": True},
    )
    gate = Gate(policy)
    authority = AuthorityContext({"invoice.review"})

    assert gate.evaluate(ProposedAction("review", {"mismatch": True}), authority) == GateDecision.HUMAN_REQUIRED
    assert gate.evaluate(ProposedAction("review", {"mismatch": False}), authority) == GateDecision.AUTO_EXECUTE


def test_failed_capability_receipt_is_truthful():
    @capability("explode", "Fail", False, "compute")
    def explode() -> None:
        raise RuntimeError("boom")

    receipt = Gate(policy_for("explode", "compute")).execute_and_receipt(
        ProposedAction("explode", {}), AuthorityContext({"compute"})
    )

    assert receipt.status == ReceiptStatus.FAILED
    assert receipt.execution.attempted is True
    assert receipt.execution.success is False
    assert receipt.execution.error == "boom"
    assert verify_receipt(receipt)


def test_receipt_mutation_is_detected():
    @capability("read", "Read", False, "read")
    def read(path: str) -> str:
        return path

    receipt = Gate(policy_for("read", "read")).execute_and_receipt(
        ProposedAction("read", {"path": "a.txt"}), AuthorityContext({"read"})
    )
    assert verify_receipt(receipt)

    receipt.required_authority = "admin"
    assert not verify_receipt(receipt)


def test_strands_hook_enforces_authority_and_emits_receipt():
    calls = []

    @tool
    @capability("send_payment", "Send payment", True, "finance.payment")
    def send_payment(amount: int) -> dict:
        calls.append(amount)
        return {"amount": amount}

    receipts = []
    agent = Agent(
        tools=[send_payment],
        hooks=create_doorman_hooks(
            policy_for("send_payment", "finance.payment", side_effect=True),
            AuthorityContext(),
            receipts=receipts,
        ),
        callback_handler=None,
    )
    result = agent.tool.send_payment(amount=25)

    assert calls == []
    assert result["status"] == "error"
    assert receipts[-1].decision == GateDecision.DENIED
    assert receipts[-1].execution.attempted is False
    assert verify_receipt(receipts[-1])


def test_strands_hook_records_success_and_failure():
    @tool
    @capability("work", "Work", False, "compute")
    def work(fail: bool) -> dict:
        if fail:
            raise RuntimeError("tool failed")
        return {"ok": True}

    receipts = []
    agent = Agent(
        tools=[work],
        hooks=create_doorman_hooks(
            policy_for("work", "compute"),
            AuthorityContext({"compute"}),
            receipts=receipts,
        ),
        callback_handler=None,
    )

    assert agent.tool.work(fail=False)["status"] == "success"
    assert agent.tool.work(fail=True)["status"] == "error"
    assert [receipt.status for receipt in receipts] == [ReceiptStatus.SUCCESS, ReceiptStatus.FAILED]
    assert all(verify_receipt(receipt) for receipt in receipts)


class OneToolModel(Model):
    """Deterministic model used to exercise the real Strands agent loop."""

    def update_config(self, **model_config: Any) -> None:
        return None

    def get_config(self) -> dict[str, Any]:
        return {"model_id": "doorman-test-model"}

    async def structured_output(self, output_model, prompt, system_prompt=None, **kwargs):
        raise NotImplementedError
        yield

    async def stream(self, messages, tool_specs=None, system_prompt=None, **kwargs):
        has_tool_result = any(
            "toolResult" in block
            for message in messages
            for block in message.get("content", [])
        )
        yield {"messageStart": {"role": "assistant"}}
        if not has_tool_result:
            yield {
                "contentBlockStart": {
                    "start": {"toolUse": {"name": "approve_invoice", "toolUseId": "approval-1"}},
                    "contentBlockIndex": 0,
                }
            }
            yield {
                "contentBlockDelta": {
                    "delta": {"toolUse": {"input": json.dumps({"invoice_id": "inv-1"})}},
                    "contentBlockIndex": 0,
                }
            }
            yield {"contentBlockStop": {"contentBlockIndex": 0}}
            yield {"messageStop": {"stopReason": "tool_use"}}
        else:
            yield {"contentBlockStart": {"start": {}, "contentBlockIndex": 0}}
            yield {
                "contentBlockDelta": {
                    "delta": {"text": "Workflow complete"},
                    "contentBlockIndex": 0,
                }
            }
            yield {"contentBlockStop": {"contentBlockIndex": 0}}
            yield {"messageStop": {"stopReason": "end_turn"}}
        yield {
            "metadata": {
                "usage": {"inputTokens": 1, "outputTokens": 1, "totalTokens": 2},
                "metrics": {"latencyMs": 1},
            }
        }


def test_strands_workflow_interrupts_and_resumes_after_human_decision():
    calls = []

    @tool
    @capability("approve_invoice", "Approve invoice", True, "invoice.approve", human_approval="ALWAYS")
    def approve_invoice(invoice_id: str) -> dict:
        calls.append(invoice_id)
        return {"approved": invoice_id}

    receipts = []
    agent = Agent(
        model=OneToolModel(),
        tools=[approve_invoice],
        hooks=create_doorman_hooks(
            policy_for("approve_invoice", "invoice.approve", side_effect=True, human_approval="ALWAYS"),
            AuthorityContext({"invoice.approve"}),
            receipts=receipts,
        ),
        callback_handler=None,
    )

    paused = agent("Approve invoice inv-1")
    assert paused.stop_reason == "interrupt"
    assert calls == []
    assert paused.interrupts[0].reason["capability"] == "approve_invoice"

    resumed = agent(
        [{"interruptResponse": {"interruptId": paused.interrupts[0].id, "response": "yes"}}]
    )
    assert resumed.stop_reason == "end_turn"
    assert calls == ["inv-1"]
    assert receipts[-1].decision == GateDecision.HUMAN_REQUIRED
    assert receipts[-1].status == ReceiptStatus.SUCCESS
    assert verify_receipt(receipts[-1])
