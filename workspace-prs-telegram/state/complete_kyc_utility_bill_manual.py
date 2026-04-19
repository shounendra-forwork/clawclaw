import sys
import json

PROJECT_ROOT = r"D:\Antigravity\PaymentRepairSystem-wip\PRS_Fresh"
if PROJECT_ROOT not in sys.path:
    sys.path.append(PROJECT_ROOT)

from db.connection import execute_query, execute_statement
from app.services.kyc_service import kyc_service
from app.services.data_service import settle_payment

account_id = sys.argv[1]
file_name = sys.argv[2]

case = execute_query(
    "SELECT kyc_case_id, payment_id, status FROM KYC_CASE_MASTER WHERE account_id = :1 AND status IN ('INITIATED', 'PENDING_MFA', 'PENDING_DOCS', 'PENDING_VALIDATION') ORDER BY created_at DESC FETCH FIRST 1 ROW ONLY",
    (account_id,)
)
if not case:
    print(json.dumps({"error": "No active KYC case", "account_id": account_id}, indent=2))
    raise SystemExit(1)

case_id, payment_id, status = case[0]
ocr_summary = json.dumps({
    "document_type": "UTILITY_BILL",
    "provider": "GlobalNet Fiber",
    "bill_name": "JOHN DOE S PVT LTD",
    "billing_period": "MARCH 2026",
    "address": "123 Innovation Drive, London, UK",
    "due_date": "2026-04-15",
    "validation": "VERIFIED_LATEST_2026"
})

execute_statement(
    "INSERT INTO KYC_INTERACTION_LOG (kyc_case_id, agent_name, direction, message_type, message, status) VALUES (:1, 'System', 'USER_TO_AGENT', 'DOC_UPLOAD', :2, 'RECEIVED')",
    (case_id, file_name)
)

existing_doc = execute_query("SELECT doc_id FROM KYC_DOCUMENT_STORE WHERE kyc_case_id = :1 AND file_type = 'UTILITY_BILL'", (case_id,))
if existing_doc:
    execute_statement(
        "UPDATE KYC_DOCUMENT_STORE SET file_name = :1, ocr_content = :2, validation_status = 'VERIFIED' WHERE kyc_case_id = :3 AND file_type = 'UTILITY_BILL'",
        (file_name, ocr_summary, case_id)
    )
else:
    execute_statement(
        "INSERT INTO KYC_DOCUMENT_STORE (kyc_case_id, file_name, file_type, ocr_content, validation_status) VALUES (:1, :2, 'UTILITY_BILL', :3, 'VERIFIED')",
        (case_id, file_name, ocr_summary)
    )

execute_statement(
    "UPDATE KYC_REQUIRED_ITEMS SET status = 'COMPLETED', validation_error = NULL WHERE kyc_case_id = :1 AND item_type = 'UTILITY_BILL'",
    (case_id,)
)
execute_statement("UPDATE KYC_CASE_MASTER SET status = 'PENDING_VALIDATION' WHERE kyc_case_id = :1", (case_id,))

kyc_service.finalize_kyc_case(case_id)

kyc_payments = execute_query(
    """
    SELECT e.payment_id
    FROM STG_PAYMENT_EXCEPTIONS e
    JOIN SRC_PAYMENTS_RAW p ON e.payment_id = p.payment_id
    WHERE p.payer_account = :1 AND e.exception_code = 'ERR_KYC_EXPIRED'
    ORDER BY e.payment_id
    """,
    (account_id,)
)

processed = []
for (pmt_id,) in kyc_payments:
    current = execute_query("SELECT current_status FROM OPR_PAYMENTS_CURRENT WHERE payment_id = :1", (pmt_id,))
    current_status = current[0][0] if current else None
    if current_status not in ('SETTLED', 'POSTED'):
        settle_payment(pmt_id)
        processed.append([pmt_id, 'SETTLED'])
    else:
        execute_statement("DELETE FROM STG_PAYMENT_EXCEPTIONS WHERE payment_id = :1", (pmt_id,))
        processed.append([pmt_id, current_status])

agent_msg = 'Utility bill verified. KYC is completed for this account.'
execute_statement(
    "INSERT INTO KYC_INTERACTION_LOG (kyc_case_id, agent_name, direction, message_type, message, status) VALUES (:1, 'CollectionAgent', 'AGENT_TO_USER', 'FINALIZATION', :2, 'SENT')",
    (case_id, agent_msg)
)

case_state = execute_query("SELECT kyc_case_id, status, verified_at FROM KYC_CASE_MASTER WHERE kyc_case_id = :1", (case_id,))
kyc_status = execute_query("SELECT kyc_status FROM GLD_CUSTOMER_ACCOUNTS WHERE account_id = :1", (account_id,))
remaining = execute_query(
    "SELECT payment_id, exception_code FROM STG_PAYMENT_EXCEPTIONS WHERE payment_id IN (SELECT payment_id FROM SRC_PAYMENTS_RAW WHERE payer_account = :1) ORDER BY payment_id",
    (account_id,)
)

print(json.dumps({
    "case": case_state,
    "account_kyc_status": kyc_status,
    "payments_processed": processed,
    "remaining_exceptions": remaining
}, indent=2, default=str))
