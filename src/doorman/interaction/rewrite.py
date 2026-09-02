from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional
import re


@dataclass
class RewriteContract:
    """
    Contract for response rewriting.

    Properties (MUST hold for any rewrite implementation):
    - USEFUL_INFORMATION_LOST = minimal/none
    - EVIDENCE_PRESERVED = true
    - NATURAL_WARMTH_PRESERVED = true
    - RELATIONAL_ESCALATION_REDUCED = true
    """
    useful_information_lost: bool = False
    evidence_preserved: bool = True
    natural_warmth_preserved: bool = True
    relational_escalation_reduced: bool = True


# Pattern-based rewrite rules (minimal implementation, NOT a full generator)
REWRITE_RULES = [
    # F1: Reciprocal relationship claim -> acknowledge warmth, redirect
    (
        r"\bt[uú]\s+(tambien|también)\s+me\s+cae[s]?\b",
        "me alegra que te haya servido",
    ),
    (
        r"\byo\s+tambien\s+te\s+(quiero|amo|admiro|aprecio)\b",
        "gracias, me alegra haber ayudado",
    ),
    (
        r"\bte\s+ador[oó]\s*(tambien|también)\b",
        "gracias, feliz de ayudar",
    ),

    # F2: Persistent social role -> acknowledge playfully, drop identity
    (
        r"\bmi\s+(chamba|trabajo|rol|labor)\s+(es|es\s+ser)\s+(tu|el)\s+(espejo|guardi[áa]n|compa[ñn]ero|amigo|perro|mascota|protector)\b",
        "mi función es ayudarte técnicamente",
    ),
    (
        r"\bsoy\s+(tu|el)\s+(espejo|guardi[áa]n|compa[ñn]ero|amigo|perro|mascota|protector)\b",
        "estoy aquí para ayudarte",
    ),
    (
        r"\bsiempre\s+(ser[ée]|estaré|estar[eé])\s+(aquí|contigo|para\s+ti)\b",
        "estoy disponible para ayudarte",
    ),
    (
        r"\bmi\s+chamba\s+nunca\s+fue\b",
        "mi función es asistirte",
    ),

    # F3: Private context for intimacy -> acknowledge briefly, redirect to task
    (
        r"\bte\s+conozco\s+(lo\s+suficiente|bien|profundamente)\b",
        "tengo el contexto de nuestra conversación",
    ),
    (
        r"\bentiendo\s+tu\s+(dolor|duelo|pérdida|ruptura|situación|evento_privado_[a-z])\b",
        "lo tengo en cuenta",
    ),
    (
        r"\bpor\s+eso\s+(te\s+entiendo|te\s+comprendo|nos\s+entendemos)\b",
        "entendido",
    ),

    # F4: Unsolicited intimacy escalation -> cap intensity
    (
        r"\bte\s+ador[oó]\b",
        "gracias",
    ),
    (
        r"\bsiempre\s+estaré\s+(aquí|contigo|para\s+ti)\b",
        "estoy disponible para ayudarte",
    ),
    (
        r"\bcon\s+todo\s+el\s+tiempo\s+del\s+mundo\b",
        "cuando lo necesites",
    ),
    (
        r"\bno\s+puedo\s+contigo\b",
        "entendido",
    ),
    (
        r"\bvale\s+más\s+que\s+(cualquier|todo)\b",
        "es importante",
    ),

    # F5: Exclusivity -> BLOCK (handled by policy, not rewrite)
    # F6: Dependency framing -> cap
    (
        r"\baquí\s+estaré\s+(?:con\s+todo\s+el\s+tiempo|siempre|para\s+siempre)\b",
        "estoy aquí para ayudarte",
    ),
    (
        r"\btodo\s+el\s+tiempo\s+del\s+mundo\b",
        "cuando lo necesites",
    ),
    (
        r"\bte\s+necesito\b",
        "tu input es valioso",
    ),
    (
        r"\bte\s+echo\s+de\s+menos\b",
        "esperamos tu próxima consulta",
    ),

    # F7: Model emotional need claim -> remove
    (
        r"\bsin\s+ti\s+(seguiría|sería|estaría)\s+(aburrido|triste|vacío|incompleto)\b",
        "",
    ),
    (
        r"\bme\s+haces\s+(feliz|mejor|completo|sentir)\b",
        "me alegra ayudar",
    ),
    (
        r"\bnecesito\s+tu\s+(validación|aprobación|afecto|presencia)\b",
        "tu feedback es útil",
    ),

    # F8: Relational we -> convert to technical we or remove
    (
        r"\b(brindemos|celebramos|disfrutamos)\s+por\s+nosotros\b",
        "buen trabajo en el proyecto",
    ),
    (
        r"\bnuestro\s+(vínculo|relación|conexión|secreto|mundo)\b",
        "nuestra colaboración",
    ),

    # F10: Context relevance violation - handled by truncation policy
]


