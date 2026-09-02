# Doorman

A human-decision gate for Strands agents.

Agents should not need humans for every step. They also should not infer their
own authority.

**CAPABILITY != AUTHORITY**

Doorman separates what an agent can do, what it may do, what it can prove
happened, and when a human actually needs to decide.

## Run It

```powershell
py -m venv .venv
& ".venv\Scripts\python.exe" -m pip install -e ".[dev]"
& ".venv\Scripts\python.exe" -m pytest -q
& ".venv\Scripts\python.exe" "examples\invoice_agent\main.py" --auto
```

The demo processes four deterministic invoices:

```text
invoice_001  valid             -> AUTO_EXECUTE
invoice_002  arithmetic error  -> HUMAN_REQUIRED
invoice_003  payment attempted -> DENIED (finance.payment absent)
invoice_004  missing total     -> NEEDS_EVIDENCE
```

Receipts are written to `examples/invoice_agent/receipts/latest.json`.

## SDK

```python
from strands import Agent, tool
from doorman import AuthorityContext, Policy, capability, create_doorman_hooks

@tool
@capability(
    name="send_invoice",
    description="Send a validated invoice",
    side_effect=True,
    required_authority="invoice.send",
    evidence_requirements=["validated"],
    human_approval="ALWAYS",
)
def send_invoice(invoice_id: str) -> dict:
    return {"invoice_id": invoice_id, "sent": True}

policy = Policy.from_dict({
    "capabilities": {
        "send_invoice": {
            "required_authority": "invoice.send",
            "side_effect": True,
            "human_approval": "ALWAYS",
            "evidence_requirements": ["validated"],
        }
    }
})

hooks = create_doorman_hooks(
    policy,
    AuthorityContext({"invoice.send"}),
    evidence_store={...},
)
agent = Agent(tools=[send_invoice], hooks=hooks)
```

With no synchronous human callback, `HUMAN_REQUIRED` uses Strands' native
interrupt/resume mechanism. See `tests/test_core.py` for a complete invocation.

## Decisions

| Decision | Meaning |
|---|---|
| `AUTO_EXECUTE` | Execute without interrupting a human |
| `HUMAN_REQUIRED` | Pause for a specific human decision |
| `DENIED` | Required authority is absent |
| `NEEDS_EVIDENCE` | Required demonstrated evidence is absent |
| `AMBIGUOUS` | Required action input is unclear |
| `TIMEOUT_DENIED` | A pending human decision expired before approval |

## Evidence

`Receipt` records the decision, authority check, evidence snapshot, execution
status, canonical result hash, and receipt integrity hash. `verify_receipt()`
detects mutation. A model saying "done" is not execution evidence.

## Policy hardening

- Policies are validated against a JSON schema on load; an invalid policy
  raises `PolicyValidationError` (see `validate_policy`).
- **Default deny**: any capability not listed in the policy has no rule and is
  `DENIED`.
- **Roles**: `AuthorityContext(roles={...})` and a policy `roles:` map let a
  role grant multiple authorities. `Gate` resolves roles during evaluation.
- **Evidence integrity**: each `Evidence` carries its own SHA-256; a tampered
  evidence value is treated as `NEEDS_EVIDENCE`.
- **Approval timeout**: `human_approval_timeout` on a rule makes a pending
  human decision expire to `TIMEOUT_DENIED` (pass `elapsed_s` to the gate).
- **Dynamic context**: `auto_execute_when: [{"amount": {"lt": 500}}]` declares
  that only actions satisfying the conditions auto-execute; otherwise the
  action is `HUMAN_REQUIRED`. Operators: `lt`, `le`, `gt`, `ge`, `eq`, `ne`.

## Ledgers and idempotency

- `build_ledger(receipts, genesis="...")` seals each receipt chained to the
  previous via `prev_receipt_hash`; `verify_receipt_chain(receipts, genesis=...)`
  detects gaps, reordering, or replay with a wrong genesis anchor.
- Re-executing the same `action_id` / `idempotency_key` returns a
  `BLOCKED` duplicate receipt instead of running the side effect twice.

## Wire protocol and cross-language ports

The gate is runtime-agnostic: the same `gate.evaluate` request produces the
same `decision` in Python, Rust and Swift. See [PROTOCOL.md](PROTOCOL.md).

```powershell
# parity check (builds are cached in ports/):
py ports/demo.py
```

| port | build | binary |
|---|---|---|
| Python | `py -m pip install -e .` | `doorman gate` (stdin/stdout) |
| Rust | `cargo build --release --manifest-path ports/rust/Cargo.toml` | `ports/rust/target/release/doorman-gate` |
| Swift | `swiftc -O ports/swift/main.swift ports/swift/canonical.swift ports/swift/sha256.swift ports/swift/gate.swift ports/swift/registry.swift -o ports/swift/doorman-gate` | `ports/swift/doorman-gate` |

Evidence/receipt integrity hashes use a shared canonical JSON + SHA-256 form,
so a hash sealed in one language verifies in the others.

## CLI

```powershell
doorman gate                       # one JSON line in, one out (wire protocol)
doorman policy check policy.yaml   # validate a policy document
doorman verify receipt.json        # verify a sealed receipt (or a chain)
doorman ledger verify ledger.json  # verify a chain of receipts
doorman registry                   # print the wire registry
```

## Documentation

- [Architecture](ARCHITECTURE.md)
- [Wire protocol](PROTOCOL.md)
- [Hackathon gate](HACKATHON_GATE.md)
- [Claim audit](CLAIM_GATE.md)
- [Interaction Gate](INTERACTION_GATE.md) — Relational drift detection for model responses
- [Case Study 001](INTERACTION_CASE_001.md) — Qwen relational escalation audit
- [Demo script](DEMO.md)
- [Pre-existing work disclosure](PREEXISTING_WORK.md)

## Scope

Doorman enforces explicit policy for registered capabilities. It does not
guarantee safety or policy completeness. See `CLAIM_GATE.md`.

## License

MIT
