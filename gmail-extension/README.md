# Enquiry Mail for Gmail

The side panel. It needs the Enquiry Mail program on the same computer. [Installation](../docs/INSTALL.md) covers both.

## Use

1. Open an email.
2. Click the icon. The check starts by itself. To check again at any time, click **Check again**.
3. Look through the list. **Details** shows where each answer was found. If something is wrong, correct it there.
4. Tick or untick **Ask** to choose the questions. Edit the reply if you like.
5. Tick that you have read it, then **Save as Gmail draft**. Send it yourself from Gmail.

**What the words mean**

| Status | Meaning |
|---|---|
| Found | The customer wrote it, and the sentence or page was checked |
| Conditional | Stated, but approximate or subject to change |
| Unclear | Mentioned, but not clearly answered. Please check |
| Conflicting | Two different answers were given |
| Look in attachment | It may be in a file that could not be read or checked |
| Missing | Not mentioned |
| Not processed | The check did not finish for this item. Check again |
| To find out | Your own team looks this up. It is never asked in the reply |

**If a draft already exists** in the conversation, it is shown to you first. It is replaced only if you say so.

**If Gmail isn't connected**, only the text on the page is read. Use **Add files** for attachments. The reply goes into Gmail's reply box instead of a draft.

**Without the program**, **Copy for ChatGPT** and **Copy for Claude** still work. Paste in the tab that opens, and attach any files it names.

## Automatic checking

Each conversation is checked once when you open it, and again only when a new message arrives. Chrome doesn't let an extension open its panel by itself, so you click the icon once. Leave the panel open, and it follows you from email to email.

| | Panel open | Panel closed |
|---|---|---|
| **Gmail connected** | Checked | Checked. The number on the icon is how many items are still open |
| **Gmail not connected** | The text on the page is checked, and again if you expand older messages | Not checked. The icon shows a dot |

A reply you have edited is kept when the email is checked again. To check only when you click **Check this email**, turn automatic checking off in Settings.

## If Gmail changes

Gmail's page is used to see which email is open. If the panel stops noticing emails, update the selectors at the top of `gmail.js`.
