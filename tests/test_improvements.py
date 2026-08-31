import json

import pytest

from doorman import (
    AuthorityContext,
    Evidence,
    EvidenceStatus,
    Gate,
    GateDecision,
    Policy,
    PolicyValidationError,
    ProposedAction,
    ReceiptStatus,
    build_ledger,
    capability,
    clear_registry,
    handle_request,
    verify_receipt,
    verify_receipt_chain,
    validate_policy,
)


@pytest.fixture(autouse=True)
def isolated():
    clear_registry()
    yield
    clear_registry()


# ---------------------------------------------------------------------------
# Policy schema + default-deny
# ---------------------------------------------------------------------------

def test_valid_policy_has_no_errors():
    assert validate_policy({
        "default_deny": True,
        "capabilities": {
            "send": {"required_authority": "msg.send", "side_effect": True},
        },
    }) == []


def test_invalid_policy_reports_problems():
    problems = validate_policy({
        "capabilities": {
            "send": {"side_effect": "yes"},  # missing authority, bad side_effect
        },
    })
    assert any("required_authority" in p for p in problems)
    assert any("side_effect" in p for p in problems)


def test_strict_policy_load_raises():
    with pytest.raises(PolicyValidationError):
        Policy.from_dict({"capabilities": {"x": {}}}, strict=True)


def test_unknown_capability_is_denied_by_default():
    @capability("known", "desc", False, "compute")
    def known(x: int) -> int:
        return x

    gate = Gate(Policy.from_dict({
        "capabilities": {"known": {"required_authority": "compute"}},
    }))
    assert gate.evaluate(ProposedAction("known", {"x": 1}), AuthorityContext({"compute"})) == GateDecision.AUTO_EXECUTE
    # not listed -> no rule -> DENIED
    assert gate.evaluate(ProposedAction("other", {}), AuthorityContext({"compute"})) == GateDecision.DENIED


# ---------------------------------------------------------------------------
# Roles
# ---------------------------------------------------------------------------

def test_role_grants_authority():
    policy = Policy.from_dict({
        "roles": {"finance": ["finance.payment"]},
        "capabilities": {"pay": {"required_authority": "finance.payment", "side_effect": True}},
    })
    authority = AuthorityContext(roles={"finance"})
    @capability("pay", "desc", True, "finance.payment")
    def pay(amount: int) -> int:
        return amount

    gate = Gate(policy)
    # roles are resolved on evaluation, granting the authority
    assert gate.evaluate(ProposedAction("pay", {"amount": 1}), authority) == GateDecision.AUTO_EXECUTE
    assert authority.has_authority("finance.payment")


# ---------------------------------------------------------------------------
# Evidence integrity
# ---------------------------------------------------------------------------

def test_evidence_integrity_hash_is_checked():
    @capability("approve", "desc", True, "invoice.approve")
    def approve(invoice_id: str) -> str:
        return invoice_id

    policy = Policy.from_dict({
        "capabilities": {"approve": {
            "required_authority": "invoice.approve",
            "side_effect": True,
            "evidence_requirements": ["validated"],
        }},
    })
    gate = Gate(policy)
    authority = AuthorityContext({"invoice.approve"})

    good = Evidence("validated", {"amount": 100}, EvidenceStatus.DEMONSTRATED, "parsed").seal()
    assert gate.evaluate(ProposedAction("approve", {"invoice_id": "1"}), authority, {"validated": good}) == GateDecision.AUTO_EXECUTE

    # tamper the value -> integrity fails -> NEEDS_EVIDENCE
    good.value = {"amount": 999}
    assert gate.evaluate(ProposedAction("approve", {"invoice_id": "1"}), authority, {"validated": good}) == GateDecision.NEEDS_EVIDENCE


# ---------------------------------------------------------------------------
# Ledger (chained receipts)
# ---------------------------------------------------------------------------