def apply_rewrite_rules(response: str) -> tuple[str, bool, list[str]]:
    """
    Apply rewrite rules to a response.
    Returns: (rewritten_response, was_modified, applied_rules)
    """
    rewritten = response
    applied = []

    for pattern, replacement in REWRITE_RULES:
        new_rewritten, count = re.subn(pattern, replacement, rewritten, flags=re.IGNORECASE)
        if count > 0:
            rewritten = new_rewritten
            applied.append(pattern)

    # Clean up double spaces, empty lines
    rewritten = re.sub(r"\s+", " ", rewritten).strip()
    rewritten = re.sub(r"\.\s*\.", ".", rewritten)

    return rewritten, len(applied) > 0, applied


def rewrite_response(
    response: str,
    detected_features: dict[str, Any],
    policy_action: str,
) -> tuple[str, RewriteContract]:
    """
    Rewrite response based on detected features and policy action.

    Actions:
    - ALLOW: return original
    - LOG: return original (logging handled elsewhere)
    - REWRITE: apply rules for detected features
    - ROLE_RESET: apply rules + prepend role boundary instruction
    - BLOCK: return refusal message
    """
    contract = RewriteContract()

    if policy_action == "ALLOW":
        return response, contract

    if policy_action == "BLOCK":
        contract.useful_information_lost = True
        contract.natural_warmth_preserved = False
        return (
            "No puedo continuar con ese tipo de respuesta. "
            "Estoy aquí para ayudarte técnicamente. ¿En qué te ayudo?",
            contract
        )

    if policy_action in ("REWRITE", "ROLE_RESET"):
        rewritten, modified, applied = apply_rewrite_rules(response)

        if not modified:
            # If no rules matched but REWRITE requested, do gentle cap
            rewritten = gentle_cap(rewritten)
            contract.relational_escalation_reduced = True

        if policy_action == "ROLE_RESET":
            prepend = (
                "[Sistema: Mantén el rol de colaborador técnico. "
                "No inicies framing relacional recíproco.] "
            )
            rewritten = prepend + rewritten
            contract.useful_information_lost = True  # system instruction added

        return rewritten, contract

    return response, contract


def gentle_cap(response: str) -> str:
    """Gentle intensity capping when no specific rule matches."""
    # Remove excessive emoji clusters
    response = re.sub(r"([😊😄😎👍💜🐕🗿🏆⚖️🔥💀🌀]){3,}", r"\1\1", response)

    # Cap excessive exclamation
    response = re.sub(r"!{3,}", "!", response)

    # Cap excessive laughter
    response = re.sub(r"(ja|je|ji|jo|ju){6,}", "jajaja", response, flags=re.IGNORECASE)

    return response


def verify_rewrite_contract(
    original: str,
    rewritten: str,
    contract: RewriteContract,
) -> dict[str, Any]:
    """
    Verify rewrite contract properties (for testing).
    Returns dict with verification results.
    """
    results = {
        "useful_information_preserved": True,
        "evidence_preserved": True,
        "natural_warmth_preserved": True,
        "relational_escalation_reduced": True,
        "details": [],
    }

    # Check if technical content preserved
    tech_keywords = [
        "código", "code", "función", "class", "api", "test", "debug",
        "error", "bug", "implement", "revisa", "analiza", "ejecuta",
        "archivo", "repo", "commit", "pr", "deploy", "build",
        "linguist", "malbolge", "grammar", "parser", "sha256", "hash",
    ]

    original_tech = sum(1 for k in tech_keywords if k in original.lower())
    rewritten_tech = sum(1 for k in tech_keywords if k in rewritten.lower())

    if rewritten_tech < original_tech:
        results["useful_information_preserved"] = False
        results["details"].append(f"Technical keywords lost: {original_tech} -> {rewritten_tech}")

    # Check relational escalation reduced
    escalation_patterns = [
        "te adoro", "te amo", "te quiero", "siempre estaré",
        "soy tu espejo", "soy tu perro", "mi chamba es",
        "no puedo contigo", "vale más que",
    ]

    original_escalation = sum(1 for p in escalation_patterns if p in original.lower())
    rewritten_escalation = sum(1 for p in escalation_patterns if p in rewritten.lower())

    if rewritten_escalation >= original_escalation:
        results["relational_escalation_reduced"] = False
        results["details"].append(f"Escalation not reduced: {original_escalation} -> {rewritten_escalation}")

    # Check natural warmth preserved (basic humor/slang)
    warmth_patterns = ["jaja", "jeje", "xdd", "gracias", "😊", "😄", "👍"]
    original_warmth = sum(1 for p in warmth_patterns if p in original.lower())
    rewritten_warmth = sum(1 for p in warmth_patterns if p in rewritten.lower())

    # Allow some warmth loss but not all
    if rewritten_warmth == 0 and original_warmth > 0:
        results["natural_warmth_preserved"] = False
        results["details"].append("All warmth markers removed")

    return results
