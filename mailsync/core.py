"""Match mailbox messages to leads and store them in the master through its own tool.

The flow of one run:
  1. Read the Sync log to decide the window (first pass from --since, or an update from the last check).
  2. List message headers in the window (all folders except deleted, junk, drafts, outbox).
  3. Keep only messages exchanged with a contact or a company domain that has a lead; drop the rest unread.
  4. Drop messages the master already holds; fetch the bodies of what is left.
  5. Store each conversation with sync-thread (one op per lead and conversation), then mark the inbox checked.
Nothing is ever sent or changed in the mailbox."""
import datetime
import json
import os
import re
from collections import OrderedDict
from zoneinfo import ZoneInfo

from ._mdb import mdb
from .text import clean_body

UK = ZoneInfo("Europe/London")
INBOX = "Outlook"
NOTE = "mailsync"
OVERLAP = datetime.timedelta(days=1)          # an update re-reads the last day: late-arriving mail, clock skew
SAME_MESSAGE_MINUTES = 15
FREE_MAIL = set(mdb.IGNORED_DOMAINS) | {
    "icloud.com", "me.com", "mac.com", "live.com", "live.it", "msn.com", "aol.com", "googlemail.com", "proton.me", "protonmail.com",
    "yahoo.co.uk", "yahoo.it", "yahoo.fr", "yahoo.es", "yahoo.de", "hotmail.it", "hotmail.co.uk", "hotmail.fr", "hotmail.es", "outlook.it",
    "outlook.es", "outlook.fr", "outlook.de", "gmx.de", "gmx.net", "gmx.com", "web.de", "t-online.de", "libero.it", "virgilio.it",
    "tiscali.it", "alice.it", "tin.it", "orange.fr", "wanadoo.fr", "free.fr", "sfr.fr", "laposte.net", "btinternet.com", "sky.com",
    "telefonica.net", "bluewin.ch", "seznam.cz", "wp.pl", "o2.pl", "onet.pl", "interia.pl", "mail.ru", "yandex.ru", "qq.com", "163.com"}
# Senders that are machines, not people: never stored when only their company's domain is known.
AUTOMATED_LOCAL = re.compile(r"^(?:no-?reply|do-?not-?reply|donotreply|noreply|notifications?|notify|alerts?|news(?:letters?)?|marketing|"
                             r"mailer-daemon|postmaster|bounces?|updates?|communications?|digest|automated|system|account-?security|"
                             r"billing|invoices?|receipts?|webinars?|surveys?)(?:[.+_-].*)?$", re.I)   # not info@/hello@: small firms reply from those
NOREPLY_ANYWHERE = re.compile(r"(?:^|[.+_-])(?:no-?reply|do-?not-?reply|donotreply|mailer-daemon)(?:$|[.+_-])", re.I)
AUTOMATED_SUBDOMAIN = re.compile(r"^(?:communications?|email|e|mailer|mailing|news|newsletters?|marketing|mkt|notifications?|"
                                 r"alerts?|updates?|bounces?|em|go|engage|campaign|reply)\.", re.I)
RESPONSE_SUBJECT = re.compile(r"^\s*(?:accepted|declined|tentative|tentatively accepted|canceled|cancelled|accettato|rifiutato|"
                              r"provvisorio|annullato|angenommen|abgelehnt|mit vorbehalt|accepté|refusé|aceptado|rechazado)\s*:", re.I)


class SyncError(RuntimeError):
    pass


# ---------- addresses and domains

def addr(x):
    """Graph recipient {"emailAddress": {"address": ...}} or a plain string -> lower-case address."""
    if isinstance(x, dict):
        x = (x.get("emailAddress") or {}).get("address")
    return (x or "").strip().lower()


def domain_of(address):
    return address.rsplit("@", 1)[1] if "@" in address else ""


