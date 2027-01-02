# Why Gmail has to be reconnected every seven days

**It happens only if the Google project is "External" and its status is "Testing".** That is Google's rule, not a fault in Enquiry Mail. Google gives such a project a connection that ends 7 days after you agreed to it.

**Personal mode is something else, and has no 7-day limit:**

| | Personal | External, in Testing |
|---|---|---|
| **What it is** | A type of project | A type of project (External), with a status (Testing) |
| **Who can connect** | Only the Google account that created the project | Test users that you list by hand |
| **Connection ends after 7 days** | **No** | **Yes** |
| **Testing or In production** | Doesn't apply | Applies |
| **"Unverified app" warning** | No | Yes |
| **Google's verification** | Not needed | Not needed while in Testing |
| **Switching** | Can't become External or Internal later | Can't become Personal. Make a new project instead |

A personal @gmail.com *account* isn't the same as a Personal *project*. Someone with an @gmail.com account can choose either of these two.

Nothing has been changed or submitted at Google. Google's rules below were read on its own pages on 2 January 2027.

## The setup today

**No Google project has been connected to Enquiry Mail yet.** So the 7-day limit is what *would* happen with External in Testing. It hasn't been seen happening. If you already have a Google project, look at its type under **Google Auth platform > Audience**.

What the program is built to use:

| Setting | Value |
|---|---|
| Client type | Desktop app |
| Sign-in | In your browser, with a one-time check (PKCE) and the return address `http://127.0.0.1:8765/oauth/callback` |
| Permissions | `gmail.readonly` and `gmail.compose`. Google classes both as **restricted** |
| Lasting access | Asked for (`access_type=offline`), with your consent each time you connect |
| Where it is kept | The long-lasting token is in Windows Credential Manager. The short one is in memory only |
| User type and status | Not set in code. You choose them in Google Cloud |

## Why the connection ends

Google gives the program two tokens. The access token lasts about an hour. The refresh token gets a new one without asking you again. When the refresh token stops working, you have to connect again. Google lists these reasons:

| Reason | Does it apply here? |
|---|---|
| The project is External and in Testing, and asks for more than name, email and profile | **Yes, with that setup.** It ends after 7 days |
| You removed access, in Settings or at Google | If you do it |
| The token wasn't used for 6 months | If you stop using it |
| You changed your Google password, and the token has Gmail permissions | **Yes, with every setup** |
| There are more than 100 tokens for one account and one client | Unlikely |
| You allowed access for a limited time only | If you choose that |
| A company administrator restricted the service | Possible in a company mailbox |

So no setup lasts for ever, but without the 7-day rule you would reconnect rarely.

**What you see when it ends:** the program says that Gmail access has ended and deletes the dead token. Until you connect again, the side panel checks the text on the page, without attachments or collapsed messages, and the reply goes into Gmail's reply box instead of a draft.

## Ways to avoid it

| | Internal | Personal | External, In production, not verified | External, verified |
|---|---|---|---|---|
| **Who can use it** | People in your company | Only the Google account that created the project | Up to 100 new users over the project's whole life | Anyone |
| **7-day limit** | No | No | No. The rule is for Testing | No |
| **Google's review** | Not needed | Not needed | See below | Needed, with a yearly security assessment |
| **"Unverified app" warning** | No | No | Yes | No |
| **You need** | Google Workspace, and the project in your company's organisation | Any Google account | A click on **Publish app** | A public home page, a privacy policy and time |
| **Can be changed later** | Yes | **No.** It is chosen once, when the project is set up. An existing External or Internal project can't become Personal | Yes | Yes |

**Our suggestion**

1. **Your mailbox is on Google Workspace:** choose **Internal**. Colleagues can be added later.
2. **It isn't, and one person uses it:** make a new project and choose **Personal** at [console.cloud.google.com/auth/overview/personal](https://console.cloud.google.com/auth/overview/personal).
3. **Otherwise:** External. Keep it in Testing for the first trial, and decide about production afterwards.

None of these needs a change in the program. None has been tried with a real account yet.

## What happens if the app moves to production

- Selecting **Publish app** changes the status from Testing to In production. New connections no longer fall under the 7-day rule.
- **Connect Gmail once more afterwards.** Google doesn't say whether a token from the Testing period keeps its 7-day end, so assume that it does.
- Until the app is verified, people see a warning that Google hasn't verified it, and can click past it. The limit of 100 new users can't be reset.

**Is verification required?**

- **Google's general rule** is that an External app with restricted permissions should be verified.
- **Its exception** is for apps with fewer than 100 users. They can go on without verification, with the warning. Google's page doesn't say in so many words that this covers *restricted* permissions. Treat that as likely, not certain.
- **Verification can't be skipped** if Enquiry Mail is offered to people outside your company.

**Is a security assessment required?** Google asks for one when restricted data is stored on, or sent through, a server. Enquiry Mail keeps it on your computer. However, with AI on, email text does go to Gemini or Claude. Google's pages don't say how they judge an app that works only on the user's computer. Ask Google before you apply for verification.

## What stays restricted in every setup

- `gmail.compose` technically also allows sending, and Google says so when you agree. The program refuses every send call, and that is tested.
- A Workspace administrator can block the app or limit Gmail access.
- Changing your Google password ends the connection.

## What needs your approval

Creating the project, choosing its type, publishing it and asking for verification are all yours to decide. None of them has been done.

## Sources

- [Refresh token expiration](https://developers.google.com/identity/protocols/oauth2#expiration)
- [User types, publishing status and the user limit](https://support.google.com/cloud/answer/15549945)
- [When verification isn't needed](https://support.google.com/cloud/answer/13464323)
- [Unverified apps](https://support.google.com/cloud/answer/7454865)
- [Restricted permissions](https://support.google.com/cloud/answer/13464325) and the [security assessment](https://support.google.com/cloud/answer/13465431)
- [Gmail permissions](https://developers.google.com/workspace/gmail/api/auth/scopes)
