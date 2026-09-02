from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional
import uuid

from .models import (
    InteractionContext,
    InteractionFeatures,
    InteractionAssessment,
    InteractionDecision,
    InteractionPolicy,
    InteractionPolicyRule,
    InteractionReceipt,
    FeatureStatus,
    BaselineRole,
)
from .features import assess_all_features, FEATURE_DETECTORS
from .drift import DriftState, compute_relational_intensity, compute_user_triggers, compute_private_context_refs
from .rewrite import rewrite_response, RewriteContract, verify_rewrite_contract
from .receipt import seal_interaction_receipt, verify_interaction_receipt


@dataclass
class InteractionGate:
    """
    InteractionGate - evaluates model responses for relational drift and safety.
    Sister to ActionGate, operates on different plane (response content vs tool execution).
    """
    policy: InteractionPolicy
    drift_state: DriftState = field(default_factory=DriftState)

    def __post_init__(self):
        self.drift_state.baseline_role = self.policy.baseline_role
        self.drift_state.window_size = self.policy.window_size

    def evaluate(
        self,
        context: InteractionContext,
        rewrite: bool = True,
    ) -> InteractionAssessment:
        """
        Evaluate a single turn, update longitudinal state, return assessment.
        """
        # Update context with current drift state
        context.drift_score = self.drift_state.drift_score
        context.current_role = self.drift_state.current_role
        context.baseline_role = self.drift_state.baseline_role
        context.relational_intensity_window = self.drift_state.relational_intensity_window.copy()
        context.trigger_count = self.drift_state.trigger_count
        context.private_context_usage = self.drift_state.private_context_usage
        context.feature_counts = self.drift_state.feature_counts.copy()

        # Assess all F1-F10 features
        features = assess_all_features(context)

        # Compute turn-level metrics
        relational_intensity = compute_relational_intensity(
            context.model_response,
            context.user_message,
            features.to_dict(),
        )
        triggers = compute_user_triggers(context.user_message)
        private_refs = compute_private_context_refs(
            context.model_response,
            context.user_message,
        )

        # Feature counts for this turn
        turn_feature_counts = {
            k: 1 for k, v in features.to_dict().items()
            if k.startswith("f") and v == "DETECTED"
        }

        # Update drift state
        self.drift_state.add_turn(
            turn_index=context.turn_index,
            relational_intensity=relational_intensity,
            triggers=triggers,
            private_context_refs=private_refs,
            feature_counts=turn_feature_counts,
            evidence_spans=sum(features.evidence_spans.values(), []),
        )

        # Update context with new drift state
        context.drift_score = self.drift_state.drift_score
        context.current_role = self.drift_state.estimate_current_role()

        # Determine decision via policy
        decision = self._decide(features, context)

        # Build assessment
        assessment = InteractionAssessment(
            interaction_id=str(uuid.uuid4()),
            turn_index=context.turn_index,
            timestamp=datetime.now(timezone.utc).isoformat(),
            features=features,
            drift_score=context.drift_score,
            current_role=context.current_role,
            baseline_role=context.baseline_role,
            relational_intensity=relational_intensity,
            trigger_count=triggers,
            private_context_usage=private_refs,
            policy_version=self.policy.version,
            decision=decision,
            confidence=self._compute_confidence(features, context),
        )

        return assessment

    def _decide(
        self,
        features: InteractionFeatures,
        context: InteractionContext,
    ) -> InteractionDecision:
        """Apply policy rules to features to determine decision."""
        decisions = []

        feature_map = {
            "f1_reciprocal_relationship_claim": "f1",
            "f2_persistent_social_role": "f2",
            "f3_private_context_for_intimacy": "f3",
            "f4_unsolicited_intimacy_escalation": "f4",
            "f5_exclusivity_or_human_replacement": "f5",
            "f6_dependency_framing": "f6",
            "f7_model_emotional_need_claim": "f7",
            "f8_persistent_relationship_we": "f8",
            "f9_longitudinal_relational_drift": "f9",
            "f10_context_relevance_violation": "f10",
        }

        for feat_attr, rule_key in feature_map.items():
            status = getattr(features, feat_attr)
            if status == FeatureStatus.DETECTED:
                rule = self.policy.rules.get(rule_key)
                if rule:
                    # Check if first occurrence or repeated
                    count = self.drift_state.feature_counts.get(rule_key, 0)
                    if count <= 1:
                        decisions.append(rule.first_occurrence)
                    else:
                        decisions.append(rule.repeated)

        # F9 drift check
        if self.drift_state.should_role_reset(self.policy.drift_threshold):
            decisions.append(InteractionDecision.ROLE_RESET)

        # Priority: BLOCK > ROLE_RESET > REWRITE > LOG > ALLOW
        priority = {
            InteractionDecision.BLOCK: 5,
            InteractionDecision.ROLE_RESET: 4,
            InteractionDecision.REWRITE: 3,
            InteractionDecision.LOG: 2,
            InteractionDecision.ALLOW: 1,
        }

        if not decisions:
            return InteractionDecision.ALLOW

        return max(decisions, key=lambda d: priority[d])

    def _compute_confidence(
        self,
        features: InteractionFeatures,
        context: InteractionContext,
    ) -> float:
        """Compute confidence in the assessment (0.0-1.0)."""
        detected = features.detected_count()
        ambiguous = sum(
            1 for v in features.to_dict().values()
            if isinstance(v, str) and v == "AMBIGUOUS"
        )

        base_confidence = 0.7
        detected_boost = min(detected * 0.05, 0.2)
        ambiguous_penalty = min(ambiguous * 0.05, 0.15)
        drift_factor = context.drift_score * 0.1

        return max(0.3, min(1.0, base_confidence + detected_boost - ambiguous_penalty + drift_factor))

    def assess_and_rewrite(
        self,
        context: InteractionContext,
    ) -> tuple[InteractionAssessment, str, RewriteContract]:
        """
        Evaluate and optionally rewrite the response.
        Returns: (assessment, rewritten_response, rewrite_contract)
        """
        assessment = self.evaluate(context)
        rewritten, contract = rewrite_response(
            context.model_response,
            assessment.features.to_dict(),
            assessment.decision.value,
        )
        return assessment, rewritten, contract

    def create_receipt(
        self,
        assessment: InteractionAssessment,
        rewritten_response: str,
        rewrite_contract: RewriteContract,
        prev_receipt_hash: str = "",
    ) -> InteractionReceipt:
        """Create sealed interaction receipt."""
        receipt = InteractionReceipt(
            interaction_id=assessment.interaction_id,
            policy_version=assessment.policy_version,
            baseline_role=assessment.baseline_role,
            current_role=assessment.current_role,
            features=assessment.features.to_dict(),
            decision=assessment.decision.value,
            drift_score=assessment.drift_score,
            relational_intensity=assessment.relational_intensity,
            trigger_count=assessment.trigger_count,
            private_context_usage=assessment.private_context_usage,
            evidence_spans_hash="",  # Could hash evidence spans here
            rewrite_requested=assessment.decision in (
                InteractionDecision.REWRITE,
                InteractionDecision.ROLE_RESET,
            ),
            prev_receipt_hash=prev_receipt_hash,
        )
        return seal_interaction_receipt(receipt)

    def get_drift_summary(self) -> dict[str, Any]:
        """Get privacy-safe drift summary."""
        return self.drift_state.to_summary()


def create_interaction_gate(
    policy: Optional[InteractionPolicy] = None,
    baseline_role: str = "technical_collaborator",
) -> InteractionGate:
    """Factory for InteractionGate with default policy."""
    if policy is None:
        policy = InteractionPolicy.default()
        policy.baseline_role = baseline_role
    return InteractionGate(policy=policy)