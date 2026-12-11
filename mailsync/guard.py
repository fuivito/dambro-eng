"""The safety check run before every save: compare the master as it was read with the master about to be written.

mailsync may only ADD messages, fill in the text of messages already recorded, update the lead fields the master tool
derives from messages, and mark its own mailbox in the Sync log. Anything else is refused: a row that disappears, a
company or contact that changes, a lead's mandate, owner, fit or company that changes, a stored message whose existing
text, time or subject would be overwritten, or another inbox's Sync log row. A refused run saves nothing.

Lead fields that change by design (stage, last contact, reply received, the next action) are listed for review."""
from ._mdb import mdb

KEYS = {"Companies": ("Company ID",), "Contacts": ("Contact ID",), "Leads": ("Lead ID",), "Activity": ("Activity ID",),
        "Imports": ("Batch ID",), "Sync log": ("Inbox", "Account")}
DERIVED = {"Companies": {"Contacts", "Open leads", "Shares website with"}, "Contacts": {"Company"}, "Leads": {"Company", "Country"},
           "Activity": {"Company", "Contact", "Row check"}, "Imports": set(), "Sync log": set()}
LEAD_FIXED = ("Company ID", "Mandate", "Owner", "Fit")          # never changed by reading mail


CONTACT_STEPS = {"Not contacted": 0, "Contacted": 1, "Replied": 2}   # the only contact statuses reading mail may move, forward


def _set(s):
    return {v.strip() for v in s.split(",") if v.strip()}


def _v(x):
    return "" if x is None else str(x).strip()


def _key(sheet, r):
    return tuple(_v(r.get(k)).lower() if k == "Account" else _v(r.get(k)) for k in KEYS[sheet])


def check(before, after, inbox, account):
    refuse, review = [], []
    for sheet, keys in KEYS.items():
        old = {_key(sheet, r): r for r in before.rows.get(sheet, [])}
        new = {_key(sheet, r): r for r in after.rows.get(sheet, [])}
        gone = [k for k in old if k not in new]
        if gone:
            refuse.append({"sheet": sheet, "what": f"{len(gone)} rows would disappear", "rows": [" / ".join(k) for k in gone[:10]]})
        for k, o in old.items():
            n = new.get(k)
            if n is None:
                continue
            cols = [c for c in mdb.SHEETS[sheet] if c not in DERIVED[sheet] and _v(o.get(c)) != _v(n.get(c))]
            if not cols:
                continue
            rid = " / ".join(k)
            if sheet == "Contacts":
                bad = []
                for c in cols:
                    was, now = _v(o.get(c)), _v(n.get(c))
                    if c == "Contacted via" and _set(was) <= _set(now):
                        continue                                    # a channel added, none removed
                    if c == "Status" and CONTACT_STEPS.get(was or "Not contacted", 99) < CONTACT_STEPS.get(now, -1):
                        continue                                    # Not contacted -> Contacted -> Replied, forward only
                    bad.append(c)
                if bad:
                    refuse.append({"sheet": sheet, "row": rid, "what": "changed", "columns": bad,
                                   "before": {c: o.get(c) for c in bad}, "after": {c: n.get(c) for c in bad}})
            elif sheet in ("Companies", "Imports"):
                refuse.append({"sheet": sheet, "row": rid, "what": "changed", "columns": cols})
            elif sheet == "Sync log":
                if k != (inbox, account.lower()):
                    refuse.append({"sheet": sheet, "row": rid, "what": "another inbox's row changed", "columns": cols})
                elif "Notes" in cols and _v(o.get("Notes")):
                    refuse.append({"sheet": sheet, "row": rid, "what": "existing note would be overwritten", "columns": ["Notes"]})
            elif sheet == "Leads":
                fixed = [c for c in cols if c in LEAD_FIXED]
                if fixed:
                    refuse.append({"sheet": sheet, "row": rid, "what": "changed", "columns": fixed})
                for c in cols:
                    if c not in LEAD_FIXED:
                        note = None
                        if c == "Next action" and _v(o.get(c)) and not mdb.COMPUTED_ACTION.match(_v(o.get(c))):
                            note = "agreed next step replaced: a newer message arrived"
                        if c in ("Outcome", "Outcome reason") and _v(o.get(c)):
                            note = "closed or parked lead reopened by a newer reply"
                        review.append({"lead": rid, "company": n.get("Company"), "field": c, "before": o.get(c), "after": n.get(c), "note": note})
            elif sheet == "Activity":
                bad = []
                for c in cols:
                    was, now = _v(o.get(c)), _v(n.get(c))
                    if not was:
                        continue                                    # an empty field filled in: allowed
                    if c == "Summary" and (now.startswith(was) or mdb.is_generic_summary(was, strict=True)):
                        continue                                    # a generic summary replaced, or more added after it
                    if c in ("Date", "Date exact?") and _v(o.get("Date exact?")) != "Yes":
                        continue                                    # an estimated date made exact
                    if c == "Channel" and {was, now} <= {"LinkedIn", "InMail"}:
                        continue
                    bad.append(c)
                if bad:
                    refuse.append({"sheet": sheet, "row": rid, "what": "existing values would be overwritten", "columns": bad,
                                   "before": {c: o.get(c) for c in bad}, "after": {c: n.get(c) for c in bad}})
    return {"refuse": refuse, "review": review}