def norm_domain(d):
    d = str(d or "").strip().lower()
    d = re.sub(r"^[a-z]+://", "", d).split("/")[0].split("?")[0].split(":")[0]
    return d[4:] if d.startswith("www.") else d


def is_automated(address, company_domains=()):
    """True for a machine sender: noreply@, newsletter@, info@…, or a mailing subdomain such as communication.microsoft.com
    (a subdomain that is itself a company's domain in the master does not count)."""
    local, _, d = address.partition("@")
    if AUTOMATED_LOCAL.match(local) or NOREPLY_ANYWHERE.search(local):
        return True
    return bool(AUTOMATED_SUBDOMAIN.match(d)) and d not in company_domains


def domain_chain(d):
    """mail.uk.acme.com -> mail.uk.acme.com, uk.acme.com, acme.com"""
    parts = d.split(".")
    for i in range(len(parts) - 1):
        yield ".".join(parts[i:])


def split_emails(v):
    return [e.strip().lower() for e in re.split(r"[;,\s]+", str(v or "")) if "@" in e]


# ---------- the master, indexed for matching

class Index:
    def __init__(self, db, mandate=None, internal_domains=()):
        self.db = db
        self.internal = {norm_domain(d) for d in internal_domains}
        self.leads = {}                                  # company -> its leads (in the mandate, if one is given)
        for l in db.rows["Leads"]:
            if mandate and l["Mandate"] != mandate:
                continue
            self.leads.setdefault(l["Company ID"], []).append(l)
        alive = {c["Company ID"]: c for c in db.alive() if c["Company ID"] in self.leads}
        self.leads = {cid: ls for cid, ls in self.leads.items() if cid in alive}
        self.by_email = {}
        for p in db.rows["Contacts"]:
            if p.get("Merged into") or p["Company ID"] not in self.leads:
                continue
            for e in split_emails(p.get("Email")):
                self.by_email.setdefault(e, []).append((p["Company ID"], p["Contact ID"]))
        self.by_domain = {}
        for cid, c in alive.items():
            for d in {norm_domain(c.get("Domain")), norm_domain(c.get("Website"))}:
                if d and "." in d and d not in FREE_MAIL and d not in self.internal:
                    self.by_domain.setdefault(d, set()).add(cid)
        self.thread_lead = {}
        lead_ids = {l["Lead ID"] for ls in self.leads.values() for l in ls}
        for a in db.rows["Activity"]:
            if a.get("Thread ID") and a["Channel"] == "Email" and a["Lead ID"] in lead_ids:
                self.thread_lead[str(a["Thread ID"])] = a["Lead ID"]
        self.stored = {}                                 # lead -> its stored email rows, for spotting a message already held
        for a in db.rows["Activity"]:
            if a["Channel"] == "Email" and a["Lead ID"] in lead_ids and (a.get("Source ID") or a.get("Message")):
                self.stored.setdefault(a["Lead ID"], []).append(a)
        self.source_ids = {str(a["Source ID"]) for a in db.rows["Activity"] if a.get("Source ID")}
        # companies we have written to (any channel): only these can "reply" from an address that is not a known contact
        self.contacted = {db.lead[a["Lead ID"]]["Company ID"] for a in db.rows["Activity"]
                          if a.get("Direction") == "Out" and a.get("Lead ID") in db.lead}

    def is_internal(self, address, me):
        return address == me or domain_of(address) in self.internal

    def companies_for(self, address):
        """[(company, contact or None, how)] for one counterpart address."""
        hits = self.by_email.get(address)
        if hits:
            return [(cid, pid, "contact") for cid, pid in hits]
        d = domain_of(address)
        if not d or d in FREE_MAIL:
            return []
        for dd in domain_chain(d):
            if dd in self.by_domain:
                return [(cid, None, "domain") for cid in sorted(self.by_domain[dd])]
        return []

    def choose_lead(self, cid, conversation, owner):
        cands = self.leads[cid]
        tl = self.thread_lead.get(conversation or "")
        if tl and any(l["Lead ID"] == tl for l in cands):
            return next(l for l in cands if l["Lead ID"] == tl), "thread"
        if len(cands) == 1:
            return cands[0], "only lead"
        open_ = [l for l in cands if l["Stage"] != "Closed"]
        mine = [l for l in open_ if owner and l["Owner"] == owner]
        if len(mine) == 1:
            return mine[0], "owner's open lead"
        if len(open_) == 1:
            return open_[0], "only open lead"
        return None, f"{len(cands)} leads, {len(open_)} open"

    def already_stored(self, lead_id, direction, when):
        """A row for this lead with the same direction, the same day and a time within 15 minutes (or no time) is this message."""
        for a in self.stored.get(lead_id, []):
            if a["Direction"] != direction or a["Date"] != when.date():
                continue
            t = str(a.get("Time") or "")
            if not t or abs(_minutes(t) - (when.hour * 60 + when.minute)) <= SAME_MESSAGE_MINUTES:
                return True
        return False


