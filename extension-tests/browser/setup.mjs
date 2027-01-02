// Starts a real Chrome with the real extension, and the real service with stand-ins for Google. Nothing reaches the internet.
import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";
import puppeteer from "puppeteer-core";

const ROOT = fileURLToPath(new URL("../../", import.meta.url));
const CHROME = process.env.CHROME_PATH || ["C:/Program Files/Google/Chrome/Application/chrome.exe", "C:/Program Files (x86)/Google/Chrome/Application/chrome.exe", "/usr/bin/google-chrome", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"].find(existsSync);
const PYTHON = process.env.PYTHON || [`${ROOT}.venv/Scripts/python.exe`, `${ROOT}.venv/bin/python`].find(existsSync) || "python";

export async function until(check, what, ms = 10000) {
  const end = Date.now() + ms;
  let last;
  while (Date.now() < end) {
    try { const r = await check(); if (r) return r; } catch (e) { last = e; }
    await new Promise((r) => setTimeout(r, 60));
  }
  throw new Error(`Waited too long for: ${what}${last ? ` (${last.message})` : ""}`);
}

export async function startService() {
  const child = spawn(PYTHON, ["-X", "utf8", `${ROOT}backend/tests/standin.py`], { stdio: ["pipe", "pipe", "inherit"] });
  const waiting = [];
  createInterface({ input: child.stdout }).on("line", (l) => waiting.shift()?.(JSON.parse(l)));
  const tell = async (name, args = {}) => {
    const r = await new Promise((ok, no) => { waiting.push(ok); child.once("exit", () => no(new Error("The service stopped."))); child.stdin.write(JSON.stringify({ do: name, ...args }) + "\n"); });
    if (r.error) throw new Error(r.error);
    return r.ok;
  };
  child.setMaxListeners(0);
  await until(async () => (await fetch("http://127.0.0.1:8765/health")).ok, "the service to start", 20000);
  return { tell, stop: async () => { const gone = new Promise((r) => child.once("exit", r)); await tell("stop").catch(() => {}); await gone; } };
}

export async function startChrome() {
  if (!CHROME) throw new Error("Chrome was not found. Set CHROME_PATH.");
  const browser = await puppeteer.launch({ executablePath: CHROME, headless: true, pipe: true, enableExtensions: true, args: ["--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1", "--window-size=1300,900"] });
  const extension = await browser.installExtension(`${ROOT}gmail-extension`);
  const base = `chrome-extension://${extension.id}/`;
  const pageAt = (part) => until(async () => { const t = browser.targets().find((x) => x.type() === "page" && x.url().includes(part)); return t && (await t.asPage()); }, `a page at ${part}`);
  return { browser, extension, base, pageAt };
}

// A page at Gmail's address that is built like Gmail. show() changes conversation without loading a page, as Gmail does.
export async function openGmail(browser) {
  const page = await browser.newPage();
  await page.setRequestInterception(true);
  page.on("request", (r) => (r.url().startsWith("https://mail.google.com/") ? r.respond({ contentType: "text/html", body: "<title>Inbox - sales@contractor.example - Gmail</title><div role='main'></div>" }) : r.abort()));
  await page.goto("https://mail.google.com/mail/u/0/");
  const show = (thread, subject, messages, { account = "sales@contractor.example", collapsed = 0, editor = null } = {}) => page.evaluate((thread, subject, messages, account, collapsed, editor) => {
    document.title = `${subject} - ${account} - Gmail`;
    const make = (tag, set, ...children) => { const e = Object.assign(document.createElement(tag), set); e.append(...children); return e; };
    const main = document.querySelector("[role=main]");
    const head = make("h2", { className: "hP", textContent: subject });
    head.dataset.legacyThreadId = thread;
    main.replaceChildren(head, ...Array.from({ length: collapsed }, () => make("div", { className: "kv", textContent: "older message" })), ...messages.map((m) => {
      const from = make("span", { className: "gD", textContent: m.name ?? "Ravi Shah" });
      from.setAttribute("email", m.from ?? "buyer@customer.example"); from.setAttribute("name", m.name ?? "Ravi Shah");
      const e = make("div", { className: "adn" }, from, make("span", { className: "g3", title: "Jan 2, 2027, 10:00 AM", textContent: "10:00" }), make("div", { className: "a3s", innerText: m.text }), ...(m.files ?? []).map((f) => make("span", { className: "aV3", textContent: f })));
      e.dataset.legacyMessageId = m.id; e.dataset.messageId = `#msg-f:${m.id}`;
      return e;
    }), make("span", { className: "ams bkH", textContent: "Reply", onclick() {
      const box = make("div", { contentEditable: "true", textContent: editor ?? "" });
      box.setAttribute("role", "textbox"); main.append(box);
    } }));
  }, thread, subject, messages, account, collapsed, editor);
  const replyBox = () => page.evaluate(() => [...document.querySelectorAll("[contenteditable]")].map((b) => b.innerText));
  return { page, show, replyBox };
}
