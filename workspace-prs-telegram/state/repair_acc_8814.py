import os
import sys
import uuid
import json

PROJECT_ROOT = r"D:\Antigravity\PaymentRepairSystem-wip\PRS_Fresh"
if PROJECT_ROOT not in sys.path:
    sys.path.append(PROJECT_ROOT)

from db.connection import execute_query
from app.agents.orchestrator import resume_after_funding

ACCOUNT_ID = "ACC-8814"

pending = execute_query(
    """
    SELECT e.payment_id
    FROM STG_PAYMENT_EXCEPTIONS e
    JOIN SRC_PAYMENTS_RAW p ON e.payment_id = p.payment_id
    WHERE p.payer_account = :1
      AND e.exception_code = 'ERR_ROUTING_VAL'
    ORDER BY e.payment_id
    """,
    (ACCOUNT_ID,)
)

payment_ids = [row[0] for row in pending]
results = []
for pmt_id in payment_ids:
    wf_id = f"WF-OPS-{uuid.uuid4().hex[:8].upper()}"
    result = resume_after_funding(wf_id, pmt_id)
    results.append({"payment_id": pmt_id, "workflow_id": wf_id, "result": result})

balance = execute_query(
    "SELECT available_balance, currency FROM SRC_ACCOUNT_BALANCE WHERE account_id = :1",
    (ACCOUNT_ID,)
)
settled = execute_query(
    "SELECT payment_id, current_status FROM OPR_PAYMENTS_CURRENT WHERE payment_id IN (SELECT payment_id FROM SRC_PAYMENTS_RAW WHERE payer_account = :1) ORDER BY payment_id",
    (ACCOUNT_ID,)
)
remaining = execute_query(
    "SELECT e.payment_id, e.exception_code FROM STG_PAYMENT_EXCEPTIONS e JOIN SRC_PAYMENTS_RAW p ON e.payment_id = p.payment_id WHERE p.payer_account = :1 ORDER BY e.payment_id",
    (ACCOUNT_ID,)
)

print(json.dumps({
    "account_id": ACCOUNT_ID,
    "processed_payment_ids": payment_ids,
    "results": results,
    "balance": balance,
    "settled": settled,
    "remaining_exceptions": remaining,
}, indent=2, default=str))
