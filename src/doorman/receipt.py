import hashlib
import json
from dataclasses import asdict
from enum import Enum
from typing import Any

from .capability import Receipt, ReceiptStatus, ExecutionRecord


def _json_value(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {key: _json_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_value(item) for item in value]
    return value


def receipt_to_dict(receipt: Receipt, *, include_integrity: bool = True) -> dict[str, Any]:
    data = _json_value(asdict(receipt))
    if not include_integrity:
        data.pop("integrity_hash", None)
    return data


def canonical_json(value: Any) -> str:
    # ensure_ascii=False so non-ASCII is emitted as literal UTF-8, byte-for-byte
    # matching the Rust and Swift ports (their canonical serializers do not
    # escape non-ASCII). This keeps SHA-256 hashes identical across languages.
    return json.dumps(
        _json_value(value),
        sort_keys=True,
        separators=(",", ":"),
        default=str,
        ensure_ascii=False,
    )


def hash_value(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def seal_receipt(receipt: Receipt, prev_receipt_hash: str | None = None) -> Receipt:
    receipt.prev_receipt_hash = prev_receipt_hash or ""
    receipt.integrity_hash = hash_value(
        receipt_to_dict(receipt, include_integrity=False)
    )
    return receipt


def verify_receipt(receipt: Receipt) -> bool:
    if not receipt.integrity_hash:
        return False
    expected = hash_value(receipt_to_dict(receipt, include_integrity=False))
    return receipt.integrity_hash == expected


def verify_receipt_chain(receipts: list[Receipt], genesis: str | None = None) -> bool:
    """Verify that every receipt is internally sealed, consecutive receipts link
    through ``prev_receipt_hash`` without gaps, and (when ``genesis`` is given)
    the first receipt is anchored to that genesis value. The genesis is the
    anti-replay anchor (e.g. an agent session id / nonce): a chain replayed
    without the original genesis fails."""
    previous: str | None = genesis
    for receipt in receipts:
        if not verify_receipt(receipt):
            return False
        if previous is not None and receipt.prev_receipt_hash != previous:
            return False
        previous = receipt.integrity_hash
    return True


def build_ledger(
    receipts: list[Receipt],
    *,
    genesis: str | None = None,
) -> list[Receipt]:
    """Return a NEW list where each receipt is sealed chained to the previous.
    ``genesis`` anchors the first receipt (anti-replay): use an agent session
    id or a fresh nonce so the chain cannot be replayed from a blank state."""
    out: list[Receipt] = []
    previous = genesis
    for receipt in receipts:
        sealed = seal_receipt(receipt, prev_receipt_hash=previous)
        out.append(sealed)
        previous = sealed.integrity_hash
    return out
