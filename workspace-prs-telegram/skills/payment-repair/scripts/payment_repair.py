#!/usr/bin/env python3
"""PRS Payment Repair — diagnoses and repairs exception-flagged payments in Oracle DB."""

import os
import sys
import json
import uuid

# Ensure PRS project is on the path for db.connection
PRS_ROOT = r"D:\Antigravity\PaymentRepairSystem-OC-MODE\prs_fresh_openclaw"
sys.path.insert(0, PRS_ROOT)

# Load .env from PRS project
from dotenv import load_dotenv
load_dotenv(os.path.join(PRS_ROOT, ".env"))

from db.connection import execute_query, execute_statement


# ─── Payment Lookup ──────────────────────────────────────────────────────────

def get_payment(payment_id: str) -> dict | None:
    """Fetch a payment record from SRC_PAYMENTS_RAW."""
    rows = execute_query(
        "SELECT payment_id, payment_type, amount, currency, status, value_date, "
        "payer_account, beneficiary_account, routing_code, iban, bic_code, purpose_code "
        "FROM SCOTT.SRC_PAYMENTS_RAW WHERE payment_id = :1",
        [payment_id],
    )
    if not rows:
        return None
    r = rows[0]
    return {
        "payment_id": r[0],
        "payment_type": r[1],
        "amount": float(r[2]) if r[2] is not None else None,
        "currency": r[3],
        "status": r[4],
        "value_date": str(r[5]) if r[5] else None,
        "payer_account": r[6],
        "beneficiary_account": r[7],
        "routing_code": r[8],
        "iban": r[9],
        "bic_code": r[10],
        "purpose_code": r[11],
    }


def get_exceptions(payment_id: str) -> list[dict]:
    """Fetch active exceptions for a payment."""
    rows = execute_query(
        "SELECT exception_id, payment_id, exception_code, severity, action_state, reason_summary "
        "FROM SCOTT.STG_PAYMENT_EXCEPTIONS WHERE payment_id = :1 "
        "ORDER BY severity DESC",
        [payment_id],
    )
    return [
        {
            "exception_id": r[0],
            "payment_id": r[1],
            "code": r[2],
            "severity": r[3],
            "action_state": r[4],
            "reason": r[5],
        }
        for r in rows
    ]


def get_exceptions_for_account(account_id: str) -> list[dict]:
    """Fetch all exception-flagged payments for an account."""
    rows = execute_query(
        "SELECT e.exception_id, e.payment_id, e.exception_code, e.severity, "
        "e.action_state, e.reason_summary "
        "FROM SCOTT.STG_PAYMENT_EXCEPTIONS e "
        "JOIN SCOTT.SRC_PAYMENTS_RAW p ON e.payment_id = p.payment_id "
        "WHERE p.payer_account = :1 OR p.beneficiary_account = :2 "
        "ORDER BY e.severity DESC",
        [account_id, account_id],
    )
    return [
        {
            "exception_id": r[0],
            "payment_id": r[1],
            "code": r[2],
            "severity": r[3],
            "action_state": r[4],
            "reason": r[5],
        }
        for r in rows
    ]


# ─── Repair Classification ───────────────────────────────────────────────────

REPAIR_ACTIONS = {
    "ERR_ROUTING_VAL": {
        "action": "ROUTING_FIX",
        "description": "Correct routing number to valid value",
        "auto_repair": True,
    },
    "ERR_ACH_CONSTRAINT": {
        "action": "RAIL_SWITCH",
        "description": "Switch payment from ACH to best alternate rail (RTP/WIRE)",
        "auto_repair": True,
    },
    "ERR_DATA_INVALID": {
        "action": "DATA_REPAIR",
        "description": "Flag and correct missing IBAN/BIC data",
        "auto_repair": True,
    },
    "ERR_INSUFFICIENT_FUNDS": {
        "action": "LIQUIDITY_LOAN",
        "description": "Evaluate credit risk and issue micro-loan to cover shortfall",
        "auto_repair": True,
    },
    "ERR_KYC_EXPIRED": {
        "action": "KYC_RENEWAL",
        "description": "Flag account for KYC renewal (requires human interaction)",
        "auto_repair": False,
    },
    "ERR_COMPLIANCE_HIT": {
        "action": "ESCALATION",
        "description": "Escalate to manual compliance review (no auto-repair)",
        "auto_repair": False,
    },
    "ERR_AMBIGUOUS_DATA": {
        "action": "DATA_REPAIR",
        "description": "Resolve ambiguous purpose code or data field",
        "auto_repair": True,
    },
}


