// A stand-in for Chrome's extension functions, and for the page that gmail.js runs in.
import { readFileSync } from "node:fs";
import { JSDOM } from "jsdom";

export const EXTENSION = new URL("../../gmail-extension/", import.meta.url);

export function fakeChrome({ local = {}, session = {} } = {}) {
  const area = (data) => ({
    data,
    get: async (k) => (typeof k === "string" ? { [k]: data[k] } : Array.isArray(k) ? Object.fromEntries(k.filter((x) => x in data).map((x) => [x, data[x]])) : Object.fromEntries(Object.entries(k).map(([a, b]) => [a, data[a] ?? b]))),
    set: async (v) => void Object.assign(data, structuredClone(v)),
    remove: async (k) => void [k].flat().forEach((x) => delete data[x]),
    setAccessLevel: async () => {}
  });
  const event = () => ({ listeners: [], addListener(f) { this.listeners.push(f); } });
  const badges = [];
  return {
    badges, opened: [],
    storage: { local: area({ ...local }), session: area({ ...session }) },
    runtime: { id: "ext", onMessage: event(), onInstalled: event(), openOptionsPage() {} },
    sidePanel: { setPanelBehavior: async () => {} },
    tabs: { onRemoved: event() },
    action: {
      setBadgeText: async ({ tabId, text }) => void badges.push({ tabId, text }), setBadgeBackgroundColor: async () => {},
      setTitle: async ({ title }) => void Object.assign(badges.at(-1) ?? {}, { title })
    }
  };
}

// A page like Gmail's. jsdom has no layout, so an element counts as visible unless it has the hidden attribute.
export function gmailPage(html, { title = "Enquiry - sales@contractor.example - Gmail" } = {}) {
  const dom = new JSDOM(`<title>${title}</title><div role="main">${html}</div>`, { url: "https://mail.google.com/mail/u/0/#inbox/x", runScripts: "outside-only", pretendToBeVisual: true });
  const { window } = dom, { document } = window;
  window.Element.prototype.getClientRects = function () { return this.closest("[hidden]") ? [] : [1]; };
  Object.defineProperty(window.HTMLElement.prototype, "innerText", {
    get() {
      const copy = this.cloneNode(true);
      copy.querySelectorAll("br").forEach((b) => b.replaceWith("\n"));
      copy.querySelectorAll("div,p").forEach((b) => b.append("\n"));
      return copy.textContent;
    }
  });
  let listener;
  const sent = [];
  window.chrome = { runtime: { id: "ext", onMessage: { addListener: (f) => (listener = f) }, sendMessage: async (m) => void sent.push(m) } };
  window.setInterval = (f) => { dom.tick = f; return 1; };
  window.eval(readFileSync(new URL("gmail.js", EXTENSION), "utf8"));
  const ask = (message, sender = { id: "ext" }) => new Promise((ok) => { if (listener(message, sender, (r) => ok(structuredClone(r))) !== true) queueMicrotask(() => ok(undefined)); });
  return { dom, document, ask, sent, tick: () => dom.tick() };
}

export const message = (id, text, { from = "buyer@customer.example", name = "Ravi Shah", files = [] } = {}) =>
  `<div class="adn" data-message-id="#msg-f:${id}" data-legacy-message-id="${id}"><span class="gD" email="${from}" name="${name}">${name}</span><span class="g3" title="Jan 2, 2027, 10:00 AM"></span><div class="a3s">${text}</div>${files.map((f) => `<span class="aV3">${f}</span>`).join("")}</div>`;
export const heading = (text = "Enquiry for piling", thread = "18f0a1b2c3d4e5f6") => `<h2 class="hP" data-legacy-thread-id="${thread}">${text}</h2>`;
