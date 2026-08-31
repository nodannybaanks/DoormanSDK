# Claim Gate

| Claim | Evidence | Status | Scope |
|---|---|---|---|
| Doorman separates capability from authority | `test_tool_exists_but_authority_absent_never_executes` | DEMONSTRATED | Registered Doorman capabilities under the supplied policy |
| Doorman gates Strands tool execution | `test_strands_hook_enforces_authority_and_emits_receipt` | DEMONSTRATED | Strands 1.54 `BeforeToolCallEvent` |
| Doorman can pause and resume a Strands workflow for human approval | `test_strands_workflow_interrupts_and_resumes_after_human_decision` | DEMONSTRATED | One native interrupt/resume workflow |
| Doorman emits sealed execution receipts | Core and Strands receipt tests plus invoice demo artifact | DEMONSTRATED | SHA-256 mutation detection, not signatures |
| Narrative alone does not become demonstrated evidence | `test_model_narrative_is_not_demonstrated_evidence` | DEMONSTRATED | Doorman evidence evaluation |
| The invoice demo routes four cases through distinct boundaries | `py examples/invoice_agent/main.py --auto` | DEMONSTRATED | Included deterministic fixtures |

## Rejected Claims

- Doorman prevents unsafe AI actions.
- Doorman makes AI safe.
- Doorman guarantees correctness.
- Doorman proves a policy is complete.
- Doorman provides cryptographic non-repudiation.

## Current Limitations

- Policy is process-local and loaded from Python dictionaries or YAML.
- Authority is one explicit context per hook provider.
- Receipts are in memory unless the application persists them.
- The invoice demo uses deterministic fixtures rather than OCR.
- AgentCore deployment and a public live demo are not demonstrated.
