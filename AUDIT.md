# Audit: Enquiry Mail

Audited 2 January 2027 at commit `f55066c` (version 1.2.0 of the extension, 1.0.0 of the plugin), before any change was made.

Every source file, manifest, README and the distributed ZIP was read. Items marked **Confirmed by running** were reproduced against the unmodified code. Items marked **Confirmed by reading** are plain from the source. The "Fix" column says what was decided; [docs/TEST_REPORT.md](docs/TEST_REPORT.md) says which fixes were implemented and tested.

## What exists

| Part | What it is |
|---|---|
| `plugins/enquiry-mail` | A Claude/ChatGPT plugin holding one skill, `SKILL.md`. Instructions only, no code. |
| `daily-mail-update.zip` | The same plugin, zipped. Contents match the folder exactly (2 files). |
| `gmail-extension` | A Chrome side panel. Reads the Gmail page, calls Gemini or Claude directly from the browser, and types a reply into Gmail's reply box. |

There is no MCP server, no backend, no Gmail API use, no Python and no automated test in the repository, although the brief refers to an "Enquiry Mail MCP". `data/Email Check List.xlsx` is also absent from the repository and its history. The original has since been [fully reconciled](docs/CHECKLIST_RECONCILIATION.md).

## Baseline that works and must survive

- Side panel follows the open conversation and keeps one result per conversation.
- One-click check with Gemini or Claude, structured JSON output, cancel button.
- Free path: "Copy for ChatGPT" and "Copy for Claude" need no key.
- Editable reply that is never overwritten once someone has typed in it.
- Scope questions merged into one line. Internal items listed separately.
- Settings export leaves out API keys. No secret was found in the files or the Git history.
- Nothing in the code sends an email.

## P0: can mislead a customer or the team

| # | Finding | Evidence | Fix |
|---|---|---|---|
| A1 | **Falsely complete reply when no question is ticked.** `buildReply` picks the template from the number of ticked boxes, not from the assessment. | Confirmed by running: 23 items missing, none ticked, reply says "We have received your details". | Completeness is computed from the assessment only. |
| A2 | **Falsely complete reply by default when items are only in unread attachments.** `in_attachment` items are not ticked by default, so A1 happens with no user action. | Confirmed by running. Not mentioned in the brief. | Unread documents make an assessment incomplete. |
| A3 | **Missing AI output becomes "Unclear".** An empty `items` list is accepted as a full check. | Confirmed by running: 27 items all "unclear", 23 of them queued as questions to the customer. | Explicit `unprocessed` state; the assessment is marked incomplete. |
| A4 | **Evidence from files is never checked.** An invented quote with `source: "file"` stays "Found". | Confirmed by running. | Quotes are checked against the text of the named file and page or sheet. |
| A5 | **Our own question counts as the customer's answer.** The quote is searched in the whole thread, including our messages and quoted history. | Confirmed by running: our "Please share the soil report" makes "Soil report" Found. | Evidence is tied to a message ID; our messages and quoted history are excluded. |
| A6 | **A real quote is treated as proof of the interpretation.** A one-letter quote passes, and the value is never compared with the quote. | Confirmed by running: value "99 boreholes", quote "A plot", result "Found". | Separate relevance, value, hedge and deferral checks that do not use the AI. |
| A7 | **A file name counts as the document.** Both the system prompt and the chat prompt say so. | Confirmed by running and reading (`lib.js:150`, `lib.js:290`). | A file name can only give "pending document review". |
| A8 | **AI text reaches the customer unchecked.** `contact_name`, `topic` and `question` are pasted into the reply. An email can steer them. | Confirmed by running: a changed bank account and a rig availability promise both appeared in the reply. | Template replies use approved wording; every reply is validated. |
| A9 | **Sequential checklist IDs.** IDs are line numbers, so editing the checklist shifts every later ID. | Confirmed by running: BOQ changes from 4 to 3 when one line is removed. | Permanent IDs such as `piling.soil_report`. |
| A10 | **Unknown and duplicate IDs accepted silently.** For duplicates the last one wins. | Confirmed by running. | The response is rejected. |

## P1: reliability and security

