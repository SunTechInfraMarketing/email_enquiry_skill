# Remaining issues

## Needed from you

| | Why it matters |
|---|---|
| **Which checklist items are optional?** | All customer items count as needed, so most enquiries show as incomplete. [Our proposal](CHECKLIST_CLASSIFICATION_PROPOSAL.md) is ready for your review |
| **A few points about the checklist** | See [points to confirm](CHECKLIST_NOTES.md#points-to-confirm) |
| **Which type of Google project?** | Internal and Personal projects stay connected. External in Testing has to be [reconnected every 7 days](GMAIL_RECONNECTION.md) |
| **A trial with a real mailbox and an AI key** | Nothing has run against the real services yet |
| **A new API key,** if version 1 was used with one | The old one was stored unencrypted in Chrome |

## Known limits

| Limit | What happens | Possible next step |
|---|---|---|
| Without AI, about half of what loosely written emails say isn't found | Items show as Unclear or Missing, never as Found. Some are then asked again | Turn on AI, then measure it with `evaluation/run.py --model` |
| Without AI, place names in lower case or Hindi script aren't recognised | The location is asked | AI, or a list of places |
| Scanned PDFs and photos aren't read without AI. With AI, what it reads there can't be checked by code | They are marked for a person to open | Text recognition on this computer |
| Old Word and Excel files (`.doc`, `.xls`), CAD files and links to shared files aren't read | Marked for a person to open | Save as DOCX, XLSX or PDF |
| Engineering drawings are recognised by their text only | The drawing itself isn't judged | None planned |
| "Found" for a document means that it looks like that document | Whether a BOQ or soil report is complete isn't judged | A person checks |
| A reply in Hindi can't be checked for promises | It needs an extra confirmation | Checks for Hindi |
| Chrome can't open the side panel by itself | You click the icon once. After that, each email you open is checked by itself while the panel stays open | Chrome doesn't allow it |
| Without a Gmail connection, emails are checked only while the panel is open | With the panel closed, the icon shows a dot instead of a number | Connect Gmail |
| Installing on a computer that has never had Python or other tools is untested | It was tried in a new folder on one computer | Try it on a second computer |
| The program has to be running | The panel says so, and the copy buttons still work | [Start it with Windows](INSTALL.md#start-it-with-windows) |
| The extension isn't in the Chrome Web Store | Each computer loads it by hand | Publish it privately |
| Two people replacing one draft in the same second | The later one wins | Gmail offers no lock |

## Left out on purpose

- **Several users, roles and permissions.** The additional instructions limit this release to one person. [How to add them](ARCHITECTURE.md#adding-more-users-later).

## Technical debt

- `engine/facts.py` and `data/checklist.json` hold many search patterns. Change them only with the evaluation running.
- AI model names and prices are in `providers/base.py` and were checked on 2 January 2027. Look at them every few months.
- Google recommends its newer Interactions API for Gemini. The one used here is still supported.
- `gmail.js` depends on Gmail's page to see which email is open.
