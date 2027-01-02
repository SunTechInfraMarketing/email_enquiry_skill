// Reads the open Gmail conversation, and puts an approved reply in the reply box when Gmail isn't connected. Never sends.
// Gmail's page has no public interface, so these selectors may need updating if Gmail changes.
(() => {
  const SEL = {
    subject: "h2.hP",
    message: "div.adn[data-message-id], div.adn[data-legacy-message-id]",
    body: "div.a3s",
    sender: "span.gD[email]",
    date: "span.g3",
    collapsed: "div.kv, div.kQ",
    clipped: 'a[href*="view=lg"]',
    attachment: "span.aV3",
    editor: 'div[contenteditable="true"][role="textbox"]',
    reply: 'span.ams.bkH, [role="button"][data-tooltip^="Reply"]:not([data-tooltip*="all"])',
    notTyped: '.gmail_signature, [data-smartmail="gmail_signature"], .gmail_quote, .gmail_quote_container'
  };
  const visible = (el) => el.getClientRects().length > 0;
  const all = (sel, root = document) => [...root.querySelectorAll(sel)].filter(visible);
  const squash = (s) => s.replace(/\s+/g, " ").trim();
  const idOf = (m) => m.dataset.legacyMessageId || m.dataset.messageId.replace(/^#/, "");

  // Gmail shows "thread-f:1790000000000000000". Its API uses the same number in hexadecimal.
  function threadIdOf(subject) {
    const hex = subject.dataset.legacyThreadId;
    if (/^[0-9a-f]{10,20}$/.test(hex || "")) return hex;
    const number = /^#?thread-f:(\d{10,20})$/.exec(subject.dataset.threadPermId || "");
    return number ? BigInt(number[1]).toString(16) : "";
  }

  function peek() {
    const subject = all(SEL.subject)[0];
    const messages = all(SEL.message);
    if (!subject || !messages.length) return null;
    const account = document.title.match(/[\w.+-]+@[\w-]+(?:\.[\w-]+)+/g)?.at(-1)?.toLowerCase() ?? "";
    const threadId = threadIdOf(subject), lastMessageId = idOf(messages.at(-1));
    return { key: `${account}|${threadId || idOf(messages[0])}`, threadId, lastMessageId, account, subject: squash(subject.innerText), expanded: messages.length };
  }

  function read() {
    const head = peek();
    if (!head) return null;
    const files = new Set();
    const messages = all(SEL.message).map((m) => {
      const from = m.querySelector(SEL.sender);
      for (const a of m.querySelectorAll(SEL.attachment)) if (a.textContent.trim()) files.add(a.textContent.trim());
      return {
        id: idOf(m), from_name: from?.getAttribute("name") || from?.textContent || "", from_email: from?.getAttribute("email") || "",
        date: m.querySelector(SEL.date)?.title || "", text: [...m.querySelectorAll(SEL.body)].map((b) => b.innerText).join("\n").trim()
      };
    });
    const collapsed = all(SEL.collapsed).length, clipped = all(SEL.clipped).length, gaps = [];
    if (collapsed) gaps.push(`${collapsed} message${collapsed > 1 ? "s are" : " is"} collapsed and ${collapsed > 1 ? "were" : "was"} not read. Expand ${collapsed > 1 ? "them" : "it"} and check again.`);
    if (clipped) gaps.push("Gmail cut off a long message, so its end was not read.");
    return { ...head, messages, files: [...files], gaps, unread: collapsed + clipped > 0 };
  }

  // Only a reply box inside this conversation. A separate compose window belongs to something else.
  const editors = () => all(SEL.editor, document.querySelector('[role="main"]') || document);

  function typed(box) {
    const copy = box.cloneNode(true);
    copy.querySelectorAll(SEL.notTyped).forEach((x) => x.remove());
    copy.querySelectorAll("div, p, br, li").forEach((x) => x.before(" ")); // lines are separate words
    return squash(copy.textContent);
  }

  // how: "" stops if something is already typed; "replace" and "above" are the person's answers to that.
  async function insert({ key, lastMessageId, text, how = "" }) {
    const same = () => { const now = peek(); return now?.key === key && now.lastMessageId === lastMessageId; };
    const moved = "This conversation changed or another one is open. Check it again, then insert.";
    if (!same()) throw new Error(moved);
    let boxes = editors();
    if (!boxes.length) {
      const button = all(SEL.reply).at(-1);
      if (!button) throw new Error("Couldn't find Gmail's Reply button. Use Copy instead.");
      button.click();
      for (let i = 0; i < 40 && !boxes.length; i++) {
        await new Promise((r) => setTimeout(r, 100));
        boxes = editors();
      }
      if (!same()) throw new Error(moved);
    }
    if (!boxes.length) throw new Error("The reply box didn't open. Use Copy instead.");
    if (boxes.length > 1) throw new Error("More than one reply box is open. Close the one you don't need, then insert.");
    const box = boxes[0], before = typed(box);
    if (before && before === squash(text)) return { inserted: false };
    if (before && !how) return { existing: before.slice(0, 300) };
    if (how === "replace") for (const n of [...box.childNodes]) if (!(n.matches?.(SEL.notTyped) || n.querySelector?.(SEL.notTyped))) n.remove();
    const draft = document.createDocumentFragment();
    for (const line of text.split("\n")) {
      const div = document.createElement("div");
      if (line) div.textContent = line;
      else div.append(document.createElement("br"));
      draft.append(div);
    }
    box.prepend(draft); // keeps the signature below
    box.focus();
    box.dispatchEvent(new InputEvent("input", { bubbles: true, inputType: "insertText" }));
    return { inserted: true };
  }

  chrome.runtime.onMessage.addListener((msg, sender, reply) => {
    if (sender.id !== chrome.runtime.id) return;
    if (msg.type === "peek") reply({ ok: true, data: peek() });
    else if (msg.type === "read") reply({ ok: true, data: read() });
    else if (msg.type === "insert") {
      insert(msg).then((data) => reply({ ok: true, data }), (e) => reply({ ok: false, error: e.message }));
      return true;
    }
  });

  // Gmail changes conversation without loading a page, so the page is looked at once a second.
  let last;
  const timer = setInterval(() => {
    if (document.hidden) return;
    const head = peek(), mark = head && `${head.key}|${head.lastMessageId}`;
    if (mark === last) return;
    last = mark;
    try { Promise.resolve(chrome.runtime.sendMessage({ type: "conversation", head })).catch(() => {}); }
    catch { clearInterval(timer); } // the extension was updated; the reloaded tab gets a new copy
  }, 1000);
})();
