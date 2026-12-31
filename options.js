import { loadSettings, parseChecklists, checkEmail, serviceFor, keyFor, SERVICES, SETTING_KEYS } from "./lib.js";
const $ = (id) => document.getElementById(id);
const say = (t, kind = "ok") => { $("saved").textContent = t; $("saved").className = kind; };
const FIELDS = [...SETTING_KEYS, "apiKey", "geminiKey"];
const values = () => Object.fromEntries(FIELDS.map((k) => [k, $(k).value.trim()]));
const showKey = () => {
  const claude = serviceFor($("model").value) === SERVICES.claude;
  $("claudeBox").hidden = !claude; $("geminiBox").hidden = claude;
};
const fill = (s) => {
  for (const k of FIELDS) if (typeof s[k] === "string") $(k).value = s[k];
  if (!$("model").value) $("model").value = "gemini-3.8-flash";
  showKey();
};
fill(await loadSettings());

$("form").oninput = () => { say("Not saved yet", "mute"); $("tested").textContent = ""; showKey(); };
$("test").onclick = async () => {
  const s = values(), { name } = serviceFor(s.model);
  const tell = (t, kind) => { $("tested").textContent = t; $("tested").className = kind; };
  if (!keyFor(s)) return tell(`Paste your ${name} API key first.`, "err");
  $("test").disabled = true; tell("Checking a sample email…", "mute");
  try {
    const email = { subject: "Piling enquiry", text: "Dear Sir, please quote for 40 bored piles, 600 mm diameter and 15 m deep, at our site in Pune. Regards, Test" };
    const r = await checkEmail({ settings: s, email, files: [] });
    tell(r.items.length ? `${name} is working. Remember to save.` : `${name} answered, but matched no checklist. Check your checklists.`, r.items.length ? "ok" : "err");
  } catch (e) { tell(e.message, "err"); }
  finally { $("test").disabled = false; }
};
$("form").onsubmit = async (e) => {
  e.preventDefault();
  if (!parseChecklists($("checklist").value).length) return say("Add at least one checklist item.", "err");
  if (!$("missingTemplate").value.includes("{{missing_list}}")) return say("The first reply needs {{missing_list}} in it.", "err");
  try {
    await chrome.storage.local.set(values());
    say("Saved");
  } catch { say("Couldn't save. Try again.", "err"); }
};
$("export").onclick = () => {
  const data = Object.fromEntries(SETTING_KEYS.map((k) => [k, $(k).value]));
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
  a.download = "rfq-checker-settings.json"; a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
};
$("import").onclick = () => $("file").click();
$("file").onchange = async () => {
  try {
    const s = JSON.parse(await $("file").files[0].text());
    if (typeof s.checklist !== "string") throw 0;
    delete s.apiKey; delete s.geminiKey;
    fill(s);
    say("Imported. Press Save to use these settings.", "mute");
  } catch { say("That isn't an RFQ Checker settings file.", "err"); }
  $("file").value = "";
};
