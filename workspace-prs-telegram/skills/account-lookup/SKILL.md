---
name: account-lookup
description: Look up account balance, customer details, loans/payments, and KYC status from the PRS Oracle database when given an account number. Use when the user provides an account ID (e.g. ACC-8814) and asks about balance, loans, payments, customer info, or account status.
metadata:
  openclaw:
    emoji: "💰"
    requires:
      bins: ["python"]
---

# Account Lookup

Query the PRS Oracle database for account information.

## When to Use

Trigger on requests containing an account number (format: `ACC-XXXX` or any alphanumeric account ID) combined with keywords like: balance, loan, payment, account status, customer, KYC.

## How to Use

Run the lookup script from the PRS project directory:

```bash
cd D:\Antigravity\PaymentRepairSystem-wip\PRS_Fresh
python -c "from skills.account_lookup import lookup; lookup('ACCOUNT_ID_HERE')"
```

Or run the standalone script:

```bash
python "C:\Users\DELL\.openclaw\workspace-prs-telegram\skills\account-lookup\scripts\account_lookup.py" ACCOUNT_ID_HERE
```

## What It Returns

- **Account Balance**: Available balance, currency, routing info, RTP status
- **Customer Info**: Name, contact, KYC status
- **Recent Payments**: Last 10 payments (as payer or beneficiary) with status
- **Payment Exceptions**: Any flagged exceptions on this account's payments

## Output Format

Present results as a concise summary:

```
🧾 Account: ACC-XXXX
💰 Balance: $X,XXX.XX (USD) | RTP: Enabled
👤 Customer: John Doe | KYC: VERIFIED
📋 Recent Payments: X found (Y successful, Z failed)
⚠️ Exceptions: X active
```

If no data is found for a section, say so briefly. Do not fabricate data.

## Error Handling

- If account not found in any table: "Account XXXX not found in the system."
- If DB connection fails: Report the error and suggest checking Oracle wallet/connectivity.
