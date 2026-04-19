---
name: payment-repair
description: Initiate a payment repair for a failed or exception-flagged payment in the PRS Oracle database. Supports routing fix, rail switch (ACH→RTP/WIRE), data repair (IBAN/BIC), and liquidity loan issuance. Use when the user provides a payment ID (e.g. PMT-ROUT-001) and asks to repair, fix, resolve, or retry a payment.
metadata:
  openclaw:
    emoji: "🔧"
    requires:
      bins: ["python"]
---

# Payment Repair

Initiate automated repair actions for exception-flagged payments in the PRS Oracle database.

## When to Use

Trigger on requests containing a payment ID (format: `PMT-XXXX` or any alphanumeric payment ID) combined with keywords like: repair, fix, resolve, retry, correct, routing, rail switch, settle, clear exception.

Also trigger when the user asks to repair all exceptions for an account (format: `ACC-XXXX`).

## How to Use

### Diagnose a payment (read-only — shows exceptions and recommended action)

```bash
python "C:\Users\DELL\.openclaw\workspace-prs-telegram\skills\payment-repair\scripts\payment_repair.py" diagnose PMT-ROUT-001
```

### Repair a specific payment

```bash
python "C:\Users\DELL\.openclaw\workspace-prs-telegram\skills\payment-repair\scripts\payment_repair.py" repair PMT-ROUT-001
```

### Repair all exception payments for an account

```bash
python "C:\Users\DELL\.openclaw\workspace-prs-telegram\skills\payment-repair\scripts\payment_repair.py" repair-account ACC-8814
```

### Settle all validated payments (move to OPR_PAYMENTS_CURRENT)

```bash
python "C:\Users\DELL\.openclaw\workspace-prs-telegram\skills\payment-repair\scripts\payment_repair.py" settle
```

## Supported Repair Types

| Exception Code | Repair Action | Description |
|---|---|---|
| ERR_ROUTING_VAL | Routing Fix | Corrects invalid routing number (e.g. 000000000 → 021000021) |
| ERR_ACH_CONSTRAINT | Rail Switch | Switches payment from ACH to best alternate rail (RTP/WIRE) |
| ERR_DATA_INVALID | Data Repair | Flags missing IBAN/BIC for correction |
| ERR_INSUFFICIENT_FUNDS | Liquidity Loan | Evaluates credit risk, issues micro-loan to cover shortfall |
| ERR_KYC_EXPIRED | KYC Flag | Flags account for KYC renewal (requires human interaction) |
| ERR_COMPLIANCE_HIT | Escalation | Escalates to manual review (no auto-repair) |

## What It Returns

- **Payment Details**: Payment ID, type, amount, status, routing, payer/beneficiary
- **Active Exceptions**: Exception code, severity, reason, action state
- **Recommended Action**: Auto-classified repair path based on exception code
- **Repair Result**: Success/failure with details of what was changed

## Output Format

### Diagnose Mode
```
🔍 Payment: PMT-ROUT-001
💳 Type: ACH | Amount: $5,000.00 | Status: RAW
🏦 Payer: ACC-8814 → Beneficiary: ACC-9922
🛣️ Routing: 000000000

⚠️ Exceptions (1):
   [HIGH] ERR_ROUTING_VAL — Routing 000000000 failed checksum.

🔧 Recommended Action: ROUTING_FIX — Correct routing number to valid value.
```

### Repair Mode
```
🔧 Repairing: PMT-ROUT-001
   ✅ Routing corrected: 000000000 → 021000021
   ✅ Exception cleared from STG_PAYMENT_EXCEPTIONS
   ✅ Payment promoted to STG_PAYMENTS_VALIDATED
```

## Error Handling

- If payment not found: "Payment XXXX not found in SRC_PAYMENTS_RAW."
- If no exceptions found: "Payment XXXX has no active exceptions."
- If exception type cannot be auto-repaired (e.g. compliance): "Exception requires manual escalation."
- If DB connection fails: Report the error and suggest checking Oracle wallet/connectivity.

## Safety

- **diagnose** is always read-only and safe to run.
- **repair** modifies database records (SRC_PAYMENTS_RAW, STG_PAYMENT_EXCEPTIONS, STG_PAYMENTS_VALIDATED). Confirm with the user before running if unsure.
- **settle** moves validated payments to the settlement queue. Confirm with the user before running.
- Compliance/sanctions exceptions (ERR_COMPLIANCE_HIT) are NEVER auto-repaired.
