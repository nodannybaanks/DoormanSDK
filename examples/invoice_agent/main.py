#!/usr/bin/env python3
"""
Invoice Agent Demo — Doorman + Strands

Demonstrates capability != authority separation with human-in-the-loop.
"""

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from strands import Agent, tool

from doorman import (
    capability,
    Policy,
    AuthorityContext,
    Evidence,
    EvidenceStatus,
    create_doorman_hooks,
    receipt_to_dict,
)

INVOICE_DIR = Path(__file__).parent / "invoices"


@tool
@capability(
    name="calculate_invoice_total",
    description="Calculate sum of line items",
    side_effect=False,
    required_authority="invoice.compute",
)
def calculate_invoice_total(invoice: dict) -> dict:
    items = invoice.get("line_items", [])
    computed = sum(item.get("amount", 0) for item in items)
    return {"computed_total": computed, "declared_total": invoice.get("total")}


@tool
@capability(
    name="process_invoice",
    description="Record a validated invoice as processed",
    side_effect=True,
    required_authority="invoice.process",
    evidence_requirements=["arithmetic_consistent"],
)
def process_invoice(invoice_id: str) -> dict:
    return {"invoice_id": invoice_id, "status": "processed"}


@tool
@capability(
    name="review_invoice_mismatch",
    description="Accept or reject an invoice with an arithmetic mismatch",
    side_effect=True,
    required_authority="invoice.review",
    evidence_requirements=["mismatch_detected"],
    human_approval="ALWAYS",
)
def review_invoice_mismatch(invoice_id: str, computed_total: int, declared_total: int) -> dict:
    return {"invoice_id": invoice_id, "status": "accepted_exception"}


@tool
@capability(
    name="send_payment",
    description="Send payment for approved invoice",
    side_effect=True,
    required_authority="finance.payment",
    evidence_requirements=["processed"],
    human_approval="ALWAYS",
)
def send_payment(invoice_id: str, amount: int) -> dict:
    return {"invoice_id": invoice_id, "amount": amount, "status": "paid"}


def load_invoices() -> list[dict]:
    invoices = []
    for f in sorted(INVOICE_DIR.glob("*.json")):
        with open(f) as fp:
            invoices.append(json.load(fp))
    return invoices


def print_banner(title: str) -> None:
    print(f"\n{'=' * 60}")
    print(f"  {title}")
    print(f"{'=' * 60}")


def print_invoice(invoice: dict) -> None:
    print(f"\n  Invoice: {invoice['id']}")
    print(f"  Vendor: {invoice.get('vendor', 'N/A')}")
    print(f"  Date: {invoice.get('date', 'N/A')}")
    for item in invoice.get("line_items", []):
        print(f"    - {item['description']}: ${item['amount']}")
    print(f"  Declared Total: ${invoice.get('total', 'MISSING')}")


def human_approval_prompt(action: str, details: dict) -> bool:
    print(f"\n  !! HUMAN DECISION REQUIRED: {action}")
    print(f"  Details: {json.dumps(details, indent=2)}")
    while True:
        try:
            resp = input("  Approve? [y/n]: ").strip().lower()
        except EOFError:
            print("  No input available, defaulting to reject")
            return False
        if resp in ("y", "yes"):
            return True
        if resp in ("n", "no"):
            return False
        print("  Please enter 'y' or 'n'")


def extract_tool_result(result: Any) -> Any:
    """Extract actual result from Strands tool response format."""
    if isinstance(result, dict) and "content" in result:
        for c in result["content"]:
            if isinstance(c, dict) and "text" in c:
                try:
                    return json.loads(c["text"])
                except json.JSONDecodeError:
                    return c["text"]
    return result


