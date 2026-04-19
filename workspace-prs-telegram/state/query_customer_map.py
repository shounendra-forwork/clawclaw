import sys
import json

PROJECT_ROOT = r"D:\Antigravity\PaymentRepairSystem-wip\PRS_Fresh"
if PROJECT_ROOT not in sys.path:
    sys.path.append(PROJECT_ROOT)

from db.connection import execute_query

account_id = sys.argv[1]
rows = execute_query(
    "SELECT account_id, telegram_bot_token, telegram_chat_id FROM GLD_CUSTOMER_ACCOUNTS WHERE account_id = :1",
    (account_id,)
)
print(json.dumps(rows, indent=2, default=str))
