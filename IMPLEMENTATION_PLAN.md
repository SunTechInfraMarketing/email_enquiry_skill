# Implementation plan

Covers the repair task, the Gmail assistant task and the additional instructions. Findings are in [AUDIT.md](AUDIT.md).

## Decisions

### 1. Backend: a local service on the user's computer

| | Local service (chosen) | Hosted FastAPI |
|---|---|---|
| Customer email | Stays on this computer, apart from what is sent to the chosen AI | Also passes through a server we run |
| Google review | None for an Internal or Personal project, or for External in Testing | Gmail scopes are "restricted". Google requires a security assessment when that data is stored on or sent through a server |
| Secrets | Windows Credential Manager | A secret store and user login must be built first |
| Cost | None | Monthly hosting |
| Drawback | Must be running on the computer | Always on |

One account is in scope, so hosting adds cost and risk and gives nothing back yet. The same FastAPI app can be hosted later.

### 2. Who decides what

The AI only *proposes* findings. Ordinary code decides their status, whether the enquiry is complete, which reply type applies and whether a reply may be shown. Code can lower an AI finding but never raise it.

### 3. Gemini through `generateContent`

Google recommends its newer Interactions API, which stores requests by default. `generateContent` is stateless and still supported. The provider is one small file, so switching later is contained.

### 4. Existing features kept, moved or removed

| Feature | Outcome |
|---|---|
| Copy for ChatGPT / Claude | Kept. Works without the service. |
| One-click check | Kept, now through the local service. |
| AI keys in Chrome | **Removed**, because the brief forbids them. Settings offers to move an existing key to the service. |
| Claude as a provider | Kept, optional. |
| Typing into Gmail's reply box | Kept as the fallback until Gmail is connected. |
| Custom checklists and templates | Kept. Old text is converted to permanent IDs. |

### 5. Conflicts between the briefs

| Conflict | Resolution |
|---|---|
| Automatic analysis "after opt-in" or always | Always on, as you decided on 2 January 2027. Opening a conversation starts the check, and it can be turned off in Settings. AI still needs its own yes. Mail that doesn't mention our kinds of work never goes to the AI. |
| Two branches, but no commits without approval | One uncommitted working tree on `fix/reliability-hardening`. A commit split is suggested in the final report. |
| Employee management and roles, or personal deployment only | Personal. Accounts are keyed by ID throughout so more can be added. Settings act as the administrator area. |
| `gmail.compose` but no sending | Google describes this scope as "manage drafts and send emails". There is no draft-only scope. The Gmail client therefore has a fixed list of permitted calls, and sending is not on it. |

## Structure

```
data/checklist.json          the one definition of checklists, questions and rules
data/reply_templates.json    approved reply wording
data/rules.json              wording of the rules shared by the skill and the chat prompt
backend/enquiry_mail/        the local service
  checklist.py  models.py    definitions and validation
  extract/                   PDF, Word, Excel, CSV, text, images
  engine/                    rules, AI prompt, evidence checks, assessment, routing, replies
  providers/                 Gemini, Claude
  gmail/                     OAuth, permitted API calls, message parsing, drafts
  service.py                 the operations; used by both interfaces below
  api.py                     HTTP interface for the Chrome extension
  mcp_server.py              MCP interface for AI clients
gmail-extension/             the side panel
plugins/enquiry-mail/        the Claude/ChatGPT skill, generated from data/
tools/build.py               generates derived files and ZIPs, and checks for drift
evaluation/                  scenarios and the scoring script
```

## Phases and what proves each one

| Phase | Work | Proof |
|---|---|---|
| 1 | Audit | `AUDIT.md`, probes against the original code |
| 2 | Canonical checklist, permanent IDs, legacy conversion | `test_checklist.py` |
| 3 | P0: states, evidence, completeness, replies | `test_evidence.py`, `test_assessment.py`, `test_reply.py` |
| 4 | P1: providers, extraction, security | `test_providers.py`, `test_extract.py`, `test_api.py` |
| 5 | Gmail: OAuth, threads, drafts | `test_gmail.py`, `test_oauth.py`, against a fake Gmail |
| 6 | Extension and MCP | `node --test`, a real Chrome run, an MCP client run |
| 7 | 100+ scenario evaluation | `evaluation/` |
| 8 | Packaging, documents, report | `tools/build.py --check`, the installer in a clean copy |

All eight phases are done. Results are in [docs/TEST_REPORT.md](docs/TEST_REPORT.md).

## Open questions for the owner

1. **The workbook.** Found and [fully reconciled](docs/CHECKLIST_RECONCILIATION.md). The unclear spellings and the duplicate are [confirmed](docs/CHECKLIST_NOTES.md#confirmed).
2. **Which items are optional?** The workbook doesn't say, so every customer question counts as needed. [A proposal](docs/CHECKLIST_CLASSIFICATION_PROPOSAL.md) is ready for review.
3. **Is the Google account Workspace or personal?** Workspace can use an Internal app. A personal account can use Google's Personal type. Only External in Testing ends the sign-in every 7 days. See [Gmail reconnection](docs/GMAIL_RECONNECTION.md).