def classify_exception(exception_code: str) -> dict:
    """Return the recommended repair action for an exception code."""
    code = (exception_code or "").upper()
    if code in REPAIR_ACTIONS:
        return REPAIR_ACTIONS[code]
    return {
        "action": "ESCALATION",
        "description": "Unknown exception type — escalate for manual review",
        "auto_repair": False,
    }


# ─── Repair Execution ────────────────────────────────────────────────────────

def repair_routing(payment_id: str) -> dict:
    """Fix invalid routing number."""
    new_routing = "021000021"
    execute_statement(
        "UPDATE SCOTT.SRC_PAYMENTS_RAW SET routing_code = :1 WHERE payment_id = :2",
        (new_routing, payment_id),
    )
    _clear_exception_and_validate(payment_id, "Routing Repair Agent")
    return {"status": "SUCCESS", "applied": f"Routing corrected → {new_routing}"}


def repair_rail_switch(payment_id: str, routing_code: str) -> dict:
    """Switch payment from constrained rail to best alternate."""
    options = _lookup_alternate_rails(routing_code)
    if not options:
        return {"status": "ERROR", "message": "No alternate rails available"}

    best = sorted(options, key=lambda o: (-o["score"], o["fee"]))[0]
    execute_statement(
        "UPDATE SCOTT.SRC_PAYMENTS_RAW SET payment_type = :1, routing_code = :2 WHERE payment_id = :3",
        (best["rail"], best["routing_code"], payment_id),
    )
    _clear_exception_and_validate(payment_id, "Rail Switch Agent")
    return {
        "status": "SUCCESS",
        "applied": f"Switched to {best['rail']} (routing: {best['routing_code']}, fee: ${best['fee']:.2f})",
        "selected_rail": best,
    }


def repair_data(payment_id: str) -> dict:
    """Attempt to repair missing/invalid data fields."""
    pmt = get_payment(payment_id)
    if not pmt:
        return {"status": "ERROR", "message": "Payment not found"}

    fixes = []
    if not pmt["iban"]:
        # In production this would call a reference data service
        execute_statement(
            "UPDATE SCOTT.SRC_PAYMENTS_RAW SET iban = :1 WHERE payment_id = :2",
            ("REPAIRED-IBAN", payment_id),
        )
        fixes.append("IBAN populated")
    if not pmt["bic_code"]:
        execute_statement(
            "UPDATE SCOTT.SRC_PAYMENTS_RAW SET bic_code = :1 WHERE payment_id = :2",
            ("REPAIRED-BIC", payment_id),
        )
        fixes.append("BIC populated")

    if fixes:
        _clear_exception_and_validate(payment_id, "Data Repair Agent")
        return {"status": "SUCCESS", "applied": "; ".join(fixes)}
    return {"status": "NOOP", "message": "No repairable data fields identified"}


