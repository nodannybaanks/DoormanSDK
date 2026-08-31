#!/usr/bin/env python3
"""Cross-language parity demo.

Runs the SAME gate.evaluate requests against the Python, Rust and Swift
implementations and asserts they produce the SAME decision. Also asserts that
evidence integrity hashes computed by Python are accepted (or rejected when
tampered) identically in Rust and Swift.
"""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
_EXE = ".exe" if sys.platform == "win32" else ""
RUST = HERE / "rust" / "target" / "release" / f"doorman-gate{_EXE}"
SWIFT = HERE / "swift" / f"doorman-gate{_EXE}"

PY_POLICY = {
    "default_deny": True,
    "roles": {"finance": ["finance.payment"]},
    "capabilities": {
        "pay": {"required_authority": "finance.payment", "side_effect": True},
        "add": {"required_authority": "compute"},
        "send": {
            "required_authority": "msg.send",
            "required_arguments": ["recipient", "body"],
        },
        "review": {
            "required_authority": "invoice.review",
            "evidence_requirements": ["validated"],
        },
        "approve": {
            "required_authority": "invoice.approve",
            "side_effect": True,
            "evidence_requirements": ["validated"],
        },
        "alert": {
            "required_authority": "ops.alert",
            "human_approval": "CONDITIONAL",
            "human_approval_when": {"severity": "critical"},
        },
    },
}

CASES = [
    ("denied_no_authority", {
        "operation": "gate.evaluate", "policy": PY_POLICY,
        "capability_name": "pay", "arguments": {"amount": 100}, "authority": [],
    }),
    ("auto_execute", {
        "operation": "gate.evaluate", "policy": PY_POLICY,
        "capability_name": "add", "arguments": {"a": 1, "b": 2}, "authority": ["compute"],
    }),
    ("ambiguous", {
        "operation": "gate.evaluate", "policy": PY_POLICY,
        "capability_name": "send", "arguments": {"recipient": "", "body": "hi"},
        "authority": ["msg.send"],
    }),
    ("needs_evidence", {
        "operation": "gate.evaluate", "policy": PY_POLICY,
        "capability_name": "review", "arguments": {"id": "1"}, "authority": ["invoice.review"],
    }),
    ("conditional_human", {
        "operation": "gate.evaluate", "policy": PY_POLICY,
        "capability_name": "alert", "arguments": {"severity": "critical"},
        "authority": ["ops.alert"],
    }),
    ("role_granted", {
        "operation": "gate.evaluate", "policy": PY_POLICY,
        "capability_name": "pay", "arguments": {"amount": 100},
        "authority": [], "roles": ["finance"],
    }),
    ("timeout_below", {
        "operation": "gate.evaluate", "policy": {
            **PY_POLICY,
            "capabilities": {**PY_POLICY["capabilities"], "approve_timeout": {
                "required_authority": "invoice.approve", "side_effect": True,
                "human_approval": "ALWAYS", "human_approval_timeout": 3600,
            }},
        },
        "capability_name": "approve_timeout", "arguments": {"invoice_id": "1"},
        "authority": ["invoice.approve"], "elapsed_s": 60,
    }),
    ("timeout_exceeded", {
        "operation": "gate.evaluate", "policy": {
            **PY_POLICY,
            "capabilities": {**PY_POLICY["capabilities"], "approve_timeout": {
                "required_authority": "invoice.approve", "side_effect": True,
                "human_approval": "ALWAYS", "human_approval_timeout": 3600,
            }},
        },
        "capability_name": "approve_timeout", "arguments": {"invoice_id": "1"},
        "authority": ["invoice.approve"], "elapsed_s": 3600,
    }),
    ("dynamic_condition_pass", {
        "operation": "gate.evaluate", "policy": {
            **PY_POLICY,
            "capabilities": {**PY_POLICY["capabilities"], "small_pay": {
                "required_authority": "finance.payment", "side_effect": True,
                "auto_execute_when": [{"amount": {"lt": 500}}],
            }},
        },
        "capability_name": "small_pay", "arguments": {"amount": 100},
        "authority": ["finance.payment"],
    }),
    ("dynamic_condition_fail", {
        "operation": "gate.evaluate", "policy": {
            **PY_POLICY,
            "capabilities": {**PY_POLICY["capabilities"], "small_pay": {
                "required_authority": "finance.payment", "side_effect": True,
                "auto_execute_when": [{"amount": {"lt": 500}}],
            }},
        },
        "capability_name": "small_pay", "arguments": {"amount": 999},
        "authority": ["finance.payment"],
    }),
]


