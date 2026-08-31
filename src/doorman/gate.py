import uuid
import time
import inspect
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


class Gate:
    def __init__(self, policy: Policy):
        self.policy = policy

    def evaluate(
        self,
        action: ProposedAction,
        authority: AuthorityContext,
        evidence: dict[str, Evidence] | None = None,
    ) -> GateDecision:
        evidence = evidence if evidence is not None else {}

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
            if evidence[req].status != EvidenceStatus.DEMONSTRATED:
                return GateDecision.NEEDS_EVIDENCE

        if rule.human_approval == "ALWAYS":
            return GateDecision.HUMAN_REQUIRED

        if rule.human_approval == "CONDITIONAL":
            if self._conditional_requires_human(action, rule, evidence):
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

    def _is_ambiguous(self, action: ProposedAction, cap: CapabilityDefinition) -> bool:
        if not cap.handler:
            return True
        signature = inspect.signature(cap.handler)
        for name, parameter in signature.parameters.items():
            if parameter.default is not inspect.Parameter.empty:
                continue
            if name not in action.arguments:
                return True
            value = action.arguments[name]
            if value is None or (isinstance(value, str) and not value.strip()):
                return True
        return False

    def execute_and_receipt(
        self,
        action: ProposedAction,
        authority: AuthorityContext,
        evidence: dict[str, Evidence] | None = None,
        human_decision: bool | None = None,
    ) -> Receipt:
        start = time.perf_counter()
        decision = self.evaluate(action, authority, evidence)

        receipt = Receipt(
            receipt_id=str(uuid.uuid4()),
            action_id=str(uuid.uuid4()),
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

        if decision == GateDecision.HUMAN_REQUIRED:
            if human_decision is True:
                return self._execute(receipt, action, start)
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

        return self._execute(receipt, action, start)

    def _execute(self, receipt: Receipt, action: ProposedAction, start: float) -> Receipt:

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
        except Exception as e:
            receipt.execution = ExecutionRecord(
                attempted=True,
                success=False,
                error=str(e),
                duration_ms=int((time.perf_counter() - start) * 1000),
            )
            receipt.status = ReceiptStatus.FAILED

        return seal_receipt(receipt)
