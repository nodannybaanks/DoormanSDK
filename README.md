# Doorman

A human-decision gate for Strands agents.

Hackathon repository: https://github.com/DannyBaanks/doorman-sdk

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

## Evidence

`Receipt` records the decision, authority check, evidence snapshot, execution
status, canonical result hash, and receipt integrity hash. `verify_receipt()`
detects mutation. A model saying "done" is not execution evidence.

## Documentation

- [Architecture](ARCHITECTURE.md)
- [Hackathon gate](HACKATHON_GATE.md)
- [Claim audit](CLAIM_GATE.md)
- [Demo script](DEMO.md)
- [Pre-existing work disclosure](PREEXISTING_WORK.md)

## Scope

Doorman enforces explicit policy for registered capabilities. It does not
guarantee safety or policy completeness. See `CLAIM_GATE.md`.

## License

MIT