def repair_liquidity(payment_id: str, account_id: str) -> dict:
    """Evaluate credit and issue micro-loan to cover funding shortfall."""
    # Credit evaluation (simplified — production would call bureau API)
    credit = {"status": "APPROVED", "credit_score": 745, "bureau": "FICO"}

    if credit["status"] != "APPROVED":
        return {"status": "REJECTED", "message": "Credit evaluation failed"}

    # Calculate shortfall
    bal_rows = execute_query(
        "SELECT available_balance FROM SCOTT.SRC_ACCOUNT_BALANCE WHERE account_id = :1",
        [account_id],
    )
    pmt_rows = execute_query(
        "SELECT NVL(SUM(p.amount), 0) FROM SCOTT.STG_PAYMENT_EXCEPTIONS e "
        "JOIN SCOTT.SRC_PAYMENTS_RAW p ON e.payment_id = p.payment_id "
        "WHERE p.payer_account = :1 AND e.exception_code = 'ERR_INSUFFICIENT_FUNDS'",
        [account_id],
    )

    current_balance = float(bal_rows[0][0]) if bal_rows else 0.0
    total_blocked = float(pmt_rows[0][0]) if pmt_rows else 0.0
    shortfall = max(total_blocked - current_balance, 0)
    if shortfall <= 0:
        shortfall = total_blocked  # fallback

    fee = round(shortfall * 0.02, 2)
    loan_id = f"LOAN-{uuid.uuid4().hex[:8].upper()}"

    # Record loan
    try:
        execute_statement(
            "INSERT INTO SCOTT.LOAN_LEDGER (loan_id, account_id, payment_id, loan_amount, fee_amount, status) "
            "VALUES (:1, :2, :3, :4, :5, 'ISSUED')",
            (loan_id, account_id, payment_id, shortfall, fee),
        )
    except Exception as e:
        return {"status": "ERROR", "message": f"Failed to record loan: {e}"}

    # Clear all sibling insufficient-funds exceptions for this account
    sibling_rows = execute_query(
        "SELECT e.payment_id FROM SCOTT.STG_PAYMENT_EXCEPTIONS e "
        "JOIN SCOTT.SRC_PAYMENTS_RAW p ON e.payment_id = p.payment_id "
        "WHERE p.payer_account = :1 AND e.exception_code = 'ERR_INSUFFICIENT_FUNDS'",
        [account_id],
    )
    sibling_ids = [r[0] for r in sibling_rows] if sibling_rows else [payment_id]

    settled = 0
    for sid in sibling_ids:
        try:
            _clear_exception_and_validate(sid, "Liquidity Agent")
            settled += 1
        except Exception:
            pass

    return {
        "status": "SUCCESS",
        "loan_id": loan_id,
        "shortfall": shortfall,
        "fee": fee,
        "settled_count": settled,
        "applied": f"Loan {loan_id} issued (${shortfall:,.2f} + ${fee:,.2f} fee) — {settled} payment(s) released",
    }


def _lookup_alternate_rails(routing_code: str) -> list[dict]:
    """Return available alternate payment rails."""
    routing = (routing_code or "UNKNOWN").upper()
    if routing == "ACH-ROUTE-99":
        return [
            {"rail": "RTP", "routing_code": "RTP-001", "bank_name": "Real Time Payments", "score": 0.96, "fee": 1.50},
            {"rail": "WIRE", "routing_code": "WIRE-001", "bank_name": "Fedwire", "score": 0.81, "fee": 12.00},
        ]
    return [
        {"rail": "RTP", "routing_code": "RTP-001", "bank_name": "Real Time Payments", "score": 0.91, "fee": 1.50},
        {"rail": "WIRE", "routing_code": "WIRE-001", "bank_name": "Fedwire", "score": 0.78, "fee": 12.00},
    ]


def _clear_exception_and_validate(payment_id: str, agent_name: str):
    """Remove exception and promote payment to validated queue."""
    execute_statement(
        "DELETE FROM SCOTT.STG_PAYMENT_EXCEPTIONS WHERE payment_id = :1",
        (payment_id,),
    )
    try:
        execute_statement(
            "INSERT INTO SCOTT.STG_PAYMENTS_VALIDATED (payment_id, validation_agent, status) "
            "VALUES (:1, :2, :3)",
            (payment_id, agent_name, "VERIFIED"),
        )
    except Exception:
        pass  # already validated


