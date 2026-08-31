"""Doorman command-line interface."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .protocol import run_stdin
from .receipt import build_ledger, verify_receipt, verify_receipt_chain
from .policy import Policy
from .policy_schema import validate_policy


def _load_json(path: Path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _cmd_gate(args) -> int:
    return run_stdin()


def _cmd_verify(args) -> int:
    data = _load_json(args.receipt)
    if isinstance(data, list):
        ok = verify_chain(data)
    else:
        ok = verify_single(data)
    print("VALID" if ok else "INVALID")
    return 0 if ok else 1


def verify_single(data) -> bool:
    from .protocol import _receipt_from_dict

    receipt = _receipt_from_dict(data)
    return verify_receipt(receipt)


def verify_chain(data) -> bool:
    from .protocol import _receipt_from_dict

    receipts = [_receipt_from_dict(item) for item in data]
    return verify_receipt_chain(receipts)


def _cmd_policy_check(args) -> int:
    path = Path(args.policy)
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() in (".yaml", ".yml"):
        import yaml

        data = yaml.safe_load(text)
    else:
        data = json.loads(text)
    problems = validate_policy(data)
    if problems:
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        return 1
    print("POLICY OK (default_deny=%s, capabilities=%d, roles=%d)" % (
        bool(data.get("default_deny", True)),
        len(data.get("capabilities", {})),
        len(data.get("roles", {})),
    ))
    return 0


def _cmd_ledger(args) -> int:
    data = _load_json(args.ledger)
    if not isinstance(data, list):
        print("ledger must be a JSON array of receipts", file=sys.stderr)
        return 1
    if verify_chain(data):
        print("LEDGER OK")
        return 0
    print("LEDGER BROKEN")
    return 1


def _cmd_registry(args) -> int:
    from .protocol import registry_discover

    print(json.dumps(registry_discover(), indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="doorman", description="Doorman gate CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("gate", help="Read one JSON line on stdin, write one on stdout")
    p.set_defaults(func=_cmd_gate)

    p = sub.add_parser("verify", help="Verify a sealed receipt (or a chain of them)")
    p.add_argument("receipt", type=Path)
    p.set_defaults(func=_cmd_verify)

    p = sub.add_parser("policy", help="Validate a policy document")
    psub = p.add_subparsers(dest="policy_cmd", required=True)
    pc = psub.add_parser("check", help="Validate a policy YAML/JSON file")
    pc.add_argument("policy", type=Path)
    pc.set_defaults(func=_cmd_policy_check)

    p = sub.add_parser("ledger", help="Verify a chain of receipts")
    psub2 = p.add_subparsers(dest="ledger_cmd", required=True)
    lc = psub2.add_parser("verify", help="Verify a ledger file (JSON array)")
    lc.add_argument("ledger", type=Path)
    lc.set_defaults(func=_cmd_ledger)

    p = sub.add_parser("registry", help="Print the wire registry")
    p.set_defaults(func=_cmd_registry)

    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())