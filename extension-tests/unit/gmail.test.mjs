import { test } from "node:test";
import assert from "node:assert/strict";
import { gmailPage, heading, message } from "./helpers.mjs";

const EDITOR = (text = "", extra = "") => `<div contenteditable="true" role="textbox">${text}${extra}</div>`;
const box = (p) => p.document.querySelector("[contenteditable]");
const lines = (e) => [...e.children].map((x) => x.textContent);

test("nothing is reported when no conversation is open", async () => {
  const p = gmailPage("<div>Inbox</div>");
  assert.equal((await p.ask({ type: "peek" })).data, null);
  assert.equal((await p.ask({ type: "read" })).data, null);
});

test("the conversation is identified by account, thread and newest message", async () => {
  const { data } = await gmailPage(heading() + message("aaa1", "one") + message("aaa2", "two")).ask({ type: "peek" });
  assert.deepEqual(data, { key: "sales@contractor.example|18f0a1b2c3d4e5f6", threadId: "18f0a1b2c3d4e5f6", lastMessageId: "aaa2", account: "sales@contractor.example", subject: "Enquiry for piling", expanded: 2 });
});

test("Gmail's decimal thread number becomes the API's hexadecimal one", async () => {
  const p = gmailPage(`<h2 class="hP" data-thread-perm-id="thread-f:1790000000000000000">S</h2>` + message("a1", "x"));
  assert.equal((await p.ask({ type: "peek" })).data.threadId, (1790000000000000000n).toString(16));
});

test("messages keep their own sender and date, and files are only names", async () => {
  const p = gmailPage(heading() + message("a1", "We need 40 piles", { files: ["BOQ.pdf"] }) + message("a2", "Noted", { from: "sales@contractor.example", name: "Us" }));
  const { data } = await p.ask({ type: "read" });
  assert.deepEqual(data.messages.map((m) => [m.id, m.from_email, m.text]), [["a1", "buyer@customer.example", "We need 40 piles"], ["a2", "sales@contractor.example", "Noted"]]);
  assert.deepEqual(data.files, ["BOQ.pdf"]);
  assert.deepEqual([data.gaps, data.unread], [[], false]);
});

test("collapsed and clipped messages are reported as not read", async () => {
  const p = gmailPage(heading() + `<div class="kv">old message with 600 mm</div>` + message("a2", `Please quote <a href="?view=lg">View entire message</a>`));
  const { data } = await p.ask({ type: "read" });
  assert.equal(data.unread, true);
  assert.match(data.gaps[0], /1 message is collapsed/);
  assert.match(data.gaps[1], /cut off/);
});

test("a hidden conversation from before is not read", async () => {
  const p = gmailPage(`<div hidden>${heading("Old", "1111111111111111")}${message("old", "old text")}</div>` + heading("New") + message("new", "new text"));
  const { data } = await p.ask({ type: "read" });
  assert.deepEqual([data.subject, data.messages.length, data.messages[0].id], ["New", 1, "new"]);
});

const target = { key: "sales@contractor.example|18f0a1b2c3d4e5f6", lastMessageId: "a1" };

test("a reply goes into an empty box, above the signature, and nothing is sent", async () => {
  const p = gmailPage(heading() + message("a1", "hi") + EDITOR("<br>", `<div class="gmail_signature">Our company</div>`) + `<div role="button" data-tooltip="Send" id="send"></div>`);
  let sent = 0;
  p.document.getElementById("send").addEventListener("click", () => sent++);
  const r = await p.ask({ type: "insert", ...target, text: "Dear Ravi,\n\nThank you." });
  assert.deepEqual(r, { ok: true, data: { inserted: true } });
  assert.deepEqual(lines(box(p)).filter(Boolean), ["Dear Ravi,", "Thank you.", "Our company"]);
  assert.equal(sent, 0);
});

test("text that someone typed is never replaced without asking", async () => {
  const p = gmailPage(heading() + message("a1", "hi") + EDITOR("My own half-written reply"));
  const r = await p.ask({ type: "insert", ...target, text: "Dear Ravi" });
  assert.deepEqual(r.data, { existing: "My own half-written reply" });
  assert.equal(box(p).textContent, "My own half-written reply");
  await p.ask({ type: "insert", ...target, text: "Dear Ravi", how: "above" });
  assert.equal(box(p).textContent, "Dear RaviMy own half-written reply");
  await p.ask({ type: "insert", ...target, text: "Dear Mr Shah", how: "replace" });
  assert.equal(box(p).textContent, "Dear Mr Shah");
});

test("inserting the same reply twice changes nothing", async () => {
  const p = gmailPage(heading() + message("a1", "hi") + EDITOR());
  await p.ask({ type: "insert", ...target, text: "Dear Ravi,\nThank you." });
  const before = box(p).innerHTML;
  assert.deepEqual((await p.ask({ type: "insert", ...target, text: "Dear Ravi,\nThank you." })).data, { inserted: false });
  assert.equal(box(p).innerHTML, before);
});

test("a reply is refused when another conversation or a newer message is open", async () => {
  const p = gmailPage(heading() + message("a1", "hi") + message("a2", "one more thing") + EDITOR());
  const r = await p.ask({ type: "insert", ...target, text: "Dear Ravi" });
  assert.equal(r.ok, false);
  assert.match(r.error, /changed or another one is open/);
  assert.equal(box(p).textContent, "");
});

test("with two reply boxes open it asks instead of guessing", async () => {
  const p = gmailPage(heading() + message("a1", "hi") + EDITOR() + EDITOR());
  assert.match((await p.ask({ type: "insert", ...target, text: "x" })).error, /More than one reply box/);
});

test("HTML in a reply stays text", async () => {
  const p = gmailPage(heading() + message("a1", "hi") + EDITOR());
  await p.ask({ type: "insert", ...target, text: "<img src=x onerror=alert(1)>" });
  assert.equal(box(p).querySelector("img"), null);
});

test("messages from other extensions are ignored", async () => {
  assert.equal(await gmailPage(heading() + message("a1", "hi")).ask({ type: "read" }, { id: "other" }), undefined);
});

test("a change of conversation is announced once", async () => {
  const p = gmailPage(heading() + message("a1", "hi"));
  p.tick(); p.tick();
  assert.equal(p.sent.length, 1);
  p.document.querySelector("[role=main]").insertAdjacentHTML("beforeend", message("a2", "more"));
  p.tick();
  assert.equal(p.sent.at(-1).head.lastMessageId, "a2");
});
