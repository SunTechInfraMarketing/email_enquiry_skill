import { call, getStatus, finished } from "./api.js";
import { el, plural, byAttention, whereFound, headline, CATEGORIES, chatPrompt } from "./lib.js";
import { RULES, CHECKLISTS, TEMPLATES } from "./rules.js";

const $ = (id) => document.getElementById(id);
const DONE = new Set(["verified", "not_applicable"]);
let tabId = null, head = null, shown, service = null, offline = null, lists = CHECKLISTS, templates = TEMPLATES;
let files = [], waiting = null, record = null; // record: { id, view, seen, expanded, reply, asked, edited, way, how, issues, overruled, order }
const UNCHECKED = { code: "unchecked", severity: "block", message: "", can_overrule: false }; // no approval until the service has checked the text

// ---- small helpers ----------------------------------------------------------------------------------------------

const say = (id, text = "", kind = "") => {
  if ($(id).textContent !== text) $(id).textContent = text; // the same text again would be read aloud again
  $(id).className = kind;
};
const status = (text, kind) => { say("status", text, kind); $("status").hidden = !text; };
const show = (id, ...content) => { const c = content.flat().filter(Boolean); $(id).replaceChildren(...c); $(id).hidden = !c.length; };
const link = (text, onclick, props = {}) => el("button", { className: "link", type: "button", textContent: text, onclick, ...props });
const settingsLink = () => link("Open Settings", () => chrome.runtime.openOptionsPage());
// Notices at once when the service stops, so that follow() can go on where it was when the service is back.
const api = (...request) => call(...request).catch((e) => { if (e.kind === "offline") { service = null; offline = e; statusAt = 0; } throw e; });
const memory = (key) => `check:${key}`;
const gmailReady = () => !!service?.gmail.connected && (!head?.account || head.account === service.gmail.account);

async function ask(message) {
  let r;
  try { r = await chrome.tabs.sendMessage(tabId, message); } catch { r = null; }
  if (!r?.ok) throw new Error(r?.error || "Gmail didn't respond. Reload the Gmail tab.");
  return r.data;
}

// Keeps what someone typed if the panel is closed and opened again. It lives in memory only.
function remember() {
  if (!record || !shown) return;
  const { id, seen, expanded, reply, asked, edited, way, how } = record;
  chrome.storage.session.set({ [memory(shown)]: { id, seen, expanded, reply, asked, edited, way, how } });
}

// ---- the service ------------------------------------------------------------------------------------------------

let statusAt = 0;
async function refreshService(now = Date.now()) {
  if (now - statusAt < (service ? 15000 : 4000)) return;
  statusAt = now;
  try {
    const first = !service;
    service = await getStatus(); offline = null;
    if (first) $("mode").value = service.settings.reply_mode;
    $("mode").querySelector("[value=ai]").disabled = !service.ai_ready;
    const c = await call("GET", "/v1/checklist");
    if (c.version !== lists.version || lists === CHECKLISTS) { lists = c.checklists; lists.version = c.version; templates = await call("GET", "/v1/templates"); drawChoices(); }
  } catch (e) { service = null; offline = e; }
}

function drawChoices() {
  const was = $("choice").value;
  $("choice").replaceChildren(new Option("Choose automatically", ""), ...lists.map((c) => new Option(c.label, c.id)));
  $("choice").value = was;
  if ($("choice").selectedIndex < 0) $("choice").value = "";
}

// ---- following the open email -------------------------------------------------------------------------------------

