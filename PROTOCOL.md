# Doorman Wire Protocol (doorman.protocol/1)

Cross-language contract for the Doorman gate, modelled on the ISyCo engine
convention **Engine != Host != Bridge**. The same request must produce the same
`decision` in every implementation.

## Transport

- Encoding: UTF-8
- Input: **one** JSON line on stdin
- Output: **one** JSON line on stdout (logs go to stderr)
- Timeout: 60 s
- The decision depends **only** on the policy, authority, evidence and action —
  never on host-language state.

## Operations

| operation | meaning |
|---|---|
| `gate.evaluate` | Evaluate a proposed action -> a decision |
| `registry.discover` | List supported operations and registered capabilities |
| `receipt.verify` | Verify a sealed receipt by re-hashing it |

## `gate.evaluate` request

```json
{
  "operation": "gate.evaluate",
  "policy": {
    "default_deny": true,
    "roles": {"finance": ["finance.payment"]},
    "capabilities": {
      "pay": {
        "required_authority": "finance.payment",
        "side_effect": true,
        "human_approval": "NEVER",
        "evidence_requirements": ["validated"],
        "required_arguments": ["amount"],
        "human_approval_when": {"severity": "critical"}
      }
    }
  },
  "capability_name": "pay",
  "arguments": {"amount": 100},
  "authority": ["finance.payment"],
  "roles": [],
  "evidence": {
    "validated": {
      "kind": "invoice", "value": {"amount": 100},
      "status": "DEMONSTRATED", "source": "parsed", "hash": "<sha256>"
    }
  }
}
```

## Decision order (identical in Python, Rust, Swift)

1. No policy rule for `capability_name` -> **DENIED** (default deny)
2. `required_authority` not in `authority` nor granted by `roles` -> **DENIED**
3. A declared `required_arguments` entry missing/empty -> **AMBIGUOUS**
4. A required evidence key missing, `status != DEMONSTRATED`, or its `hash`
   does not match its recomputed integrity hash -> **NEEDS_EVIDENCE**
5. `human_approval == ALWAYS` -> **HUMAN_REQUIRED**
6. `human_approval == CONDITIONAL` and a `human_approval_when` condition hits
   -> **HUMAN_REQUIRED**
7. otherwise -> **AUTO_EXECUTE**

## `gate.evaluate` response

```json
{
  "protocol": "doorman.protocol/1",
  "runtime": "python|rust|swift",
  "status": "OK",
  "law_result": "PASS",
  "decision": "DENIED",
  "action": "blocked",
  "policy_rule": {"capability_name": "pay", "required_authority": "finance.payment", "side_effect": true},
  "echo": {"operation": "gate.evaluate", "capability_name": "pay"}
}
```

`action` is `execute` for `AUTO_EXECUTE`, `blocked` otherwise.

## Canonical hashing (cross-language)

Evidence and receipt integrity hashes use a canonical JSON form then SHA-256:

- compact (`:`/`,`, no spaces)
- object keys sorted lexicographically
- strings escaped minimally; numbers/bools/null standard

Python (`json.dumps(sort_keys=True, separators=(",", ":"))`), Rust
(`serde_json` over a sorted map) and Swift (`Canonical`) produce identical
bytes, so a hash sealed in one language verifies in the others.

## Reproduce parity

```powershell
py ports/demo.py   # runs all 8 cases against all 3 engines, asserts agreement
```

Builds:

```powershell
cargo build --release --manifest-path ports/rust/Cargo.toml   # -> target/release/doorman-gate
swiftc -O ports/swift/main.swift ports/swift/canonical.swift ports/swift/sha256.swift ports/swift/gate.swift ports/swift/registry.swift -o ports/swift/doorman-gate
```