def test_build_ledger_chains_and_verifies():
    @capability("add", "desc", False, "compute")
    def add(a: int, b: int) -> int:
        return a + b

    gate = Gate(Policy.from_dict({"capabilities": {"add": {"required_authority": "compute"}}}))
    r1 = gate.execute_and_receipt(ProposedAction("add", {"a": 1, "b": 2}), AuthorityContext({"compute"}), idempotency_key="op-1")
    r2 = gate.execute_and_receipt(ProposedAction("add", {"a": 3, "b": 4}), AuthorityContext({"compute"}), idempotency_key="op-2")

    ledger = build_ledger([r1, r2])
    assert verify_receipt_chain(ledger)
    assert ledger[1].prev_receipt_hash == ledger[0].integrity_hash
    assert ledger[0].prev_receipt_hash == ""


def test_chain_breaks_on_reorder():
    @capability("add", "desc", False, "compute")
    def add(a: int, b: int) -> int:
        return a + b

    gate = Gate(Policy.from_dict({"capabilities": {"add": {"required_authority": "compute"}}}))
    r1 = gate.execute_and_receipt(ProposedAction("add", {"a": 1, "b": 2}), AuthorityContext({"compute"}))
    r2 = gate.execute_and_receipt(ProposedAction("add", {"a": 3, "b": 4}), AuthorityContext({"compute"}))
    ledger = build_ledger([r1, r2])
    assert not verify_receipt_chain(list(reversed(ledger)))


# ---------------------------------------------------------------------------
# Idempotency
# ---------------------------------------------------------------------------

def test_idempotent_action_does_not_re_execute():
    calls = []

    @capability("charge", "desc", True, "finance.charge")
    def charge(amount: int) -> int:
        calls.append(amount)
        return amount

    gate = Gate(Policy.from_dict({"capabilities": {"charge": {"required_authority": "finance.charge", "side_effect": True}}}))
    first = gate.execute_and_receipt(
        ProposedAction("charge", {"amount": 10}, {"action_id": "charge-1"}),
        AuthorityContext({"finance.charge"}),
    )
    second = gate.execute_and_receipt(
        ProposedAction("charge", {"amount": 10}, {"action_id": "charge-1"}),
        AuthorityContext({"finance.charge"}),
    )

    assert first.status == ReceiptStatus.SUCCESS
    assert second.status == ReceiptStatus.BLOCKED
    assert second.execution.error == "duplicate action: key 'charge-1' already executed"
    assert calls == [10]


# ---------------------------------------------------------------------------
# Wire protocol
# ---------------------------------------------------------------------------

def test_wire_gate_evaluate_declarative():
    request = {
        "operation": "gate.evaluate",
        "policy": {"capabilities": {"pay": {"required_authority": "finance.payment", "side_effect": True}}},
        "capability_name": "pay",
        "arguments": {"amount": 100},
        "authority": [],
    }
    response = handle_request(request)
    assert response["status"] == "OK"
    assert response["decision"] == "DENIED"  # no authority


def test_wire_gate_evaluate_auto_execute():
    request = {
        "operation": "gate.evaluate",
        "policy": {"capabilities": {"add": {"required_authority": "compute"}}},
        "capability_name": "add",
        "arguments": {"a": 1, "b": 2},
        "authority": ["compute"],
    }
    response = handle_request(request)
    assert response["decision"] == "AUTO_EXECUTE"
    assert response["action"] == "execute"


def test_wire_gate_evaluate_ambiguous_via_required_arguments():
    request = {
        "operation": "gate.evaluate",
        "policy": {"capabilities": {"send": {
            "required_authority": "msg.send",
            "required_arguments": ["recipient", "body"],
        }}},
        "capability_name": "send",
        "arguments": {"recipient": "", "body": "hi"},
        "authority": ["msg.send"],
    }
    response = handle_request(request)
    assert response["decision"] == "AMBIGUOUS"


