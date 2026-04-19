import sys
import uuid
import json

PROJECT_ROOT = r"D:\Antigravity\PaymentRepairSystem-wip\PRS_Fresh"
if PROJECT_ROOT not in sys.path:
    sys.path.append(PROJECT_ROOT)

from db.connection import execute_query
from app.agents.orchestrator import resume_after_funding

account_id = sys.argv[1]

pending = execute_query(
    """
    SELECT DISTINCT e.payment_id, e.exception_code
    FROM STG_PAYMENT_EXCEPTIONS e
    JOIN SRC_PAYMENTS_RAW p ON e.payment_id = p.payment_id
    WHERE p.payer_account = :1
    ORDER BY e.payment_id
    """,
    (account_id,)
)

results = []
for pmt_id, exception_code in pending:
    wf_id = f"WF-OPS-{uuid.uuid4().hex[:8].upper()}"
    result = resume_after_funding(wf_id, pmt_id)
    results.append({
        "payment_id": pmt_id,
        "exception_code": exception_code,
        "workflow_id": wf_id,
        "result": result,
    })

balance = execute_query(
    "SELECT available_balance, currency FROM SRC_ACCOUNT_BALANCE WHERE account_id = :1",
    (account_id,)
)
remaining = execute_query(
    """
    SELECT e.payment_id, e.exception_code
    FROM STG_PAYMENT_EXCEPTIONS e
    JOIN SRC_PAYMENTS_RAW p ON e.payment_id = p.payment_id
    WHERE p.payer_account = :1
    ORDER BY e.payment_id
    """,
    (account_id,)
)
settled = execute_query(
    """
    SELECT payment_id, current_status
    FROM OPR_PAYMENTS_CURRENT
    WHERE payment_id IN (
        SELECT payment_id FROM SRC_PAYMENTS_RAW WHERE payer_account = :1
    )
    ORDER BY payment_id
    """,
    (account_id,)
)

print(json.dumps({
    "account_id": account_id,
    "processed": results,
    "balance": balance,
    "remaining_exceptions": remaining,
    "settled": settled,
}, indent=2, default=str))
