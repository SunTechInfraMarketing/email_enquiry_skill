# Enquiry Mail

Checks piling, civil and machinery hiring enquiries against our checklist, and writes a reply that asks for anything missing. It never sends an email.

There are two ways to use it. They follow the same checklist and the same rules.

| | Gmail assistant | Claude or ChatGPT plugin |
|---|---|---|
| **Where** | A side panel next to the open email in Gmail | A chat |
| **Needs** | Windows, Chrome, and a small program on your computer | A Claude or ChatGPT account |
| **Reads attachments** | Yes, by itself | If you attach them |
| **Saves a Gmail draft** | Yes, after you approve it | No |

## Gmail assistant

1. [Install it](docs/INSTALL.md). This takes about 15 minutes.
2. [Connect Gmail](docs/GOOGLE_CLOUD_SETUP.md). This is done once in Google Cloud.
3. Open an email in Gmail and click the Enquiry Mail icon. From then on, each email you open is checked by itself.

The panel shows what the customer has given, with the sentence or page it came from, and what is still missing. Edit the reply, tick that you have read it, and save it as a draft in the same conversation. You send it yourself from Gmail.

AI is off at first. Without it, emails are checked with fixed rules on your computer. Those rules are careful but find less, especially in long, loosely written emails. You can turn on Gemini or Claude in Settings.

Without the program, the panel can still copy the email and checklist into a free ChatGPT or Claude chat.

## Claude plugin (any plan, on web or desktop)

1. Turn on **Settings > Capabilities > Code execution and file creation**.
2. Open **Plugins > Add > Add marketplace**.
3. Paste the link to this GitHub page, then add **enquiry-mail**.
4. To check your inbox, also connect **Gmail** on the Plugins page.

## ChatGPT plugin

**Business or Enterprise** (an admin does this once)

1. Open **Admin > Plugins > Add > Import marketplace**.
2. Paste the link to this GitHub page and approve GitHub access.
3. Make **enquiry-mail** available to the team.

**Free, Go, Plus or Pro**

1. Download [daily-mail-update.zip](daily-mail-update.zip). Don't unzip it.
2. In ChatGPT, open **Plugins**, choose to upload a plugin, and pick the file.

If your screen asks for a skill instead of a plugin, upload [SKILL.md](plugins/enquiry-mail/skills/daily-mail-update/SKILL.md). If you see neither option, create a Project and paste the text of SKILL.md into its instructions. The same zip also works in Claude, under **Plugins > Add > Upload plugin**.

**How to use the plugin**

- **"Daily mail update"** checks the last 24 hours of mail. Your email must be connected.
- **"Check this email"**, followed by the pasted email, checks just that one.

## Changing the checklist

**On your own computer:** edit it in the extension's Settings. **Export settings** makes a file that teammates can import.

**For everyone, including the plugin:**

1. Edit `data/checklist.json`, `data/reply_templates.json` or `data/rules.json`. Never change an item's `id`.
2. Run `python tools/build.py`. It updates the plugin, its ZIP and the extension from those files.
3. Run the tests. They fail if any copy is out of date.

## Documents

| | |
|---|---|
| [Installation](docs/INSTALL.md) | Install, start, update, remove |
| [Google Cloud setup](docs/GOOGLE_CLOUD_SETUP.md) | Connect Gmail and get a Gemini key |
| [Moving from version 1](docs/MIGRATION.md) | What changes and what is kept |
| [Security and privacy](docs/SECURITY.md) | What is stored, what is sent where |
| [Architecture](docs/ARCHITECTURE.md) | How it works, and why |
| [Gmail reconnection](docs/GMAIL_RECONNECTION.md) | Why Google can ask you to connect again every 7 days |
| [Checklist notes](docs/CHECKLIST_NOTES.md) | Duplicates and unclear items in the checklist |
| [Checklist reconciliation](docs/CHECKLIST_RECONCILIATION.md) | Every entry of the original workbook, and where it is now |
| [Classification proposal](docs/CHECKLIST_CLASSIFICATION_PROPOSAL.md) | Which items could be optional. For review, not in use |
| [Test report](docs/TEST_REPORT.md) | What was tested, and how accurate it is |
| [Remaining issues](docs/REMAINING_ISSUES.md) | Known limits and open questions |
| [Audit](AUDIT.md) | What was wrong in version 1 |

Never put an API key or the Google client file in this repository.
