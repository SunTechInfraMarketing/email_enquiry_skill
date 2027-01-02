# Security and privacy

## What goes where

| Data | Where it goes | How long it is kept |
|---|---|---|
| The open conversation and its attachments | The program on this computer, in memory | 24 hours at most, or until the program stops |
| The same text, if **Use AI** is on | Google (Gemini) or Anthropic (Claude), whichever you chose | Under that provider's terms |
| Your edits to a reply | Chrome's memory for this session | Until Chrome closes |
| Drafts | Your own Gmail | Until you delete them |
| Activity list, AI usage and which drafts we made | `%LOCALAPPDATA%\EnquiryMail\records.sqlite3`. It holds conversation IDs, but no email text, names or addresses | 90 days. You can change this in Settings |
| API keys, Google client secret and Gmail connection | Windows Credential Manager | Until you remove them |
| Settings, checklists, replies and the connected Gmail address | `%LOCALAPPDATA%\EnquiryMail` | Until you delete them |

**Delete activity and checks** in Settings clears the checks and records at once.

**Each conversation you open is checked automatically.** It is read by the program on this computer. It goes to an AI only if you turned AI on, and an automatic check never sends an email that doesn't mention any of our kinds of work. You can turn automatic checks off in Settings. Emails you don't open are never read.

## Protections

**It can't send email.**
Google's drafts permission technically also allows sending. The Gmail client therefore refuses every call that isn't on its fixed list. Sending, deleting and searching the inbox aren't on it. Tests try them.

**A person approves every draft.**
The program refuses to save text that wasn't checked for that conversation, or that has an open warning. Some problems can't be overruled: claiming that everything was received when it wasn't, unfinished template parts and an empty reply.

**Emails are treated as information, never as instructions.**
Customer text is marked as untrusted when it goes to the AI, and the AI has no tools. Its answer must match a fixed structure, and every finding is checked by code. Hidden text in an email isn't used. Tests include emails that order the AI to mark everything as received, change bank details or promise a rig.

**MCP tools can't be misused by an email.**
There is no tool to send, to change settings or to read keys. Saving drafts is off by default. When it is on, a person has to answer yes each time, in the AI app.

**Only the paired extension can use the program.**
It listens on this computer only, and checks the address, the origin and a token on each request. The program also proves its identity before the extension sends the token or any email, in case another program has taken its port.

**Hostile files and emails are contained.**
Files are read in a separate process with limits on time, memory and size. Very long emails are cut, and the cut is shown.

**Logs hold no content.**
Only the type of an error is written, never its text.

## What this doesn't protect against

- **Harmful software running under your own Windows account.** It can read Credential Manager and your mail, as it could without Enquiry Mail. Lock your computer and keep it updated.
- **An AI app that approves drafts by itself.** Some can answer the approval question without showing it to you. That is why this is off by default.
- **Two people replacing the same draft in the same second.** The program checks just before it writes, but Gmail offers no lock.
- **The first pairing.** The code is typed by hand, and the program can't yet prove its identity at that point.

## If a key may have leaked

1. Delete the key at [aistudio.google.com/apikey](https://aistudio.google.com/apikey) or [platform.claude.com](https://platform.claude.com), and make a new one.
2. Enter the new one in Settings.
3. For Gmail access, click **Disconnect**. Also remove Enquiry Mail at [myaccount.google.com/permissions](https://myaccount.google.com/permissions).

**If you used version 1 with an API key,** make a new one. The old key was stored unencrypted in Chrome.

## For developers

- Never commit `.env`, `client_secret*.json` or keys. `.gitignore` covers them, and a test looks for them.
- To add a Gmail call, add it to `PERMITTED` in `gmail/client.py`. Nothing else talks to Gmail.
- To add a setting that other people's files may change, think of `show()` in `options.js`. Imported files can't change whether AI, automatic checks or drafts from AI apps are on.
