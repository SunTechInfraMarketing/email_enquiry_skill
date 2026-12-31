// Reads the open Gmail conversation and puts a draft in the reply box. Never sends.
// Gmail has no public page API, so these selectors may need updating if Gmail changes.
(() => {
  const SEL = {
    subject: "h2.hP",
    message: "div.adn[data-message-id], div.adn[data-legacy-message-id]",
    body: "div.a3s",
    sender: "span.gD[email]",
    date: "span.g3",
    collapsed: "div.kv, div.kQ",
    attachment: "span.aV3",
    editor: 'div[contenteditable="true"][role="textbox"]',
    reply: 'span.ams.bkH, [role="button"][data-tooltip^="Reply"]:not([data-tooltip*="all"])'
  };
  const MAX = 60000;
  const visible = (el) => el.getClientRects().length > 0;
  const all = (sel, root = document) => [...root.querySelectorAll(sel)].filter(visible);
  const idOf = (m) => m.dataset.messageId || m.dataset.legacyMessageId;

  function peek() {
    const subject = all(SEL.subject)[0];
    const messages = all(SEL.message);
    if (!subject || !messages.length) return null;
    return { key: idOf(messages.at(-1)) + "|" + location.pathname, subject: subject.innerText.trim() };
  }

  function read() {
    const head = peek();
    if (!head) return null;
    const parts = all(SEL.message).map((m) => {
      const from = m.querySelector(SEL.sender);
      const files = [...m.querySelectorAll(SEL.attachment)].map((a) => a.textContent.trim()).filter(Boolean);
      return {
        files,
        text: [
          `From: ${from ? `${from.getAttribute("name") || from.textContent} <${from.getAttribute("email")}>` : "unknown"}`,
          `Date: ${m.querySelector(SEL.date)?.title || "unknown"}`,
          files.length ? `Attachments (names only): ${files.join(", ")}` : "",
          "",
          [...m.querySelectorAll(SEL.body)].map((b) => b.innerText).join("\n").trim()
        ].join("\n")
      };
    });
    const text = parts.map((p) => p.text).join("\n\n----- next message -----\n\n");
    return {
      ...head,
      text: text.slice(-MAX), // keep the newest part of very long threads
      truncated: text.length > MAX,
      collapsed: all(SEL.collapsed).length,
      attachments: [...new Set(parts.flatMap((p) => p.files))]
    };
  }

  const editor = () => all(SEL.editor, document.querySelector('[role="main"]') || document).at(-1);

  async function insert({ key, text }) {
    if (peek()?.key !== key) throw new Error("A different email is open now. Go back to the one you checked, then insert.");
    let box = editor();
    if (!box) {
      const button = all(SEL.reply).at(-1);
      if (!button) throw new Error("Couldn't find Gmail's Reply button. Use Copy instead.");
      button.click();
      for (let i = 0; i < 40 && !box; i++) {
        await new Promise((r) => setTimeout(r, 100));
        box = editor();
      }
    }
    if (!box) throw new Error("The reply box didn't open. Use Copy instead.");
    const draft = document.createDocumentFragment();
    for (const line of text.split("\n")) {
      const div = document.createElement("div");
      if (line) div.textContent = line;
      else div.append(document.createElement("br"));
      draft.append(div);
    }
    box.prepend(draft); // keeps an existing signature or draft below
    box.focus();
    box.dispatchEvent(new InputEvent("input", { bubbles: true, inputType: "insertText" }));
  }

  chrome.runtime.onMessage.addListener((msg, sender, reply) => {
    if (sender.id !== chrome.runtime.id) return;
    if (msg.type === "peek") reply({ ok: true, data: peek() });
    else if (msg.type === "read") reply({ ok: true, data: read() });
    else if (msg.type === "insert") {
      insert(msg).then(() => reply({ ok: true }), (e) => reply({ ok: false, error: e.message }));
      return true;
    }
  });
})();
