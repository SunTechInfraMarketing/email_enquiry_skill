"""Turns Gmail API messages into plain conversation data. Everything here treats the email as untrusted."""
from __future__ import annotations

import base64
import binascii
import html
import re
from datetime import datetime, timezone
from email.utils import getaddresses, parseaddr

from ..engine import text as T
from ..models import Conversation, Message

MAX_BODY, MAX_THREAD = 150_000, 400_000  # characters; what is cut off is reported
_BLOCK = {"p", "div", "tr", "table", "ul", "ol", "li", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "section", "article", "header", "footer", "pre", "hr"}
_SKIP = {"script", "style", "head", "title", "template", "noscript", "svg"}
_VOID = {"br", "img", "hr", "input", "meta", "link", "area", "base", "col", "embed", "source", "track", "wbr"}
_HIDDEN = re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden|font-size\s*:\s*(?:0(?![.\d]*[1-9])|[01](?:\.\d+)?px)|opacity\s*:\s*0(?![.\d]*[1-9])|max-height\s*:\s*0(?![.\d]*[1-9])", re.I)
_WHITE = re.compile(r"(?:^|[;\s])color\s*:\s*(?:#fff(?:fff)?\b|white\b|transparent\b|rgba?\(\s*255\s*,\s*255\s*,\s*255)", re.I)
_MEDIA = re.compile(r"@media[^{}]{0,300}\{(?:[^{}]{0,2000}\{[^{}]{0,2000}\}){0,200}[^{}]{0,2000}\}", re.I)
QUOTE_MARK = "\u2063quoted\u2063"


_TAG = re.compile(r"</?([a-z][^\s/>]{0,60})", re.I)
_ATTRIBUTE = re.compile(r"""[\s/]*([^\s"'<>/=]{1,100})(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]*)))?""")
_RAW_END = {t: re.compile(rf"</{t}\b", re.I) for t in ("script", "style", "title", "template", "noscript")}


class _Text:
    """Visible text only. Hidden text is left out, because a person reading the email would not see it.

    It reads each character about once. Python's own HTML parser can take minutes for a small email full of broken tags.
    """

    def feed(self, s: str) -> None:
        at, end = 0, len(s)
        while at < end:
            start = s.find("<", at)
            if start < 0:
                return self.handle_data(html.unescape(s[at:]))
            if start > at:
                self.handle_data(html.unescape(s[at:start]))
            if s.startswith("<!--", start):
                close, skip = s.find("-->", start + 4), 3
            elif s.startswith(("<!", "<?"), start):
                close, skip = s.find(">", start), 1
            elif m := _TAG.match(s, start):
                at = self._tag(s, m)
                continue
            else:
                self.handle_data("<")
                at = start + 1
                continue
            if close < 0:
                return None  # never closed: a mail program shows nothing after it either
            at = close + skip
        return None

    def _tag(self, s: str, m: re.Match) -> int:
        tag, at, attributes = m[1].lower(), m.end(), []
        if s[m.start() + 1] == "/":
            close = s.find(">", at)
            self.handle_endtag(tag)
            return close + 1 if close >= 0 else len(s)
        while (a := _ATTRIBUTE.match(s, at)) and a.end() > at:
            if len(attributes) < 60:
                attributes.append((a[1].lower(), html.unescape(next((x for x in a.groups()[1:] if x is not None), ""))))
            at = a.end()
        while at < len(s) and s[at] in " \t\r\n/\"'=":
            at += 1
        at += s.startswith(">", at)
        self.handle_starttag(tag, attributes)
        if tag in _RAW_END:  # no tags inside these
            close = _RAW_END[tag].search(s, at)
            self.handle_data(s[at:close.start() if close else len(s)])
            return close.start() if close else len(s)
        return at

    def __init__(self):
        self.out: list[str] = []
        self.stack: list[tuple[str, bool, bool]] = []  # tag, hides its content, has a background
        self.open: dict[str, int] = {}
        self.off = self.painted = 0  # how many open tags hide their content, and how many have a background
        self.hidden = False
        self.style, self.hiding = "", set()  # class names that the email's own style sheet hides

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        if tag == "br":
            self.out.append("\n")
            return
        if tag in _VOID:
            return
        style = a.get("style", "")[:2000]
        painted = "background" in style.lower() or "bgcolor" in a
        off = tag in _SKIP or "hidden" in a or bool(_HIDDEN.search(style)) or bool(self.hiding & set(a.get("class", "").split()))
        # White text is only readable on a background. Without one it is there for a program to read, not a person.
        off = off or bool(_WHITE.search(style)) and not (painted or self.painted)
        if off and tag not in _SKIP:
            self.hidden = True
        self.stack.append((tag, off, painted))
        self.open[tag] = self.open.get(tag, 0) + 1
        self.off += off
        self.painted += painted
        if tag in _BLOCK and not (tag in ("tr", "li") and self.out and self.out[-1].endswith("\n")):
            self.out.append("\n")
        if tag in ("td", "th") and self.out and not self.out[-1].endswith("\n"):
            self.out.append(" | ")
        if re.search(r"\bgmail_quote\b", a.get("class", "")) or (tag == "blockquote" and a.get("type") == "cite"):
            self.out.append(f"\n{QUOTE_MARK}\n")

    def handle_endtag(self, tag):
        if tag == "style":
            self._read_style()
        if self.open.get(tag):  # closes everything opened since, and nothing when the tag was never opened
            while True:
                name, off, painted = self.stack.pop()
                self.open[name] -= 1
                self.off -= off
                self.painted -= painted
                if name == tag:
                    break
        if tag in _BLOCK:
            self.out.append("\n")

    def _read_style(self):
        for block in _MEDIA.sub(" ", self.style[:100_000]).split("}"):
            names, _, rule = block.partition("{")
            if _HIDDEN.search(rule[:2000]):
                self.hiding |= {m[1] for x in names[-2000:].split(",") if (m := re.search(r"\.([\w-]+)$", x.strip()))}
        self.style = ""

    def handle_data(self, data):
        if self.open.get("style") and len(self.style) < 100_000:
            self.style += data[:100_000]
        if not self.off:
            self.out.append(re.sub(r"[ \t\r\n]+", " ", data))


