import sys
import json

PROJECT_ROOT = r"D:\Antigravity\PaymentRepairSystem-wip\PRS_Fresh"
if PROJECT_ROOT not in sys.path:
    sys.path.append(PROJECT_ROOT)

from db.connection import execute_query, execute_statement

account_id = sys.argv[1]
file_name = sys.argv[2]

case = execute_query(
    "SELECT kyc_case_id, payment_id, status FROM KYC_CASE_MASTER WHERE account_id = :1 AND status IN ('INITIATED', 'PENDING_MFA', 'PENDING_DOCS') ORDER BY created_at DESC FETCH FIRST 1 ROW ONLY",
    (account_id,)
)
if not case:
    print(json.dumps({"error": "No active KYC case", "account_id": account_id}, indent=2))
    raise SystemExit(1)

case_id, payment_id, status = case[0]
error_msg = "Utility bill rejected: issue date is 2023-10-15. Latest bill from 2026 is required."
ocr_summary = json.dumps({
    "document_type": "UTILITY_BILL",
    "provider": "GlobalNet Fiber",
    "bill_name": "JOHN DOE'S PVT LTD",
    "issue_date": "2023-10-15",
    "due_date": "2023-10-30",
    "address": "123 Innovation Drive, London, UK",
    "validation": "REJECTED_OUTDATED"
})

execute_statement(
    "INSERT INTO KYC_INTERACTION_LOG (kyc_case_id, agent_name, direction, message_type, message, status) VALUES (:1, 'System', 'USER_TO_AGENT', 'DOC_UPLOAD', :2, 'RECEIVED')",
    (case_id, file_name)
)

execute_statement(
    "INSERT INTO KYC_DOCUMENT_STORE (kyc_case_id, file_name, file_type, ocr_content, validation_status) VALUES (:1, :2, 'UTILITY_BILL', :3, 'REJECTED')",
    (case_id, file_name, ocr_summary)
)

execute_statement(
    "UPDATE KYC_REQUIRED_ITEMS SET status = 'PENDING', validation_error = :1, retry_count = NVL(retry_count, 0) + 1 WHERE kyc_case_id = :2 AND item_type = 'UTILITY_BILL'",
    (error_msg, case_id)
)

execute_statement("UPDATE KYC_CASE_MASTER SET status = 'PENDING_DOCS' WHERE kyc_case_id = :1", (case_id,))
agent_msg = 'Utility bill not accepted. Please send your latest utility bill from 2026 to continue KYC.'
execute_statement(
    "INSERT INTO KYC_INTERACTION_LOG (kyc_case_id, agent_name, direction, message_type, message, status) VALUES (:1, 'CollectionAgent', 'AGENT_TO_USER', 'DOC_REQUEST', :2, 'SENT')",
    (case_id, agent_msg)
)

items = execute_query("SELECT item_type, status, validation_error, retry_count FROM KYC_REQUIRED_ITEMS WHERE kyc_case_id = :1 AND item_type = 'UTILITY_BILL'", (case_id,))
print(json.dumps({
    "case_id": case_id,
    "payment_id": payment_id,
    "status": "PENDING_DOCS",
    "utility_bill_review": items,
    "next_step": "UPLOAD_LATEST_UTILITY_BILL_2026"
}, indent=2, default=str))
