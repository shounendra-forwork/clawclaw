import sys
import json

PROJECT_ROOT = r"D:\Antigravity\PaymentRepairSystem-wip\PRS_Fresh"
if PROJECT_ROOT not in sys.path:
    sys.path.append(PROJECT_ROOT)

from db.connection import execute_query

chat_id = sys.argv[1]
rows = execute_query(
    "SELECT account_id, customer_name, kyc_status FROM GLD_CUSTOMER_ACCOUNTS WHERE telegram_chat_id = :1",
    (chat_id,)
)
print(json.dumps(rows, indent=2, default=str))