def html_to_text(source: str) -> tuple[str, bool]:
    """(visible text, whether hidden text was left out)."""
    p = _Text()
    p.feed(source)
    lines = [re.sub(r"[ \t\u00a0]+", " ", x).strip(" ") for x in "".join(p.out).split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip(), p.hidden


# ---- separating what was written from what was quoted --------------------------------------------------------------

# [^\S\n] is a space that is not a new line. With \s, every empty line would start a search through all the lines after it.
_FORWARD = re.compile(r"(?im)^[^\S\n]*(?:-{2,}\s*forwarded message\s*-{2,}|begin forwarded message\s*:)\s*$")
_REPLY = re.compile(
    r"(?im)^[^\S\n]*(?:on\b[^\n]{6,160}(?:\n[^\n]{0,120})?\bwrote\s*:\s*$|-{2,}\s*original (?:message|appointment)\s*-{2,}\s*$|(?:\*?from\*?\s*:[^\n]+\n\s*\*?(?:sent|date)\*?\s*:[^\n]+\n(?:\s*\*?(?:to|cc|subject)\*?\s*:[^\n]*\n?)+)"
    + f"|{QUOTE_MARK}$)")
_HEADER_LINE = re.compile(r"(?i)^\s*\*?(from|sent|date|to|cc|subject|reply-to)\*?\s*:")
_SIGN_OFF = re.compile(r"(?im)^[^\S\n]*(?:(?:thanks|thank you|thanking you|best|warm|kind|with)?[ ,&]*(?:and |with |n )?(?:best |warm |kind )?(?:regards|wishes)|yours (?:sincerely|faithfully|truly)|sincerely|धन्यवाद|सादर)\b[ ,.!]*(?P<rest>[^\n]{0,60})$|^-- $")


def split_signature(text: str) -> tuple[str, str]:
    """A signature starts at the last sign-off and is short. Longer text after it is kept as content."""
    last = None
    for last in _SIGN_OFF.finditer(text):
        pass
    if not last:
        return text.strip(), ""
    after = text[last.end():].strip()
    if len(after.splitlines()) > 12 or len(after) > 900 or re.search(r"(?im)^[^\S\n]*(p\.?\s?s\.?|note)\b", after):
        return text.strip(), ""
    return text[:last.start()].strip(), text[last.start():].strip()


def split_body(text: str) -> dict:
    """{own, signature, quoted, quoted_from, forwarded, forwarded_from, older}"""
    out = {"own": "", "signature": "", "quoted": "", "quoted_from": "", "forwarded": "", "forwarded_from": "", "older": ""}
    text = T.tidy(text)
    f, r = _FORWARD.search(text), _REPLY.search(text)
    first_quoted_line = re.search(r"(?m)^>", text)
    if first_quoted_line and (not r or first_quoted_line.start() < r.start()):
        r = first_quoted_line
    if f and (not r or f.start() <= r.start() or text[r.start():f.start()].strip() == QUOTE_MARK):
        top, rest, kind = text[:min(f.start(), r.start() if r else f.start())], text[f.end():], "forwarded"
    elif r:
        top, rest, kind = text[:r.start()], text[r.start():], "quoted"
    else:
        top, rest, kind = text, "", ""
    out["own"], out["signature"] = split_signature(top.replace(QUOTE_MARK, ""))
    if kind:
        head = rest[:800]
        addresses = re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", "\n".join(x for x in head.splitlines()[:8] if re.search(r"(?i)from|wrote|^\s*on\b", x)) or head.split("\n\n")[0])
        out[f"{kind}_from"] = addresses[0].lower() if addresses else ""
        lines = [re.sub(r"^(?:>\s?)+", "", x) for x in rest.replace(QUOTE_MARK, "").split("\n")]
        while lines and (not lines[0].strip() or _HEADER_LINE.match(lines[0]) or re.match(r"(?i)^\s*(on\b.*|.*\bwrote\s*:|-{2,}.*-{2,})\s*$", lines[0])):
            lines.pop(0)
        body = "\n".join(lines).strip()
        nested = _REPLY.search(body)
        if nested:  # its writer is not known, so it is not used as evidence, and the person is told
            body, out["older"] = body[:nested.start()], body[nested.end():]
        out[kind] = split_signature(body)[0]
    return out


def is_ours(address: str, account: str, domains: set[str]) -> bool:
    address = address.lower()
    return bool(address) and (address == account.lower() or address.rsplit("@", 1)[-1] in domains)


# ---- Gmail API payloads ------------------------------------------------------------------------------------------

def _decode(data: str) -> bytes:
    try:
        return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))
    except (binascii.Error, ValueError):
        return b""


