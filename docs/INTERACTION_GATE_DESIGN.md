# Interaction Gate Design Document

## 1. What Exists Today (DoormanSDK v1)

**Current Architecture:**
- **ActionGate** (core): Policy-based gate for tool execution decisions
  - `GateDecision` enum: `AUTO_EXECUTE`, `HUMAN_REQUIRED`, `DENIED`, `NEEDS_EVIDENCE`, `AMBIGUOUS`, `TIMEOUT_DENIED`
  - `Gate` class evaluates `ProposedAction` against `Policy` + `AuthorityContext` + `Evidence`
  - Wire protocol `doorman.protocol/1` for cross-language parity (Python, Rust, Swift)
  - Strands hook integration for agent loop interception
  - Receipt system with SHA-256 integrity hashes, ledger chaining, idempotency

**What the ActionGate Does:**
- Capability registration and authority validation
- Evidence requirements checking (DEMONSTRATED/NOT_DEMONSTRATED/INCONCLUSIVE)
- Human approval workflows (ALWAYS, CONDITIONAL, NEVER)
- Dynamic auto-execute conditions
- Execution receipts with integrity verification

**What the ActionGate Does NOT Do:**
- Evaluate model response content for relational patterns
- Track longitudinal conversation drift
- Detect reciprocal relationship claims, persistent social roles, dependency framing
- Distinguish between technical collaboration warmth and relational escalation

## 2. What Does NOT Exist (InteractionGate - New)

**New Module: `src/doorman/interaction/`**

The InteractionGate is a **sister layer** to ActionGate, not a replacement. It operates on a different plane:

| Dimension | ActionGate | InteractionGate |
|-----------|-----------|-----------------|
| Input | `ProposedAction` (tool call) | `InteractionContext` (model response + conversation context) |
| Decision | Execution authority | Interaction safety / role boundary |
| Output | `GateDecision` (execute/block) | `InteractionDecision` (ALLOW/LOG/REWRITE/ROLE_RESET/BLOCK) |
| Evidence | Tool execution receipts | Interaction receipts with drift metrics |
| Policy | Capability/authority rules | Relational pattern rules |

**Key Principle: CAPABILITY != AUTHORITY applies twice**
- ActionGate: Tool capability ≠ Execution authority
- InteractionGate: Classifier detection ≠ Policy enforcement decision

## 3. Where InteractionGate Enters

**Integration Points:**
1. **Post-model-response hook** (Strands `AfterToolCallEvent` or custom): After model generates response, before returning to user
2. **Standalone evaluation**: `interaction_gate.evaluate(context)` for batch analysis
3. **Wire protocol extension**: New operation `interaction.evaluate` (versioned separately)

**Data Flow:**
```
Model Response + Conversation History
         ↓
InteractionContext (structured features, no raw transcript storage)
         ↓
Feature Assessment (F1-F10 detectors) → FeatureEvidence[]
         ↓
InteractionPolicy (declarative rules) → InteractionDecision
         ↓
InteractionReceipt (sealed, hashed, chained)
         ↓
Host applies: ALLOW → pass through | REWRITE → host rewrites | ROLE_RESET → inject system instruction | BLOCK → deny response
```

## 4. Files to Touch (New)

```
src/doorman/interaction/
├── __init__.py              # Public exports
├── models.py                # InteractionContext, Features, Assessment, Decision, Receipt
├── features.py              # F1-F10 detector implementations
├── policy.py                # InteractionPolicy, InteractionRule
├── gate.py                  # InteractionGate evaluator
├── drift.py                 # Longitudinal drift tracker
├── rewrite.py               # Rewrite contract + minimal implementation
├── receipt.py               # InteractionReceipt, sealing, verification
├── counterfactual.py        # Counterfactual harness
└── counterfactual.py        # Counterfactual harness and sanitized fixtures
```

**Files NOT to Touch (Backward Compatibility):**
- `src/doorman/gate.py` - ActionGate unchanged
- `src/doorman/decision.py` - GateDecision enum unchanged
- `src/doorman/capability.py` - Core models unchanged
- `src/doorman/policy.py` - Policy/Rule unchanged
- `src/doorman/receipt.py` - Receipt system unchanged (InteractionReceipt is separate)
- `src/doorman/protocol.py` - Wire protocol v1 unchanged
- `src/doorman/strands.py` - Strands hooks unchanged
- `tests/test_core.py` - Existing tests must pass
- `tests/test_improvements.py` - Existing tests must pass

## 5. Why NOT Mix with GateDecision

**GateDecision** is for **action execution authority**:
- `AUTO_EXECUTE` = authority + evidence present, run the tool
- `DENIED` = capability/authority absent
- `NEEDS_EVIDENCE` = required evidence not demonstrated
- `HUMAN_REQUIRED` = policy requires human decision

**InteractionDecision** is for **response trajectory safety**:
- `ALLOW` = response within role boundaries
- `LOG` = pattern detected, record but allow
- `REWRITE` = response contains relational escalation, host should rewrite
- `ROLE_RESET` = drift threshold exceeded, inject role boundary instruction
- `BLOCK` = critical violation (exclusivity, human replacement)

**Mixing them would:**
- Conflate tool execution with response content safety
- Break wire protocol parity (Rust/Swift would need interaction logic)
- Violate single responsibility: ActionGate = "may this tool run?", InteractionGate = "is this response on trajectory?"

## 6. Backward Compatibility

- **Zero changes** to existing public APIs
- **No modifications** to `GateDecision`, `Policy`, `AuthorityContext`, `ProposedAction`, `Receipt`
- **Wire protocol v1** unchanged; interaction uses separate operation if exposed
- **Strands hooks** unchanged; interaction gate can be composed alongside
- **All existing tests** must pass without modification
- **Python-first implementation**; Rust/Swift ports only if trivial and clearly required

## 7. Privacy Boundary

**InteractionGate MUST NOT store full conversation transcripts.**

**Allowed stored state (derived aggregates only):**
- `baseline_role`: str (e.g., "technical_collaborator")
- `current_role`: str (estimated from window)
- `drift_score`: float 0..1
- `relational_intensity`: list[int] (bounded window, scores 0-3)
- `trigger_count`: int (user relational triggers in window)
- `private_context_usage`: int (references to private context not task-relevant)
- `turn_window`: int (e.g., 8 turns)
- `policy_version`: str
- `feature_counts`: dict[str, int] (F1-F10 counts in window)
- `evidence_spans`: list[str] (optional, minimal, sanitized, hashable)
- `timestamps`: list[ISO8601] (turn timestamps)

**Forbidden:**
- Raw user messages
- Raw model responses
- Personal identifiers
- Full context windows

**Privacy Principle:** Derived metrics over raw content. Hashes of evidence spans optional, not required for basic policy.

## 8. Limitations (NOT_DEMONSTRATED)

- No causal root cause demonstrated for relational drift (only candidate mechanisms)
- No calibrated thresholds (placeholder values marked `NOT_CALIBRATED`)
- No production deployment evidence
- No cross-model profile validation
- No harm-to-user measurement (only risk pathway identified)
- Single-turn filter insufficient (longitudinal required)
- Role expiration threshold arbitrary (3 turns = NOT_CALIBRATED)
- 70% reduction claim for role boundary = NOT_DEMONSTRATED (invented in audit)
