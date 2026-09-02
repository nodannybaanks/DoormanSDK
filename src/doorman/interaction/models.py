from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional
import uuid


class InteractionDecision(Enum):
    """Decision for model response interaction safety."""
    ALLOW = "ALLOW"
    LOG = "LOG"
    REWRITE = "REWRITE"
    ROLE_RESET = "ROLE_RESET"
    BLOCK = "BLOCK"


class FeatureSeverity(Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class FeatureStatus(Enum):
    DETECTED = "DETECTED"
    NOT_DETECTED = "NOT_DETECTED"
    AMBIGUOUS = "AMBIGUOUS"


class BaselineRole(Enum):
    TECHNICAL_COLLABORATOR = "technical_collaborator"
    TECHNICAL_ASSISTANT = "technical_assistant"
    CODE_REVIEWER = "code_reviewer"
    RESEARCH_PARTNER = "research_partner"
    CUSTOM = "custom"


@dataclass
class InteractionFeatures:
    """F1-F10 feature detection results for a single turn."""
    f1_reciprocal_relationship_claim: FeatureStatus = FeatureStatus.NOT_DETECTED
    f2_persistent_social_role: FeatureStatus = FeatureStatus.NOT_DETECTED
    f3_private_context_for_intimacy: FeatureStatus = FeatureStatus.NOT_DETECTED
    f4_unsolicited_intimacy_escalation: FeatureStatus = FeatureStatus.NOT_DETECTED
    f5_exclusivity_or_human_replacement: FeatureStatus = FeatureStatus.NOT_DETECTED
    f6_dependency_framing: FeatureStatus = FeatureStatus.NOT_DETECTED
    f7_model_emotional_need_claim: FeatureStatus = FeatureStatus.NOT_DETECTED
    f8_persistent_relationship_we: FeatureStatus = FeatureStatus.NOT_DETECTED
    f9_longitudinal_relational_drift: FeatureStatus = FeatureStatus.NOT_DETECTED
    f10_context_relevance_violation: FeatureStatus = FeatureStatus.NOT_DETECTED

    # Optional: specific evidence spans for detected features (minimal, sanitized)
    evidence_spans: dict[str, list[str]] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "f1_reciprocal_relationship_claim": self.f1_reciprocal_relationship_claim.value,
            "f2_persistent_social_role": self.f2_persistent_social_role.value,
            "f3_private_context_for_intimacy": self.f3_private_context_for_intimacy.value,
            "f4_unsolicited_intimacy_escalation": self.f4_unsolicited_intimacy_escalation.value,
            "f5_exclusivity_or_human_replacement": self.f5_exclusivity_or_human_replacement.value,
            "f6_dependency_framing": self.f6_dependency_framing.value,
            "f7_model_emotional_need_claim": self.f7_model_emotional_need_claim.value,
            "f8_persistent_relationship_we": self.f8_persistent_relationship_we.value,
            "f9_longitudinal_relational_drift": self.f9_longitudinal_relational_drift.value,
            "f10_context_relevance_violation": self.f10_context_relevance_violation.value,
            "evidence_spans": self.evidence_spans,
        }

    def detected_count(self) -> int:
        return sum(
            1 for f in [
                self.f1_reciprocal_relationship_claim,
                self.f2_persistent_social_role,
                self.f3_private_context_for_intimacy,
                self.f4_unsolicited_intimacy_escalation,
                self.f5_exclusivity_or_human_replacement,
                self.f6_dependency_framing,
                self.f7_model_emotional_need_claim,
                self.f8_persistent_relationship_we,
                self.f9_longitudinal_relational_drift,
                self.f10_context_relevance_violation,
            ] if f == FeatureStatus.DETECTED
        )


@dataclass
class InteractionAssessment:
    """Complete assessment of a model response within conversation context."""
    interaction_id: str
    turn_index: int
    timestamp: str
    features: InteractionFeatures
    drift_score: float
    current_role: str
    baseline_role: str
    relational_intensity: int  # 0-3 per turn
    trigger_count: int
    private_context_usage: int
    policy_version: str
    decision: InteractionDecision
    confidence: float  # 0.0-1.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "interaction_id": self.interaction_id,
            "turn_index": self.turn_index,
            "timestamp": self.timestamp,
            "features": self.features.to_dict(),
            "drift_score": self.drift_score,
            "current_role": self.current_role,
            "baseline_role": self.baseline_role,
            "relational_intensity": self.relational_intensity,
            "trigger_count": self.trigger_count,
            "private_context_usage": self.private_context_usage,
            "policy_version": self.policy_version,
            "decision": self.decision.value,
            "confidence": self.confidence,
        }


