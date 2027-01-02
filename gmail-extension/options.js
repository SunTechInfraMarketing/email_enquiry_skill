import { call, getStatus } from "./api.js";
import { el, checklistText, readSettingsFile, oldSettings } from "./lib.js";

const $ = (id) => document.getElementById(id);
const say = (id, text, kind = "ok") => { if ($(id).textContent !== text) $(id).textContent = text; $(id).className = kind; };
const TICKS = ["auto_analyse", "use_ai", "mcp_drafts"], CHOICES = ["reply_mode", "reply_language"];
const REPLIES = ["missing_information", "complete", "acknowledgement", "follow_up"];
const OLD = ["apiKey", "geminiKey", "checklist", "missingTemplate", "completeTemplate", "model"];
let status = null, retry = 0, loaded = {}, labels = {}; // loaded: what the checklist and replies were when the page read them

// ---- connection with the service -----------------------------------------------------------------------------------

async function start() {
  let problem = null;
  clearTimeout(retry);
  try { status = await getStatus(); } catch (e) { status = null; problem = e; }
  $("all").hidden = !status; $("pairForm").hidden = problem?.kind !== "pairing"; $("retry").hidden = !problem || problem.kind === "pairing";
  if (problem?.kind === "offline") retry = setTimeout(start, 2000); // goes on by itself as soon as Enquiry Mail has started
  if (!status) say("service", problem.kind === "pairing" ? "Not connected yet." : problem.message, problem.kind === "pairing" ? "mute" : "err");
  else {
    drawService();
    drawGmail(); fillSettings(status.settings);
    try { await loadTexts(); await loadActivity(); } catch (e) { say("saved", e.message, "err"); }
  }
  await drawOld();
}

const drawService = () => say("service", ["Connected.", status.problem].filter(Boolean).join(" "), status.problem ? "err" : "ok");
$("retry").onclick = start;
$("pairForm").onsubmit = async (e) => {
  e.preventDefault();
  try {
    const { token } = await call("POST", "/v1/pair", { code: $("code").value });
    await chrome.storage.local.set({ token });
    $("code").value = "";
    await start();
  } catch (err) { say("service", err.message, "err"); }
};

// ---- Gmail -----------------------------------------------------------------------------------------------------------

function drawGmail() {
  const g = status.gmail;
  say("gmail", g.connected ? `Connected as ${g.account}.` : g.client ? "Not connected." : "Not connected. Choose your Google client file first.", g.connected ? "ok" : "mute");
  $("connect").hidden = g.connected; $("connect").disabled = !g.client; $("disconnect").hidden = !g.connected;
}

async function gmail(action) {
  try { status = { ...status, ...(await action()) }; drawGmail(); } catch (e) { say("gmail", e.message, "err"); }
}

$("client").onclick = () => $("clientFile").click();
$("clientFile").onchange = async () => {
  const file = await $("clientFile").files[0]?.text();
  $("clientFile").value = "";
  if (file) await gmail(() => call("PUT", "/v1/gmail/client", { file }));
};
let connecting = false;
$("connect").onclick = async () => {
  try {
    const { url } = await call("POST", "/v1/gmail/connect");
    connecting = true;
    await chrome.tabs.create({ url });
    say("gmail", "Finish in the Google tab, then come back here.", "mute");
  } catch (e) { say("gmail", e.message, "err"); }
};
document.addEventListener("visibilitychange", async () => {
  if (document.hidden || !connecting || !status) return;
  await gmail(getStatus);
  connecting = !status.gmail.connected;
});
$("disconnect").onclick = () => gmail(async () => { await call("POST", "/v1/gmail/disconnect"); return getStatus(); });

// ---- the form ----------------------------------------------------------------------------------------------------------

const provider = () => status.models.find((m) => m.id === $("model").value)?.provider ?? "gemini";
const NAMES = { gemini: "Gemini", claude: "Claude" };

function fillSettings(s) {
  const groups = Object.entries({ gemini: "Google Gemini", claude: "Claude" }).map(([p, label]) => {
    const g = el("optgroup", { label });
    g.append(...status.models.filter((m) => m.provider === p).map((m) => new Option(m.label, m.id)));
    return g;
  });
  $("model").replaceChildren(...groups);
  for (const k of TICKS) if (k in s) $(k).checked = s[k];
  for (const k of [...CHOICES, "model", "daily_ai_calls"]) if (k in s) $(k).value = s[k];
  if (s.our_domains) $("our_domains").value = s.our_domains.join(", ");
  if (!$("model").value) $("model").value = status.settings.model;
  if (s.keep_days) $("keep_days").value = s.keep_days;
  drawKey();
}

