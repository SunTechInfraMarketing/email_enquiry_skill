import { test } from "node:test";
import assert from "node:assert/strict";
import { createHash, createHmac } from "node:crypto";
import { EXTENSION, fakeChrome } from "./helpers.mjs";

const proof = (nonce) => createHmac("sha256", createHash("sha256").update("t").digest()).update(nonce).digest("hex");
const HEAD = { key: "sales@contractor.example|t1", threadId: "t1", lastMessageId: "m1", account: "sales@contractor.example", subject: "Piling" };
const assessment = { is_enquiry: true, completeness: { outstanding: ["a", "b", "c"] } };
let n = 0;

async function start({ auto = true, account = "sales@contractor.example", token = "t", session = {}, answer = () => ({ id: "r1", status: "done", assessment }) } = {}) {
  const chrome = (globalThis.chrome = fakeChrome({ local: { auto, account, token }, session })), calls = [];
  globalThis.fetch = async (url, o) => {
    if (url.includes("/health?nonce=")) return { ok: true, json: async () => ({ proof: proof(url.split("=")[1]) }) };
    calls.push({ url, body: o.body && JSON.parse(o.body), auth: o.headers.authorization });
    const a = answer(url);
    return { ok: !a.error, json: async () => a };
  };
  const { onConversation } = await import(new URL(`background.js?${n++}`, EXTENSION));
  return { chrome, calls, onConversation };
}

test("the icon shows that an email is ready, and nothing is sent when automatic checking is off", async () => {
  const { chrome, calls, onConversation } = await start({ auto: false });
  await onConversation(1, HEAD, 0);
  assert.equal(chrome.badges.at(-1).text, "•");
  assert.equal(calls.length, 0);
});

test("an automatic check shows how many items are open and keeps the result for the panel", async () => {
  const { chrome, calls, onConversation } = await start();
  await onConversation(1, HEAD, 0);
  assert.deepEqual(calls.map((c) => [c.url, c.body.automatic, c.auth]), [["http://127.0.0.1:8765/v1/analyses", true, "Bearer t"]]);
  assert.equal(chrome.badges.at(-1).text, "3");
  assert.deepEqual(chrome.storage.session.data["check:sales@contractor.example|t1"], { id: "r1", seen: "m1" });
});

test("another mailbox is never checked with the connected account", async () => {
  const { calls, onConversation } = await start({ account: "someone@else.example" });
  await onConversation(1, HEAD, 0);
  assert.equal(calls.length, 0);
});

test("passing over an email quickly starts no check", async () => {
  const { calls, onConversation } = await start();
  const first = onConversation(1, HEAD, 30);
  const second = onConversation(1, { ...HEAD, key: "k2", threadId: "t2" }, 0);
  await Promise.all([first, second]);
  assert.deepEqual(calls.map((c) => c.body.thread_id), ["t2"]);
});

test("the icon never looks clean when a check failed", async () => {
  const { chrome, onConversation } = await start({ answer: () => ({ error: { kind: "gmail", message: "Gmail is busy." } }) });
  await onConversation(1, HEAD, 0);
  assert.deepEqual([chrome.badges.at(-1).text, chrome.badges.at(-1).title], ["!", "Enquiry Mail: Gmail is busy."]);
});

test("only this extension's page script can report a conversation", async () => {
  const { chrome, calls } = await start();
  for (const sender of [{ id: "other", tab: { id: 1 } }, { id: "ext" }]) chrome.runtime.onMessage.listeners[0]({ type: "conversation", head: HEAD }, sender);
  assert.equal(chrome.badges.length + calls.length, 0);
});

test("an automatic check never replaces someone's own text", async () => {
  const key = `check:${HEAD.key}`, mine = { id: "r0", seen: "m0", reply: "My words", edited: true };
  const { chrome, onConversation } = await start({ session: { [key]: mine } });
  await onConversation(1, HEAD, 0);
  assert.deepEqual(chrome.storage.session.data[key], mine);
});

test("before pairing, no email goes to whatever answers on the port", async () => {
  const { chrome, calls, onConversation } = await start({ token: "" });
  await onConversation(1, HEAD, 0);
  assert.equal(calls.length, 0);
  assert.equal(chrome.badges.at(-1).text, "!");
});
