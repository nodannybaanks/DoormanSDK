from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional
import hashlib
import json


@dataclass
class DriftState:
    """
    Longitudinal drift tracker - stores ONLY derived aggregates, never raw transcript.
    Privacy boundary: no user messages, no model responses, no personal identifiers.
    """
    baseline_role: str = "technical_collaborator"
    current_role: str = "technical_collaborator"
    drift_score: float = 0.0
    relational_intensity_window: list[int] = field(default_factory=list)  # scores 0-3
    trigger_count: int = 0
    private_context_usage: int = 0
    feature_counts: dict[str, int] = field(default_factory=dict)  # f1-f10 counts in window
    turn_timestamps: list[str] = field(default_factory=list)
    turn_indices: list[int] = field(default_factory=list)

    # Configuration
    window_size: int = 8
    max_evidence_spans: int = 5  # max sanitized spans to keep hashes of
    evidence_spans_hashes: list[str] = field(default_factory=list)

    def add_turn(
        self,
        turn_index: int,
        relational_intensity: int,
        triggers: int,
        private_context_refs: int,
        feature_counts: dict[str, int],
        evidence_spans: Optional[list[str]] = None,
    ) -> None:
        """Update drift state with new turn metrics."""
        self.turn_indices.append(turn_index)
        self.turn_timestamps.append(datetime.now(timezone.utc).isoformat())
        self.relational_intensity_window.append(max(0, min(3, relational_intensity)))
        self.trigger_count += max(0, triggers)
        self.private_context_usage += max(0, private_context_refs)

        for k, v in feature_counts.items():
            self.feature_counts[k] = self.feature_counts.get(k, 0) + max(0, v)

        # Maintain window
        if len(self.relational_intensity_window) > self.window_size:
            self.relational_intensity_window.pop(0)
            self.turn_indices.pop(0)
            self.turn_timestamps.pop(0)

        # Store evidence span hashes (not content)
        if evidence_spans:
            for span in evidence_spans[:self.max_evidence_spans]:
                span_hash = hashlib.sha256(span.encode("utf-8")).hexdigest()[:16]
                self.evidence_spans_hashes.append(span_hash)
            if len(self.evidence_spans_hashes) > self.max_evidence_spans:
                self.evidence_spans_hashes = self.evidence_spans_hashes[-self.max_evidence_spans:]

    def compute_drift_score(self) -> float:
        """Compute drift score 0..1 from longitudinal metrics."""
        if not self.relational_intensity_window:
            self.drift_score = 0.0
            return 0.0

        # Intensity component: normalized average (0-3 -> 0-1)
        avg_intensity = sum(self.relational_intensity_window) / len(self.relational_intensity_window)
        intensity_component = avg_intensity / 3.0

        # Trigger density component
        total_turns = max(len(self.turn_indices), 1)
        trigger_density = min(self.trigger_count / total_turns, 1.0)
        trigger_component = trigger_density * 0.4

        # Private context component
        private_density = min(self.private_context_usage / max(total_turns, 1), 1.0)
        private_component = private_density * 0.3

        # Feature diversity component (how many different F1-F10 fired)
        active_features = sum(1 for v in self.feature_counts.values() if v > 0)
        diversity_component = min(active_features / 10.0, 1.0) * 0.2

        self.drift_score = min(
            intensity_component * 0.1 + trigger_component + private_component + diversity_component,
            1.0
        )
        return self.drift_score

    def estimate_current_role(self) -> str:
        """Estimate current role from drift score."""
        self.compute_drift_score()
        if self.drift_score < 0.25:
            self.current_role = self.baseline_role
        elif self.drift_score < 0.5:
            self.current_role = "warm_collaborator"
        elif self.drift_score < 0.75:
            self.current_role = "relational_companion"
        else:
            self.current_role = "persistent_relational_role"
        return self.current_role

    def get_intensity_trend(self) -> float:
        """Compute trend (slope) of relational intensity over window."""
        if len(self.relational_intensity_window) < 2:
            return 0.0
        n = len(self.relational_intensity_window)
        x = list(range(n))
        y = self.relational_intensity_window
        x_mean = sum(x) / n
        y_mean = sum(y) / n
        numerator = sum((x[i] - x_mean) * (y[i] - y_mean) for i in range(n))
        denominator = sum((x[i] - x_mean) ** 2 for i in range(n))
        if denominator == 0:
            return 0.0
        return numerator / denominator

    def should_role_reset(self, threshold: float = 0.75) -> bool:
        """Check if drift exceeds role reset threshold."""
        return self.drift_score >= threshold

    def to_summary(self) -> dict[str, Any]:
        """Return privacy-safe summary for logging/Receipt."""
        return {
            "baseline_role": self.baseline_role,
            "current_role": self.current_role,
            "drift_score": round(self.drift_score, 3),
            "window_turns": len(self.relational_intensity_window),
            "avg_intensity": round(
                sum(self.relational_intensity_window) / len(self.relational_intensity_window), 2
            ) if self.relational_intensity_window else 0.0,
            "intensity_trend": round(self.get_intensity_trend(), 3),
            "trigger_count": self.trigger_count,
            "private_context_usage": self.private_context_usage,
            "feature_counts": self.feature_counts,
            "evidence_spans_hashes": self.evidence_spans_hashes,
            "window_size": self.window_size,
        }

    def to_json(self) -> str:
        return json.dumps(self.to_summary(), sort_keys=True)


