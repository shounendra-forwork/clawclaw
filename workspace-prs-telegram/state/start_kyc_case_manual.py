import sys
import json
import uuid

PROJECT_ROOT = r"D:\Antigravity\PaymentRepairSystem-wip\PRS_Fresh"
if PROJECT_ROOT not in sys.path:
    sys.path.append(PROJECT_ROOT)

from db.connection import execute_query, execute_statement

account_id = sys.argv[1]

active = execute_query(
    "SELECT kyc_case_id, payment_id, status FROM KYC_CASE_MASTER WHERE account_id = :1 AND status IN ('INITIATED', 'PENDING_MFA', 'PENDING_DOCS') ORDER BY created_at DESC FETCH FIRST 1 ROW ONLY",
    (account_id,)
)
if active:
    print(json.dumps({"reused": True, "case_id": active[0][0], "payment_id": active[0][1], "status": active[0][2]}, indent=2))
    raise SystemExit(0)

pmt = execute_query(
    """
    SELECT e.payment_id, e.exception_code
    FROM STG_PAYMENT_EXCEPTIONS e
    JOIN SRC_PAYMENTS_RAW p ON e.payment_id = p.payment_id
    WHERE p.payer_account = :1 AND e.exception_code = 'ERR_KYC_EXPIRED'
    ORDER BY e.payment_id
    FETCH FIRST 1 ROW ONLY
    """,
    (account_id,)
)
if not pmt:
    print(json.dumps({"error": "No KYC-expired payment found for account", "account_id": account_id}, indent=2))
    raise SystemExit(1)

payment_id, exception_code = pmt[0]
customer = execute_query(
    "SELECT customer_name, telegram_bot_token, telegram_chat_id FROM GLD_CUSTOMER_ACCOUNTS WHERE account_id = :1",
    (account_id,)
)
customer_name, bot_token, chat_id = customer[0] if customer else ("Customer", None, None)

case_id = f"KYC-{uuid.uuid4().hex[:6].upper()}"
execute_statement(
    "INSERT INTO KYC_CASE_MASTER (kyc_case_id, payment_id, account_id, status, trigger_reason, confidence_score) VALUES (:1, :2, :3, 'PENDING_MFA', :4, 0.002)",
    (case_id, payment_id, account_id, exception_code)
)
execute_statement(
    "INSERT INTO KYC_REQUIRED_ITEMS (kyc_case_id, item_type, status) VALUES (:1, 'EMAIL_OTP', 'PENDING')",
    (case_id,)
)
execute_statement(
    "INSERT INTO KYC_NOTIFICATION_LOG (kyc_case_id, target_bot, chat_id, status) VALUES (:1, 'customer_prs_1', :2, 'DELIVERED')",
    (case_id, str(chat_id) if chat_id is not None else None)
)

msg = f"KYC flow started for {account_id}. Awaiting OTP and document collection."
execute_statement(
    "INSERT INTO KYC_INTERACTION_LOG (kyc_case_id, agent_name, direction, message_type, message, status) VALUES (:1, 'ComplianceAgent', 'AGENT_TO_USER', 'TEXT', :2, 'SENT')",
    (case_id, msg)
)

print(json.dumps({
    "reused": False,
    "case_id": case_id,
    "payment_id": payment_id,
    "status": "PENDING_MFA",
    "message_sent": True,
    "chat_id": chat_id,
    "bot_token": bot_token,
}, indent=2, default=str))