async function follow() {
  const had = !!service;
  await refreshService();
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  let next = null, message = "Open an email in Gmail to check it.";
  if (tab?.url?.startsWith("https://mail.google.com/")) {
    tabId = tab.id;
    try { next = await ask({ type: "peek" }); } catch { message = "Reload this Gmail tab once so the email can be read."; }
  }
  head = next;
  const key = head?.key ?? null, changed = key !== shown;
  $("subject").textContent = head ? head.subject : "No email open";
  if (changed || (service && !had && !record)) await open(key);
  else if (service && !had && record?.issues.some((i) => i.code === "unchecked")) record.reply === null ? write() : checkText(); // the service is back
  $("start").hidden = !head; $("free").hidden = !head;
  drawHint(message);
  drawButtons();
  if (!head || !service || waiting) return;
  const arrived = !!record && record.seen !== head.lastMessageId; // a message arrived after the check
  const grew = !!record?.expanded && !gmailReady() && head.expanded > record.expanded; // only the page is read, and it shows more messages now
  const stale = arrived || grew, auto = service.settings.auto_analyse;
  const mark = `${key}|${head.lastMessageId}|${gmailReady() ? "" : head.expanded}`;
  // Not on the first look, so that flicking through mail does not start a check on every email.
  if (auto && !changed && (!record || stale) && tried !== mark) { tried = mark; check({ automatic: true }); }
  else if (stale && !auto && told !== mark) { told = mark; status(arrived ? "A new message has arrived since this check. Check again before you reply." : "More messages are open now than were checked. Check again to include them.", "err"); }
}
let typing = 0, tried = "", told = "", blank = 0, rescued = null; // blank: how often the page had no text yet. rescued: someone's own text whose check the service no longer holds

async function open(key) {
  shown = key; files = []; record = null; rescued = null; tried = told = ""; blank = 0; clearTimeout(typing);
  waiting?.abort(); waiting = null;
  $("choice").value = ""; $("result").hidden = true; $("all").checked = false;
  drawFiles(); status();
  if (!key || !service) return;
  const saved = (await chrome.storage.session.get(memory(key)))[memory(key)];
  if (!saved?.id) return;
  try {
    const view = await call("GET", `/v1/analyses/${saved.id}`);
    if (shown !== key || view.status !== "done") return;
    accept(view, saved, saved).catch((e) => status(e.message, "err")); // not awaited, so other emails can be opened while a reply is written
  } catch (e) {
    if (e.kind !== "expired" || shown !== key) return;
    if (saved.edited) { rescued = saved; status("This check is no longer held. Check again. The reply you edited is kept."); }
    else chrome.storage.session.remove(memory(key));
  }
}

function drawHint(message) {
  const g = service?.gmail;
  const [text, settings] = !head ? [message] : offline?.kind === "pairing" ? ["Connect this extension to Enquiry Mail on this computer first. ", true]
    : offline ? [`${offline.message} Until then, you can copy the email into a chat below.`]
    : service?.problem ? [`${service.problem} `, true]
    : g?.connected && !gmailReady() ? [`This mailbox is ${head.account}, but Gmail is connected for ${g.account}. Only the text on this page can be checked.`]
    : g && !g.connected ? ["Gmail isn't connected, so attachments and collapsed messages aren't read. ", true] : [""];
  if (text === hint) return; // drawing it again would take the focus away from its link
  hint = text;
  show("hint", text, text && settings && settingsLink());
}
let hint = null;

function drawButtons() {
  $("check").disabled = !service || !!waiting;
  $("check").textContent = record ? "Check again" : "Check this email";
  $("check").className = record ? "" : "main";
  $("cancel").hidden = !waiting;
  $("add").hidden = !service || gmailReady(); $("add").disabled = !!waiting;
}

// ---- checking ------------------------------------------------------------------------------------------------------

async function check({ automatic = false, force = false } = {}) {
  if (waiting) return;
  const mine = (waiting = new AbortController()), key = shown, choice = $("choice").value, options = { signal: mine.signal, onStage: (s) => shown === key && status(`${s}…`) };
  drawButtons(); drawFiles(); status("Checking…");
  try {
    let job, seen = { seen: head.lastMessageId };
    if (gmailReady()) job = await api("POST", "/v1/analyses", { thread_id: head.threadId, message_id: head.threadId ? "" : head.lastMessageId, choice, force, automatic }, options);
    else {
      const email = await ask({ type: "read" });
      if (email?.key !== key) throw new Error("The open email changed. Try again.");
      if (automatic && !email.messages.some((m) => m.text) && ++blank < 5) { tried = ""; return status(); } // Gmail is still loading it
      const unopened = email.files.filter((n) => !files.some((f) => f.filename === n));
      job = await api("POST", "/v1/analyses/page", { subject: email.subject, account: email.account, thread_id: email.threadId, messages: email.messages, files, unopened, gaps: email.gaps, unread_messages: email.unread, choice, force, automatic }, options);
      seen = { seen: email.lastMessageId, expanded: email.expanded };
    }
    const view = await finished(job, options);
    if (shown !== key) return;
    status();
    await accept(view, seen, record?.edited ? { reply: record.reply, asked: record.asked, edited: true } : rescued);
  } catch (e) {
    if (shown !== key) return;
    if (e.name === "AbortError") status("Stopped waiting. The check may still finish in the background.");
    else status(e.message, "err");
  } finally {
    if (waiting === mine) waiting = null;
    drawButtons(); drawFiles();
  }
}

