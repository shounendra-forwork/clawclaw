import sys
import json

PROJECT_ROOT = r"D:\Antigravity\PaymentRepairSystem-wip\PRS_Fresh"
if PROJECT_ROOT not in sys.path:
    sys.path.append(PROJECT_ROOT)

from db.connection import execute_query

account_id = sys.argv[1]
rows = execute_query(
    "SELECT loan_id, account_id, amount, status FROM OPR_LOAN_STORE WHERE account_id = :1 ORDER BY loan_id",
    (account_id,)
)
print(json.dumps(rows, indent=2, default=str))
