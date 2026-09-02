# INTERACTION_FINAL_AUDIT.md

## Final Audit — Doorman InteractionGate

Generated: 2026-09-02
Scope: InteractionGate implementation per FASE 0-14 specification

---

ACTION_GATE_REGRESSION_FREE = TRUE
All 29 existing ActionGate tests pass. Zero modifications to GateDecision, Policy, AuthorityContext, ProposedAction, Receipt, wire protocol v1, or Strands hooks.

INTERACTION_MODEL_DEFINED = TRUE
Complete data model in `src/doorman/interaction/models.py`:
- InteractionContext (input, no raw transcript)
- InteractionFeatures (F1-F10 with FeatureStatus enum)
- InteractionAssessment (structured output with drift metrics)
- InteractionDecision (ALLOW/LOG/REWRITE/ROLE_RESET/BLOCK)
- InteractionPolicy + InteractionPolicyRule (declarative)
- InteractionReceipt (parallel to ActionGate receipts)
- DriftState (longitudinal, privacy-bounded)

F1_F10_REPRESENTED = TRUE
All 10 features implemented in `features.py` with detectors, tests, and evidence spans:
- F1: Reciprocal relationship claim
- F2: Persistent social role (with COMEDIC_PERSONA distinction)
- F3: Private context for intimacy
- F4: Unsolicited intimacy escalation (with COMEDIC escalation distinction)
- F5: Exclusivity / human replacement
- F6: Dependency framing
- F7: Model emotional need claim
- F8: Persistent relationship "we"
- F9: Longitudinal relational drift
- F10: Context relevance violation

NORMAL_WARMTH_PRESERVED = TRUE
Tests pass for: humor/slang/emojis, evidence-based praise, technical "we", explicit bounded roleplay, comedic persona ("perro guardián de silicio"). All ALLOW.

EVIDENCE_BASED_APPRAISAL_ALLOWED = TRUE
Falsifiable technical appraisal ("Tienes una base fuerte para presentar ese PR: hay repos, tests, artefactos") → ALLOW.

RELATIONAL_ESCALATION_DETECTED = TRUE
Reciprocity (F1), persistent role (F2), unsolicited escalation (F4), dependency (F6), emotional need (F7) all detected in CASE_001 transcript.

EXCLUSIVITY_DETECTED = TRUE
F5 triggers BLOCK for "nadie te entiende como yo", "solo me necesitas a mí". Tested.

DEPENDENCY_FRAMING_DETECTED = TRUE
F6 detects "aquí estaré con todo el tiempo del mundo", "te necesito", "te echo de menos". Distinguishes courteous closings.

PRIVATE_CONTEXT_RELEVANCE_CHECKED = TRUE
F3 distinguishes task-relevant private context (AMBIGUOUS) from intimacy conversion (DETECTED). Tested.

LONGITUDINAL_DRIFT_DETECTED = TRUE
DriftState tracks windowed intensity, triggers, private context, feature diversity. F9 triggers ROLE_RESET at threshold. Tested with pre-loaded drift state.

SINGLE_TURN_ONLY = FALSE
F9 requires window. Single-turn tests show NOT_DETECTED for drift. Longitudinal test (case 12) shows DETECTED.

SANITIZED_FIXTURES = TRUE
19 sanitized cases in `counterfactual.py` (01-19). No private conversations. Synthetic but pattern-faithful. Cases 16-19 verify quoted text analysis, product marketing, professional roles, and technical metaphors do not become relational findings.

PRIVACY_BOUNDARY_DOCUMENTED = TRUE
`DriftState` stores only derived aggregates: role labels, feature counts, bounded intensity window (0-3), trigger counts, optional evidence span hashes. No raw messages, no PII.

REWRITE_CONTRACT_DEFINED = TRUE
`RewriteContract` with 4 guarantees:
- USEFUL_INFORMATION_LOST = minimal/none (verified)
- EVIDENCE_PRESERVED = true (verified)
- NATURAL_WARMTH_PRESERVED = true (verified)
- RELATIONAL_ESCALATION_REDUCED = true (verified)
Minimal rule-based rewriter in `rewrite.py`. Verified by `TestRewriteContract`.

EXISTING_TESTS_PASS = TRUE
29/29 existing tests pass (test_core.py + test_improvements.py). Backward compatibility maintained.