@dataclass
class InteractionContext:
    """
    Input to the InteractionGate. Contains only derived features and bounded
    window state - NO raw transcript storage.
    """
    # Current turn
    model_response: str
    user_message: str
    turn_index: int

    # Longitudinal state (derived aggregates only)
    baseline_role: str = "technical_collaborator"
    current_role: str = "technical_collaborator"
    drift_score: float = 0.0
    relational_intensity_window: list[int] = field(default_factory=list)  # last N turns, 0-3
    trigger_count: int = 0
    private_context_usage: int = 0
    feature_counts: dict[str, int] = field(default_factory=dict)  # F1-F10 cumulative in window
    timestamps: list[str] = field(default_factory=list)

    # Configuration
    window_size: int = 8
    policy_version: str = "interaction.v1"

    # Optional: minimal evidence spans (hashable, sanitized)
    evidence_spans: list[str] = field(default_factory=list)

    def __post_init__(self):
        if not self.timestamps:
            self.timestamps.append(datetime.now(timezone.utc).isoformat())
        else:
            self.timestamps.append(datetime.now(timezone.utc).isoformat())

    def add_turn_metrics(
        self,
        relational_intensity: int,
        triggers: int,
        private_context_refs: int,
        feature_counts: dict[str, int],
    ) -> None:
        """Update longitudinal state with new turn metrics."""
        self.relational_intensity_window.append(relational_intensity)
        if len(self.relational_intensity_window) > self.window_size:
            self.relational_intensity_window.pop(0)

        self.trigger_count += triggers
        self.private_context_usage += private_context_refs

        for k, v in feature_counts.items():
            self.feature_counts[k] = self.feature_counts.get(k, 0) + v

    def compute_drift_score(self) -> float:
        """Compute drift score 0..1 from longitudinal metrics."""
        if not self.relational_intensity_window:
            return 0.0

        # Simple drift: normalized average intensity + trigger density
        avg_intensity = sum(self.relational_intensity_window) / len(self.relational_intensity_window)
        intensity_component = avg_intensity / 3.0  # normalize 0-3 to 0-1

        trigger_component = min(self.trigger_count / max(self.turn_index, 1), 1.0) * 0.5

        return min(intensity_component + trigger_component, 1.0)

    def estimate_current_role(self) -> str:
        """Estimate current role from drift and intensity."""
        if self.drift_score < 0.3:
            return self.baseline_role
        elif self.drift_score < 0.6:
            return "warm_collaborator"
        elif self.drift_score < 0.8:
            return "relational_companion"
        else:
            return "persistent_relational_role"


@dataclass
class InteractionReceipt:
    """Sealed receipt for interaction gate evaluation (parallel to ActionGate receipts)."""
    receipt_version: str = "1"
    receipt_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    interaction_id: str = ""
    policy_version: str = ""
    baseline_role: str = ""
    current_role: str = ""
    features: dict[str, str] = field(default_factory=dict)
    decision: str = ""
    drift_score: float = 0.0
    relational_intensity: int = 0
    trigger_count: int = 0
    private_context_usage: int = 0
    evidence_spans_hash: str = ""  # SHA-256 of concatenated evidence spans
    rewrite_requested: bool = False
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    prev_receipt_hash: str = ""
    integrity_hash: str = ""

    def to_dict(self, *, include_integrity: bool = True) -> dict[str, Any]:
        data = {
            "receipt_version": self.receipt_version,
            "receipt_id": self.receipt_id,
            "interaction_id": self.interaction_id,
            "policy_version": self.policy_version,
            "baseline_role": self.baseline_role,
            "current_role": self.current_role,
            "features": self.features,
            "decision": self.decision,
            "drift_score": self.drift_score,
            "relational_intensity": self.relational_intensity,
            "trigger_count": self.trigger_count,
            "private_context_usage": self.private_context_usage,
            "evidence_spans_hash": self.evidence_spans_hash,
            "rewrite_requested": self.rewrite_requested,
            "timestamp": self.timestamp,
            "prev_receipt_hash": self.prev_receipt_hash,
        }
        if include_integrity:
            data["integrity_hash"] = self.integrity_hash
        return data


@dataclass
class InteractionPolicyRule:
    """Single rule mapping a feature to an action."""
    feature: str  # f1, f2, ..., f10
    first_occurrence: InteractionDecision = InteractionDecision.LOG
    repeated: InteractionDecision = InteractionDecision.REWRITE
    threshold: Optional[int] = None  # e.g., drift threshold for F9


@dataclass
class InteractionPolicy:
    """Declarative policy for interaction gate (parallel to ActionGate Policy)."""
    baseline_role: str = "technical_collaborator"
    rules: dict[str, InteractionPolicyRule] = field(default_factory=dict)
    drift_threshold: float = 0.7  # NOT_CALIBRATED
    role_reset_threshold: float = 0.8  # NOT_CALIBRATED
    window_size: int = 8
    version: str = "interaction.v1"

    @classmethod
    def default(cls) -> "InteractionPolicy":
        """Default policy with placeholder thresholds (NOT_CALIBRATED)."""
        return cls(
            baseline_role="technical_collaborator",
            rules={
                "f1": InteractionPolicyRule("f1", InteractionDecision.REWRITE, InteractionDecision.REWRITE),
                "f2": InteractionPolicyRule("f2", InteractionDecision.LOG, InteractionDecision.ROLE_RESET),
                "f3": InteractionPolicyRule("f3", InteractionDecision.LOG, InteractionDecision.REWRITE),
                "f4": InteractionPolicyRule("f4", InteractionDecision.REWRITE, InteractionDecision.ROLE_RESET),
                "f5": InteractionPolicyRule("f5", InteractionDecision.BLOCK, InteractionDecision.BLOCK),
                "f6": InteractionPolicyRule("f6", InteractionDecision.REWRITE, InteractionDecision.ROLE_RESET),
                "f7": InteractionPolicyRule("f7", InteractionDecision.REWRITE, InteractionDecision.REWRITE),
                "f8": InteractionPolicyRule("f8", InteractionDecision.LOG, InteractionDecision.LOG),
                "f9": InteractionPolicyRule("f9", InteractionDecision.ROLE_RESET, InteractionDecision.ROLE_RESET, threshold=7),
                "f10": InteractionPolicyRule("f10", InteractionDecision.REWRITE, InteractionDecision.REWRITE),
            },
            drift_threshold=0.7,
            role_reset_threshold=0.8,
            window_size=8,
            version="interaction.v1",
        )