"""Wire-protocol handler for the Doorman cross-language gate.

Implements the engine contract (Engine != Host != Bridge): ONE JSON line in on
stdin, ONE JSON line out on stdout. This module is capability-agnostic: the
decision depends only on the policy, authority, evidence and action, so the
exact same request produces the exact same decision in Python, Rust and Swift.
"""
from __future__ import annotations

import sys
from typing import Any

from .capability import (
    ProposedAction,
    AuthorityContext,
    GateDecision,
    Evidence,
    EvidenceStatus,
    Receipt,
    ReceiptStatus,
    ExecutionRecord,
    list_capabilities,
)
from .policy import Policy
from .gate import Gate
from .receipt import hash_value, seal_receipt

PROTOCOL = "doorman.protocol/1"
OPERATIONS = ["gate.evaluate", "registry.discover", "receipt.verify", "canonical.hash"]


def build_policy(request_policy: dict[str, Any] | None) -> Policy:
    return Policy.from_dict(request_policy or {"capabilities": {}}, strict=False)


def build_authority(
    authority: list[str] | None,
    roles: list[str] | None,
    policy: Policy,
) -> AuthorityContext:
    ctx = AuthorityContext(
        grants=set(authority or []),
        roles=set(roles or []),
    )
    if ctx.roles:
        ctx.resolve_roles({role: set(a) for role, a in policy.roles.items()})
    return ctx


def build_evidence(wire_evidence: dict[str, Any] | None) -> dict[str, Evidence]:
    out: dict[str, Evidence] = {}
    for key, item in (wire_evidence or {}).items():
        status = str(item.get("status", "DEMONSTRATED")).upper()
        try:
            status_enum = EvidenceStatus(status)
        except ValueError:
            status_enum = EvidenceStatus.NOT_DEMONSTRATED
        ev = Evidence(
            key=key,
            value=item.get("value"),
            status=status_enum,
            source=item.get("source", ""),
            kind=item.get("kind", "generic"),
            integrity_hash=item.get("hash", ""),
        )
        out[key] = ev
    return out


def evaluate_wire(
    request: dict[str, Any],
) -> dict[str, Any]:
    policy = build_policy(request.get("policy"))
    gate = Gate(policy)
    authority = build_authority(
        request.get("authority"),
        request.get("roles"),
        policy,
    )
    evidence = build_evidence(request.get("evidence"))
    action = ProposedAction(
        capability_name=request.get("capability_name", ""),
        arguments=request.get("arguments", {}),
        caller_context=request.get("caller_context", {}) or {},
    )
    decision = gate.evaluate_declarative(
        action, authority, evidence, elapsed_s=request.get("elapsed_s")
    )
    rule = policy.get_rule(action.capability_name)

    action_out = "execute" if decision == GateDecision.AUTO_EXECUTE else "blocked"
    return {
        "protocol": PROTOCOL,
        "runtime": "python",
        "status": "OK",
        "law_result": "PASS",
        "decision": decision.value,
        "action": action_out,
        "policy_rule": {
            "capability_name": action.capability_name,
            "required_authority": rule.required_authority if rule else "",
            "side_effect": rule.side_effect if rule else False,
        },
        "echo": {
            "operation": "gate.evaluate",
            "capability_name": action.capability_name,
        },
    }


def registry_discover() -> dict[str, Any]:
    return {
        "protocol": PROTOCOL,
        "runtime": "python",
        "status": "OK",
        "law_result": "PASS",
        "action": "registry",
        "operations": OPERATIONS,
        "capabilities": [cap.name for cap in list_capabilities()],
    }


def verify_wire(request: dict[str, Any]) -> dict[str, Any]:
    from .receipt import verify_receipt_chain

    genesis = request.get("genesis")
    if request.get("receipts") is not None:
        items = request.get("receipts") or []
        try:
            receipts = [_receipt_from_dict(item) for item in items]
        except Exception:
            return _verify_fail("malformed receipt chain")
        valid = verify_receipt_chain(receipts, genesis=genesis)
        return _verify_result(valid)

    payload = request.get("receipt") or {}
    try:
        receipt = _receipt_from_dict(payload)
    except Exception:
        return _verify_fail("malformed receipt")
    valid = _verify_receipt_dict(receipt)
    return _verify_result(valid)


def _verify_result(valid: bool) -> dict[str, Any]:
    return {
        "protocol": PROTOCOL,
        "runtime": "python",
        "status": "OK" if valid else "DENY",
        "law_result": "PASS" if valid else "FAIL",
        "action": "verify",
        "valid": valid,
        "echo": {"operation": "receipt.verify"},
    }