def _charset(part: dict) -> str:
    value = next((h.get("value", "") for h in part.get("headers", []) if h.get("name", "").lower() == "content-type"), "")
    m = re.search(r'charset\s*=\s*"?([\w.:-]+)', value, re.I)
    return m[1] if m else "utf-8"


def _text_of(part: dict) -> str:
    raw = _decode((part.get("body") or {}).get("data", ""))[:MAX_BODY]
    try:
        return raw.decode(_charset(part), errors="replace")
    except LookupError:
        return raw.decode("utf-8", errors="replace")


def walk(part: dict, depth: int = 0):
    """Every part of a message. Nesting is limited so that a hostile email cannot exhaust the stack."""
    if not isinstance(part, dict) or depth > 20:
        return
    yield part
    for p in part.get("parts") or []:
        yield from walk(p, depth + 1)


def headers_of(message: dict) -> dict[str, str]:
    out: dict[str, str] = {}
    for h in (message.get("payload") or {}).get("headers", []):
        out.setdefault(str(h.get("name", "")).lower(), str(h.get("value", "")))
    return out


def body_of(message: dict) -> tuple[str, bool, bool]:
    """(text, whether hidden text was left out, whether the end was cut off)."""
    plain, rich = [], []
    for p in walk(message.get("payload") or {}):
        if p.get("filename"):
            continue
        if p.get("mimeType") == "text/plain":
            plain.append(_text_of(p))
        elif p.get("mimeType") == "text/html":
            rich.append(_text_of(p))
    text, markup = "\n".join(plain).strip(), "\n".join(rich)
    cut = len(text) >= MAX_BODY or len(markup) >= MAX_BODY
    text, markup = text[:MAX_BODY], markup[:MAX_BODY]
    if markup and (len(text) < 20 or re.search(r"<table", markup, re.I)):
        converted, hidden = html_to_text(markup)
        if converted:
            return converted, hidden, cut
    return text, bool(markup) and html_to_text(markup)[1], cut


def attachments_of(message: dict) -> list[dict]:
    """Name, type, size and Gmail's attachment ID. Small inline pictures such as logos are marked."""
    out = []
    for p in walk(message.get("payload") or {}):
        name = p.get("filename")
        if not name:
            continue
        body = p.get("body") or {}
        heads = {h.get("name", "").lower(): h.get("value", "") for h in p.get("headers", [])}
        mime, size = p.get("mimeType", ""), int(body.get("size") or 0)
        inline = mime.startswith("image/") and "content-id" in heads and not heads.get("content-disposition", "").lower().startswith("attachment")
        out.append({"filename": re.sub(r"[\x00-\x1f]", "", name)[:200], "mime_type": mime, "size": size, "part_id": p.get("partId", ""), "attachment_id": body.get("attachmentId", ""),
                    "data": body.get("data", ""), "logo": inline and size < 60_000})
    return out


