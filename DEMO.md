# Three-Minute Demo

## Recording Command

```powershell
& ".venv\Scripts\python.exe" "examples\invoice_agent\main.py" --auto
```

## Timeline

| Time | Visual | Narration |
|---|---|---|
| 0:00-0:20 | Title and policy | "Most agents either ask too often or act with implied authority. Doorman adds an explicit decision boundary to Strands." |
| 0:20-0:35 | Architecture diagram | "The model proposes. Policy decides. Capability is not authority." |
| 0:35-1:40 | Invoice terminal demo | Explain the four decisions as they appear |
| 1:40-2:10 | Native interrupt test | Show the pause/resume test passing |
| 2:10-2:35 | Receipt JSON | Show authority, evidence, execution, and integrity hash |
| 2:35-3:00 | README/close | "Human-in-the-loop should mean the right human decision, not human-in-every-loop." |

## Demo Beats

1. `invoice_001` is consistent and processed autonomously.
2. `invoice_002` has `$600` in line items and `$650` declared, so a human
   decision is requested and rejected in deterministic demo mode.
3. `invoice_003` is processed, but `send_payment` is denied because the agent
   lacks `finance.payment`, even though the tool exists.
4. `invoice_004` has no declared total, so its evidence remains
   `NOT_DEMONSTRATED` and processing stops.
5. Open `examples/invoice_agent/receipts/latest.json` and show one successful
   and one blocked receipt.

## Exact Claims

- Doorman separates registered tool capability from explicit action authority.
- Doorman routes selected Strands tool calls to native human interruption.
- Doorman resumes the tested workflow after an interrupt response.
- Doorman emits SHA-256-sealed receipts for gated outcomes.

Do not claim general AI safety, guaranteed correctness, or policy completeness.