| # | Finding | Evidence | Fix |
|---|---|---|---|
| B1 | **`gemini-4-argon` no longer exists.** Google shut it down on 15 December 2026. Old projects are silently routed to `gemini-4-carbon`; new projects get an error. | Google's [deprecations page](https://aistudio.google.com/docs/deprecations), read 2 January 2027. | Replaced by `gemini-4-carbon`; saved settings migrate. |
| B2 | **API keys live in Chrome storage, unencrypted**, and are used from browser code. | Confirmed by reading. | Keys move to a local service and the Windows Credential Manager. |
| B3 | **Collapsed messages are not read.** The panel warns, but items are still reported "Missing". | Confirmed by running. | Whole thread through the Gmail API. The page reader stays as a fallback and can never report "complete". |
| B4 | **Long threads are cut to the last 60,000 characters**, mid-message, losing the sender of the oldest message. | Confirmed by running. | Cut only between messages, and say what was left out. |
| B5 | **Inserting twice duplicates the reply**, and it is placed on top of whatever someone had already written. | Confirmed by running. | Existing text is detected and the person chooses. |
| B6 | **The conversation check is weak.** It uses the last message ID and the page path, not the thread ID. Any visible editor can be picked. | Confirmed by reading. | Thread ID is checked before every action. |
| B7 | **No retry and no timeout** on AI calls. A single 503 fails the check. | Confirmed by running: one attempt. | Limited retries with back-off, and a timeout. |
| B8 | **Word and Excel text loses structure.** Table cells become loose lines. Headers, footers and merged cells are lost, hidden sheets are read but not marked as hidden, dates appear as serial numbers, and formulas without a saved result disappear. Sheets that fail to load are skipped silently. | Confirmed by reading. | New extractor with page, sheet and cell references, and a status per file. |
| B9 | **Attachments must be downloaded and added by hand.** | README. | Fetched through the Gmail API. |
| B10 | **No contradiction check in code.** It depends entirely on the AI noticing. | Confirmed by reading. | Independent comparison of values across messages and files. |
| B11 | **Four copies of the business rules that disagree**: `SKILL.md`, the system prompt, `chatPrompt()` and the default checklist text. | For example `SKILL.md` says to read attachments; `chatPrompt()` says an attached file counts as Found. "Not applicable" exists in two of the three prompts. | One canonical file. The others are generated from it, and a test fails if they drift. |
| B12 | **No automated tests.** | Confirmed by reading. | Python and JavaScript suites. |

## P2: maintainability

| # | Finding | Fix |
|---|---|---|
| C1 | The ZIP is rebuilt by hand, so it can go stale. | A build script with a check mode. |
| C2 | `generateContent` is now Google's legacy API, and the documented schema field is `responseFormat`. The old fields still appear in the reference. | Use the documented field. Stay on `generateContent` because the newer API stores requests by default. |
| C3 | Checklist duplicates and ambiguities are undocumented. | Listed in [docs/CHECKLIST_NOTES.md](docs/CHECKLIST_NOTES.md). |
| C4 | Two checklists with the same heading cannot be told apart. | Checklists have IDs. |
| C5 | The product has three names: "Enquiry Mail", "RFQ Checker" and "daily-mail-update". | The extension is now "Enquiry Mail for Gmail". The skill name is unchanged so installed copies keep working. |

## Where each fix is tested

| Finding | Test |
|---|---|
| A1, A2 | `test_nothing_ticked_is_never_a_complete_reply`, `test_everything_in_unread_files_is_never_a_complete_reply`, `test_unread_attachment_prevents_complete` |
| A3, A10 | `test_empty_ai_answer_is_incomplete_not_unclear`, `test_empty_ai_answer_is_never_complete`, `test_wrong_structure_is_rejected`, `test_unknown_and_repeated_ids_are_reported` |
| A4 to A7 | `test_invented_quote_from_a_file_is_not_found`, `test_our_own_words_are_never_evidence`, the A6 cases in `test_evidence.py`, `test_file_name_is_not_the_document` |
| A8 | `test_ai_text_is_cleaned`, `test_ai_reply_that_fails_a_check_is_replaced_by_the_template` |
| A9, C4 | `test_removing_an_item_does_not_change_other_ids`, `test_old_text_format_keeps_permanent_ids`, `test_three_lists_with_unique_permanent_ids` |
| B1 | `test_models_are_the_ones_in_the_documentation` |
| B2 | `test_keys_are_write_only`, and "the key never reaches Chrome" in the Chrome journey |
| B3, B4 | `test_gaps_in_the_conversation_prevent_complete`, "collapsed and clipped messages are reported", `test_long_threads_are_cut_between_messages_and_reported` |
| B5, B6 | "inserting the same reply twice changes nothing", "a reply is refused when another conversation or a newer message is open", `test_same_reply_twice_makes_one_draft` |
| B7, C2 | `test_busy_server_is_tried_again`, `test_timeout_is_reported`, `test_request_shape` |
| B8 | `test_extract.py` |
| B9 | `test_whole_journey_without_ai`, `test_attachment_that_cannot_be_fetched_is_reported` |
| B10 | `test_two_sources_that_disagree` |
| B11, C1 | `test_extension_and_skill_are_built_from_the_one_definition`, "the chat prompt has the same rules" |
| B12 | The suites themselves |
| C3, C5 | Documents and names only, so no test |