// Shows a finished check. Text that someone typed is never replaced, and a reply already written for this check is used again.
async function accept(view, { seen, expanded }, kept) {
  const key = shown;
  record = { id: view.id, view, seen, expanded, reply: null, asked: view.assessment.suggested_questions, edited: false, issues: [UNCHECKED], overruled: new Set() };
  const ids = new Set(view.assessment.findings.map((f) => f.field_id));
  if (kept?.edited || (kept?.id === view.id && kept.reply)) Object.assign(record, { reply: kept.reply, asked: (kept.asked ?? []).filter((i) => ids.has(i)), edited: !!kept.edited, way: kept.way, how: kept.how });
  rescued = null;
  const mine = record;
  draw(); drawReply(); drawIssues(); // at once, so the reply to the last customer can't be saved for this one
  if (!view.assessment.is_enquiry) return remember();
  if (mine.reply === null) await write();
  else { await checkText(); if (mine === record && mine.edited) status("Your edits were kept."); }
  if (mine === record && shown === key) remember();
}

// ---- drawing the result ------------------------------------------------------------------------------------------------

function draw() {
  const { assessment: a, messages } = record.view;
  const seen = new Map(messages.map((m) => [m.id, `Email${m.date ? `, ${nice(m.date)}` : ""}`]));
  $("result").hidden = false;
  show("customerBody", [a.contact_name || a.sender, a.company].filter(Boolean).length && el("p", {}, [a.contact_name || a.sender, a.company].filter(Boolean).join(", ")), a.project_name && el("p", {}, `Project: ${a.project_name}`), el("p", {}, a.summary),
    a.is_enquiry && el("p", { className: "mute" }, `${a.checklist_labels.join(" and ")} checklist. ${a.engine.label}.`));
  show("warn", [...a.notices, ...a.problems, ...a.gaps].map((t) => el("p", {}, t)));
  const open = a.is_enquiry;
  for (const id of ["counts", "listBox", "replyBox", "approval"]) $(id).hidden = !open;
  $("headline").textContent = headline(a);
  $("counts").replaceChildren(...Object.entries(a.readiness).filter(([k]) => k !== "internal").map(([k, v]) => el("li", {}, el("span", {}, CATEGORIES[k] ?? k), el("b", {}, `${v.found} of ${v.total}`))));
  const client = new Map(a.findings.filter((f) => f.visibility === "client").map((f) => [f.field_id, f]));
  record.order ??= byAttention([...client.values()]).map((f) => f.field_id); // items stay where they are while someone works through them
  $("items").replaceChildren(...record.order.map((id) => row(client.get(id), seen)));
  const team = a.findings.filter((f) => f.visibility === "internal");
  $("teamItems").replaceChildren(...team.map((f) => row(f, seen))); $("team").hidden = !team.length;
  const docs = a.documents.filter((d) => d.status !== "ignored");
  const DOC = { read: ["Read", "found"], partial: ["Partly read", "unclear"] };
  $("docItems").replaceChildren(...docs.map((d) => el("li", {}, el("b", {}, d.filename), el("span", { className: "val" }, el("span", { className: `state ${(DOC[d.status] ?? [0, "missing"])[1]}` }, (DOC[d.status] ?? ["Open it yourself"])[0]), d.reason ? `: ${d.reason}` : ""))));
  $("docs").hidden = !docs.length;
  drawTo();
}

const nice = (iso) => { const d = new Date(iso); return isNaN(d) ? iso : d.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }); };
const COLOUR = { verified: "found", not_applicable: "not_applicable", missing: "missing", conflicting: "missing", unprocessed: "missing" };

