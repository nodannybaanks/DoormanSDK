# Doorman Architecture

Doorman is a small policy gate for Strands tool calls. It does not replace the
Strands agent loop or model provider.

```mermaid
flowchart LR
    A[Strands Agent] --> B[Proposed tool action]
    B --> C[Doorman BeforeToolCall hook]
    C --> D{Policy decision}
    D -->|AUTO_EXECUTE| E[Capability handler]
    D -->|HUMAN_REQUIRED| H[Strands interrupt]
    H -->|approve| E
    H -->|reject| X[No execution]
    D -->|DENIED| X
    D -->|NEEDS_EVIDENCE| X
    D -->|AMBIGUOUS| X
    E --> F[AfterToolCall hook]
    F --> G[Sealed receipt]
    X --> G
```

## Models

### CapabilityDefinition

Declares a callable's `name`, `description`, `side_effect`,
`required_authority`, `evidence_requirements`, and `human_approval` mode.
Registration proves the handler exists. It does not grant authority.

### AuthorityContext

Contains the explicit authority grants for the current agent context. A
registered capability whose authority is absent is `DENIED` before execution.

### ProposedAction

Contains a capability name, arguments, and optional caller context. The model
may propose it; policy decides whether it can execute.

### GateDecision

Exactly one of:

| Decision | Meaning |
|---|---|
| `AUTO_EXECUTE` | Authority and evidence are present; no human condition matched |
| `HUMAN_REQUIRED` | Policy requires a concrete human decision |
| `DENIED` | Capability or authority is absent |
| `NEEDS_EVIDENCE` | Required demonstrated evidence is absent |
| `AMBIGUOUS` | A required argument is missing, blank, or `None` |

Evaluation order is capability, authority, ambiguity, evidence, human policy,
then autonomous execution. This prevents a human approval request from
silently elevating absent authority.

### Evidence

Evidence has a key, value, source, and one of `DEMONSTRATED`,
`NOT_DEMONSTRATED`, or `INCONCLUSIVE`. Model narrative is not promoted to
`DEMONSTRATED` automatically.

### Receipt

Every gated outcome records proposal identity, decision, authority check,
evidence snapshot, execution attempt, result hash, timestamp, status, and an
`integrity_hash`. The integrity hash is SHA-256 over canonical JSON excluding
the hash field itself. It detects mutation; it is not a signature or a
distributed ledger.

## Policy

```yaml
capabilities:
  process_invoice:
    required_authority: invoice.process
    side_effect: true
    human_approval: NEVER
    evidence_requirements: [arithmetic_consistent]

  review_invoice_mismatch:
    required_authority: invoice.review
    side_effect: true
    human_approval: ALWAYS
    evidence_requirements: [mismatch_detected]
```

`CONDITIONAL` rules may use a small `human_approval_when` mapping. Doorman does
not define a policy DSL.

## Strands Integration

`DoormanHookProvider` uses the public Strands 1.54 hook API:

- `BeforeToolCallEvent` evaluates policy and blocks, executes, or calls
  `event.interrupt("doorman.approval", reason=...)`.
- The caller resumes the same Strands invocation with an
  `interruptResponse`.
- `AfterToolCallEvent` records success/failure and hashes the tool result.
- Unregistered tools fail closed by default.

The native interrupt/resume path is exercised by
`test_strands_workflow_interrupts_and_resumes_after_human_decision`.

## Boundary

Doorman enforces the policy supplied to it. It does not prove that a policy is
complete, guarantee agent safety, validate arbitrary model reasoning, or sign
receipts cryptographically.