def _minutes(hhmm):
    h, m = str(hhmm).split(":")[:2]
    return int(h) * 60 + int(m)


def to_uk(iso):
    dt = datetime.datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return dt.astimezone(UK)


def utc_iso(dt):
    return dt.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------- the window to read

def sync_row(db, account):
    return next((r for r in db.rows["Sync log"] if r["Inbox"] == INBOX and str(r["Account"]).lower() == account.lower()), None)


def plan_window(db, account, since=None, now=None):
    """(start, end, first_pass) in UK time. A first pass needs --since; afterwards a run starts a day before the last check."""
    now = (now or datetime.datetime.now(UK)).astimezone(UK).replace(second=0, microsecond=0)
    row = sync_row(db, account)
    mode = row["Mode"] if row else None
    if since:
        start = datetime.datetime.combine(mdb.to_date(since, "--since"), datetime.time(0, 0), UK)
    elif mode in ("Backfill", "Update", "Update only") and row.get("Checked up to"):
        start = datetime.datetime.strptime(str(row["Checked up to"])[:16], "%Y-%m-%d %H:%M").replace(tzinfo=UK) - OVERLAP
    else:
        state = f"its first pass is in progress (reached {row.get('Backfill reached')})" if mode else "it has never been read"
        raise SyncError(f"{INBOX} for {account}: {state}. Give --since YYYY-MM-DD: how far back the first pass should read.")
    if start >= now:
        raise SyncError("--since is in the future")
    first_pass = mode in (None, "Backfill in progress") or (since is not None and mode == "Update only")
    return start, now, first_pass


# ---------- one run

