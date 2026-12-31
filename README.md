# Enquiry Mail

Checks piling, civil and machinery hiring enquiries against our checklist and suggests a reply asking for anything missing. Works in Claude and ChatGPT.

## Claude (any plan, on web or desktop)
1. Turn on **Settings > Capabilities > Code execution and file creation**.
2. Open **Plugins > Add > Add marketplace**.
3. Paste the link to this GitHub page, then add **enquiry-mail**.
4. To check your inbox, also connect **Gmail** on the Plugins page.

## ChatGPT Business or Enterprise (an admin does this once)
1. Open **Admin > Plugins > Add > Import marketplace**.
2. Paste the link to this GitHub page and approve GitHub access.
3. Make **enquiry-mail** available to the team.

## ChatGPT Free, Go, Plus or Pro
1. Download [daily-mail-update.zip](daily-mail-update.zip). Don't unzip it.
2. In ChatGPT, open **Plugins**, choose to upload a plugin, and pick the file.

If your screen asks for a skill instead of a plugin, upload [SKILL.md](plugins/enquiry-mail/skills/daily-mail-update/SKILL.md) instead. If you see neither option, create a Project and paste the text of SKILL.md into its instructions.

The same zip also works in Claude, under **Plugins > Add > Upload plugin**.

## How to use it
- **"Daily mail update"** checks the last 24 hours of mail. Your email must be connected.
- **"Check this email"**, followed by the pasted email, checks just that one.

It never sends an email. Read each reply before you send it.

## Gmail extension (works with free ChatGPT, no API key)
The `gmail-extension` folder is a Chrome extension that reads the open email for you.
- **Free:** click **Copy for ChatGPT** or **Copy for Claude**, then paste. The email, checklist and instructions are all included.
- **One click:** add a Gemini or Claude API key and it checks the email inside Gmail.

See [its instructions](gmail-extension/README.md). Never put an API key in this repository.

## Changing the checklist
1. Edit `plugins/enquiry-mail/skills/daily-mail-update/SKILL.md`.
2. Raise `version` in `plugins/enquiry-mail/.claude-plugin/plugin.json`.
3. Zip the `.claude-plugin` and `skills` folders from inside `plugins/enquiry-mail` together, and replace `daily-mail-update.zip`.

The Gmail extension keeps its own copy of the checklist in its settings.