function row(f, seen) {
  const internal = f.visibility === "internal";
  const about = el("details", { id: `about:${f.field_id}` }, el("summary", { "aria-label": `Details for ${f.label}` }, "Details")), said = el("p", { className: "err", role: "status" });
  if (f.note && !f.evidence.some((e) => e.source_type === "person")) about.append(el("p", {}, f.note));
  for (const e of f.evidence) about.append(el("p", { className: "quote" }, e.quote ? `“${e.quote}” ` : "", el("span", { className: "mute" }, whereFound(e, seen))));
  const value = el("input", { type: "text", value: f.value, maxLength: 300, "aria-label": `${internal ? "Answer" : "What the customer said"} for ${f.label}`, placeholder: internal ? "Answer" : "What the customer said" });
  const decide = (decision) => review(f, decision, value.value).catch((e) => { said.textContent = e.message; });
  about.append(el("div", { className: "row" }, value, el("button", { type: "button", textContent: "Mark as found", onclick: () => decide("found") }), el("button", { type: "button", textContent: "Not applicable", onclick: () => decide("not_applicable") }),
    DONE.has(f.status) && el("button", { type: "button", textContent: internal ? "Not known" : "Mark as missing", onclick: () => decide("missing") })), said);
  const main = el("span", { className: "val" }, el("span", { className: `state ${COLOUR[f.status] ?? "unclear"}` }, f.status_label), f.value ? `: ${f.value}` : "");
  const li = el("li", {}, el("b", {}, f.label), main, about);
  if (!internal) {
    const box = el("input", { type: "checkbox", checked: record.asked.includes(f.field_id), "aria-label": `Ask about ${f.label}` });
    box.onchange = () => {
      record.asked = box.checked ? [...record.asked, f.field_id] : record.asked.filter((x) => x !== f.field_id);
      selectionChanged();
    };
    li.append(el("label", {}, box, "Ask"));
  }
  return li;
}

async function review(f, decision, value) {
  const mine = record, view = await api("POST", `/v1/analyses/${mine.id}/review`, { field_id: f.field_id, decision, value });
  if (mine !== record) return; // another email is open by now
  record.view = view;
  if (decision !== "missing") record.asked = record.asked.filter((x) => x !== f.field_id);
  else if (f.visibility === "client" && !record.asked.includes(f.field_id)) record.asked = [...record.asked, f.field_id];
  const open = [...document.querySelectorAll("#items details[open], #teamItems details[open]")].map((d) => [d.id, d.querySelector("input").value]);
  draw();
  for (const [id, typed] of open) { $(id).open = true; if (id !== `about:${f.field_id}`) $(id).querySelector("input").value = typed; }
  const about = $(`about:${f.field_id}`);
  about.open = true; about.querySelector("summary").focus();
  selectionChanged();
}

// ---- the reply ---------------------------------------------------------------------------------------------------------

const WAY = { template: "Standard template.", ai: "Written by AI and checked.", manual: "Standard template. Check it with care." };

// A template can follow every tick. An AI reply costs money and time, and typed text belongs to the person, so those wait.
function selectionChanged() {
  if (record.edited || record.way === "ai") { remember(); say("replySaid", "Use Write again to update the reply."); checkText(); }
  else write();
}

let writing = 0;
async function write() {
  const turn = ++writing, mine = record;
  $("rebuild").disabled = true; $("how").textContent = "Writing…"; say("replySaid");
  try {
    const r = await api("POST", `/v1/analyses/${mine.id}/reply`, { selected: mine.asked, mode: $("mode").value });
    if (turn !== writing || mine !== record) return;
    Object.assign(record, { reply: r.text, edited: false, way: r.mode, overruled: new Set() });
    record.how = [WAY[r.mode], r.state === "needs_manual_review" && r.route_reasons.join(" "), r.notice].filter(Boolean).join(" ");
    record.issues = r.issues.map((i) => ({ ...i, can_overrule: false }));
    drawReply(); await checkText(); remember();
  } catch (e) { if (mine === record) { $("how").textContent = ""; say("replySaid", e.message, "err"); } }
  finally { if (turn === writing) $("rebuild").disabled = false; }
}

function drawReply() {
  $("reply").value = record.reply ?? "";
  $("how").textContent = record.edited ? "Edited by you." : record.how ?? "";
  notApproved();
}

