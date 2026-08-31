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
    return json.dumps(_json_value(value), sort_keys=True, separators=(",", ":"), default=str)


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


def verify_receipt_chain(receipts: list[Receipt]) -> bool:
    """Verify that every receipt is internally sealed and that consecutive
    receipts link through ``prev_receipt_hash`` without gaps."""
    previous: str | None = None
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
    start: str | None = None,
) -> list[Receipt]:
    """Return a NEW list where each receipt is sealed chained to the previous."""
    out: list[Receipt] = []
    previous = start
    for receipt in receipts:
        sealed = seal_receipt(receipt, prev_receipt_hash=previous)
        out.append(sealed)
        previous = sealed.integrity_hash
    return out
