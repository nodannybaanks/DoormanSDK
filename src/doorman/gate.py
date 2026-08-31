import uuid
import time
import inspect
import threading
from datetime import datetime, timezone

from .capability import (
    CapabilityDefinition,
    ProposedAction,
    AuthorityContext,
    GateDecision,
    Evidence,
    EvidenceStatus,
    Receipt,
    ExecutionRecord,
    ReceiptStatus,
    get_capability,
)
from .policy import Policy
from .receipt import hash_value, seal_receipt


def _compare(value: object, value_num: float | None, op: str, expected: object) -> bool:
    if op == "eq":
        return value == expected
    if op == "ne":
        return value != expected
    if value_num is None:
        return False
    try:
        expected_num = float(expected)
    except (TypeError, ValueError):
        return False
    if op == "lt":
        return value_num < expected_num
    if op == "le":
        return value_num <= expected_num
    if op == "gt":
        return value_num > expected_num
    if op == "ge":
        return value_num >= expected_num
    return False


class Gate:
    def __init__(self, policy: Policy):
        self.policy = policy
        self._role_grants = {
            role: set(auths) for role, auths in policy.roles.items()
        }
        self._lock = threading.RLock()
        self._executed: dict[str, str] = {}

    def _resolve_authority(self, authority: AuthorityContext) -> AuthorityContext:
        if authority.roles:
            authority.resolve_roles(self._role_grants)
        return authority

    def evaluate(
        self,
        action: ProposedAction,
        authority: AuthorityContext,
        evidence: dict[str, Evidence] | None = None,
        elapsed_s: float | None = None,
    ) -> GateDecision:
        evidence = evidence if evidence is not None else {}
        self._resolve_authority(authority)

        cap = get_capability(action.capability_name)
        if not cap:
            return GateDecision.DENIED

        rule = self.policy.get_rule(action.capability_name)
        if not rule:
            return GateDecision.DENIED

        if not authority.has_authority(rule.required_authority):
            return GateDecision.DENIED

        if self._is_ambiguous(action, cap):
            return GateDecision.AMBIGUOUS

        for req in rule.evidence_requirements:
            if req not in evidence:
                return GateDecision.NEEDS_EVIDENCE
            item = evidence[req]
            if item.status != EvidenceStatus.DEMONSTRATED:
                return GateDecision.NEEDS_EVIDENCE
            if item.integrity_hash and not item.verify_integrity():
                return GateDecision.NEEDS_EVIDENCE

        if rule.human_approval == "ALWAYS":
            if self._timed_out(rule, elapsed_s):
                return GateDecision.TIMEOUT_DENIED
            return GateDecision.HUMAN_REQUIRED

        if rule.human_approval == "CONDITIONAL":
            if self._conditional_requires_human(action, rule, evidence):
                if self._timed_out(rule, elapsed_s):
                    return GateDecision.TIMEOUT_DENIED
                return GateDecision.HUMAN_REQUIRED

        if rule.auto_execute_when and not self._auto_execute_conditions(action, rule):
            return GateDecision.HUMAN_REQUIRED

        return GateDecision.AUTO_EXECUTE

    def evaluate_declarative(
        self,
        action: ProposedAction,
        authority: AuthorityContext,
        evidence: dict[str, Evidence] | None = None,
        elapsed_s: float | None = None,
    ) -> GateDecision:
        """Policy-only evaluation that does not depend on the Python registry.

        Used by the cross-language wire protocol, where the same capability may
        be registered in Rust/Swift rather than here. Ambiguity comes from the
        policy rule's declared ``required_arguments``.
        """
        evidence = evidence if evidence is not None else {}
        self._resolve_authority(authority)

        rule = self.policy.get_rule(action.capability_name)
        if not rule:
            return GateDecision.DENIED

        if not authority.has_authority(rule.required_authority):
            return GateDecision.DENIED

        if rule.required_arguments and self._missing_arguments(
            action.arguments, rule.required_arguments
        ):
            return GateDecision.AMBIGUOUS

        for req in rule.evidence_requirements:
            if req not in evidence:
                return GateDecision.NEEDS_EVIDENCE
            item = evidence[req]
            if item.status != EvidenceStatus.DEMONSTRATED:
                return GateDecision.NEEDS_EVIDENCE
            if item.integrity_hash and not item.verify_integrity():
                return GateDecision.NEEDS_EVIDENCE

        if rule.human_approval == "ALWAYS":
            if self._timed_out(rule, elapsed_s):
                return GateDecision.TIMEOUT_DENIED
            return GateDecision.HUMAN_REQUIRED

        if rule.human_approval == "CONDITIONAL":
            if self._conditional_requires_human(action, rule, evidence):
                if self._timed_out(rule, elapsed_s):
                    return GateDecision.TIMEOUT_DENIED
                return GateDecision.HUMAN_REQUIRED

        if rule.auto_execute_when and not self._auto_execute_conditions(action, rule):
            return GateDecision.HUMAN_REQUIRED

        return GateDecision.AUTO_EXECUTE

    def _conditional_requires_human(
        self,
        action: ProposedAction,
        rule: "PolicyRule",
        evidence: dict[str, Evidence],
    ) -> bool:
        for key, expected in rule.human_approval_when.items():
            if key.startswith("evidence."):
                item = evidence.get(key.removeprefix("evidence."))
                actual = item.value if item else None
            else:
                actual = action.arguments.get(key)
            if actual == expected:
                return True
        return False

    @staticmethod
    def _timed_out(rule: "PolicyRule", elapsed_s: float | None) -> bool:
        if elapsed_s is None or rule.human_approval_timeout is None:
            return False
        return elapsed_s >= rule.human_approval_timeout

    @staticmethod
    def _auto_execute_conditions(action: ProposedAction, rule: "PolicyRule") -> bool:
        for cond in rule.auto_execute_when:
            for field, ops in cond.items():
                value = action.arguments.get(field)
                if value is None:
                    return False
                try:
                    value_num = float(value)
                except (TypeError, ValueError):
                    value_num = None
                for op, expected in ops.items():
                    if not _compare(value, value_num, op, expected):
                        return False
        return True

    def _is_ambiguous(self, action: ProposedAction, cap: CapabilityDefinition) -> bool:
        rule = self.policy.get_rule(action.capability_name)
        if rule and rule.required_arguments:
            return self._missing_arguments(action.arguments, rule.required_arguments)
        if not cap.handler:
            return True
        signature = inspect.signature(cap.handler)
        required = [
            name
            for name, parameter in signature.parameters.items()
            if parameter.default is inspect.Parameter.empty
            and name not in ("self", "kwargs", "args")
        ]
        return self._missing_arguments(action.arguments, required)

    @staticmethod
    def _missing_arguments(arguments: dict, required: list[str]) -> bool:
        for name in required:
            value = arguments.get(name)
            if value is None or (isinstance(value, str) and not value.strip()):
                return True
        return False

    def execute_and_receipt(
        self,
        action: ProposedAction,
        authority: AuthorityContext,
        evidence: dict[str, Evidence] | None = None,
        human_decision: bool | None = None,
        idempotency_key: str | None = None,
    ) -> Receipt:
        start = time.perf_counter()
        self._resolve_authority(authority)
        decision = self.evaluate(action, authority, evidence)

        key = idempotency_key or action.caller_context.get("action_id") or ""
        receipt = Receipt(
            receipt_id=str(uuid.uuid4()),
            action_id=key or str(uuid.uuid4()),
            capability_name=action.capability_name,
            decision=decision,
            required_authority=self.policy.get_rule(action.capability_name).required_authority
            if self.policy.has_rule(action.capability_name)
            else "",
            authority_present=authority.has_authority(
                self.policy.get_rule(action.capability_name).required_authority
            )
            if self.policy.has_rule(action.capability_name)
            else False,
            evidence=list(evidence.values()) if evidence else [],
            timestamp=datetime.now(timezone.utc).isoformat(),
        )

        with self._lock:
            already = self._executed.get(key)
            if key and already and decision == GateDecision.AUTO_EXECUTE:
                receipt.status = ReceiptStatus.BLOCKED
                receipt.execution = ExecutionRecord(
                    attempted=False,
                    success=None,
                    error=f"duplicate action: key '{key}' already executed",
                    duration_ms=int((time.perf_counter() - start) * 1000),
                )
                return seal_receipt(receipt)

            if decision == GateDecision.HUMAN_REQUIRED:
                if human_decision is True:
                    return self._execute(receipt, action, start, key)
                if human_decision is False:
                    receipt.status = ReceiptStatus.BLOCKED
                    receipt.execution = ExecutionRecord(
                        attempted=False, success=None, error="human rejected", duration_ms=0
                    )
                    return seal_receipt(receipt)
                receipt.status = ReceiptStatus.HUMAN_PENDING
                receipt.execution = ExecutionRecord(
                    attempted=False, success=None, error="awaiting human decision", duration_ms=0
                )
                return seal_receipt(receipt)

            if decision != GateDecision.AUTO_EXECUTE:
                receipt.status = ReceiptStatus.BLOCKED
                receipt.execution = ExecutionRecord(
                    attempted=False,
                    success=None,
                    error=decision.value,
                    duration_ms=int((time.perf_counter() - start) * 1000),
                )
                return seal_receipt(receipt)

            return self._execute(receipt, action, start, key)

    def _execute(
        self,
        receipt: Receipt,
        action: ProposedAction,
        start: float,
        key: str | None = None,
    ) -> Receipt:

        cap = get_capability(action.capability_name)
        if not cap or not cap.handler:
            receipt.status = ReceiptStatus.FAILED
            receipt.execution = ExecutionRecord(
                attempted=True,
                success=False,
                error="capability handler not found",
                duration_ms=int((time.perf_counter() - start) * 1000),
            )
            return seal_receipt(receipt)

        try:
            result = cap.handler(**action.arguments)
            receipt.execution = ExecutionRecord(
                attempted=True,
                success=True,
                error=None,
                duration_ms=int((time.perf_counter() - start) * 1000),
            )
            receipt.result_hash = hash_value(result)
            receipt.status = ReceiptStatus.SUCCESS
            if key:
                with self._lock:
                    self._executed[key] = receipt.receipt_id
        except Exception as e:
            receipt.execution = ExecutionRecord(
                attempted=True,
                success=False,
                error=str(e),
                duration_ms=int((time.perf_counter() - start) * 1000),
            )
            receipt.status = ReceiptStatus.FAILED

        return seal_receipt(receipt)
