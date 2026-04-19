import sys
import json

PROJECT_ROOT = r"D:\Antigravity\PaymentRepairSystem-wip\PRS_Fresh"
if PROJECT_ROOT not in sys.path:
    sys.path.append(PROJECT_ROOT)

from db.connection import execute_query

case_id = sys.argv[1]
case = execute_query("SELECT kyc_case_id, payment_id, account_id, status, trigger_reason, confidence_score FROM KYC_CASE_MASTER WHERE kyc_case_id = :1", (case_id,))
items = execute_query("SELECT item_type, status FROM KYC_REQUIRED_ITEMS WHERE kyc_case_id = :1 ORDER BY item_type", (case_id,))
print(json.dumps({"case": case, "items": items}, indent=2, default=str))