_FILE_HOSTS = re.compile(r"https?://(?:[\w-]+\.)*(drive\.google\.com|docs\.google\.com|dropbox\.com|wetransfer\.com|we\.tl|1drv\.ms|onedrive\.live\.com|sharepoint\.com|box\.com|mega\.nz)/[^\s<>\"')]+", re.I)


def file_links(text: str) -> list[str]:
    """Links to shared files. They are listed for a person to open and are never fetched."""
    return list(dict.fromkeys(m.group(0) for m in _FILE_HOSTS.finditer(text)))[:10]


def build_conversation(thread: dict, account: str, our_domains: set[str]) -> tuple[Conversation, list[tuple[str, dict]]]:
    """(conversation without document contents, [(message id, attachment)])."""
    raw = [m for m in thread.get("messages", []) if "DRAFT" not in (m.get("labelIds") or [])]
    raw.sort(key=lambda m: int(m.get("internalDate") or 0))
    conv = Conversation(thread_id=str(thread.get("id", "")), account=account, source="gmail_api")
    files, parts, total = [], [], 0
    for m in raw:
        h = headers_of(m)
        name, address = parseaddr(h.get("from", ""))
        body, hidden, cut = body_of(m)
        if cut or total + len(body) > MAX_THREAD:
            conv.gaps.append("This conversation is very long, so part of it was not read.")
        body = body[:max(0, MAX_THREAD - total)]
        total += len(body)
        split = split_body(body)
        stamp = int(m.get("internalDate") or 0) / 1000
        msg = Message(
            id=str(m.get("id", "")), from_name=name, from_email=address.lower(), to=[a for _, a in getaddresses([h.get("to", "")]) if a], cc=[a for _, a in getaddresses([h.get("cc", "")]) if a],
            reply_to=parseaddr(h.get("reply-to", ""))[1], date=datetime.fromtimestamp(stamp, timezone.utc).isoformat(timespec="minutes") if stamp else h.get("date", ""),
            subject=h.get("subject", ""), text=split["own"], signature=split["signature"], ours=is_ours(address, account, our_domains), rfc_message_id=h.get("message-id", ""), references=h.get("references", ""))
        conv.messages.append(msg)
        parts.append(split)
        files += [(msg.id, a) for a in attachments_of(m)]
        if hidden and not msg.ours:
            conv.gaps.append("An email contains hidden text. It was not used. Be careful with this message.")
    conv.subject = conv.messages[0].subject if conv.messages else ""
    add_unseen(conv, parts, account, our_domains)
    conv.gaps = list(dict.fromkeys(conv.gaps))
    return conv, files


def add_unseen(conv: Conversation, parts: list[dict], account: str, our_domains: set[str]) -> None:
    """Keeps forwarded or quoted text only if the customer wrote it and it is not already in the thread."""
    seen = T.squash(" ".join(m.text for m in conv.messages))
    known = T.squash(" ".join(f"{m.text} {m.signature}" for m in conv.messages))
    for m, p in zip(conv.messages, parts):
        older = [T.squash(x.lstrip("> ")) for x in p["older"].splitlines() if not _HEADER_LINE.match(x.lstrip("> ")) and not _REPLY.search(x.lstrip("> "))]
        older = [x for x in older if len(x) > 12]
        if older and sum(x not in known for x in older) >= len(older) * 0.4:
            conv.gaps.append("An email contains older messages from another conversation. They were not checked.")
        for kind in ("forwarded", "quoted"):
            body, author = p[kind], p[f"{kind}_from"]
            if not body:
                continue
            lines = [T.squash(x) for x in body.splitlines() if len(x.strip()) > 12]
            new = [x for x in lines if x not in seen]
            if not new or len(new) < len(lines) * 0.4:
                continue
            if author and not is_ours(author, account, our_domains):
                m.forwarded = f"{m.forwarded}\n{body}".strip()
            elif kind == "forwarded" and not author:
                m.forwarded = f"{m.forwarded}\n{body}".strip()
            elif not author:
                conv.gaps.append("Some older quoted text could not be matched to a sender, so it was not used.")
