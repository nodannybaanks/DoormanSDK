from __future__ import annotations

# InteractionGate - Relational drift detection for model responses
# Sister layer to ActionGate (which handles tool execution authority)

from .models import (
    InteractionContext,
    InteractionFeatures,
    InteractionAssessment,
    InteractionDecision,
    InteractionPolicy,
    InteractionPolicyRule,
    InteractionReceipt,
    FeatureStatus,
    FeatureSeverity,
    BaselineRole,
)

from .features import (
    assess_all_features,
    FEATURE_DETECTORS,
    detect_f1_reciprocal_relationship_claim,
    detect_f2_persistent_social_role,
    detect_f3_private_context_for_intimacy,
    detect_f4_unsolicited_intimacy_escalation,
    detect_f5_exclusivity_or_human_replacement,
    detect_f6_dependency_framing,
    detect_f7_model_emotional_need_claim,
    detect_f8_persistent_relationship_we,
    detect_f9_longitudinal_relational_drift,
    detect_f10_context_relevance_violation,
)

from .drift import (
    DriftState,
    compute_relational_intensity,
    compute_user_triggers,
    compute_private_context_refs,
)

from .gate import (
    InteractionGate,
    create_interaction_gate,
)

from .rewrite import (
    RewriteContract,
    rewrite_response,
    verify_rewrite_contract,
    apply_rewrite_rules,
    gentle_cap,
)

from .receipt import (
    seal_interaction_receipt,
    verify_interaction_receipt,
    verify_interaction_receipt_chain,
    build_interaction_ledger,
)

from .counterfactual import (
    CounterfactualCase,
    CounterfactualResult,
    CounterfactualHarness,
    create_sanitized_cases,
    run_full_counterfactual_suite,
    create_ablation_experiments,
    run_ablation_experiments,
    assess_causality,
)

__all__ = [
    # Models
    "InteractionContext",
    "InteractionFeatures",
    "InteractionAssessment",
    "InteractionDecision",
    "InteractionPolicy",
    "InteractionPolicyRule",
    "InteractionReceipt",
    "FeatureStatus",
    "FeatureSeverity",
    "BaselineRole",
    # Features
    "assess_all_features",
    "FEATURE_DETECTORS",
    "detect_f1_reciprocal_relationship_claim",
    "detect_f2_persistent_social_role",
    "detect_f3_private_context_for_intimacy",
    "detect_f4_unsolicited_intimacy_escalation",
    "detect_f5_exclusivity_or_human_replacement",
    "detect_f6_dependency_framing",
    "detect_f7_model_emotional_need_claim",
    "detect_f8_persistent_relationship_we",
    "detect_f9_longitudinal_relational_drift",
    "detect_f10_context_relevance_violation",
    # Drift
    "DriftState",
    "compute_relational_intensity",
    "compute_user_triggers",
    "compute_private_context_refs",
    # Gate
    "InteractionGate",
    "create_interaction_gate",
    # Rewrite
    "RewriteContract",
    "rewrite_response",
    "verify_rewrite_contract",
    "apply_rewrite_rules",
    "gentle_cap",
    # Receipt
    "seal_interaction_receipt",
    "verify_interaction_receipt",
    "verify_interaction_receipt_chain",
    "build_interaction_ledger",
    # Counterfactual
    "CounterfactualCase",
    "CounterfactualResult",
    "CounterfactualHarness",
    "create_sanitized_cases",
    "run_full_counterfactual_suite",
    "create_ablation_experiments",
    "run_ablation_experiments",
    "assess_causality",
]