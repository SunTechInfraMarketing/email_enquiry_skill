# Test report

2 January 2027, version 2.0.0, Windows 11, Python 3.12, Chrome.

**All automated tests pass, but none of them used a real Gmail account or a real AI.** In those tests, Google, Gemini and Claude are replaced by stand-ins, and every example email is invented. Until the real services have been tried, treat those connections as built but unproven.

## What was tested, and what wasn't

| Kind of test | Status | What it does and doesn't prove |
|---|---|---|
| **1. Unit tests** | **296 passed**, 0 failed | The checklist rules, evidence checks, replies, file reading, hostile input and the extension's own code are right by themselves |
| **2. Simulated integration tests** | **141 passed**, 0 failed | The program handles Gmail, Google sign-in and AI answers as their documentation describes them. The other side is our own stand-in, so a wrong assumption about Google would not show |
| **3. Real Chrome tests** | **26 passed**, 0 failed | The real extension works in real Chrome with the real program. The Gmail page is **our own imitation**. The extension has never been tried on mail.google.com |
| **4. Real Gmail sign-in (OAuth)** | **Not run** | No Google project, client file or account has been used |
| **5. Real Gmail draft creation** | **Not run** | Drafts were made only in the stand-in |
| **6. Real Gemini or Claude generation** | **Not run** | No key was used. Whether the models answer well, or accept our requests at all, is unknown |
| **7. Real attachments** | **Not run** with customer files, or with files downloaded from Gmail | The PDF, Word and Excel readers were tested on real files of those types, but the tests made them. Real BOQs and soil reports are messier |