let checking = 0;
async function checkText() {
  const turn = ++checking, mine = record;
  const { issues } = await api("POST", `/v1/analyses/${mine.id}/check-reply`, { text: $("reply").value }).catch((e) => ({ issues: [{ code: "unchecked", severity: "block", message: e.message, can_overrule: false }] }));
  if (turn !== checking || mine !== record) return;
  record.issues = issues;
  record.overruled = new Set([...record.overruled].filter((c) => issues.some((i) => i.code === c)));
  drawIssues();
}

function drawIssues() {
  $("blanks").textContent = record.issues.filter((i) => i.severity === "warn").map((i) => i.message).join(" ");
  const stops = new Map(); // one line for each kind, because someone's answer counts for the kind
  for (const i of record.issues) if (i.severity === "block") stops.set(i.code, { ...i, message: [stops.get(i.code)?.message, i.message].filter(Boolean).join(" ") });
  $("issues").replaceChildren(...[...stops.values()].map((i) => {
    const box = el("input", { type: "checkbox", checked: record.overruled.has(i.code) });
    box.onchange = () => { box.checked ? record.overruled.add(i.code) : record.overruled.delete(i.code); drawSave(); };
    return el("li", {}, el("p", { className: "err" }, i.message), i.can_overrule && el("label", { className: "tick" }, box, " I have checked this and it is right"));
  }));
  drawSave();
}

const notApproved = () => { $("approve").checked = false; show("existing"); say("saveSaid"); drawSave(); };
const blocked = () => (record.issues ?? []).some((i) => i.severity === "block" && !(i.can_overrule && record.overruled.has(i.code)));
function drawSave() {
  $("approve").disabled = blocked();
  if (blocked()) $("approve").checked = false;
  $("save").disabled = !$("approve").checked;
}

function drawTo() {
  const { recipient: r, can_draft } = record.view;
  $("save").textContent = can_draft ? "Save as Gmail draft" : "Insert into Gmail";
  show("to", can_draft && (r.to ? `To: ${r.to}` : ""), can_draft && r.warning && el("span", { className: "err" }, ` ${r.warning}`));
  $("allBox").hidden = !(can_draft && r.cc?.length);
  if (r.cc?.length) $("allText").textContent = `Also copy ${r.cc.length > 3 ? plural(r.cc.length, "person", "people") : r.cc.join(", ")}`;
}

// ---- approval -------------------------------------------------------------------------------------------------------------

async function save(replace = null, how = "") {
  const mine = record, text = $("reply").value, { can_draft } = mine.view;
  $("save").disabled = true; show("existing"); say("saveSaid");
  try {
    if (!$("approve").checked) throw new Error("Tick that you have read this reply first.");
    if (head?.key !== shown) throw new Error("A different email is open now. Go back to the one you checked.");
    if (can_draft) {
      const r = await api("POST", `/v1/analyses/${mine.id}/draft`, { text, approved: $("approve").checked, overruled: [...mine.overruled], reply_all: $("all").checked && !$("allBox").hidden, replace });
      if (mine === record) say("saveSaid", [r.created || replace ? "Saved as a draft in this conversation." : "This reply is already saved as a draft.", r.created && r.note, "Review and send it in Gmail."].filter(Boolean).join(" "), "ok");
    } else {
      const r = await ask({ type: "insert", key: shown, lastMessageId: mine.seen, text, how });
      if (mine !== record) return;
      if (r.existing) return show("existing", el("p", {}, "The reply box already has text in it:"), el("p", { className: "quote" }, r.existing),
        el("div", { className: "row" }, el("button", { type: "button", textContent: "Replace it", onclick: () => save(null, "replace") }), el("button", { type: "button", textContent: "Put this above it", onclick: () => save(null, "above") })));
      say("saveSaid", r.inserted ? "Added to your Gmail reply. Review it there, then send." : "This reply is already in the reply box.", "ok");
    }
  } catch (e) {
    if (mine !== record) return;
    if (e.kind === "draft_exists" || e.kind === "draft_changed") showExisting(e);
    else { say("saveSaid", e.message, "err"); if (e.kind === "needs_review" || e.kind === "unchecked") checkText(); }
  } finally { if (mine === record) drawSave(); }
}

