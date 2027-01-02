# Architecture

## Overview

```mermaid
flowchart LR
  subgraph chrome [Chrome]
    G[gmail.js<br>which email is open] --> P[panel.js<br>side panel]
    O[options.js<br>settings]
    B[background.js<br>icon, automatic check]
  end
  subgraph pc [Program on the same computer, 127.0.0.1:8765]
    A[api.py<br>HTTP, paired extension only]
    M[mcp_server.py<br>MCP over stdio]
    S[service.py<br>all operations]
    E[engine/<br>rules, evidence, assessment, routing, replies]
    X[extract/<br>PDF, Word, Excel, CSV]
    K[(Credential Manager<br>keys and tokens)]
    D[(records.sqlite3<br>no email text)]
  end
  P & O & B --> A --> S
  C[Claude Desktop or<br>another MCP client] --> M --> S
  S --> E & X & K & D
  S -->|fixed list of calls| GM[Gmail API]
  S -->|only if AI is on| AI[Gemini or Claude]
  J[data/*.json<br>checklist, rules, templates] --> E
  J -->|tools/build.py| SK[SKILL.md and extension copy]
```

Four separate things share one set of rules: the **extension** (what people see), the **Gmail client** (reads conversations, saves drafts), the **MCP server** (the same operations for AI apps) and the **skill** (instructions for a chat, with no code).

## How an email is checked

1. **Read.** The Gmail API returns the whole conversation. Each message is split into new text, quoted text, forwarded text and signature. Anything left out is recorded as a gap.
2. **Extract.** Attachments are read in a separate process with time and memory limits. Each piece of text keeps its page, or its sheet and cells.
3. **Propose.** Either fixed rules or an AI suggests an answer for each item, with a quote.
4. **Verify.** Code decides the status. It checks that the quote is really in the named source, that the customer wrote it, that it answers this item, and that the value says no more than the quote. It looks for conditions, and for other sources that disagree.
5. **Judge completeness.** An enquiry is complete only if every customer item is settled, every file was read and there are no gaps. Ticked boxes play no part.
6. **Choose the reply.** See below.
7. **Check the reply.** The same check runs on templates, AI text and a person's edits.
8. **Approve.** A person ticks that they have read it. Any later edit removes the tick.
9. **Save a draft.** The program looks for existing drafts and new messages first.

The main rule is that **AI proposes and code decides**. Code can lower an AI finding but never raise it.

## Which reply is used

| Situation | Reply |
|---|---|
| Not an enquiry | None |
| The check is incomplete, sources disagree, or many findings could not be confirmed | Template, marked for careful reading |
| Several kinds of work, several conditions, or another language | AI if it is on, otherwise template |
| Everything else | Template |

An AI reply that fails the reply check is replaced by the template.

## Decisions

### Local program instead of a hosted server

| | Local (chosen) | Hosted |
|---|---|---|
| Customer email | Stays on the computer, apart from what goes to the chosen AI | Also passes through our server |
| Google review | None for an Internal or Personal project, or for External in Testing | Security assessment, because restricted Gmail data passes through a server |
| Login and key storage | Windows already provides it | Has to be built and maintained |
| Cost | None | Monthly |
| Drawback | Has to be running on the computer | Always on |

One account is in scope, so a server would add cost and risk for no benefit. The same program can be hosted later. That would need user login, a shared database and Google's assessment.

### Google sign-in in the program, not in the extension

The program uses the Desktop app flow with PKCE and a one-time state value, and keeps the lasting token in Credential Manager. Chrome's own sign-in (`chrome.identity`) would put tokens in the browser, and its client type can't be used by the program.

### Gemini through `generateContent`

Google recommends its newer Interactions API, which stores requests by default. `generateContent` doesn't, and is still supported. The provider is one file, so a switch is contained.

### Adding more users later

Checks, drafts and settings already carry the Gmail account they belong to, and the engine knows nothing about accounts. More users would need changes to `oauth.py` (a token for each account), `secrets.py` (names for each account) and `api.py` (login). `engine/`, `extract/` and `drafts.py` would stay as they are.

## Files

| Path | Role |
|---|---|
| `data/checklist.json` | Items, permanent IDs, questions, search words |
| `data/rules.json`, `data/reply_templates.json` | Wording of the rules, and approved replies |
| `backend/enquiry_mail/service.py` | Every operation. Both interfaces call this and nothing else |
| `engine/facts.py`, `engine/rules.py` | The fixed rules |
| `engine/ai.py` | What the AI is asked, and the check of its structure |
| `engine/evidence.py` | The status of each item |
| `engine/assessment.py`, `engine/routing.py` | Completeness, and which reply is used |
| `engine/reply.py` | Templates, AI replies and the reply check |
| `gmail/client.py` | The fixed list of Gmail calls |
| `tools/build.py` | Writes the skill, its ZIP and the extension's copy from `data/` |
| `evaluation/` | Scenarios and scoring |
