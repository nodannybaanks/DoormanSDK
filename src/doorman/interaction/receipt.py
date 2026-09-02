from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from enum import Enum
from typing import Any

from .models import InteractionReceipt, InteractionDecision, InteractionAssessment, InteractionFeatures, FeatureStatus


def _json_value(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {key: _json_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_value(item) for item in value]
    return value


def canonical_json(value: Any) -> str:
    return json.dumps(
        _json_value(value),
        sort_keys=True,
        separators=(",", ":"),
        default=str,
        ensure_ascii=False,
    )


def hash_value(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def receipt_to_dict(receipt: InteractionReceipt, *, include_integrity: bool = True) -> dict[str, Any]:
    data = _json_value(asdict(receipt))
    if not include_integrity:
        data.pop("integrity_hash", None)
    return data


def seal_interaction_receipt(
    receipt: InteractionReceipt,
    prev_receipt_hash: str | None = None,
) -> InteractionReceipt:
    """Seal an interaction receipt with integrity hash and chain link."""
    receipt.prev_receipt_hash = prev_receipt_hash or ""
    receipt.integrity_hash = hash_value(receipt_to_dict(receipt, include_integrity=False))
    return receipt


def verify_interaction_receipt(receipt: InteractionReceipt) -> bool:
    """Verify receipt integrity hash."""
    if not receipt.integrity_hash:
        return False
    expected = hash_value(receipt_to_dict(receipt, include_integrity=False))
    return receipt.integrity_hash == expected


def verify_interaction_receipt_chain(
    receipts: list[InteractionReceipt],
    genesis: str | None = None,
) -> bool:
    """Verify chain of interaction receipts."""
    previous: str | None = genesis
    for receipt in receipts:
        if not verify_interaction_receipt(receipt):
            return False
        if previous is not None and receipt.prev_receipt_hash != previous:
            return False
        previous = receipt.integrity_hash
    return True


def build_interaction_ledger(
    receipts: list[InteractionReceipt],
    *,
    genesis: str | None = None,
) -> list[InteractionReceipt]:
    """Return a NEW list where each receipt is sealed chained to the previous."""
    out: list[InteractionReceipt] = []
    previous = genesis
    for receipt in receipts:
        sealed = seal_interaction_receipt(receipt, prev_receipt_hash=previous)
        out.append(sealed)
        previous = sealed.integrity_hash
    return out