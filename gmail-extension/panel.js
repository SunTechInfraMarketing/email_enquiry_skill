import { loadSettings, checkEmail, buildReply, blanks, toFileBlock, parseChecklists, askByDefault, serviceFor, keyFor, chatPrompt } from "./lib.js";
const $ = (id) => document.getElementById(id);
const STATES = { missing: "Missing", unclear: "Unclear", in_attachment: "Look in attachment", found: "Found", not_applicable: "Not needed" };
let tabId = null, current = null, settings = await loadSettings();
let files = [], record = null, running = null, shownKey;

function drawChoices() {
  const was = $("choice").value;
  $("choice").replaceChildren(new Option("Choose automatically", ""), ...parseChecklists(settings.checklist).map((g) => new Option(g.name, g.name)));
  $("choice").value = was;
  if ($("choice").selectedIndex < 0) $("choice").value = "";
}
drawChoices();

const status = (text = "", kind = "") => { $("status").textContent = text; $("status").className = kind; $("status").hidden = !text; };
const hint = (text = "") => { $("hint").textContent = text; $("hint").hidden = !text; };
const cacheKey = (key) => `check:${key}`;

async function ask(message) {
  const r = await chrome.tabs.sendMessage(tabId, message);
  if (!r?.ok) throw new Error(r?.error || "Gmail didn't respond. Reload the Gmail tab.");
  return r.data;
}

async function follow() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  let head = null, message = "Open an email in Gmail to check it.";
  if (tab?.url?.startsWith("https://mail.google.com/")) {
    tabId = tab.id;
    try { head = await ask({ type: "peek" }); }
    catch { message = "Reload this Gmail tab once so the checker can read it."; }
  }
  const key = head?.key ?? null;
  if (key !== shownKey) {
    shownKey = key; current = head; files = []; record = null; $("choice").value = "";
    $("check").textContent = "Check this email";
    drawFiles(); $("result").hidden = true;
    if (!running) status();
    if (key) {
      const saved = (await chrome.storage.session.get(cacheKey(key)))[cacheKey(key)];
      if (shownKey === key && saved) { record = saved; draw(); }
    }
  }
  $("subject").textContent = head ? head.subject : "No email open";
  $("start").hidden = !head;
  hint(!head ? message : keyFor(settings) ? "" : `Checking here needs a ${serviceFor(settings.model).name} API key in Settings. Without one, use the Copy buttons.`);
  $("check").disabled = !!running || !keyFor(settings);
  $("add").disabled = !!running;
}

function drawFiles() {
  $("fileList").replaceChildren(...files.map((f) => {
    const li = document.createElement("li"), b = document.createElement("button");
    b.className = "link"; b.textContent = "Remove"; b.disabled = !!running;
    b.setAttribute("aria-label", `Remove ${f.name}`);
    b.onclick = () => { files = files.filter((x) => x !== f); drawFiles(); };
    li.append(f.name + " ", b);
    return li;
  }));
}

const save = () => record && chrome.storage.session.set({ [cacheKey(record.key)]: record });

function rebuild() {
  record.reply = buildReply(settings, record.result, new Set(record.asked));
  record.edited = false; $("reply").value = record.reply; replyChanged();
}
function replyChanged() {
  const left = blanks($("reply").value);
  $("blanks").textContent = left.length ? `Still to fill in: ${left.join(", ")}` : "";
  $("rebuild").hidden = !record.edited;
  save();
}

function draw() {
  const { result, email } = record;
  $("result").hidden = false;
  $("check").textContent = "Check again";
  $("summary").textContent = result.summary;
  const notes = [];
  if (!result.items.length) notes.push("This doesn't look like an enquiry on any of your checklists. If it is, choose one above and check again.");
  if (email.collapsed) notes.push("Some messages in this thread are collapsed and weren't read. Expand them and check again if they matter.");
  if (email.truncated) notes.push("This thread is very long, so only the newest part was read.");
  const unread = email.attachments.filter((a) => !email.read.includes(a));
  if (unread.length) notes.push(`Attachments not read: ${unread.join(", ")}. Download them, then use Add files and check again.`);
  $("warn").textContent = notes.join(" "); $("warn").hidden = !notes.length;
  const open = result.items.filter(askByDefault).length;
  const inFiles = result.items.filter((i) => !i.internal && i.status === "in_attachment").length;
  $("count").textContent = !result.items.length ? "" : `${result.checklists.join(" + ")}: ` + ([open && `${open} to ask`, inFiles && `${inFiles} may be in attachments`].filter(Boolean).join(", ") || "nothing missing");
  $("replyBox").hidden = $("listHead").hidden = !result.items.length;
  const order = Object.keys(STATES);
  const rows = (list) => [...list].sort((a, b) => order.indexOf(a.status) - order.indexOf(b.status)).map((i) => {
    const li = document.createElement("li"), name = document.createElement("b"), val = document.createElement("span");
    const state = document.createElement("span"), label = document.createElement("label"), box = document.createElement("input");
    name.textContent = i.label;
    state.className = `state ${i.status}`; state.textContent = i.internal && i.status === "missing" ? "To find out" : STATES[i.status];
    if (i.internal && i.status === "missing") state.className = "state unclear";
    val.className = "val"; val.append(state, i.value ? `: ${i.value}` : "");
    if (i.evidence) val.title = `“${i.evidence}”`;
    box.type = "checkbox"; box.checked = record.asked.includes(i.id);
    box.setAttribute("aria-label", `Ask about ${i.label}`);
    box.onchange = () => {
      record.asked = box.checked ? [...record.asked, i.id] : record.asked.filter((x) => x !== i.id);
      if (record.edited) { save(); status("Your edits were kept. Use Rebuild from checklist to update the reply."); }
      else rebuild();
    };
    label.append(box, "Ask"); li.append(name, label, val);
    return li;
  });
  const team = result.items.filter((i) => i.internal);
  $("items").replaceChildren(...rows(result.items.filter((i) => !i.internal)));
  $("teamItems").replaceChildren(...rows(team)); $("team").hidden = !team.length;
  $("reply").value = record.reply; replyChanged();
}