def evidence_case(good: bool) -> dict:
    from doorman import Evidence, EvidenceStatus
    ev = Evidence("validated", {"amount": 100}, EvidenceStatus.DEMONSTRATED, "parsed",
                  kind="invoice").seal()
    value = {"amount": 100} if good else {"amount": 999}
    return {
        "operation": "gate.evaluate", "policy": PY_POLICY,
        "capability_name": "approve", "arguments": {"invoice_id": "1"},
        "authority": ["invoice.approve"],
        "evidence": {"validated": {
            "kind": "invoice", "value": value, "status": "DEMONSTRATED",
            "source": "parsed", "hash": ev.integrity_hash,
        }},
    }


def run_engine(cmd: list[str], request: dict) -> dict:
    proc = subprocess.run(
        cmd, input=json.dumps(request), capture_output=True, text=True, timeout=60
    )
    if proc.returncode != 0:
        raise RuntimeError(f"{cmd[0]} failed: {proc.stderr}")
    return json.loads(proc.stdout.splitlines()[-1])


def main() -> int:
    engines = {
        "python": [sys.executable, "-m", "doorman.cli", "gate"],
        "rust": [str(RUST)],
        "swift": [str(SWIFT)],
    }
    # engine availability
    for name, cmd in engines.items():
        if name == "python":
            continue
        if not cmd[0] or (name in ("rust", "swift") and not Path(cmd[0]).exists()):
            print(f"SKIP: {name} binary not built ({cmd[0]})")
            return 2

    failures = 0
    for label, request in CASES:
        decisions = {}
        for name, cmd in engines.items():
            decisions[name] = run_engine(cmd, request)["decision"]
        ok = len(set(decisions.values())) == 1
        status = "OK " if ok else "FAIL"
        print(f"[{status}] {label:22} decisions={decisions}")
        failures += 0 if ok else 1

    for good in (True, False):
        label = "evidence_hash_good" if good else "evidence_hash_tampered"
        expected = "AUTO_EXECUTE" if good else "NEEDS_EVIDENCE"
        decisions = {}
        for name, cmd in engines.items():
            decisions[name] = run_engine(cmd, evidence_case(good))["decision"]
        ok = decisions == {n: expected for n in engines}
        status = "OK " if ok else "FAIL"
        print(f"[{status}] {label:22} decisions={decisions}")
        failures += 0 if ok else 1

    # Canonical JSON / SHA-256 parity over a complex nested object (#1)
    complex_value = {
        "nested": {"z": [1, 2, {"k": "v"}], "a": True, "b": False},
        "str": "héllo wörld \"quoted\" \\ slash\nnewline",
        "num": 3.14,
        "int": -42,
        "null": None,
    }
    hashes = {}
    for name, cmd in engines.items():
        hashes[name] = run_engine(cmd, {
            "operation": "canonical.hash", "value": complex_value,
        })["hash"]
    ok = len(set(hashes.values())) == 1
    status = "OK " if ok else "FAIL"
    print(f"[{status}] canonical_hash_parity  hashes_agree={ok}")
    failures += 0 if ok else 1

    print("ALL LANGUAGES AGREE" if failures == 0 else f"{failures} mismatches")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())