function drawKey() {
  const p = provider(), has = status.keys[`${p}_api_key`];
  $("keyLabel").textContent = `${NAMES[p]} API key`;
  $("key").placeholder = has ? "Saved. Paste a new one to replace it." : "";
  $("keyText").textContent = `${p === "claude" ? "Create one at platform.claude.com. " : ""}Kept in this computer's password store, never in Chrome. Set a spending limit on it.`;
  $("geminiNote").hidden = p !== "gemini"; $("removeKey").hidden = !has;
}

const settings = () => ({
  ...Object.fromEntries(TICKS.map((k) => [k, $(k).checked])), ...Object.fromEntries([...CHOICES, "model"].map((k) => [k, $(k).value])),
  daily_ai_calls: Number($("daily_ai_calls").value) || 0, our_domains: $("our_domains").value.split(/[\s,;]+/).filter(Boolean)
});

async function loadChecklist() {
  const { checklists } = await call("GET", "/v1/checklist");
  labels = Object.fromEntries(checklists.flatMap((c) => c.items.map((i) => [i.id, i.label])));
  $("checklist").value = loaded.checklist = checklistText(checklists);
}
async function loadReplies() {
  const t = await call("GET", "/v1/templates");
  for (const k of REPLIES) $(k).value = loaded[k] = t[k];
}
const loadTexts = async () => { await loadChecklist(); await loadReplies(); };

function notes(list = []) {
  $("checklistNotes").replaceChildren(...list.map((n) => el("p", {}, n)));
  $("checklistNotes").hidden = !list.length;
}

// Saves only what changed. The steps are in order, so a message names the first one that failed.
async function save() {
  const key = $("key").value.trim(), all = !!status.problem; // a file that can't be read is written again
  if (key) { status = await call("PUT", `/v1/keys/${provider()}_api_key`, { value: key }); $("key").value = ""; }
  await call("PATCH", "/v1/settings", settings());
  if (all || $("checklist").value !== loaded.checklist) notes((await call("PUT", "/v1/checklist", { text: $("checklist").value })).notes);
  if (all || REPLIES.some((k) => $(k).value !== loaded[k])) await call("PUT", "/v1/templates", Object.fromEntries(REPLIES.map((k) => [k, $(k).value])));
  status = await getStatus();
  await loadTexts(); drawKey(); drawService();
}

$("form").oninput = () => { say("saved", "Not saved yet", "mute"); for (const id of ["tested", "checklistSaid", "repliesSaid"]) say(id, ""); drawKey(); };
$("form").onsubmit = async (e) => {
  e.preventDefault(); notes();
  try { await save(); say("saved", "Saved"); loadActivity(); } catch (err) { say("saved", err.message, "err"); }
};

$("test").onclick = async () => {
  $("test").disabled = true; say("tested", "Saving, then checking a sample email…", "mute");
  try {
    await save(); say("saved", "Saved");
    const r = await call("POST", "/v1/ai/test");
    say("tested", r.ok ? "Working." : "It answered, but didn't understand the sample email. Try another model.", r.ok ? "ok" : "err");
  } catch (e) { say("tested", e.message, "err"); }
  finally { $("test").disabled = false; }
};
$("removeKey").onclick = async () => {
  try { status = await call("PUT", `/v1/keys/${provider()}_api_key`, { value: "" }); drawKey(); say("tested", "Key removed."); } catch (e) { say("tested", e.message, "err"); }
};

// A reset replaces someone's own text, so it takes a second press.
function twice(id, question, action) {
  const b = $(id), label = b.textContent;
  let timer = 0;
  b.onclick = async () => {
    if (!timer) { b.textContent = question; timer = setTimeout(() => { timer = 0; b.textContent = label; }, 5000); return; }
    clearTimeout(timer); timer = 0; b.textContent = label;
    await action();
  };
}
// Only that part is read again, so other changes that aren't saved yet stay.
const reset = (path, load, said) => async () => {
  try { await call("DELETE", path); await load(); say(said, "Replaced."); } catch (e) { say(said, e.message, "err"); }
};
twice("resetChecklist", "Press again to replace your checklists", async () => { notes(); await reset("/v1/checklist", loadChecklist, "checklistSaid")(); });
twice("resetTemplates", "Press again to replace your replies", reset("/v1/templates", loadReplies, "repliesSaid"));

// ---- sharing, old settings, activity --------------------------------------------------------------------------------------

