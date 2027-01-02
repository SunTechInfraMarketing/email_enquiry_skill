# Google Cloud setup

This connects Enquiry Mail to your Gmail account. You do it once, and it takes about 15 minutes. None of it has been done for you, and no Google account was used while building this.

Sign in to [console.cloud.google.com](https://console.cloud.google.com) with the same Google account as your mailbox if you can.

**Who can do what**

| | Company mailbox (Google Workspace) | Your own @gmail.com address |
|---|---|---|
| Steps 1 to 3, 5 to 8 | Anyone, unless your administrator has blocked new projects | You |
| Audience (step 4) | **Internal**, recommended. The project must belong to your company's organisation | The **Personal** project type, recommended for one person, or **External** |
| An administrator is needed | If creating projects is blocked, or if outside apps are blocked. They then allow your client ID in the Admin console, under **Security > Access and data control > API controls** | No |

## 1. Create a project

At the top of the page, open the project list and click **New project**. Name it "Enquiry Mail". With a company mailbox, choose your company under **Organisation**.

## 2. Turn on the Gmail API

Open **Menu > APIs & Services > Library**, search for **Gmail API** and click **Enable**.

## 3. Set up the consent screen

Open **Menu > Google Auth platform > Branding** and click **Get started**. Enter the app name "Enquiry Mail" and your own email address.

Read step 4 first if you want the **Personal** type. It has its own start page, and can't be chosen afterwards.

## 4. Choose the audience

- **Internal** if you have a company mailbox. Only people in your company can use it, no Google review is needed, and the connection lasts.
- **Personal** if you don't, and only you will use it. Choose it when you first set up the project, at [console.cloud.google.com/auth/overview/personal](https://console.cloud.google.com/auth/overview/personal). Create the project with the same Google account as your mailbox, because no other account can connect. The choice can't be changed later. No Google review is needed, and the connection lasts.
- **External** otherwise. Leave it in **Testing**. Google then ends the connection **every 7 days**, and you click **Connect Gmail** again. [Why, and what else you can do](GMAIL_RECONNECTION.md).

Enter a contact address, accept the policy and click **Create**.

## 5. Create the client

Open **Google Auth platform > Clients** and click **Create client**. Choose **Desktop app**, not Web application or Chrome extension. Click **Create**, then download the JSON file straight away, because Google may not show the secret again.

Keep this file private. Never add it to GitHub.

## 6. Redirect address

There is nothing to enter for a Desktop app. Enquiry Mail uses `http://127.0.0.1:8765/oauth/callback`, which only your own computer can reach. If Google shows `redirect_uri_mismatch`, the client is of the wrong type. Create it again as a Desktop app.

## 7. Add the Gmail permissions

Open **Google Auth platform > Data Access > Add or remove scopes**. Add these two and save:

| Permission | Used for |
|---|---|
| `https://www.googleapis.com/auth/gmail.readonly` | Reading the conversation you open, and its attachments |
| `https://www.googleapis.com/auth/gmail.compose` | Saving an approved reply as a draft |

Google describes the second one as "Manage drafts and send emails", because it has no permission for drafts only. Enquiry Mail doesn't ask for `gmail.send`. Its Gmail code has a fixed list of permitted calls, and sending isn't on it.

## 8. Add test users (External only)

Open **Google Auth platform > Audience**, click **Add users** under **Test users**, and add your own Gmail address.

## 9. Production verification

**You don't need this** for Internal, for Personal, or for External in Testing.

You would need it to offer Enquiry Mail to people outside your company. Both permissions are "restricted", so Google would review the app, and would also require a security assessment if email data passed through a server. No verification has been requested or completed.

## 10. Get a Gemini key (optional)

1. Open [aistudio.google.com/apikey](https://aistudio.google.com/apikey) and create a key.
2. **Turn on billing for its project.** On the free tier, Google can use what you send to improve its products and people may review it. That isn't suitable for client emails.
3. Set a monthly budget alert under **Menu > Billing > Budgets & alerts**.

## 11. Give Enquiry Mail the file and the key

There are no environment variables or `.env` files to edit. In the extension's Settings:

1. Under **Gmail**, click **Choose Google client file** and pick the JSON file from step 5. You can then delete the file.
2. Under **AI**, tick **Use AI**, paste the key and click **Save**. Then click **Test connection**. It checks a made-up email.

The client secret, the key and the Gmail connection are kept in Windows Credential Manager. They are never stored in Chrome.

## 12. Connect and test Gmail

1. Click **Connect Gmail**, choose your account, tick **both** permissions and continue. With External, Google first warns that the app isn't verified. Continue only because this is your own app. Internal and Personal projects don't show this warning.
2. Settings should say **Connected as** your address.
3. Open a real enquiry in Gmail and click the Enquiry Mail icon. The check starts by itself. Look for the customer's details, and for any attachments under **Attachments**.

## 13. Test a draft

Use an email you sent to yourself from another account, not a customer's.

1. Check it, read the reply, tick the approval and click **Save as Gmail draft**.
2. In Gmail, the draft should be in the same conversation and addressed to the sender. Nothing should be in **Sent**.
3. Click **Save as Gmail draft** again. It should say that the reply is already saved, and there should still be one draft.
4. Change the draft in Gmail, then save a different reply from the panel. It should show you the existing draft and ask before replacing it.
5. Delete the draft.

**To end access at any time**, click **Disconnect** in Settings, or remove Enquiry Mail at [myaccount.google.com/permissions](https://myaccount.google.com/permissions).