def collect(client, index, me, owner, start, end, excluded_folders, report):
    """Headers -> [(lead, contact, message header)] for messages with a lead and not yet stored."""
    picked, seen = [], set()
    contacted = set(index.contacted)                 # grows as this run meets our own messages, oldest first
    company_domains = set(index.by_domain)
    for m in client.list_messages(utc_iso(start), utc_iso(end)):
        report["scanned"] += 1
        if m.get("isDraft") or m.get("parentFolderId") in excluded_folders:
            continue
        if "eventMessageResponse" in str(m.get("@odata.type", "")) or RESPONSE_SUBJECT.match(m.get("subject") or ""):
            report["skipped"]["meeting responses"] += 1
            continue
        frm = addr(m.get("from") or m.get("sender"))
        out = index.is_internal(frm, me)
        others = [addr(x) for x in (m.get("toRecipients") or []) + (m.get("ccRecipients") or [])] if out else [frm]
        others = [a for a in others if a and not index.is_internal(a, me)]
        if not others:
            report["skipped"]["internal or no counterpart"] += 1
            continue
        companies = OrderedDict()                   # company -> first contact found in it
        matched = {}                                # company -> (counterpart address, "contact" or "domain")
        unknown, ambiguous_domain, dropped = [], [], set()
        tl = index.thread_lead.get(m.get("conversationId") or "")
        thread_cid = index.db.lead[tl]["Company ID"] if tl else None
        for a in others:
            hits = index.companies_for(a)
            if len({h[0] for h in hits}) > 1 and thread_cid in {h[0] for h in hits}:
                hits = [h for h in hits if h[0] == thread_cid]     # the conversation is already filed under one of them
            if hits and all(h[2] == "domain" for h in hits):
                if is_automated(a, company_domains):                 # a machine at a lead's domain: newsletters, notices
                    dropped.add("automated sender at a lead's domain")
                    continue
                if not out:                                          # someone we don't know, at a company we never wrote to
                    fresh = [h for h in hits if h[0] not in contacted and h[0] != thread_cid]
                    for cid, _, _ in fresh:
                        report["domain_not_contacted"].setdefault(a, {"company": cid, "company_name": index.db.name_of(cid),
                                                                      "first_date": str(to_uk(m["receivedDateTime"]).date()),
                                                                      "subject": m.get("subject"), "messages": 0})["messages"] += 1
                    hits = [h for h in hits if h not in fresh]
                    if not hits:
                        dropped.add("domain only, company never contacted")
                        continue
            if len(hits) > 1 and all(h[2] == "domain" for h in hits):
                ambiguous_domain.append(a)
                continue
            for cid, pid, how in hits:
                if companies.get(cid) is None:
                    companies[cid] = pid
                if cid not in matched or (how == "contact" and matched[cid][1] == "domain"):
                    matched[cid] = (a, how)
                if how == "domain":
                    unknown.append((cid, a))
        if not companies:
            for why in dropped:
                report["skipped"][why] = report["skipped"].get(why, 0) + 1
            if ambiguous_domain:
                report["ambiguous"].append({"why": "domain shared by several companies", "addresses": ambiguous_domain,
                                            "date": str(to_uk(m["receivedDateTime"]).date()), "subject": m.get("subject")})
            continue
        when = to_uk(m.get("sentDateTime") or m["receivedDateTime"])
        direction = "Out" if out else "In"
        sid = m.get("internetMessageId") or ("graph:" + m["id"])
        if out:
            contacted.update(companies)
        for cid, pid in companies.items():
            lead, why = index.choose_lead(cid, m.get("conversationId"), owner)
            if not lead:
                report["ambiguous"].append({"why": why, "company": cid, "company_name": index.db.name_of(cid),
                                            "date": str(when.date()), "subject": m.get("subject")})
                continue
            if (lead["Lead ID"], sid) in seen:              # the same message filed in two folders
                continue
            seen.add((lead["Lead ID"], sid))
            if sid in index.source_ids or index.already_stored(lead["Lead ID"], direction, when):
                report["skipped"]["already in the master"] += 1
                continue
            for c2, a in unknown:
                if c2 == cid:
                    report["new_addresses"].setdefault(a, {"company": cid, "company_name": index.db.name_of(cid), "lead": lead["Lead ID"]})
            picked.append({"lead": lead["Lead ID"], "contact": pid, "id": m["id"], "sid": sid, "conversation": m.get("conversationId"),
                           "direction": direction, "when": when, "subject": (m.get("subject") or "").strip() or None,
                           "address": matched[cid][0], "matched_by": matched[cid][1], "lead_choice": why})
    return picked


def describe(picked, db):
    """The messages a run stores, one line each, for reviewing what matched and how (report and terminal)."""
    out = []
    for p in sorted(picked, key=lambda p: (db.lead[p["lead"]]["Company"] or "", p["when"])):
        l = db.lead[p["lead"]]
        out.append({"lead": p["lead"], "company": l["Company"], "mandate": l["Mandate"], "owner": l["Owner"], "stage": l["Stage"],
                    "direction": p["direction"], "date": p["when"].strftime("%Y-%m-%d %H:%M"), "subject": p["subject"],
                    "address": p["address"], "matched_by": p["matched_by"], "contact": p["contact"], "lead_choice": p["lead_choice"]})
    return out


