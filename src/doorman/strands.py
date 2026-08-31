import time
import uuid
from datetime import datetime, timezone
from typing import Any, Callable
from dataclasses import dataclass, field

from strands.hooks import HookProvider, HookRegistry, BeforeToolCallEvent, AfterToolCallEvent
from strands.types.tools import ToolUse

from .capability import (
    CapabilityDefinition,
    ProposedAction,
    AuthorityContext,
    GateDecision,
    Evidence,
    EvidenceStatus,
    Receipt,
    ReceiptStatus,
    ExecutionRecord,
    get_capability,
)
from .gate import Gate
from .policy import Policy
from .receipt import hash_value, seal_receipt


@dataclass
class DoormanConfig:
    policy: Policy
    authority: AuthorityContext
    evidence_store: dict[str, Evidence] = field(default_factory=dict)
    human_input_handler: Callable[[str, dict[str, Any]], bool] | None = None
    receipts: list[Receipt] = field(default_factory=list)
    fail_closed: bool = True


class DoormanHookProvider(HookProvider):
    def __init__(self, config: DoormanConfig):
        self.config = config
        self.gate = Gate(config.policy)
        self._pending: dict[str, tuple[ProposedAction, GateDecision, float]] = {}

    def register_hooks(self, registry: HookRegistry) -> None:
        registry.add_callback(BeforeToolCallEvent, self.on_before_tool_call, order=0)
        registry.add_callback(AfterToolCallEvent, self.on_after_tool_call, order=0)

    def on_before_tool_call(self, event: BeforeToolCallEvent) -> None:
        tool_use: ToolUse = event.tool_use
        tool_name = tool_use.get("name", "")

        cap = get_capability(tool_name)
        if not cap:
            if self.config.fail_closed:
                event.cancel_tool = "DENIED: tool is not a registered Doorman capability"
                self.config.receipts.append(self._blocked_receipt(tool_name, GateDecision.DENIED, "unregistered capability"))
            return

        action = ProposedAction(
            capability_name=tool_name,
            arguments=tool_use.get("input", {}),
            caller_context={"tool_use_id": tool_use.get("toolUseId", "")},
        )

        decision = self.gate.evaluate(action, self.config.authority, self.config.evidence_store)
        tool_use_id = tool_use.get("toolUseId", str(uuid.uuid4()))

        if decision == GateDecision.AUTO_EXECUTE:
            self._pending[tool_use_id] = (action, decision, time.perf_counter())
            return

        if decision == GateDecision.HUMAN_REQUIRED:
            if self.config.human_input_handler:
                approved = self.config.human_input_handler(tool_name, action.arguments)
            else:
                response = event.interrupt(
                    "doorman.approval",
                    reason={
                        "capability": tool_name,
                        "arguments": action.arguments,
                        "required_authority": cap.required_authority,
                    },
                )
                approved = response is True or (
                    isinstance(response, str) and response.lower() in {"y", "yes", "approve", "approved"}
                )
            if approved:
                self._pending[tool_use_id] = (action, decision, time.perf_counter())
                return
            event.cancel_tool = f"HUMAN_REQUIRED: human rejected {tool_name}"
            self.config.receipts.append(self._blocked_receipt(tool_name, decision, "human rejected"))
            return

        event.cancel_tool = f"{decision.value}: {self._decision_reason(decision, tool_name)}"
        self.config.receipts.append(
            self._blocked_receipt(tool_name, decision, self._decision_reason(decision, tool_name))
        )

    def on_after_tool_call(self, event: AfterToolCallEvent) -> None:
        tool_use_id = event.tool_use.get("toolUseId", "")
        pending = self._pending.pop(tool_use_id, None)
        if pending is None:
            return
        action, decision, started = pending
        rule = self.config.policy.get_rule(action.capability_name)
        success = event.exception is None and event.result.get("status") == "success"
        receipt = Receipt(
            receipt_id=str(uuid.uuid4()),
            action_id=tool_use_id or str(uuid.uuid4()),
            capability_name=action.capability_name,
            decision=decision,
            required_authority=rule.required_authority if rule else "",
            authority_present=bool(rule and self.config.authority.has_authority(rule.required_authority)),
            evidence=list(self.config.evidence_store.values()),
            execution=ExecutionRecord(
                attempted=True,
                success=success,
                error=str(event.exception) if event.exception else (None if success else "tool returned error"),
                duration_ms=int((time.perf_counter() - started) * 1000),
            ),
            result_hash=hash_value(event.result),
            timestamp=datetime.now(timezone.utc).isoformat(),
            status=ReceiptStatus.SUCCESS if success else ReceiptStatus.FAILED,
        )
        self.config.receipts.append(seal_receipt(receipt))

    def _blocked_receipt(self, tool_name: str, decision: GateDecision, reason: str) -> Receipt:
        rule = self.config.policy.get_rule(tool_name)
        receipt = Receipt(
            receipt_id=str(uuid.uuid4()),
            action_id=str(uuid.uuid4()),
            capability_name=tool_name,
            decision=decision,
            required_authority=rule.required_authority if rule else "",
            authority_present=bool(rule and self.config.authority.has_authority(rule.required_authority)),
            evidence=list(self.config.evidence_store.values()),
            execution=ExecutionRecord(attempted=False, success=None, error=reason, duration_ms=0),
            timestamp=datetime.now(timezone.utc).isoformat(),
            status=ReceiptStatus.BLOCKED,
        )
        return seal_receipt(receipt)

    def _decision_reason(self, decision: GateDecision, tool_name: str) -> str:
        reasons = {
            GateDecision.DENIED: "insufficient authority",
            GateDecision.NEEDS_EVIDENCE: "missing required evidence",
            GateDecision.AMBIGUOUS: "ambiguous parameters",
        }
        return reasons.get(decision, decision.value)


def create_doorman_hooks(
    policy: Policy,
    authority: AuthorityContext,
    evidence_store: dict[str, Evidence] | None = None,
    human_input_handler: Callable[[str, dict[str, Any]], bool] | None = None,
    receipts: list[Receipt] | None = None,
    fail_closed: bool = True,
) -> list[HookProvider]:
    config = DoormanConfig(
        policy=policy,
        authority=authority,
        evidence_store=evidence_store if evidence_store is not None else {},
        human_input_handler=human_input_handler,
        receipts=receipts if receipts is not None else [],
        fail_closed=fail_closed,
    )
    return [DoormanHookProvider(config)]