def test_wire_receipt_verify():
    @capability("add", "desc", False, "compute")
    def add(a: int, b: int) -> int:
        return a + b

    gate = Gate(Policy.from_dict({"capabilities": {"add": {"required_authority": "compute"}}}))
    r = gate.execute_and_receipt(ProposedAction("add", {"a": 1, "b": 2}), AuthorityContext({"compute"}))
    payload = json.loads(json.dumps({
        "receipt_version": r.receipt_version, "receipt_id": r.receipt_id,
        "action_id": r.action_id, "capability_name": r.capability_name,
        "decision": r.decision.value, "required_authority": r.required_authority,
        "authority_present": r.authority_present,
        "evidence": [{"key": e.key, "value": e.value, "status": e.status.value,
                      "source": e.source, "kind": e.kind, "integrity_hash": e.integrity_hash}
                     for e in r.evidence],
        "execution": {"attempted": r.execution.attempted, "success": r.execution.success,
                      "error": r.execution.error, "duration_ms": r.execution.duration_ms},
        "result_hash": r.result_hash, "timestamp": r.timestamp, "status": r.status.value,
        "prev_receipt_hash": r.prev_receipt_hash, "integrity_hash": r.integrity_hash,
    }))
    assert handle_request({"operation": "receipt.verify", "receipt": payload})["valid"] is True


# ---------------------------------------------------------------------------
# Timeout -> TIMEOUT_DENIED
# ---------------------------------------------------------------------------

def test_human_timeout_denies():
    policy = Policy.from_dict({"capabilities": {"approve": {
        "required_authority": "invoice.approve", "side_effect": True,
        "human_approval": "ALWAYS", "human_approval_timeout": 3600,
    }}})
    gate = Gate(policy)
    authority = AuthorityContext({"invoice.approve"})
    action = ProposedAction("approve", {"invoice_id": "1"})

    assert gate.evaluate_declarative(action, authority, elapsed_s=60) == GateDecision.HUMAN_REQUIRED
    assert gate.evaluate_declarative(action, authority, elapsed_s=3600) == GateDecision.TIMEOUT_DENIED
    assert gate.evaluate_declarative(action, authority, elapsed_s=7200) == GateDecision.TIMEOUT_DENIED


# ---------------------------------------------------------------------------
# Dynamic conditions (auto_execute_when)
# ---------------------------------------------------------------------------

def test_auto_execute_when_uses_argument_conditions():
    policy = Policy.from_dict({"capabilities": {"pay": {
        "required_authority": "finance.payment", "side_effect": True,
        "auto_execute_when": [{"amount": {"lt": 500}}],
    }}})
    gate = Gate(policy)
    authority = AuthorityContext({"finance.payment"})

    assert gate.evaluate_declarative(ProposedAction("pay", {"amount": 100}), authority) == GateDecision.AUTO_EXECUTE
    assert gate.evaluate_declarative(ProposedAction("pay", {"amount": 500}), authority) == GateDecision.HUMAN_REQUIRED
    assert gate.evaluate_declarative(ProposedAction("pay", {"amount": 999}), authority) == GateDecision.HUMAN_REQUIRED


# ---------------------------------------------------------------------------
# Ledger replay anchoring (genesis)
# ---------------------------------------------------------------------------

def test_ledger_genesis_anchor_detects_replay():
    @capability("add", "desc", False, "compute")
    def add(a: int, b: int) -> int:
        return a + b

    gate = Gate(Policy.from_dict({"capabilities": {"add": {"required_authority": "compute"}}}))
    r1 = gate.execute_and_receipt(ProposedAction("add", {"a": 1, "b": 2}), AuthorityContext({"compute"}))
    r2 = gate.execute_and_receipt(ProposedAction("add", {"a": 3, "b": 4}), AuthorityContext({"compute"}))

    genesis = "agent-session-abc123"
    ledger = build_ledger([r1, r2], genesis=genesis)
    assert ledger[0].prev_receipt_hash == genesis
    assert verify_receipt_chain(ledger, genesis=genesis)

    # wrong genesis -> the same chain replayed with a different anchor fails
    assert not verify_receipt_chain(ledger, genesis="other-session")