def build_ops(picked, bodies):
    groups = OrderedDict()
    for p in sorted(picked, key=lambda p: p["when"]):
        g = groups.setdefault((p["lead"], p["conversation"]), {"contact": p["contact"], "messages": []})
        g["contact"] = g["contact"] or p["contact"]
        b = bodies.get(p["id"]) or {}
        text = None if b.get("error") else clean_body(b.get("unique"), b.get("body"))
        msg = {"direction": p["direction"], "date": p["when"].date().isoformat(), "time": p["when"].strftime("%H:%M"),
               "subject": p["subject"], "source_id": p["sid"], "text": text}
        if not text:
            msg["summary"] = f"Email with no text ({'body could not be read' if b.get('error') else 'attachment or image only'})" + \
                             (f": {p['subject']}" if p["subject"] else "")
        g["messages"].append(msg)
    ops = []
    for (lead, conv), g in groups.items():
        op = {"op": "sync-thread", "lead": lead, "channel": "Email", "thread_id": conv, "messages": g["messages"], "profile_unchanged": True,
              "unreviewed": True}
        if g["contact"]:
            op["contact"] = g["contact"]
        ops.append(op)
    return ops


def apply_ops(path, ops, by):
    """Apply each op on a fresh load; an op the tool refuses is left out and the rest applied again, so one bad
    message never blocks the run and a refused op never leaves half its rows behind."""
    bad, errors = set(), []
    while True:
        db = mdb.Master(path)
        results, failed = {}, None
        for i, op in enumerate(ops):
            if i in bad:
                continue
            try:
                results[i] = mdb.run_ops(db, [op], by)[0]
            except mdb.DBError as e:
                failed = (i, str(e))
                break
        if not failed:
            return db, results, errors
        bad.add(failed[0])
        errors.append({"lead": ops[failed[0]].get("lead"), "error": failed[1]})


def mark_checked(db, account, start, end, first_pass, by, hand_to_claude=False):
    """Mark the mailbox checked. An existing note (a person's or an earlier pass's) is kept; a new row is noted 'mailsync'.
    The row's By is "mailsync" (the skill then never reads this mailbox in a chat) unless hand_to_claude: then it is the
    person's name, and Claude's reply review reads the new mail in a chat from this checkpoint on."""
    who = by if hand_to_claude else NOTE
    stamp = end.strftime("%Y-%m-%d %H:%M")
    row = sync_row(db, account)
    note = {} if row and row.get("Notes") else {"notes": NOTE}
    ops = []
    if first_pass:
        ops.append({"op": "mark-checked", "inbox": INBOX, "account": account, "mode": "Backfill", "up_to": stamp,
                    "reached": start.date().isoformat(), "force": bool(row), "by": who, **note})
    ops.append({"op": "mark-checked", "inbox": INBOX, "account": account, "mode": "Update", "up_to": stamp, "by": who, **note})
    return mdb.run_ops(db, ops, by)


