import sys
import json
from datetime import datetime, timedelta

PROJECT_ROOT = r"D:\Antigravity\PaymentRepairSystem-wip\PRS_Fresh"
if PROJECT_ROOT not in sys.path:
    sys.path.append(PROJECT_ROOT)

from db.connection import execute_query, execute_statement

account_id = sys.argv[1]
otp_code = sys.argv[2]

case = execute_query(
    "SELECT kyc_case_id, payment_id, status FROM KYC_CASE_MASTER WHERE account_id = :1 AND status IN ('INITIATED', 'PENDING_MFA', 'PENDING_DOCS') ORDER BY created_at DESC FETCH FIRST 1 ROW ONLY",
    (account_id,)
)
if not case:
    print(json.dumps({"error": "No active KYC case", "account_id": account_id}, indent=2))
    raise SystemExit(1)

case_id, payment_id, status = case[0]

execute_statement(
    "INSERT INTO KYC_INTERACTION_LOG (kyc_case_id, agent_name, direction, message_type, message, status) VALUES (:1, 'System', 'USER_TO_AGENT', 'OTP_SUBMISSION', :2, 'RECEIVED')",
    (case_id, otp_code)
)

execute_statement("UPDATE KYC_OTP_VERIFICATION SET status = 'EXPIRED' WHERE kyc_case_id = :1 AND otp_type = 'EMAIL' AND status = 'ACTIVE'", (case_id,))
execute_statement(
    "INSERT INTO KYC_OTP_VERIFICATION (kyc_case_id, otp_type, otp_code, expiry_ts, status) VALUES (:1, 'EMAIL', :2, :3, 'VERIFIED')",
    (case_id, otp_code, datetime.now() + timedelta(minutes=10))
)
execute_statement("UPDATE KYC_REQUIRED_ITEMS SET status = 'COMPLETED' WHERE kyc_case_id = :1 AND item_type = 'EMAIL_OTP'", (case_id,))

passport = execute_query("SELECT item_type, status FROM KYC_REQUIRED_ITEMS WHERE kyc_case_id = :1 AND item_type = 'PASSPORT'", (case_id,))
if not passport:
    execute_statement("INSERT INTO KYC_REQUIRED_ITEMS (kyc_case_id, item_type, status) VALUES (:1, 'PASSPORT', 'PENDING')", (case_id,))
else:
    execute_statement("UPDATE KYC_REQUIRED_ITEMS SET status = 'PENDING' WHERE kyc_case_id = :1 AND item_type = 'PASSPORT'", (case_id,))

execute_statement("UPDATE KYC_CASE_MASTER SET status = 'PENDING_DOCS' WHERE kyc_case_id = :1", (case_id,))
agent_msg = 'OTP verified. Please provide your passport document to continue KYC.'
execute_statement(
    "INSERT INTO KYC_INTERACTION_LOG (kyc_case_id, agent_name, direction, message_type, message, status) VALUES (:1, 'CollectionAgent', 'AGENT_TO_USER', 'DOC_REQUEST', :2, 'SENT')",
    (case_id, agent_msg)
)

items = execute_query("SELECT item_type, status FROM KYC_REQUIRED_ITEMS WHERE kyc_case_id = :1 ORDER BY item_type", (case_id,))
print(json.dumps({
    "case_id": case_id,
    "payment_id": payment_id,
    "status": "PENDING_DOCS",
    "items": items,
    "next_step": "PASSPORT"
}, indent=2, default=str))