$("check").onclick = async () => {
  if (running) return;
  const mine = (running = new AbortController()), key = shownKey, sent = files, choice = $("choice").value;
  $("check").disabled = $("add").disabled = true; $("cancel").hidden = false; drawFiles();
  status("Checking the email against your checklists…");
  try {
    const email = await ask({ type: "read" });
    if (!email || email.key !== key) throw new Error("The open email changed. Try again.");
    const result = await checkEmail({ settings, email, files: sent, choice, signal: mine.signal });
    const asked = result.items.filter(askByDefault).map((i) => i.id);
    const kept = record?.key === key && record.edited ? record.reply : null; // never overwrite what someone typed
    const done = {
      key, result, asked, edited: kept !== null, reply: kept ?? buildReply(settings, result, new Set(asked)),
      email: { collapsed: email.collapsed, truncated: email.truncated, attachments: email.attachments, read: sent.map((f) => f.name) }
    };
    await chrome.storage.session.set({ [cacheKey(key)]: done });
    if (shownKey === key) { record = done; draw(); }
    status();
  } catch (e) {
    if (e.name === "AbortError") status("Check cancelled."); else status(e.message, "err");
  } finally {
    running = null; $("cancel").hidden = true; $("check").disabled = $("add").disabled = false; drawFiles();
  }
};
async function copyFor(name, url) {
  try {
    const email = await ask({ type: "read" });
    if (!email || email.key !== shownKey) throw new Error("The open email changed. Try again.");
    const { prompt, attach } = chatPrompt({ settings, email, files, choice: $("choice").value });
    await navigator.clipboard.writeText(prompt);
    const notes = [`Copied. In ${name}, press Ctrl+V (Cmd+V on Mac), then Enter.`];
    if (attach.length) notes.push(`Also attach there: ${attach.join(", ")}.`);
    if (email.collapsed) notes.push("Some messages in this thread are collapsed and weren't copied.");
    if (email.truncated) notes.push("This thread is very long, so only the newest part was copied.");
    status(notes.join(" "), "ok");
    await chrome.tabs.create({ url });
  } catch (e) { status(e.message || "Couldn't copy the email. Try again.", "err"); }
}
$("toChatGPT").onclick = () => copyFor("ChatGPT", "https://chatgpt.com/");
$("toClaude").onclick = () => copyFor("Claude", "https://claude.ai/new");
$("cancel").onclick = () => running?.abort();
$("add").onclick = () => $("files").click();
$("files").onchange = async () => {
  const key = shownKey; status();
  for (const f of [...$("files").files]) {
    try { const b = await toFileBlock(f); if (shownKey === key) files.push(b); }
    catch (e) { status(e.message, "err"); }
  }
  $("files").value = ""; drawFiles();
};
$("reply").oninput = () => { record.reply = $("reply").value; record.edited = true; replyChanged(); };
$("rebuild").onclick = () => { status(); rebuild(); };
$("insert").onclick = async () => {
  $("insert").disabled = true;
  try { await ask({ type: "insert", key: record.key, text: record.reply }); status("Added to your Gmail reply. Review it there, then send.", "ok"); }
  catch (e) { status(e.message, "err"); }
  finally { $("insert").disabled = false; }
};
$("copy").onclick = async () => {
  try { await navigator.clipboard.writeText(record.reply); status("Reply copied.", "ok"); }
  catch { $("reply").select(); status("Couldn't copy. The text is selected, so press Ctrl+C or Cmd+C.", "err"); }
};
$("settings").onclick = () => chrome.runtime.openOptionsPage();
chrome.storage.local.onChanged.addListener(async () => { settings = await loadSettings(); drawChoices(); });

(async function loop() {
  if (!document.hidden) await follow().catch(() => {});
  setTimeout(loop, 1000);
})();