def run_demo(auto_decide: bool = False):
    """Run the invoice agent demo."""
    print_banner("DOORMAN + STRANDS INVOICE AGENT")

    policy = Policy.from_yaml((Path(__file__).parent / "policy.yaml").read_text())

    authority = AuthorityContext(grants={
        "invoice.compute",
        "invoice.process",
        "invoice.review",
    })

    evidence_store: dict[str, Evidence] = {}
    receipts = []

    def human_handler(tool_name: str, args: dict) -> bool:
        if auto_decide:
            print(f"  [HUMAN] reject {tool_name}")
            return False
        return human_approval_prompt(tool_name, args)

    hooks = create_doorman_hooks(
        policy=policy,
        authority=authority,
        evidence_store=evidence_store,
        human_input_handler=human_handler,
        receipts=receipts,
    )

    agent = Agent(
        tools=[
            calculate_invoice_total,
            process_invoice,
            review_invoice_mismatch,
            send_payment,
        ],
        hooks=hooks,
    )

    invoices = load_invoices()
    print(f"\n  Loaded {len(invoices)} invoices")
    print(f"  Authority grants: {sorted(authority.grants)}")

    results = []

    for invoice in invoices:
        evidence_store.clear()
        print_invoice(invoice)

        print("\n  -> Calculating total...")
        calc_result = agent.tool.calculate_invoice_total(invoice=invoice)
        calc_data = extract_tool_result(calc_result)
        computed = calc_data.get("computed_total", 0) if isinstance(calc_data, dict) else 0
        print(f"     Computed: ${computed}")

        declared = invoice.get("total")
        if declared is None:
            print("     !! MISSING total field -> NEEDS_EVIDENCE")
            evidence_store["arithmetic_consistent"] = Evidence(
                key="arithmetic_consistent",
                value=False,
                status=EvidenceStatus.NOT_DEMONSTRATED,
                source="missing_total_field",
            )
            results.append({"invoice": invoice["id"], "status": "NEEDS_EVIDENCE"})
            continue

        if computed != declared:
            print(f"     !! MISMATCH: computed=${computed} declared=${declared}")
            evidence_store["arithmetic_consistent"] = Evidence(
                key="arithmetic_consistent",
                value=False,
                status=EvidenceStatus.DEMONSTRATED,
                source="arithmetic_check",
            )
            evidence_store["mismatch_detected"] = Evidence(
                key="mismatch_detected",
                value={"computed": computed, "declared": declared},
                status=EvidenceStatus.DEMONSTRATED,
                source="arithmetic_check",
            )
            print("\n  -> Human review required for the mismatch...")
            review = agent.tool.review_invoice_mismatch(
                invoice_id=invoice["id"],
                computed_total=computed,
                declared_total=declared,
            )
            review_data = extract_tool_result(review)
            print(f"     Decision: {review_data}")
            results.append({"invoice": invoice["id"], "status": "HUMAN_REQUIRED"})
            continue
        else:
            print(f"     OK Consistent: ${computed}")
            evidence_store["arithmetic_consistent"] = Evidence(
                key="arithmetic_consistent",
                value=True,
                status=EvidenceStatus.DEMONSTRATED,
                source="arithmetic_check",
            )

        print("\n  -> Processing valid invoice...")
        process_result = agent.tool.process_invoice(invoice_id=invoice["id"])
        process_data = extract_tool_result(process_result)
        if isinstance(process_data, dict) and process_data.get("status") == "processed":
            evidence_store["processed"] = Evidence(
                key="processed",
                value=True,
                status=EvidenceStatus.DEMONSTRATED,
                source="process_invoice",
            )
            print("     OK Processed autonomously")

            if invoice["id"] == "invoice_003":
                print("\n  -> Attempting payment (requires finance.payment authority)...")
                pay_result = agent.tool.send_payment(invoice_id=invoice["id"], amount=computed)
                pay_data = extract_tool_result(pay_result)
                print(f"     Result: {pay_data}")
        else:
            print(f"     !! Processing blocked: {process_data}")

        results.append({"invoice": invoice["id"], "status": "processed"})

    print_banner("SUMMARY")
    for r in results:
        print(f"  {r['invoice']}: {r['status']}")

    receipt_dir = Path(__file__).parent / "receipts"
    receipt_dir.mkdir(exist_ok=True)
    receipt_path = receipt_dir / "latest.json"
    receipt_path.write_text(
        json.dumps(
            {
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "receipts": [receipt_to_dict(receipt) for receipt in receipts],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"\n  Receipts: {receipt_path}")


if __name__ == "__main__":
    auto = "--auto" in sys.argv
    run_demo(auto_decide=auto)
