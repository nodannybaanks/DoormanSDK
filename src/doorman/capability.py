from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable
import functools


class HumanApprovalMode(Enum):
    NEVER = "NEVER"
    CONDITIONAL = "CONDITIONAL"
    ALWAYS = "ALWAYS"


class EvidenceStatus(Enum):
    DEMONSTRATED = "DEMONSTRATED"
    NOT_DEMONSTRATED = "NOT_DEMONSTRATED"
    INCONCLUSIVE = "INCONCLUSIVE"


class GateDecision(Enum):
    AUTO_EXECUTE = "AUTO_EXECUTE"
    HUMAN_REQUIRED = "HUMAN_REQUIRED"
    DENIED = "DENIED"
    NEEDS_EVIDENCE = "NEEDS_EVIDENCE"
    AMBIGUOUS = "AMBIGUOUS"
    TIMEOUT_DENIED = "TIMEOUT_DENIED"


class ReceiptStatus(Enum):
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    BLOCKED = "BLOCKED"
    HUMAN_PENDING = "HUMAN_PENDING"


@dataclass
class CapabilityDefinition:
    name: str
    description: str
    side_effect: bool
    required_authority: str
    evidence_requirements: list[str] = field(default_factory=list)
    human_approval: HumanApprovalMode = HumanApprovalMode.NEVER
    handler: Callable | None = None


@dataclass
class Evidence:
    key: str
    value: Any
    status: EvidenceStatus
    source: str
    kind: str = "generic"
    integrity_hash: str = ""

    def seal(self) -> "Evidence":
        from .receipt import hash_value

        self.integrity_hash = hash_value(
            {
                "key": self.key,
                "value": self.value,
                "status": self.status.value,
                "source": self.source,
                "kind": self.kind,
            }
        )
        return self

    def verify_integrity(self) -> bool:
        from .receipt import hash_value

        if not self.integrity_hash:
            return False
        expected = hash_value(
            {
                "key": self.key,
                "value": self.value,
                "status": self.status.value,
                "source": self.source,
                "kind": self.kind,
            }
        )
        return self.integrity_hash == expected


@dataclass
class ProposedAction:
    capability_name: str
    arguments: dict[str, Any]
    caller_context: dict[str, Any] = field(default_factory=dict)


@dataclass
class AuthorityContext:
    grants: set[str] = field(default_factory=set)
    roles: set[str] = field(default_factory=set)
    role_grants: set[str] = field(default_factory=set)

    def has_authority(self, authority: str) -> bool:
        return authority in self.grants or authority in self.role_grants

    def resolve_roles(self, role_grants: dict[str, set[str]]) -> "AuthorityContext":
        """Set the authorities each role grants, then return self."""
        resolved: set[str] = set()
        for role in self.roles:
            resolved.update(role_grants.get(role, ()))
        self.role_grants = resolved
        return self


@dataclass
class ExecutionRecord:
    attempted: bool
    success: bool | None
    error: str | None
    duration_ms: int


@dataclass
class Receipt:
    receipt_version: str = "1"
    receipt_id: str = ""
    action_id: str = ""
    capability_name: str = ""
    decision: GateDecision = GateDecision.DENIED
    required_authority: str = ""
    authority_present: bool = False
    evidence: list[Evidence] = field(default_factory=list)
    execution: ExecutionRecord | None = None
    result_hash: str | None = None
    timestamp: str = ""
    status: ReceiptStatus = ReceiptStatus.BLOCKED
    prev_receipt_hash: str = ""
    integrity_hash: str = ""


_capability_registry: dict[str, CapabilityDefinition] = {}


def capability(
    name: str,
    description: str,
    side_effect: bool,
    required_authority: str,
    evidence_requirements: list[str] | None = None,
    human_approval: HumanApprovalMode | str = HumanApprovalMode.NEVER,
) -> Callable:
    def decorator(func: Callable) -> Callable:
        approval_mode = (
            human_approval
            if isinstance(human_approval, HumanApprovalMode)
            else HumanApprovalMode(human_approval.upper())
        )
        cap = CapabilityDefinition(
            name=name,
            description=description,
            side_effect=side_effect,
            required_authority=required_authority,
            evidence_requirements=evidence_requirements or [],
            human_approval=approval_mode,
            handler=func,
        )
        _capability_registry[name] = cap

        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            return func(*args, **kwargs)

        wrapper._doorman_capability = cap
        return wrapper

    return decorator


def get_capability(name: str) -> CapabilityDefinition | None:
    return _capability_registry.get(name)


def list_capabilities() -> list[CapabilityDefinition]:
    return list(_capability_registry.values())


def clear_registry() -> None:
    _capability_registry.clear()
