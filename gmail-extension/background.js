// Shows on the toolbar icon whether the open conversation is ready or checked, and starts the automatic check.
// It never opens the side panel by itself.
import { call, finished } from "./api.js";

// Keep the pairing token out of reach of scripts that run in web pages.
chrome.storage.local.setAccessLevel({ accessLevel: "TRUSTED_CONTEXTS" });
chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true });
chrome.runtime.onInstalled.addListener(({ reason, previousVersion }) => {
  if (reason === "install" || (reason === "update" && previousVersion?.startsWith("1."))) chrome.runtime.openOptionsPage();
});

const SETTLE = 1500; // someone flicking through mail should not start a check on every email
const open = new Map(); // tab -> the conversation shown in it

function badge(tabId, text, title, color = "#0b57a4") {
  const quiet = () => {}; // the tab may be gone
  chrome.action.setBadgeText({ tabId, text }).catch(quiet);
  chrome.action.setBadgeBackgroundColor({ tabId, color }).catch(quiet);
  chrome.action.setTitle({ tabId, title }).catch(quiet);
}

export async function onConversation(tabId, head, settle = SETTLE) {
  const mark = head ? `${head.key}|${head.lastMessageId}` : "";
  open.set(tabId, mark);
  if (!head) return badge(tabId, "", "Enquiry Mail");
  const { auto, account } = await chrome.storage.local.get({ auto: false, account: "" });
  badge(tabId, "•", "Enquiry Mail: ready to check this email");
  if (!auto || (head.account && head.account !== account)) return;
  await new Promise((r) => setTimeout(r, settle));
  if (open.get(tabId) !== mark) return;
  badge(tabId, "…", "Enquiry Mail: checking this email");
  try {
    const job = await finished(await call("POST", "/v1/analyses", { thread_id: head.threadId, message_id: head.threadId ? "" : head.lastMessageId, automatic: true }), {
      onStage: () => open.get(tabId) === mark && badge(tabId, "…", "Enquiry Mail: checking this email")
    });
    const name = `check:${head.key}`, old = (await chrome.storage.session.get(name))[name];
    if (!old?.edited && old?.id !== job.id) await chrome.storage.session.set({ [name]: { id: job.id, seen: head.lastMessageId } }); // never over someone's own text
    if (open.get(tabId) !== mark) return;
    const a = job.assessment;
    if (!a.is_enquiry) return badge(tabId, "", "Enquiry Mail: not an enquiry");
    const left = a.completeness.outstanding.length;
    badge(tabId, String(left), `Enquiry Mail: ${left} checklist item${left === 1 ? "" : "s"} still open`, left ? "#855300" : "#566372");
  } catch (e) {
    if (open.get(tabId) === mark) badge(tabId, "!", `Enquiry Mail: ${e.message}`, "#b3261e");
  }
}

chrome.runtime.onMessage.addListener((msg, sender) => {
  if (sender.id === chrome.runtime.id && sender.tab && msg?.type === "conversation") onConversation(sender.tab.id, msg.head);
});
chrome.tabs.onRemoved.addListener((tabId) => open.delete(tabId));
