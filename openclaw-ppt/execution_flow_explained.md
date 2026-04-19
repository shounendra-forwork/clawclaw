# OpenClaw PRS — End-to-End Execution Flow

How a Telegram message becomes a payment action.

---

## Architecture Overview

```mermaid
flowchart LR
    A["📱 Telegram User"] -->|message| B["🤖 Telegram Bot"]
    B -->|webhook/polling| C["⚡ OpenClaw Gateway"]
    C -->|route binding| D["🧭 PRS Agent"]
    D -->|reads| E["📄 SOUL.md + Skills"]
    D -->|executes| F["🐍 Python Scripts"]
    F -->|queries/updates| G["🗄️ Oracle DB"]
    D -->|reply| B
    B -->|response| A
```

---

## Step-by-Step Flow

### 1️⃣ User Sends a Telegram Message

A user (operator or customer) sends a message to the Telegram bot (token: `8583068873:AAE…`) — e.g.:

> _"What's the status of ACC-8814?"_

or

> _"Repair PMT-ROUT-001"_

---

### 2️⃣ OpenClaw Gateway Receives the Message

The **OpenClaw Gateway** is a Node.js process running locally on port `18789`:

```
gateway.cmd → node openclaw/dist/index.js gateway --port 18789
```

It polls the Telegram Bot API for new updates (stored offset in [update-offset-default.json](file:///c:/Users/DELL/.openclaw/telegram/update-offset-default.json)).

The gateway is the **central message bus** — it receives messages from all channels (Telegram, Zalo, etc.) and decides where to route them.

---

### 3️⃣ Routing: Message → PRS Agent

The gateway checks the **bindings** in [openclaw.json](file:///c:/Users/DELL/.openclaw/openclaw.json):

```json
"bindings": [
  {
    "type": "route",
    "agentId": "prs",
    "match": { "channel": "telegram" }
  }
]
```

**All Telegram messages** are routed to the `prs` agent. This agent has its own isolated workspace at:

```
C:\Users\DELL\.openclaw\workspace-prs-telegram\
```

Sessions are scoped `per-channel-peer` — each Telegram user gets their own conversation thread with the agent.

---

### 4️⃣ PRS Agent Wakes Up

The PRS agent loads its personality and instructions:

| File | Purpose |
|------|---------|
| [SOUL.md](file:///c:/Users/DELL/.openclaw/workspace-prs-telegram/SOUL.md) | Identity — _"You are the PRS Telegram lane. Be crisp, reliable, descriptive."_ |
| [AGENTS.md](file:///c:/Users/DELL/.openclaw/workspace-prs-telegram/AGENTS.md) | Boundaries — stay focused on KYC, liquidity, payment-repair |
| [IDENTITY.md](file:///c:/Users/DELL/.openclaw/workspace-prs-telegram/IDENTITY.md) | Name: "PRS Operator", emoji: 🧭 |

The agent uses **GPT-5.4** (`openai/gpt-5.4`) as its LLM brain.

---

### 5️⃣ Agent Classifies the Intent

The LLM reads the user's message against the available **skills** (documented in SKILL.md files):

| Skill | Trigger Pattern | What It Does |
|-------|----------------|--------------|
| [account-lookup](file:///c:/Users/DELL/.openclaw/workspace-prs-telegram/skills/account-lookup/SKILL.md) | `ACC-XXXX` + balance/status/payments/KYC keywords | Read-only account query |
| [payment-repair](file:///c:/Users/DELL/.openclaw/workspace-prs-telegram/skills/payment-repair/SKILL.md) | `PMT-XXXX` + repair/fix/resolve keywords | Diagnose and repair payments |

The agent autonomously decides which skill to invoke based on the message content.

---

### 6️⃣ Skill Execution (Python Scripts)

The agent runs the appropriate Python script via shell:

#### Scenario A: Account Lookup
```bash
python "...\skills\account-lookup\scripts\account_lookup.py" ACC-8814
```

This script ([account_lookup.py](file:///c:/Users/DELL/.openclaw/workspace-prs-telegram/skills/account-lookup/scripts/account_lookup.py)):

1. Connects to the **Oracle DB** via `db.connection` (from the PRS project at `D:\Antigravity\PaymentRepairSystem-wip\PRS_Fresh`)
2. Queries 4 data sources:
   - `GLD_ACCOUNT_BALANCE` / `SRC_ACCOUNT_BALANCE` → balance, routing, RTP status
   - `GLD_CUSTOMER_ACCOUNTS` → customer name, contact, KYC status
   - `SRC_PAYMENTS_RAW` → last 10 payments (in/out)
   - `STG_PAYMENT_EXCEPTIONS` → active exceptions
3. Outputs formatted summary + raw JSON

#### Scenario B: Payment Repair
```bash
python "...\skills\payment-repair\scripts\payment_repair.py" diagnose PMT-ROUT-001
python "...\skills\payment-repair\scripts\payment_repair.py" repair PMT-ROUT-001
```

This script ([payment_repair.py](file:///c:/Users/DELL/.openclaw/workspace-prs-telegram/skills/payment-repair/scripts/payment_repair.py)):

1. **Diagnoses** → reads payment + exceptions, classifies repair type
2. **Repairs** → executes the appropriate fix based on exception code:

| Exception Code | Auto-Repair Action | DB Changes |
|---|---|---|
| `ERR_ROUTING_VAL` | Fix routing → `021000021` | Updates `SRC_PAYMENTS_RAW` |
| `ERR_ACH_CONSTRAINT` | Switch rail ACH → RTP/WIRE | Updates payment type + routing |
| `ERR_DATA_INVALID` | Populate missing IBAN/BIC | Updates IBAN/BIC fields |
| `ERR_INSUFFICIENT_FUNDS` | Issue micro-loan | Inserts into `LOAN_LEDGER`, clears siblings |
| `ERR_KYC_EXPIRED` | 🚫 Manual — flags for KYC renewal | No auto-repair |
| `ERR_COMPLIANCE_HIT` | 🚫 Manual — escalation | No auto-repair |

3. **Clears exception** → deletes from `STG_PAYMENT_EXCEPTIONS`
4. **Promotes** → inserts into `STG_PAYMENTS_VALIDATED`
5. **Settles** (optional) → moves to `OPR_PAYMENTS_CURRENT` with status `POSTED`

---

### 7️⃣ Agent Formats & Delivers the Response

The agent reads the script output, formats it into a user-friendly Telegram message, and the gateway delivers it back to the user. Example:

```
🧾 Account: ACC-8814
💰 Balance: $12,450.00 (USD) | RTP: Enabled
👤 Customer: John Doe | KYC: VERIFIED
📋 Recent Payments: 5 found (3 successful, 2 failed)
⚠️ Exceptions: 2 found
   [HIGH] ERR_ROUTING_VAL on PMT-ROUT-001 — Routing 000000000 failed checksum.
   [MEDIUM] ERR_INSUFFICIENT_FUNDS on PMT-LIQ-001 — Balance below required amount.
```

---

## Data Flow Diagram

```mermaid
flowchart TD
    subgraph Telegram
        U["👤 User Message"]
    end

    subgraph OpenClaw["⚡ OpenClaw Engine"]
        GW["Gateway :18789"]
        BIND["Route Binding<br/>telegram → prs agent"]
        LLM["GPT-5.4 Brain"]
        SKILLS["Skills Registry<br/>account-lookup | payment-repair"]
    end

    subgraph Execution["🐍 Python Runtime"]
        AL["account_lookup.py"]
        PR["payment_repair.py"]
    end

    subgraph Database["🗄️ Oracle DB"]
        SRC["SRC_PAYMENTS_RAW"]
        BAL["SRC/GLD_ACCOUNT_BALANCE"]
        CUST["GLD_CUSTOMER_ACCOUNTS"]
        EXC["STG_PAYMENT_EXCEPTIONS"]
        VAL["STG_PAYMENTS_VALIDATED"]
        OPR["OPR_PAYMENTS_CURRENT"]
        LOAN["LOAN_LEDGER"]
    end

    U --> GW --> BIND --> LLM
    LLM --> SKILLS
    SKILLS -->|"ACC-XXXX query"| AL
    SKILLS -->|"PMT-XXXX repair"| PR
    AL --> BAL & CUST & SRC & EXC
    PR --> SRC & EXC
    PR -->|"repair"| VAL
    PR -->|"settle"| OPR
    PR -->|"loan"| LOAN
```

---

## State Management

Additional scripts in [state/](file:///c:/Users/DELL/.openclaw/workspace-prs-telegram/state/) support the workflow:

| Script | Purpose |
|--------|---------|
| `lookup_account_by_chat.py` | Maps a Telegram `chat_id` → `account_id` via `GLD_CUSTOMER_ACCOUNTS.telegram_chat_id` |
| `query_customer_map.py` | Looks up `telegram_bot_token` + `telegram_chat_id` for account-specific bot routing |
| `repair_acc_8814.py` | Pre-built repair script for ACC-8814 |
| `query_kyc_case.py` | Checks KYC case status |
| `start_kyc_case_manual.py` | Initiates KYC verification flow |

---

## Summary — The 7-Step Pipeline

```
📱 Telegram Message
  ↓
⚡ OpenClaw Gateway (Node.js, port 18789)
  ↓
🔀 Route Binding (telegram → prs agent)
  ↓
🧠 GPT-5.4 LLM (reads SOUL.md, classifies intent)
  ↓
🎯 Skill Selection (account-lookup OR payment-repair)
  ↓
🐍 Python Script Execution (queries/updates Oracle DB)
  ↓
📱 Formatted Response → Telegram
```
