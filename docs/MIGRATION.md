# Moving from version 1

Version 1 was the "RFQ Checker" extension and the `daily-mail-update` skill.

## What you do

1. [Install version 2](INSTALL.md). If you replace the files in the old extension's folder, Chrome keeps your old settings.
2. The Settings page shows **Settings from version 1**. Connect the computer first, then click **Move them here**.
3. Look at the checklists and replies. If anything is wrong, correct it and save.

Your old settings are deleted from Chrome only after they have been stored in the new place. If a step fails, they stay.

For the plugin, update it in Claude, or upload the new [daily-mail-update.zip](../daily-mail-update.zip) in ChatGPT.

## What changes

| Version 1 | Version 2 | Why |
|---|---|---|
| The extension calls Gemini or Claude directly | A small program on your computer does | The API key was stored unencrypted in Chrome |
| API key in Chrome | Windows Credential Manager | Same |
| Attachments are downloaded and added by hand | Read through the Gmail API | Nothing is missed. **Add files** is still there when Gmail isn't connected |
| The reply is typed into Gmail's reply box | Saved as a draft in the conversation | The reply box could belong to another email. It is still used when Gmail isn't connected |
| Checklist items are numbered by line | Permanent IDs | Removing one line changed the meaning of all later ones |
| Unticking every question gives the "we have everything" reply | The reply follows the check, not the ticks | It told customers that nothing was missing when it was |
| An attachment named "BOQ" counts as a BOQ | Its content is checked | A name proves nothing |
| AI runs as soon as a key is saved | Only after you tick **Use AI** | Email text leaves the computer |

## What is kept

Copy for ChatGPT and Claude, both AI providers, your own checklists and reply templates, `{{missing_list}}` in old templates, **(find out)** items, settings files exported from version 1, and the plugin's name.

## What was removed

- **Keys in Chrome.** See above.
- **Gemini 4 Argon.** Google shut it down on 15 December 2026. Saved settings that name it move to Gemini 4 Carbon.
- **The Word and Excel reader inside the extension.** The program reads these files now, with page, sheet and cell references.

## Going back

Version 1 is in the Git history, in the last commit before this change. Load its `gmail-extension` folder in Chrome. You would have to enter your API key again. Drafts in Gmail are not affected.