$("export").onclick = async () => {
  const { our_domains, model, reply_mode, reply_language, daily_ai_calls } = status.settings;
  const data = { kind: "enquiry-mail-settings", checklist: loaded.checklist, templates: Object.fromEntries(REPLIES.map((k) => [k, loaded[k]])), settings: { our_domains, model, reply_mode, reply_language, daily_ai_calls } };
  const a = el("a", { href: URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" })), download: "enquiry-mail-settings.json" });
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
};

// Puts values in the form for the person to look at. Nothing is stored until they save.
// A file can never change whether AI, automatic checks or drafts from other apps are on.
function show({ checklist, templates, settings: s }) {
  const { use_ai, auto_analyse, mcp_drafts, ...safe } = s;
  fillSettings(safe);
  if (checklist) $("checklist").value = checklist;
  for (const k of REPLIES) if (typeof templates?.[k] === "string") $(k).value = templates[k].replaceAll("{{missing_list}}", "{{question_list}}");
}
$("import").onclick = () => $("file").click();
$("file").onchange = async () => {
  try { show(readSettingsFile(await $("file").files[0].text())); say("saved", "Imported. Press Save to use these settings.", "mute"); }
  catch { say("saved", "That isn't an Enquiry Mail settings file.", "err"); }
  $("file").value = "";
};

async function drawOld() {
  const old = await chrome.storage.local.get(OLD);
  $("old").hidden = !Object.keys(old).length;
  const key = old.apiKey || old.geminiKey;
  $("oldText").textContent = `Chrome still holds ${key ? "an API key and " : ""}settings from the earlier version.${key ? " There the key is not encrypted, so move or delete it." : ""}${status ? "" : " Connect this computer first, then move them."}`;
  $("oldMove").disabled = !status;
}
$("oldMove").onclick = async () => {
  try {
    const old = await chrome.storage.local.get(OLD);
    for (const [name, value] of [["gemini_api_key", old.geminiKey], ["claude_api_key", old.apiKey]]) if (value) status = await call("PUT", `/v1/keys/${name}`, { value });
    show(oldSettings(old));
    await save();
    await chrome.storage.local.remove(OLD); // only after everything is safely stored
    await drawOld(); say("saved", "Your earlier settings were moved.");
  } catch (e) { say("oldSaid", e.message, "err"); }
};
twice("oldDelete", "Press again to delete them", async () => { await chrome.storage.local.remove(OLD); await drawOld(); });

const EVENTS = {
  checked: "Email checked", reviewed: "Item set by a person", reply_written: "Reply written", draft_saved: "Draft saved", draft_kept: "Draft already there", draft_replaced: "Draft replaced",
  extension_paired: "Extension connected", checklist_changed: "Checklists changed", templates_changed: "Replies changed", settings_changed: "Settings changed", key_saved: "API key saved", key_removed: "API key removed",
  gmail_connected: "Gmail connected", gmail_disconnected: "Gmail disconnected"
};
const DECISIONS = { found: "found", not_applicable: "not applicable", missing: "missing" };
function about({ event, detail }) {
  if (event === "reviewed") { const [id, decision] = detail.split(": "); return `${labels[id] ?? "An item that is no longer on the checklist"}: ${DECISIONS[decision] ?? decision}`; }
  if (event.startsWith("draft_")) return [detail.includes("AI client") && "From another AI app", detail.includes("overruled") && "A person overruled a warning"].filter(Boolean).join(". ");
  if (event.startsWith("key_")) return NAMES[detail.split("_")[0]] ?? "";
  return event === "checked" ? (detail.startsWith("rules") ? "Basic check" : "With AI") : "";
}
async function loadActivity() {
  const [u, { events }] = await Promise.all([call("GET", "/v1/usage"), call("GET", "/v1/activity")]);
  $("usage").textContent = `AI in the last ${u.days} days: ${u.calls} requests, about $${u.cost_usd.toFixed(2)}.`;
  $("events").replaceChildren(...events.map((e) => el("tr", {}, el("td", {}, new Date(e.at * 1000).toLocaleString()), el("td", {}, EVENTS[e.event] ?? e.event), el("td", { className: "mute" }, about(e)))));
}
$("keep_days").onchange = async () => {
  try { await call("PATCH", "/v1/settings", { keep_days: Number($("keep_days").value) }); await loadActivity(); say("deleted", "Saved."); } catch (e) { say("deleted", e.message, "err"); }
};
twice("deleteData", "Press again to delete", async () => {
  try { await call("DELETE", "/v1/data"); await chrome.storage.session.clear(); await loadActivity(); say("deleted", "Deleted."); } catch (e) { say("deleted", e.message, "err"); }
});

start();