## D: found in the new code before release

These were never in version 1. They were found by evaluation and by separate security and usability reviews of version 2, and are fixed.

| # | Finding | Fix | Test |
|---|---|---|---|
| D1 | A real sentence with a wrong figure or unit from the AI was accepted as Found | The value has to be in the quote and fit the item | `test_evidence.py`, `test_an_ai_that_lies_gets_nothing_marked_as_found` |
| D2 | A reply written for one customer could be saved in another customer's conversation, through the HTTP interface | Only text written or checked for that conversation can be saved | `test_a_reply_for_one_customer_cannot_be_saved_for_another` |
| D3 | A value could say more than its quote, and a question or other work could be read as an answer | Every word of the value needs support in the quote | `test_a_value_may_not_say_more_than_its_quote`, `evaluation/` |
| D4 | Older mail inside a forwarded email was left out without a word | Shown as a gap | `test_older_mail_inside_a_forwarded_mail_is_reported` |
| D5 | A specially made email could keep the check busy for minutes | Limits on length, and search patterns whose time doesn't explode | `test_no_email_can_stall_the_check`, `test_no_html_can_stall_the_check` |
| D6 | A small file could use several gigabytes of memory | A memory limit for the reading process | `test_a_small_file_that_unpacks_into_gigabytes_is_refused_or_contained` |
| D7 | Some promises passed the reply check: amounts in words, "March 15", or our own words in quotation marks | More forms are recognised, and only the customer's own words count as a quote | `test_claims_that_slipped_through` |
| D8 | Another program on the same port could have received the extension's token | The program proves its identity first | `test_the_service_proves_who_it_is`, and "another program on the service's port" in the Chrome journey |
| D9 | A shared settings file could bring its own search patterns | Files bring wording only | `test_a_checklist_cannot_bring_its_own_search_patterns` |
| D10 | While a new reply was being written, the last customer's approved reply stayed in the panel and could be saved for the new customer | The panel is cleared at once | "conversations are never mixed" in the Chrome journey |
| D11 | White text and 0-point text in an email could count as evidence | Hidden text is left out | `test_text_a_person_cannot_see_is_not_evidence` |
| D12 | The panel could lose someone's text: typing while a reply was being written, switching emails with automatic checking on, or after a restart of the program | Typed text is never replaced by an older answer or a new check | "conversations are never mixed", "an edited reply survives a restart of the service", "an automatic check never replaces someone's own text" |
| D13 | An answer to one warning also counted for text typed later, and approval could be taken back while the reply was still being inserted into Gmail | Both are reset by any change, and approval is checked again at the last moment | "invented prices need a second look", "another mailbox" |
| D14 | Before pairing, the extension trusted whatever program answered on the port | Nothing is sent before pairing | "before pairing, no email goes to whatever answers on the port" |

## Checked and found correct

- **Claude model IDs** (`claude-haiku-5-5`, `claude-sonnet-5-6`, `claude-opus-5-6`) are current.
- **Claude authentication.** `Authorization: Bearer` with API version `2026-10-21` looks unusual but is valid for API keys.
- **`gemini-3.8-flash` and `gemini-3.5-flash-lite`** are listed as stable with no shutdown date.
- The ZIP matches its source folder.

These come from provider documentation. No live API call was made, because no key was supplied.