def settle_all() -> dict:
    """Move all validated payments to OPR_PAYMENTS_CURRENT (settlement)."""
    try:
        execute_statement(
            "INSERT INTO SCOTT.OPR_PAYMENTS_CURRENT (payment_id, current_status) "
            "SELECT v.payment_id, 'POSTED' FROM SCOTT.STG_PAYMENTS_VALIDATED v "
            "WHERE v.payment_id NOT IN (SELECT payment_id FROM SCOTT.OPR_PAYMENTS_CURRENT)"
        )
        execute_statement(
            "UPDATE SCOTT.SRC_PAYMENTS_RAW SET status = 'SETTLED' "
            "WHERE payment_id IN (SELECT payment_id FROM SCOTT.STG_PAYMENTS_VALIDATED)"
        )
        count_rows = execute_query("SELECT COUNT(*) FROM SCOTT.OPR_PAYMENTS_CURRENT")
        total = int(count_rows[0][0]) if count_rows else 0
        return {"status": "SUCCESS", "settled_count": total}
    except Exception as e:
        return {"status": "ERROR", "message": str(e)}


# ─── Diagnose ────────────────────────────────────────────────────────────────

def diagnose(payment_id: str) -> dict:
    """Read-only diagnosis of a payment and its exceptions."""
    pmt = get_payment(payment_id)
    if not pmt:
        return {"error": f"Payment {payment_id} not found in SRC_PAYMENTS_RAW"}

    exceptions = get_exceptions(payment_id)
    recommendations = []
    for exc in exceptions:
        action = classify_exception(exc["code"])
        recommendations.append({
            "exception_code": exc["code"],
            "severity": exc["severity"],
            "reason": exc["reason"],
            **action,
        })

    return {
        "payment": pmt,
        "exceptions": exceptions,
        "recommendations": recommendations,
    }


# ─── Repair Orchestrator ─────────────────────────────────────────────────────

def repair(payment_id: str) -> dict:
    """Repair all auto-repairable exceptions on a payment."""
    pmt = get_payment(payment_id)
    if not pmt:
        return {"error": f"Payment {payment_id} not found in SRC_PAYMENTS_RAW"}

    exceptions = get_exceptions(payment_id)
    if not exceptions:
        return {"payment_id": payment_id, "status": "NO_EXCEPTIONS", "message": "No active exceptions"}

    results = []
    for exc in exceptions:
        action_info = classify_exception(exc["code"])
        code = exc["code"].upper()

        if not action_info["auto_repair"]:
            results.append({
                "exception_code": code,
                "status": "SKIPPED",
                "reason": action_info["description"],
            })
            continue

        if code == "ERR_ROUTING_VAL":
            res = repair_routing(payment_id)
        elif code == "ERR_ACH_CONSTRAINT":
            res = repair_rail_switch(payment_id, pmt.get("routing_code", ""))
        elif code in ("ERR_DATA_INVALID", "ERR_AMBIGUOUS_DATA"):
            res = repair_data(payment_id)
        elif code == "ERR_INSUFFICIENT_FUNDS":
            res = repair_liquidity(payment_id, pmt["payer_account"])
        else:
            res = {"status": "SKIPPED", "reason": "No handler for this exception type"}

        results.append({"exception_code": code, **res})

    return {"payment_id": payment_id, "repairs": results}


def repair_account(account_id: str) -> dict:
    """Repair all exception-flagged payments for an account."""
    exceptions = get_exceptions_for_account(account_id)
    if not exceptions:
        return {"account_id": account_id, "status": "NO_EXCEPTIONS", "message": "No active exceptions"}

    payment_ids = list(dict.fromkeys(e["payment_id"] for e in exceptions))
    results = []
    for pid in payment_ids:
        results.append(repair(pid))

    return {"account_id": account_id, "payments_repaired": len(payment_ids), "results": results}


# ─── Display Formatting ──────────────────────────────────────────────────────

