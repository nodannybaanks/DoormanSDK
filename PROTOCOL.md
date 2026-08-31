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
| `receipt.verify` | Verify a sealed receipt or a chain (with optional genesis anchor) |
| `canonical.hash` | Return the canonical SHA-256 of a value (cross-language parity probe) |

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
        "human_approval_timeout": 3600,
        "auto_execute_when": [{"amount": {"lt": 500}}],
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
  "elapsed_s": 60,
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
7. At steps 5-6, if `elapsed_s >= human_approval_timeout` ->
   **TIMEOUT_DENIED** (the pending human decision expired)
8. `auto_execute_when` conditions present but not all satisfied ->
   **HUMAN_REQUIRED** (dynamic context check: e.g. only small amounts
   auto-execute)
9. otherwise -> **AUTO_EXECUTE**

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
- non-ASCII emitted as literal UTF-8 (not `\uXXXX`)
- strings escaped minimally; numbers/bools/null standard

Python (`json.dumps(sort_keys=True, separators=(",", ":"), ensure_ascii=False)`),
Rust (`serde_json` over a sorted map) and Swift (`Canonical`) produce identical
bytes, so a hash sealed in one language verifies in the others. This is
inspired by RFC 8785 (JSON Canonicalization Scheme) but does **not** claim
strict RFC 8785 compliance (which would escape non-ASCII as `\uXXXX`); the
guarantee here is byte-for-byte parity across the three ports, which
`ports/demo.py` verifies for complex nested values via the `canonical.hash`
operation.

## Receipt chains and replay anchoring

`receipt.verify` accepts either a single `receipt`, or a `receipts` array plus
an optional `genesis` string. A chain is valid only if each receipt is sealed,
consecutive receipts link through `prev_receipt_hash`, and (when `genesis` is
given) the first receipt is anchored to it. Anchor the chain to an agent
session id / fresh nonce so a chain replayed from a blank state fails.

## Reproduce parity

```powershell
py ports/demo.py   # runs all 8 cases against all 3 engines, asserts agreement
```

Builds:

```powershell
cargo build --release --manifest-path ports/rust/Cargo.toml   # -> target/release/doorman-gate
swiftc -O ports/swift/main.swift ports/swift/canonical.swift ports/swift/sha256.swift ports/swift/gate.swift ports/swift/registry.swift -o ports/swift/doorman-gate
```