def _verify_fail(message: str) -> dict[str, Any]:
    return {
        "protocol": PROTOCOL,
        "runtime": "python",
        "status": "FAIL",
        "law_result": "FAIL",
        "action": "verify",
        "valid": False,
        "message": message,
        "echo": {"operation": "receipt.verify"},
    }


def _receipt_from_dict(data: dict[str, Any]) -> Receipt:
    from .capability import GateDecision, EvidenceStatus

    status_map = {
        "SUCCESS": ReceiptStatus.SUCCESS,
        "FAILED": ReceiptStatus.FAILED,
        "BLOCKED": ReceiptStatus.BLOCKED,
        "HUMAN_PENDING": ReceiptStatus.HUMAN_PENDING,
    }
    exec_data = data.get("execution")
    return Receipt(
        receipt_version=str(data.get("receipt_version", "1")),
        receipt_id=data.get("receipt_id", ""),
        action_id=data.get("action_id", ""),
        capability_name=data.get("capability_name", ""),
        decision=GateDecision(data.get("decision", "DENIED")),
        required_authority=data.get("required_authority", ""),
        authority_present=bool(data.get("authority_present", False)),
        evidence=[
            Evidence(
                key=e.get("key", ""),
                value=e.get("value"),
                status=EvidenceStatus(e.get("status", "NOT_DEMONSTRATED")),
                source=e.get("source", ""),
                kind=e.get("kind", "generic"),
                integrity_hash=e.get("integrity_hash", ""),
            )
            for e in data.get("evidence", [])
        ],
        execution=ExecutionRecord(
            attempted=bool(exec_data.get("attempted", False)) if exec_data else False,
            success=exec_data.get("success") if exec_data else None,
            error=exec_data.get("error") if exec_data else None,
            duration_ms=int(exec_data.get("duration_ms", 0)) if exec_data else 0,
        )
        if exec_data
        else None,
        result_hash=data.get("result_hash"),
        timestamp=data.get("timestamp", ""),
        status=status_map.get(data.get("status", ""), ReceiptStatus.BLOCKED),
        prev_receipt_hash=data.get("prev_receipt_hash", ""),
        integrity_hash=data.get("integrity_hash", ""),
    )


def _verify_receipt_dict(receipt: Receipt) -> bool:
    if not receipt.integrity_hash:
        return False
    expected = hash_value(
        {
            "receipt_version": receipt.receipt_version,
            "receipt_id": receipt.receipt_id,
            "action_id": receipt.action_id,
            "capability_name": receipt.capability_name,
            "decision": receipt.decision.value,
            "required_authority": receipt.required_authority,
            "authority_present": receipt.authority_present,
            "evidence": [
                {
                    "key": e.key,
                    "value": e.value,
                    "status": e.status.value,
                    "source": e.source,
                    "kind": e.kind,
                    "integrity_hash": e.integrity_hash,
                }
                for e in receipt.evidence
            ],
            "execution": None
            if receipt.execution is None
            else {
                "attempted": receipt.execution.attempted,
                "success": receipt.execution.success,
                "error": receipt.execution.error,
                "duration_ms": receipt.execution.duration_ms,
            },
            "result_hash": receipt.result_hash,
            "timestamp": receipt.timestamp,
            "status": receipt.status.value,
            "prev_receipt_hash": receipt.prev_receipt_hash,
        }
    )
    return receipt.integrity_hash == expected


def handle_request(request: dict[str, Any]) -> dict[str, Any]:
    operation = request.get("operation", "gate.evaluate")
    if operation == "registry.discover":
        return registry_discover()
    if operation == "receipt.verify":
        return verify_wire(request)
    if operation == "canonical.hash":
        return hash_wire(request)
    return evaluate_wire(request)


def hash_wire(request: dict[str, Any]) -> dict[str, Any]:
    from .receipt import canonical_json

    value = request.get("value")
    return {
        "protocol": PROTOCOL,
        "runtime": "python",
        "status": "OK",
        "law_result": "PASS",
        "action": "hash",
        "hash": hash_value(value),
        "canonical": canonical_json(value),
        "echo": {"operation": "canonical.hash"},
    }


def run_stdin() -> int:
    """Read one JSON line on stdin and write one JSON line on stdout."""
    import json

    data = sys.stdin.read().strip()
    if not data:
        print(json.dumps({
            "protocol": PROTOCOL,
            "runtime": "python",
            "status": "FAIL",
            "law_result": "FAIL",
            "action": "error",
            "message": "empty stdin",
        }))
        return 1
    try:
        request = json.loads(data)
    except json.JSONDecodeError as e:
        print(json.dumps({
            "protocol": PROTOCOL,
            "runtime": "python",
            "status": "FAIL",
            "law_result": "FAIL",
            "action": "error",
            "message": f"invalid JSON: {e}",
        }))
        return 1
    response = handle_request(request)
    print(json.dumps(response, sort_keys=True))
    return 0