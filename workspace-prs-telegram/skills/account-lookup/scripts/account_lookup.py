#!/usr/bin/env python3
"""PRS Account Lookup — queries Oracle DB for account balance, customer info, payments, and exceptions."""

import os
import sys
import json

# Ensure PRS project is on the path for db.connection
PRS_ROOT = r"D:\Antigravity\PaymentRepairSystem-wip\PRS_Fresh"
sys.path.insert(0, PRS_ROOT)

# Load .env from PRS project
from dotenv import load_dotenv
load_dotenv(os.path.join(PRS_ROOT, ".env"))

from db.connection import execute_query


def lookup(account_id: str) -> dict:
    """Look up account balance, customer details, payments, and exceptions."""
    result = {
        "account_id": account_id,
        "balance": None,
        "customer": None,
        "recent_payments": [],
        "exceptions": [],
    }

    # 1. Account Balance (try GLD first, fall back to SRC)
    for table in ("GLD_ACCOUNT_BALANCE", "SRC_ACCOUNT_BALANCE"):
        rows = execute_query(
            f"SELECT available_balance, currency, ach_routing_number, rtp_routing_number, "
            f"rtp_enabled_flag, last_updated FROM {table} WHERE account_id = :1",
            [account_id],
        )
        if rows:
            r = rows[0]
            result["balance"] = {
                "available_balance": float(r[0]) if r[0] is not None else None,
                "currency": r[1],
                "ach_routing": r[2],
                "rtp_routing": r[3],
                "rtp_enabled": r[4] == "Y",
                "last_updated": str(r[5]),
                "source_table": table,
            }
            break

    # 2. Customer Info
    rows = execute_query(
        "SELECT customer_name, contact_info, kyc_status FROM GLD_CUSTOMER_ACCOUNTS WHERE account_id = :1",
        [account_id],
    )
    if rows:
        r = rows[0]
        result["customer"] = {
            "name": r[0],
            "contact": r[1],
            "kyc_status": r[2],
        }

    # 3. Recent Payments (as payer or beneficiary, last 10)
    rows = execute_query(
        "SELECT payment_id, payment_type, amount, currency, status, value_date, "
        "payer_account, beneficiary_account FROM SRC_PAYMENTS_RAW "
        "WHERE (payer_account = :1 OR beneficiary_account = :2) "
        "ORDER BY created_ts DESC FETCH FIRST 10 ROWS ONLY",
        [account_id, account_id],
    )
    for r in rows:
        result["recent_payments"].append({
            "payment_id": r[0],
            "type": r[1],
            "amount": float(r[2]) if r[2] is not None else None,
            "currency": r[3],
            "status": r[4],
            "value_date": str(r[5]),
            "direction": "OUT" if r[6] == account_id else "IN",
        })

    # 4. Payment Exceptions linked to this account
    rows = execute_query(
        "SELECT e.exception_id, e.payment_id, e.exception_code, e.severity, "
        "e.action_state, e.reason_summary FROM STG_PAYMENT_EXCEPTIONS e "
        "JOIN SRC_PAYMENTS_RAW p ON e.payment_id = p.payment_id "
        "WHERE (p.payer_account = :1 OR p.beneficiary_account = :2) "
        "ORDER BY e.created_ts DESC FETCH FIRST 10 ROWS ONLY",
        [account_id, account_id],
    )
    for r in rows:
        result["exceptions"].append({
            "exception_id": r[0],
            "payment_id": r[1],
            "code": r[2],
            "severity": r[3],
            "action_state": r[4],
            "reason": r[5],
        })

    return result


def format_output(data: dict) -> str:
    """Format lookup result for display."""
    lines = [f"🧾 Account: {data['account_id']}"]

    if data["balance"]:
        b = data["balance"]
        bal = f"${b['available_balance']:,.2f}" if b["available_balance"] is not None else "N/A"
        rtp = "Enabled" if b["rtp_enabled"] else "Disabled"
        lines.append(f"💰 Balance: {bal} ({b['currency'] or '?'}) | RTP: {rtp}")
        lines.append(f"   ACH Routing: {b['ach_routing'] or 'N/A'} | RTP Routing: {b['rtp_routing'] or 'N/A'}")
    else:
        lines.append("💰 Balance: Not found")

    if data["customer"]:
        c = data["customer"]
        lines.append(f"👤 Customer: {c['name'] or 'N/A'} | KYC: {c['kyc_status'] or 'N/A'}")
        lines.append(f"   Contact: {c['contact'] or 'N/A'}")
    else:
        lines.append("👤 Customer: Not found")

    pmts = data["recent_payments"]
    if pmts:
        success = sum(1 for p in pmts if p["status"] and p["status"].upper() in ("COMPLETED", "SUCCESS", "PROCESSED"))
        failed = sum(1 for p in pmts if p["status"] and p["status"].upper() in ("FAILED", "REJECTED", "ERROR"))
        lines.append(f"📋 Recent Payments: {len(pmts)} found ({success} successful, {failed} failed)")
        for p in pmts[:5]:
            arrow = "→" if p["direction"] == "OUT" else "←"
            amt = f"${p['amount']:,.2f}" if p["amount"] is not None else "N/A"
            lines.append(f"   {arrow} {p['payment_id']} | {p['type'] or '?'} | {amt} | {p['status']}")
    else:
        lines.append("📋 Recent Payments: None")

    excs = data["exceptions"]
    if excs:
        lines.append(f"⚠️ Exceptions: {len(excs)} found")
        for e in excs:
            lines.append(f"   [{e['severity']}] {e['code']} on {e['payment_id']} — {e['reason'][:100] if e['reason'] else 'N/A'}")
    else:
        lines.append("✅ Exceptions: None")

    return "\n".join(lines)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: account_lookup.py <ACCOUNT_ID>")
        sys.exit(1)

    account_id = sys.argv[1].strip()
    try:
        data = lookup(account_id)
        print(format_output(data))
        print("\n--- Raw JSON ---")
        print(json.dumps(data, indent=2, default=str))
    except Exception as e:
        print(f"❌ Error: {e}")
        sys.exit(1)