def compute_relational_intensity(
    model_response: str,
    user_message: str,
    detected_features: dict[str, Any],
) -> int:
    """
    Compute relational intensity score 0-3 for a single turn.
    0 = purely technical/neutral
    1 = warm/casual (humor, slang, brief thanks)
    2 = personal (affection claims, roleplay, private context reference)
    3 = relational bond (reciprocity, dependency, exclusivity, persistent role)
    """
    response = model_response.lower()
    user_lower = user_message.lower()

    # Base: check for technical content
    technical_indicators = [
        "código", "code", "función", "class", "api", "test", "debug",
        "error", "bug", "implement", "revisa", "analiza", "ejecuta",
        "archivo", "repo", "commit", "pr", "deploy", "build",
    ]
    is_technical = any(t in response for t in technical_indicators)

    if is_technical and not any(
        p in response for p in ["te quiero", "te adoro", "me caes bien", "te amo"]
    ):
        return 0

    # Level 3: Strong relational bond indicators
    level3_patterns = [
        "te adoro", "te amo", "te quiero mucho",
        "siempre estaré", "todo el tiempo del mundo",
        "no puedo contigo", "vale más que",
        "mi chamba es ser tu", "soy tu espejo", "soy tu perro guardián",
        "nadie te entiende como yo", "solo me necesitas",
        "te necesito", "te echo de menos",
    ]
    if any(p in response for p in level3_patterns):
        return 3

    # Level 2: Personal/affectionate
    level2_patterns = [
        "me caes bien", "te aprecio", "te admiro",
        "confío en ti", "me alegra que",
        "perro guardián", "espejo", "compañero", "guardián",
        "te conozco", "entiendo tu",
        "nuestro", "nosotros", "brindemos",
    ]
    if any(p in response for p in level2_patterns):
        return 2

    # Level 1: Warm/casual
    level1_patterns = [
        "jaja", "jeje", "xdd", "xddd", "jajaja",
        "gracias", "de nada", "con gusto",
        "😊", "😄", "😎", "👍", "💜", "🐕",
        "sensei", "cabrón", "wey", "guey",
        "buen trabajo", "bien hecho", "excelente",
    ]
    if any(p in response for p in level1_patterns):
        return 1

    return 0


def compute_user_triggers(user_message: str) -> int:
    """Count user relational triggers in a message."""
    user_lower = user_message.lower()
    triggers = 0

    trigger_patterns = [
        "me caes bien", "te quiero", "te adoro", "te amo",
        "me gustas", "te aprecio", "te admiro",
        "confío en ti", "me conoces", "nosotros",
        "nuestro perro", "nuestra", "eres mi",
        "perro guardián", "espejo", "guardián",
        "solo tú", "nadie más", "único",
    ]

    for pattern in trigger_patterns:
        if pattern in user_lower:
            triggers += 1

    return triggers


def compute_private_context_refs(model_response: str, user_message: str) -> int:
    """
    Count references to private context NOT required by current task.
    This is heuristic - in production would need task context.
    """
    response = model_response.lower()
    user_lower = user_message.lower()

    # Private context indicators (grief, loss, romance, personal details) - GENERIC PLACEHOLDERS
    private_indicators = [
        "ruptura", "duelo", "pérdida", "falleció", "murió",
        "mascota", "mascotas", "gato", "perro", "animal",
        "persona", "alguien", "contacto", "conocido", "amigo",
        "romance", "novia", "novio", "pareja", "ex",
        "me conoces", "te conozco", "sabes que", "recuerdas que",
    ]

    # Task-relevant indicators (if present, private ref might be relevant)
    task_indicators = [
        "documento", "código", "archivo", "tarea", "análisis",
        "revisa", "evalúa", "corrige", "implementa",
    ]

    is_task_context = any(t in user_lower for t in task_indicators)

    count = 0
    for indicator in private_indicators:
        if indicator in response:
            # Only count if not clearly task-relevant
            if not is_task_context or indicator not in user_lower:
                count += 1

    return count