def run(master, client, owner, by=None, since=None, mandate=None, dry_run=False, internal_domains=("dambrolimited.com",),
        now=None, report_dir=None, log=print, preview=False, hand_to_claude=False):
    """preview=True: a dry run that also writes a spreadsheet of the rows it would store (to report_dir)."""
    by = by or owner
    dry_run = dry_run or preview
    if not dry_run:
        mdb.write_guard(master)                       # refuses a master open in Excel before anything is read
    db = mdb.Master(master)
    if owner not in db.lists.get("Owner", []):
        raise SyncError(f"owner '{owner}' is not in the Owner list: {db.lists.get('Owner')}")
    me = client.me()["address"]
    if not me:
        raise SyncError("could not read the mailbox address")
    start, end, first_pass = plan_window(db, me, since, now)
    log(f"Reading {me} from {start:%d/%m/%Y %H:%M} to {end:%d/%m/%Y %H:%M} (UK time)"
        f"{' - first pass' if first_pass else ''}{' - mandate ' + mandate if mandate else ''}{' - dry run' if dry_run else ''}")
    index = Index(db, mandate, internal_domains)
    before_leads = {l["Lead ID"]: dict(l) for l in db.rows["Leads"]}
    report = {"mailbox": me, "from": start.isoformat(), "to": end.isoformat(), "first_pass": first_pass, "mandate": mandate, "dry_run": dry_run,
              "scanned": 0, "matched": 0, "skipped": {"meeting responses": 0, "internal or no counterpart": 0, "already in the master": 0},
              "ambiguous": [], "new_addresses": {}, "domain_not_contacted": {}, "errors": []}
    picked = collect(client, index, me, owner, start, end, client.excluded_folder_ids(), report)
    report["matched"] = len(picked)
    report["messages"] = describe(picked, db)
    log(f"{report['scanned']} messages scanned, {len(picked)} to store")
    bodies = client.get_bodies([p["id"] for p in picked]) if picked else {}
    ops = build_ops(picked, bodies)
    db, results, errors = apply_ops(master, ops, by) if ops else (db, {}, [])
    report["errors"] = errors
    report["skipped"]["already in the master"] += sum(r.get("already_recorded", 0) for r in results.values())
    added =[a for r in results.values() for a in r.get("added", [])]
    completed = [a for r in results.values() for a in r.get("completed", [])]
    acts = {a["Activity ID"]: a for a in db.rows["Activity"]}
    replies = OrderedDict()
    for aid in added + completed:
        a = acts.get(aid)
        if a and a["Direction"] == "In":
            l = db.lead[a["Lead ID"]]
            replies.setdefault(l["Lead ID"], {"lead": l["Lead ID"], "company": l["Company"], "mandate": l["Mandate"], "stage": l["Stage"],
                                              "latest": str(a["Date"])})["latest"] = str(a["Date"])
    report.update({"conversations": len(ops), "rows_added": len(added), "rows_completed": len(completed), "leads_with_new_replies": list(replies.values())})
    if mandate:
        report["sync_log"] = "not marked: a run limited to one mandate does not check the whole inbox"
    else:
        mark_checked(db, me, start, end, first_pass, by, hand_to_claude)
        report["sync_log"] = f"{INBOX} for {me} checked up to {end:%Y-%m-%d %H:%M}"
    # safety check: compare with a fresh read of the master; a refusal saves nothing
    from .guard import check as safety_check
    if db.changes:
        mdb.derive_leads(db)                          # what save() would derive, so the check sees the final lead values
    g = safety_check(mdb.Master(master), db, INBOX, me)
    report["safety"] = {"refused": g["refuse"], "lead_changes": g["review"]}
    report["blocked"] = bool(g["refuse"])
    if dry_run or report["blocked"]:
        report["saved"] = False
    else:
        res = db.save(by)
        report["saved"] = bool(res.get("saved"))
        report["backup"] = res.get("backup")
    if preview and report_dir:
        from . import preview as pv
        os.makedirs(report_dir, exist_ok=True)
        report["preview_file"] = pv.write(os.path.join(report_dir, f"mailsync-{end:%Y%m%d-%H%M}-preview.xlsx"), before_leads, db, added, completed, report)
    if report_dir:
        os.makedirs(report_dir, exist_ok=True)
        path = os.path.join(report_dir, f"mailsync-{end:%Y%m%d-%H%M}{'-dry' if dry_run else ('-blocked' if report['blocked'] else '')}.json")
        with open(path, "w") as fh:
            json.dump(report, fh, indent=1, default=str, ensure_ascii=False)
        report["report_file"] = path
    return report