def format_diagnose(data: dict) -> str:
    """Format diagnose result for display."""
    if "error" in data:
        return f"❌ {data['error']}"

    pmt = data["payment"]
    amt = f"${pmt['amount']:,.2f}" if pmt["amount"] is not None else "N/A"
    lines = [
        f"🔍 Payment: {pmt['payment_id']}",
        f"💳 Type: {pmt['payment_type'] or '?'} | Amount: {amt} | Status: {pmt['status']}",
        f"🏦 Payer: {pmt['payer_account']} → Beneficiary: {pmt['beneficiary_account']}",
        f"🛣️  Routing: {pmt['routing_code'] or 'N/A'} | IBAN: {pmt['iban'] or 'N/A'} | BIC: {pmt['bic_code'] or 'N/A'}",
    ]

    excs = data["exceptions"]
    if excs:
        lines.append(f"\n⚠️  Exceptions ({len(excs)}):")
        for e in excs:
            lines.append(f"   [{e['severity']}] {e['code']} — {e['reason'][:120] if e['reason'] else 'N/A'}")
    else:
        lines.append("\n✅ No active exceptions")

    recs = data.get("recommendations", [])
    if recs:
        lines.append(f"\n🔧 Recommended Actions:")
        for r in recs:
            auto = "✅ Auto" if r["auto_repair"] else "🚫 Manual"
            lines.append(f"   {auto} | {r['action']} — {r['description']}")

    return "\n".join(lines)


def format_repair(data: dict) -> str:
    """Format repair result for display."""
    if "error" in data:
        return f"❌ {data['error']}"

    lines = [f"🔧 Repair Result: {data['payment_id']}"]

    if data.get("status") == "NO_EXCEPTIONS":
        lines.append("   ✅ No active exceptions — nothing to repair")
        return "\n".join(lines)

    for r in data.get("repairs", []):
        status_icon = "✅" if r.get("status") == "SUCCESS" else "⏭️" if r.get("status") == "SKIPPED" else "❌"
        detail = r.get("applied") or r.get("reason") or r.get("message") or ""
        lines.append(f"   {status_icon} {r['exception_code']}: {detail}")

    return "\n".join(lines)


def format_repair_account(data: dict) -> str:
    """Format account-wide repair result."""
    if "error" in data:
        return f"❌ {data['error']}"

    if data.get("status") == "NO_EXCEPTIONS":
        return f"✅ Account {data['account_id']}: No active exceptions"

    lines = [f"🔧 Account Repair: {data['account_id']} ({data['payments_repaired']} payments)"]
    for result in data.get("results", []):
        lines.append(format_repair(result))
    return "\n".join(lines)


# ─── CLI Entry Point ─────────────────────────────────────────────────────────

USAGE = """Usage:
  payment_repair.py diagnose <PAYMENT_ID>       — Read-only diagnosis
  payment_repair.py repair <PAYMENT_ID>          — Repair a single payment
  payment_repair.py repair-account <ACCOUNT_ID>  — Repair all payments for an account
  payment_repair.py settle                       — Settle all validated payments"""


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(USAGE)
        sys.exit(1)

    command = sys.argv[1].strip().lower()

    try:
        if command == "diagnose":
            if len(sys.argv) < 3:
                print("Usage: payment_repair.py diagnose <PAYMENT_ID>")
                sys.exit(1)
            payment_id = sys.argv[2].strip()
            data = diagnose(payment_id)
            print(format_diagnose(data))
            print("\n--- Raw JSON ---")
            print(json.dumps(data, indent=2, default=str))

        elif command == "repair":
            if len(sys.argv) < 3:
                print("Usage: payment_repair.py repair <PAYMENT_ID>")
                sys.exit(1)
            payment_id = sys.argv[2].strip()
            data = repair(payment_id)
            print(format_repair(data))
            print("\n--- Raw JSON ---")
            print(json.dumps(data, indent=2, default=str))

        elif command == "repair-account":
            if len(sys.argv) < 3:
                print("Usage: payment_repair.py repair-account <ACCOUNT_ID>")
                sys.exit(1)
            account_id = sys.argv[2].strip()
            data = repair_account(account_id)
            print(format_repair_account(data))
            print("\n--- Raw JSON ---")
            print(json.dumps(data, indent=2, default=str))

        elif command == "settle":
            data = settle_all()
            if data["status"] == "SUCCESS":
                print(f"✅ Settlement complete: {data['settled_count']} payments posted")
            else:
                print(f"❌ Settlement error: {data['message']}")
            print("\n--- Raw JSON ---")
            print(json.dumps(data, indent=2, default=str))

        else:
            print(f"Unknown command: {command}")
            print(USAGE)
            sys.exit(1)

    except Exception as e:
        print(f"❌ Error: {e}")
        sys.exit(1)
