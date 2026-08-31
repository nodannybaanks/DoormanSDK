from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import yaml

from .policy_schema import validate_policy


class PolicyValidationError(ValueError):
    """Raised when a policy document is structurally invalid."""


@dataclass
class PolicyRule:
    capability_name: str
    required_authority: str
    side_effect: bool
    human_approval: str = "NEVER"
    evidence_requirements: list[str] = field(default_factory=list)
    human_approval_when: dict[str, Any] = field(default_factory=dict)
    required_arguments: list[str] = field(default_factory=list)
    human_approval_timeout: float | None = None
    auto_execute_when: list[dict[str, dict[str, Any]]] = field(default_factory=list)


@dataclass
class Policy:
    """An allowlist of capability rules. Anything not listed is DENIED."""

    rules: dict[str, PolicyRule] = field(default_factory=dict)
    roles: dict[str, list[str]] = field(default_factory=dict)
    default_deny: bool = True

    @staticmethod
    def _build(
        data: dict[str, Any],
        validate: bool,
        strict: bool,
    ) -> "Policy":
        if validate:
            problems = validate_policy(data)
            if problems:
                msg = "; ".join(problems)
                if strict:
                    raise PolicyValidationError(msg)
        policy = cls = Policy
        policy = cls(
            roles=dict(data.get("roles", {}) or {}),
            default_deny=bool(data.get("default_deny", True)),
        )
        for name, rule_data in (data.get("capabilities", {}) or {}).items():
            policy.rules[name] = PolicyRule(
                capability_name=name,
                required_authority=rule_data.get("required_authority", ""),
                side_effect=bool(rule_data.get("side_effect", False)),
                human_approval=str(rule_data.get("human_approval", "NEVER")).upper(),
                evidence_requirements=list(rule_data.get("evidence_requirements", []) or []),
                human_approval_when=dict(rule_data.get("human_approval_when", {}) or {}),
                required_arguments=list(rule_data.get("required_arguments", []) or []),
                human_approval_timeout=rule_data.get("human_approval_timeout"),
                auto_execute_when=list(rule_data.get("auto_execute_when", []) or []),
            )
        return policy

    @classmethod
    def from_yaml(cls, yaml_str: str, *, validate: bool = True, strict: bool = True) -> "Policy":
        data = yaml.safe_load(yaml_str) or {}
        return cls._build(data, validate=validate, strict=strict)

    @classmethod
    def from_dict(cls, data: dict[str, Any], *, validate: bool = True, strict: bool = True) -> "Policy":
        return cls._build(data, validate=validate, strict=strict)

    def get_rule(self, capability_name: str) -> PolicyRule | None:
        return self.rules.get(capability_name)

    def has_rule(self, capability_name: str) -> bool:
        return capability_name in self.rules

    def grants_for(self, roles: set[str]) -> set[str]:
        """Expand a set of role names into the authorities they grant."""
        granted: set[str] = set()
        for role in roles:
            granted.update(self.roles.get(role, []))
        return granted