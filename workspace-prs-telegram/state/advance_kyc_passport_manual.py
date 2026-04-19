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
ocr_summary = json.dumps({
    "document_type": "PASSPORT",
    "country": "GBR",
    "passport_no": "P12345678",
    "surname": "DOE",
    "given_names": "JOHN",
    "dob": "1989-10-12",
    "issue_date": "2023-01-04",
    "expiry_date": "2033-01-03",
    "authority": "HM PASSPORT OFFICE",
    "validation": "NAME_MATCH_AND_VALID"
})

execute_statement(
    "INSERT INTO KYC_INTERACTION_LOG (kyc_case_id, agent_name, direction, message_type, message, status) VALUES (:1, 'System', 'USER_TO_AGENT', 'DOC_UPLOAD', :2, 'RECEIVED')",
    (case_id, file_name)
)

existing_doc = execute_query("SELECT doc_id FROM KYC_DOCUMENT_STORE WHERE kyc_case_id = :1 AND file_type = 'PASSPORT'", (case_id,))
if existing_doc:
    execute_statement(
        "UPDATE KYC_DOCUMENT_STORE SET file_name = :1, ocr_content = :2, validation_status = 'VERIFIED' WHERE kyc_case_id = :3 AND file_type = 'PASSPORT'",
        (file_name, ocr_summary, case_id)
    )
else:
    execute_statement(
        "INSERT INTO KYC_DOCUMENT_STORE (kyc_case_id, file_name, file_type, ocr_content, validation_status) VALUES (:1, :2, 'PASSPORT', :3, 'VERIFIED')",
        (case_id, file_name, ocr_summary)
    )

execute_statement("UPDATE KYC_REQUIRED_ITEMS SET status = 'COMPLETED' WHERE kyc_case_id = :1 AND item_type = 'PASSPORT'", (case_id,))

bill = execute_query("SELECT item_type, status FROM KYC_REQUIRED_ITEMS WHERE kyc_case_id = :1 AND item_type = 'UTILITY_BILL'", (case_id,))
if not bill:
    execute_statement("INSERT INTO KYC_REQUIRED_ITEMS (kyc_case_id, item_type, status) VALUES (:1, 'UTILITY_BILL', 'PENDING')", (case_id,))
else:
    execute_statement("UPDATE KYC_REQUIRED_ITEMS SET status = 'PENDING' WHERE kyc_case_id = :1 AND item_type = 'UTILITY_BILL'", (case_id,))

execute_statement("UPDATE KYC_CASE_MASTER SET status = 'PENDING_DOCS' WHERE kyc_case_id = :1", (case_id,))
agent_msg = 'Passport verified. Please provide your latest utility bill to continue KYC.'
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
    "next_step": "UTILITY_BILL"
}, indent=2, default=str))
