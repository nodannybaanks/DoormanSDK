from dataclasses import dataclass, field
from typing import Any
import yaml


@dataclass
class PolicyRule:
    capability_name: str
    required_authority: str
    side_effect: bool
    human_approval: str = "NEVER"
    evidence_requirements: list[str] = field(default_factory=list)
    human_approval_when: dict[str, Any] = field(default_factory=dict)


@dataclass
class Policy:
    rules: dict[str, PolicyRule] = field(default_factory=dict)

    @classmethod
    def from_yaml(cls, yaml_str: str) -> "Policy":
        data = yaml.safe_load(yaml_str)
        policy = cls()
        if not data or "capabilities" not in data:
            return policy
        for name, rule_data in data["capabilities"].items():
            policy.rules[name] = PolicyRule(
                capability_name=name,
                required_authority=rule_data.get("required_authority", ""),
                side_effect=rule_data.get("side_effect", False),
                human_approval=str(rule_data.get("human_approval", "NEVER")).upper(),
                evidence_requirements=rule_data.get("evidence_requirements", []),
                human_approval_when=rule_data.get("human_approval_when", {}),
            )
        return policy

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Policy":
        policy = cls()
        for name, rule_data in data.get("capabilities", {}).items():
            policy.rules[name] = PolicyRule(
                capability_name=name,
                required_authority=rule_data.get("required_authority", ""),
                side_effect=rule_data.get("side_effect", False),
                human_approval=str(rule_data.get("human_approval", "NEVER")).upper(),
                evidence_requirements=rule_data.get("evidence_requirements", []),
                human_approval_when=rule_data.get("human_approval_when", {}),
            )
        return policy

    def get_rule(self, capability_name: str) -> PolicyRule | None:
        return self.rules.get(capability_name)

    def has_rule(self, capability_name: str) -> bool:
        return capability_name in self.rules
