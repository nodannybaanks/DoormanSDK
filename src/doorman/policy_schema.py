"""Policy schema validation and default-deny enforcement.

The wire format for a policy is a single JSON/YAML object::

    {
      "default_deny": true,
      "roles": {"finance": ["finance.payment", "invoice.review"]},
      "capabilities": {
        "send_payment": {
          "required_authority": "finance.payment",
          "side_effect": true,
          "human_approval": "NEVER|CONDITIONAL|ALWAYS",
          "evidence_requirements": ["validated"],
          "human_approval_when": {"amount": 1000}
        }
      }
    }

Validation returns a list of problems. An empty list means the policy is
structurally valid AND, when ``default_deny`` is true, every required field is
present. ``default_deny`` itself is the allowlist contract: any capability that
is not explicitly listed has no rule and is therefore DENIED at evaluation time.
"""
from __future__ import annotations

from typing import Any, List

HUMAN_APPROVAL_MODES = {"NEVER", "CONDITIONAL", "ALWAYS"}


def validate_policy(data: Any) -> List[str]:
    """Return a list of human-readable problems in the policy document."""
    errors: List[str] = []

    if not isinstance(data, dict):
        return ["policy must be a JSON/YAML object"]

    if "capabilities" not in data:
        errors.append("missing top-level 'capabilities' mapping")

    default_deny = data.get("default_deny", True)
    if not isinstance(default_deny, bool):
        errors.append("'default_deny' must be a boolean")

    roles = data.get("roles", {})
    if not isinstance(roles, dict):
        errors.append("'roles' must be a mapping of role name to authority list")

    caps = data.get("capabilities", {})
    if not isinstance(caps, dict):
        errors.append("'capabilities' must be a mapping")

    for name, rule in caps.items():
        if not isinstance(name, str) or not name:
            errors.append("capability names must be non-empty strings")
        if not isinstance(rule, dict):
            errors.append(f"capability '{name}': rule must be an object")
            continue
        if not rule.get("required_authority"):
            errors.append(f"capability '{name}': missing 'required_authority'")
        if not isinstance(rule.get("side_effect", False), bool):
            errors.append(f"capability '{name}': 'side_effect' must be a boolean")
        ha = str(rule.get("human_approval", "NEVER")).upper()
        if ha not in HUMAN_APPROVAL_MODES:
            errors.append(
                f"capability '{name}': 'human_approval' must be one of "
                f"{sorted(HUMAN_APPROVAL_MODES)}"
            )
        ev = rule.get("evidence_requirements", [])
        if not isinstance(ev, list) or not all(isinstance(x, str) for x in ev):
            errors.append(f"capability '{name}': 'evidence_requirements' must be a list of strings")
        haw = rule.get("human_approval_when", {})
        if not isinstance(haw, dict):
            errors.append(f"capability '{name}': 'human_approval_when' must be a mapping")
        ra = rule.get("required_arguments", [])
        if not isinstance(ra, list) or not all(isinstance(x, str) for x in ra):
            errors.append(f"capability '{name}': 'required_arguments' must be a list of strings")
        if rule.get("human_approval_timeout") is not None:
            if not isinstance(rule.get("human_approval_timeout"), (int, float)):
                errors.append(f"capability '{name}': 'human_approval_timeout' must be a number (seconds)")
        aew = rule.get("auto_execute_when", [])
        if not isinstance(aew, list):
            errors.append(f"capability '{name}': 'auto_execute_when' must be a list")
        for cond in aew:
            if not isinstance(cond, dict):
                errors.append(f"capability '{name}': each auto_execute_when condition must be an object")
                continue
            for field, ops in cond.items():
                if not isinstance(ops, dict) or not ops:
                    errors.append(f"capability '{name}': condition on '{field}' must be a non-empty {op: {value}} map")
                    continue
                for op in ops:
                    if op not in ("lt", "le", "gt", "ge", "eq", "ne"):
                        errors.append(f"capability '{name}': unknown operator '{op}' in condition on '{field}'")

    return errors


def is_valid_policy(data: Any) -> bool:
    return not validate_policy(data)