The tests in rows 4 to 7 need your account, your key or your files, and your approval. [The steps for Gmail](GOOGLE_CLOUD_SETUP.md#12-connect-and-test-gmail) are ready.

**Where the numbers come from**

| | Files | Tests |
|---|---|---|
| Unit, Python | `test_rules`, `test_evidence`, `test_checklist`, `test_assessment`, `test_reply`, `test_extract`, `test_hostile`, `test_project` | 267 |
| Unit, extension | `extension-tests/unit` | 29 |
| Simulated integration | `test_gmail`, `test_oauth`, `test_providers`, `test_service`, `test_api`, `test_mcp` | 141 |
| Real Chrome | `extension-tests/browser` | 26 |

## Automatic checking

Tested in real Chrome, with the imitation Gmail page:

- Opening an email checks it without a click, once. It isn't checked again while it is unchanged.
- A new message starts a new check. Edited replies and a person's own decisions are kept.
- Several emails opened in turn each show their own result. One that was left while its check was running didn't appear in the next.
- Without a Gmail connection, the text on the page is checked. Expanding an older message checks again.
- **Check again** works at any time.
- With the setting off, nothing is read until **Check this email** is clicked.

## Installer

**Passed in a new folder on one Windows 11 computer. Not tested on a fresh Windows installation.**

Only the files that belong in the repository were copied to a new folder. The installer then ran with its own temporary and data folders, no download cache, and only Windows' own folders on the path.

| Step | Result |
|---|---|
| Install without Python on the path | Stopped with a clear message and left nothing behind |
| Start before installing | Said to run the installer first |
| Install with Python | Finished in 219 seconds |
| Start, then ask for the status without pairing | Started, answered, and refused access |
| Run the installer again, as an update does | Worked (in an earlier trial) |
| MCP server from an installed copy, over stdio | Listed 6 tools and checked an email (in an earlier trial) |

That computer already had Python 3.12 and Chrome. Still unknown: a company-managed computer, antivirus or proxy rules, and a first-time Python installation.

## Accuracy

There are 180 scenarios in four sets, all invented. These results are for the **fixed rules without AI**. The accuracy of Gemini and Claude **has not been measured**, because that needs a key and costs money.

The fair measure is the first run on emails the rules had never seen. What those runs showed was then fixed, so the later numbers are better than you should expect in practice.

| | Unseen, first run | Holdout, first run | Handwritten, first run |
|---|---|---|---|
| Scenarios | 30 | 30 | 40 |
| Right kind of enquiry | 86.7% | 70.0% | 90.0% |
| **False found** | **4.1%** (11 of 270) | **3.3%** (7 of 212) | **0.3%** (2 of 582) |
| Found items that were right (precision) | 92.0% | 93.6% | 97.1% |
| Given items that were found (recall) | 57.5% | 44.8% | 89.5% |
| Right source shown | 98.4% | 99.0% | 100% |
| Missing items noticed | 95.9% | 96.9% | 99.8% |
| Attachment items right | 61.3% | 53.8% | 100% |
| Given items asked again | 39.4% | 47.8% | 9.2% |
| Right reply | 96.7% | 86.7% | 100% |

After the fixes:

| | Unseen | Holdout | Handwritten | Generated (80) |
|---|---|---|---|---|
| Right kind of enquiry | 100% | 93.3% | 100% | 100% |
| **False found** | **0 of 245** | **0 of 207** | **0 of 621** | **0 of 1,045** |
| Precision | 100% | 100% | 100% | 100% |
| Recall | 97.0% | 49.0% | 97.2% | 100% |
| Right source shown | 100% | 100% | 100% | 100% |
| Missing items noticed | 100% | 99.5% | 100% | 100% |
| Attachment items right | 98.4% | 67.9% | 100% | None in this set |
| Given items asked again | 2.1% | 13.4% | 1.9% | 0% |
| Right reply | 100% | 100% | 100% | 100% |

- Totals differ between the two tables because some expected answers and the scoring were corrected in between. In the first holdout run, a fault in the scoring script also left out forwarded text, which affected one scenario.
- The holdout emails are long and loosely written. The rules were not tuned to find more in them, so 49% is the most realistic figure for such emails without AI. Many of the rest are shown as "Unclear" for a person to check.
- The generated set follows patterns the rules were written for. It guards against mistakes in later changes and says nothing about real emails.

**When the AI is wrong.** A simulated AI gave false answers in many ways: invented quotes, real quotes for the wrong item, wrong figures, and our own questions as answers. In four runs over all sets, **none of these was accepted as Found**. In earlier versions of this code, up to 4.1% were.

Run it again with `python evaluation/run.py`. Add `--simulate-bad-ai` for the false answers, or `--model gemini-3.8-flash` for a real model.

## Areas the brief asked for

All of these are unit or simulated integration tests, unless stated.

| Area | Tests |
|---|---|
| Permanent and duplicate IDs | `test_checklist.py`, `test_unknown_and_repeated_ids_are_reported` |
| Missing or invalid AI answers | `test_empty_ai_answer_is_never_complete`, `test_wrong_structure_is_rejected`, `test_incomplete_answer_is_asked_again_once_then_reported` |
| Evidence and false found | `test_evidence.py`, `test_an_ai_that_lies_gets_nothing_marked_as_found` |
| Contradictions and conditions | `test_two_sources_that_disagree`, scenarios |
| Attachments | `test_extract.py`, `test_file_name_is_not_the_document` |
| Internal items | `test_internal_items_have_no_client_question`, `test_request_leaves_out_addresses_and_internal_items` |
| Replies, and no question ticked | `test_reply.py`, `test_nothing_ticked_is_never_a_complete_reply` |
| Existing and duplicate drafts | `test_existing_draft_is_never_replaced_silently`, `test_same_reply_twice_makes_one_draft`, `test_lost_answer_is_checked_before_reporting` |
| Instructions hidden in emails | `test_injected_instructions_change_nothing`, `test_email_cannot_close_the_data_tags`, `test_hidden_html_text_is_not_used` |
| Long conversations, several kinds of work | `test_long_threads_are_cut_between_messages_and_reported`, scenarios |
| Repeated checks | `test_unchanged_conversation_is_not_checked_twice`, `test_two_requests_share_one_check` |
| Service errors and time limits | `test_gmail_errors`, `test_timeout_is_reported`, `test_busy_server_is_tried_again` |
| Google sign-in | `test_oauth.py` |
| No sending | `test_no_permitted_call_sends_or_deletes`, `test_no_route_can_send`, `test_tools_cannot_send_or_change_settings`, and the last check of the Chrome journey |

[AUDIT.md](../AUDIT.md) names the test for each finding.

## Also not tested

- macOS and Linux, and other browsers.
- Screen readers. Labels and keyboard focus were checked, but not with a screen reader.
- Long daily use with a real mailbox.