function showExisting(e) {
  say("saveSaid", e.kind === "draft_changed" ? e.message : "", "err");
  show("existing", el("p", {}, "This conversation already has a draft. It was not changed."), ...e.details.drafts.map((d) => el("div", {},
    el("p", { className: "quote" }, d.preview || "(empty)"),
    el("p", { className: "mute" }, d.has_attachments ? "It has attachments, so edit it in Gmail." : d.unchanged ? "Saved by Enquiry Mail." : "Written or edited in Gmail."),
    !d.has_attachments && el("button", { type: "button", textContent: "Replace this draft", onclick: () => save({ draft_id: d.draft_id, message_id: d.message_id }) }))));
}

// ---- files and chat copy ----------------------------------------------------------------------------------------------------

function drawFiles() {
  $("fileList").replaceChildren(...files.map((f) => el("li", {}, `${f.filename} `, link("Remove", () => { files = files.filter((x) => x !== f); drawFiles(); }, { disabled: !!waiting, "aria-label": `Remove ${f.filename}` }))));
}

async function addFiles(list) {
  const key = shown; status();
  for (const f of list) {
    if (f.size > 30e6 || files.reduce((n, x) => n + x.data_b64.length, 0) + f.size * 1.34 > 55e6) { status(`${f.name} is too large to add.`, "err"); continue; }
    const data = await new Promise((ok) => { const r = new FileReader(); r.onload = () => ok(r.result.split(",")[1] ?? ""); r.onerror = () => ok(null); r.readAsDataURL(f); });
    if (data === null) status(`Couldn't read ${f.name}.`, "err");
    else if (shown === key) files.push({ filename: f.name, mime_type: f.type, data_b64: data });
  }
  drawFiles();
}

async function copyFor(name, url) {
  try {
    const email = await ask({ type: "read" });
    if (email?.key !== shown) throw new Error("The open email changed. Try again.");
    const { prompt, attach, notes } = chatPrompt({ rules: RULES, checklists: lists, templates, email, choice: $("choice").value });
    await navigator.clipboard.writeText(prompt);
    status([`Copied. In ${name}, press Ctrl+V (Cmd+V on Mac), then Enter.`, attach.length && `Also attach there: ${attach.join(", ")}.`, ...notes].filter(Boolean).join(" "), "ok");
    await chrome.tabs.create({ url });
  } catch (e) { status(e.message || "Couldn't copy the email. Try again.", "err"); }
}

// ---- events -------------------------------------------------------------------------------------------------------------------

$("check").onclick = () => check({ force: !!record });
$("cancel").onclick = () => waiting?.abort();
$("add").onclick = () => $("files").click();
$("files").onchange = async () => { await addFiles([...$("files").files]); $("files").value = ""; };
$("mode").onchange = () => { if (!record.edited) write(); else say("replySaid", "Use Write again to update the reply."); };
$("rebuild").onclick = () => write();
$("reply").oninput = () => {
  if (!record) return;
  writing++; checking++; $("rebuild").disabled = false; // answers about the earlier text no longer count, and never replace this one
  Object.assign(record, { reply: $("reply").value, edited: true, overruled: new Set() });
  $("how").textContent = "Edited by you."; notApproved(); remember();
  record.issues = [UNCHECKED]; drawSave(); say("replySaid");
  clearTimeout(typing); typing = setTimeout(checkText, 500);
};
$("approve").onchange = drawSave;
$("save").onclick = () => save();
$("copy").onclick = async () => {
  try { await navigator.clipboard.writeText($("reply").value); say("replySaid", "Copied.", "ok"); }
  catch { $("reply").select(); say("replySaid", "Couldn't copy. The text is selected, so press Ctrl+C or Cmd+C.", "err"); }
};
$("toChatGPT").onclick = () => copyFor("ChatGPT", "https://chatgpt.com/");
$("toClaude").onclick = () => copyFor("Claude", "https://claude.ai/new");
$("settings").onclick = () => chrome.runtime.openOptionsPage();
chrome.storage.local.onChanged.addListener((c) => { if (c.token || c.auto || c.account) statusAt = 0; });
drawChoices();

(async function loop() {
  if (!document.hidden) await follow().catch(() => {});
  setTimeout(loop, 1000);
})();
