# RFQ Checker for Gmail

## Install (each teammate)
1. Download this folder and keep it somewhere permanent.
2. In Chrome, open `chrome://extensions` and turn on **Developer mode**.
3. Click **Load unpacked** and choose this folder (the one with `manifest.json` in it).
4. To use it without an API key, close the settings page and skip to step 5. Otherwise, choose Gemini or Claude, paste that service's API key, click **Test connection**, then **Save**. Your checklists are already filled in.
5. Reload Gmail and pin the extension.

## Update an existing copy
Replace the files in the same folder, click the reload arrow on the extension at `chrome://extensions`, then reload Gmail. Your saved settings stay.

## Which Gemini key to use
Use a key from a Google project with billing turned on. On the free tier Google can use what you send to improve its products, so it isn't suitable for client emails.

## Use
Open an email, click the extension icon, then **Check this email**. Adjust the "Ask" boxes, edit the reply, and click **Insert into Gmail**. It never sends anything.

### Without an API key (works with free ChatGPT or Claude)
Open an email, click the extension icon, then **Copy for ChatGPT** or **Copy for Claude**. A new tab opens. Paste, attach any files it names, and press Enter. Copy the finished reply back into Gmail.

### Attachments
Attachments aren't read automatically. Download them and use **Add files** (PDF, Excel, Word, image, CSV or text).

## Share the setup
Settings > **Export settings** creates a file teammates can import. It leaves out the API key.

## If Gmail changes
The extension reads Gmail's page. If it stops finding emails or the reply box, update the selectors at the top of `gmail.js`.
