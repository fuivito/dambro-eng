"""Turn an email body into the few lines the sender actually wrote."""
import re

from ._mdb import mdb

MAX_CHARS = 4000

# A line where the message proper ends: signature delimiters, legal disclaimers, mobile footers.
_END = re.compile(
    r"^\s*(?:--\s*$|_{5,}|-{5,}\s*$"
    r"|(?:this|the information in this) (?:e-?mail|message|communication)\b.{0,80}\b(?:confidential|intended|privileged)"
    r"|confidentiality (?:notice|note)|disclaimer\b|privileged (?:&|and) confidential"
    r"|questo messaggio|il presente messaggio|le informazioni contenute|informativa (?:privacy|ai sensi)"
    r"|diese (?:e-?mail|nachricht)|ce (?:message|courriel)|este (?:mensaje|correo)"
    r"|sent from my (?:iphone|ipad|android|mobile)|inviato da|von meinem|enviado desde|envoy[ée] de mon"
    r"|get outlook for|scarica outlook|outlook (?:für|pour|para) )",
    re.I)
# A sign-off on its own line. After it, the next line (the name) is kept and a short block below it (a signature with
# title, company, address, phone) is dropped. A long block is kept: it is more message, not a signature.
_SIGNOFF = re.compile(
    r"^\s*(?:best(?: regards| wishes)?|kind regards|regards|warm regards|many thanks|thanks(?: again)?|thank you|cheers|all the best|yours(?: sincerely| faithfully)?"
    r"|cordiali saluti|distinti saluti|saluti|un saluto|un caro saluto|grazie(?: mille)?|a presto"
    r"|mit freundlichen gr(?:ü|ue)(?:ß|ss)en|viele gr(?:ü|ue)(?:ß|ss)e|beste gr(?:ü|ue)(?:ß|ss)e|liebe gr(?:ü|ue)(?:ß|ss)e"
    r"|cordialement|bien (?:à vous|cordialement)|saludos(?: cordiales)?|un saludo|atentamente|met vriendelijke groet(?:en)?)[,.!]?\s*$",
    re.I)
SIGNATURE_MAX_LINES = 10
_NOISE = [
    (re.compile(r"\[cid:[^\]]*\]"), ""),                     # inline images
    (re.compile(r"<(?:https?|mailto):[^>\s]+>"), ""),         # link targets that Outlook adds after the link text
    (re.compile(r"[ \t ]+\n"), "\n"),
    (re.compile(r"[ \t ]{2,}"), " "),
]


def _cut_signature(lines):
    for i, ln in enumerate(lines):
        if i and _SIGNOFF.match(ln):
            rest = [j for j in range(i + 1, len(lines)) if lines[j].strip()]
            if not rest:
                return lines
            name = rest[0]
            tail = [lines[j] for j in rest[1:]]
            if len(tail) <= SIGNATURE_MAX_LINES:
                return lines[:name + 1]
    return lines


def clean_body(unique_body, full_body=None):
    """unique_body: the part Exchange says is new in this message (Graph's uniqueBody, as text).
    full_body: the whole body, used when uniqueBody is empty; its quoted history is cut by the master tool's rules."""
    text = (unique_body or "").strip() or (full_body or "")
    if not text.strip():
        return None
    for rx, rep in _NOISE:
        text = rx.sub(rep, text)
    text = mdb.clean_message(text) or ""
    out, seen_text = [], False
    for ln in text.split("\n"):
        if seen_text and _END.match(ln):
            break
        if ln.strip():
            seen_text = True
        out.append(ln.rstrip())
    out = _cut_signature(out)
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()
    if len(text) > MAX_CHARS:
        text = text[:MAX_CHARS].rstrip() + "\n[truncated: the full message is in Outlook]"
    return text or None