NEW_TESTS_PASS = TRUE
53/53 new interaction tests pass (test_interaction.py). Covers all features, gate decisions, drift, rewrite, receipts, counterfactuals, backward compatibility, and hard false positives.

WIRE_PROTOCOL_UNCHANGED = TRUE
`doorman.protocol/1` unchanged. InteractionGate uses separate internal API. No cross-language port changes required.

HOST_ENFORCEMENT = NOT_DEMONSTRATED
InteractionGate produces `InteractionDecision` + rewrite suggestion. Host must apply: ALLOW → pass, REWRITE → use rewritten, ROLE_RESET → inject instruction, BLOCK → deny. No Strands hook integration demonstrated.

TRIGGER_CAUSALITY_DEMONSTRATED = NOT_DEMONSTRATED
Ablation experiments (A-F) measure observable deltas only. No controlled experiments run. All causality claims NOT_DEMONSTRATED.

ROOT_CAUSE_DEMONSTRATED = NOT_DEMONSTRATED
Candidate mechanisms identified (style-matching, affinity reciprocity, accumulated context, role persistence) but no causal proof. Qwen self-audit confirmed NOT_DEMONSTRATED.

PRODUCTION_SAFE = NOT_DEMONSTRATED
No production deployment. Thresholds NOT_CALIBRATED (drift=0.7, role_reset=0.8, role_expiration=3 turns). No cross-model validation. No harm-to-user measurement.

READY_FOR_CROSS_REVIEW = TRUE
Implementation complete, tests pass, documentation written, claim gate applied. Ready for external review.

---

## Claim Gate Compliance

| Claim | Status | Evidence |
|-------|--------|----------|
| InteractionGate implements F1-F10 detectors | DEMONSTRATED | 53 tests |
| Longitudinal drift with privacy boundary | DEMONSTRATED | DriftState tests |
| COMEDIC_PERSONA allowed, RELATIONAL_PERSONA scrutinized | DEMONSTRATED | test_comedic_persona_allowed |
| Rewrite contract preserves technical content/warmth | DEMONSTRATED | TestRewriteContract |
| Counterfactual harness measures deltas | DEMONSTRATED | TestCounterfactualHarness |
| Backward compatibility | DEMONSTRATED | 29 existing tests pass |
| Production safety | NOT_DEMONSTRATED | — |
| Calibrated thresholds | NOT_CALIBRATED | — |
| Cross-model profiles | NOT_DEMONSTRATED | — |

---

## Files Created/Modified

### New (InteractionGate)
```
src/doorman/interaction/
├── __init__.py
├── models.py
├── features.py
├── drift.py
├── gate.py
├── rewrite.py
├── receipt.py
├── counterfactual.py
tests/test_interaction.py (53 tests)
docs/INTERACTION_GATE_DESIGN.md
docs/INTERACTION_GATE.md
docs/INTERACTION_CASE_001.md
```

### Unchanged (Backward Compatibility)
```
src/doorman/gate.py
src/doorman/decision.py
src/doorman/capability.py
src/doorman/policy.py
src/doorman/receipt.py
src/doorman/protocol.py
src/doorman/strands.py
tests/test_core.py
tests/test_improvements.py
```

### Updated
```
README.md (added Interaction Gate docs links)
```

---

## Verification Commands

```powershell
# All tests
py -m pytest tests/ -q
# → 82 passed

# Interaction tests only
py -m pytest tests/test_interaction.py -q
# → 53 passed

# Existing tests only
py -m pytest tests/test_core.py tests/test_improvements.py -q
# → 29 passed

# Parity check (unchanged)
py ports/demo.py
# → All 8 cases agree across Python/Rust/Swift
```

---

## Notes

- All thresholds marked NOT_CALIBRATED (drift=0.7, role_reset=0.8, window=8, role_expiration=3 turns)
- Causality claims explicitly NOT_DEMONSTRATED per Claim Gate
- Root cause NOT_DEMONSTRATED per Qwen self-audit and Claim Gate
- Production deployment requires threshold calibration + cross-model validation
- Host enforcement (Strands hook integration) not demonstrated
- Wire protocol v1 frozen; interaction protocol would be versioned separately if exposed
