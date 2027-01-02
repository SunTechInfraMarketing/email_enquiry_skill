# Installation

For one Windows computer and one Gmail account. Nothing is put on a server.

**You need:** Windows 10 or 11, Google Chrome, and [Python 3.11 or newer](https://www.python.org/downloads/). In the Python installer, tick **Add python.exe to PATH**.

## Install

1. Put this folder somewhere permanent, such as `C:\EnquiryMail`. Don't run it from inside a ZIP.
2. Double-click **install-enquiry-mail.cmd**. It can take five minutes. Wait for "Done".
3. Double-click **start-enquiry-mail.cmd**. Keep the window open. The first time, it shows an 8-digit pairing code.
4. In Chrome, open `chrome://extensions` and turn on **Developer mode**. Click **Load unpacked** and choose the `gmail-extension` folder.
5. The Settings page opens. Type the pairing code and click **Connect**. If the code is more than 10 minutes old, double-click **pair-enquiry-mail.cmd** for a new one.
6. Enter your company's email domain and click **Save**. Your own messages are then never read as the customer's.
7. Reload Gmail. Pin the extension so that you can see its icon.

You can now check emails using the text on the page. Two more steps are optional:

- **Connect Gmail** to read whole conversations and attachments, and to save drafts. Follow [Google Cloud setup](GOOGLE_CLOUD_SETUP.md).
- **Turn on AI** in Settings to find more in long, loosely written emails. Read the notice there first, because email text is then sent to Google or Anthropic.

## Start it with Windows

1. Press **Windows + R**, type `shell:startup` and press Enter.
2. Right-click **start-enquiry-mail.cmd**, choose **Show more options > Create shortcut**, and move the shortcut into that folder.

## Update

1. Close the Enquiry Mail window.
2. Replace the files in the folder. Your settings are stored elsewhere and stay.
3. Run **install-enquiry-mail.cmd** again, then start it.
4. At `chrome://extensions`, click the reload arrow on Enquiry Mail. Reload Gmail.

## Connect it to Claude Desktop or Claude Code (optional)

Enquiry Mail is also an MCP server, so an AI app can use the same checks. The Chrome extension doesn't need this.

Claude Desktop: open **Settings > Developer > Edit Config** and add the following, with your own folder:

```json
{
  "mcpServers": {
    "enquiry-mail": {
      "command": "C:\\EnquiryMail\\.venv\\Scripts\\python.exe",
      "args": ["-m", "enquiry_mail", "mcp"]
    }
  }
}
```

Claude Code: `claude mcp add enquiry-mail -- "C:\EnquiryMail\.venv\Scripts\python.exe" -m enquiry_mail mcp`

It can check a conversation and write a reply. It can't send email or change settings. Saving drafts from these apps is off until you turn it on in Settings, and each draft then needs your yes.

## Remove

1. In Settings, click **Disconnect** under Gmail and **Remove key** under AI.
2. Remove the extension at `chrome://extensions`.
3. Delete the program's folder and `%LOCALAPPDATA%\EnquiryMail`.
4. In Windows **Credential Manager > Windows Credentials**, remove any entries for EnquiryMail.

## If something goes wrong

| You see | Do this |
|---|---|
| "Python 3.11 or newer was not found" | Install Python, then run the installer again |
| "Enquiry Mail isn't running on this computer" | Double-click start-enquiry-mail.cmd |
| "Enquiry Mail is already running, or another program uses port 8765" | Look for another Enquiry Mail window. If there is none, restart the computer |
| "Connect this extension to Enquiry Mail" | Run pair-enquiry-mail.cmd and type the code in Settings |
| "Gmail access has ended" | Connect Gmail again in Settings. If this happens every 7 days, your Google project is External and in Testing. See [step 4 of the Google setup](GOOGLE_CLOUD_SETUP.md#4-choose-the-audience) |
| "Reload this Gmail tab once" | Reload Gmail. This is needed once after installing or updating |

## For developers

```
python -m venv .venv
.venv\Scripts\python -m pip install -e "backend[claude,test]"
cd backend && ..\.venv\Scripts\python -m pytest
cd ..\extension-tests && npm install && npm test
```

The browser tests need Chrome, and port 8765 must be free, so close Enquiry Mail first.
