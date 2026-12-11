import datetime
import os

import pytest

from masterdb import masterdb as mdb
from mailsync import core
from mailsync.text import clean_body

ME = "alice@dambrolimited.com"
UTC = datetime.timezone.utc
NOW = datetime.datetime.now(UTC).replace(second=0, microsecond=0)


def ago(days, hours=0):
    return (NOW - datetime.timedelta(days=days, hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")


def msg(mid, frm, to, when, subject="Hello", conv="conv-1", unique="Thanks, happy to talk next week.", body=None, cc=(), **extra):
    rec = lambda a: {"emailAddress": {"address": a}}
    m = {"id": mid, "internetMessageId": f"<{mid}@mail>", "conversationId": conv, "subject": subject, "from": rec(frm),
         "toRecipients": [rec(a) for a in to], "ccRecipients": [rec(a) for a in cc], "sentDateTime": when, "receivedDateTime": when,
         "parentFolderId": "inbox", "isDraft": False, "_unique": unique, "_body": body}
    m.update(extra)
    return m


class FakeGraph:
    def __init__(self, messages, me=ME):
        self.messages, self.address = messages, me
        self.bodies_asked = []

    def me(self):
        return {"address": self.address, "name": "Alice"}

    def excluded_folder_ids(self):
        return {"deleted"}

    def list_messages(self, since, until):
        for m in sorted(self.messages, key=lambda m: m["receivedDateTime"]):
            if since <= m["receivedDateTime"] < until:
                yield {k: v for k, v in m.items() if not k.startswith("_")}

    def get_bodies(self, ids):
        self.bodies_asked += list(ids)
        by = {m["id"]: m for m in self.messages}
        return {i: {"unique": by[i]["_unique"], "body": by[i]["_body"]} for i in ids}


def rows(path, sheet="Activity"):
    return mdb.Master(path).rows[sheet]


def lead_of(path, company, mandate="Test mandate A"):
    db = mdb.Master(path)
    cid = next(c["Company ID"] for c in db.rows["Companies"] if c["Company name"] == company)
    return next(l for l in db.rows["Leads"] if l["Company ID"] == cid and l["Mandate"] == mandate)


def run(path, client, **kw):
    kw.setdefault("since", (NOW - datetime.timedelta(days=30)).date().isoformat())
    return core.run(path, client, "Alice", internal_domains=("dambrolimited.com",), log=lambda *a: None, **kw)


def test_first_pass_stores_matched_mail_only(master):
    client = FakeGraph([
        msg("m1", ME, ["anna@acme-dental.de"], ago(5), subject="Intro", unique="Dear Anna, we act for a buyer..."),
        msg("m2", "anna@acme-dental.de", [ME], ago(4), subject="RE: Intro"),
        msg("m3", "someone@random.com", [ME], ago(4), conv="c-x"),                       # no company
        msg("m4", "giovanni@dambrolimited.com", [ME], ago(3), conv="c-int"),            # internal only
        msg("m5", "newperson@acme-dental.de", [ME], ago(2), conv="conv-1"),             # known domain, unknown person
        msg("m6", "anna@acme-dental.de", [ME], ago(2), subject="Accepted: Call", conv="c-cal"),
        msg("m7", "anna@acme-dental.de", [ME], ago(1), parentFolderId="deleted", conv="c-del"),
    ])
    rep = run(master, client)
    assert rep["saved"] and rep["first_pass"]
    assert rep["rows_added"] == 3
    assert set(client.bodies_asked) == {"m1", "m2", "m5"}                   # bodies of unmatched mail are never fetched
    assert rep["skipped"]["meeting responses"] == 1
    assert "newperson@acme-dental.de" in rep["new_addresses"]
    acts = rows(master)
    assert [a["Direction"] for a in acts] == ["Out", "In", "In"]
    assert acts[0]["Type"] == "Message" and acts[1]["Type"] == "Reply"
    assert acts[1]["Contact ID"] and acts[1]["Thread ID"] == "conv-1"
    lead = lead_of(master, "Acme Dental GmbH")
    assert lead["Stage"] == "In conversation" and lead["Email"] == "Yes"
    assert [x["lead"] for x in rep["leads_with_new_replies"]] == [lead["Lead ID"]]
    log = rows(master, "Sync log")
    assert len(log) == 1 and log[0]["Inbox"] == "Outlook" and log[0]["Account"] == ME and log[0]["Mode"] == "Update"


def test_second_run_is_an_update_and_adds_nothing_twice(master):
    msgs = [msg("m1", ME, ["anna@acme-dental.de"], ago(5)), msg("m2", "anna@acme-dental.de", [ME], ago(4))]
    run(master, FakeGraph(msgs))
    msgs.append(msg("m3", ME, ["anna@acme-dental.de"], ago(0, 2), unique="Great, Tuesday at 10 works."))
    rep = core.run(master, FakeGraph(msgs), "Alice", log=lambda *a: None)          # no --since: starts a day before the last check
    assert not rep["first_pass"] and rep["rows_added"] == 1
    assert len(rows(master)) == 3
    rep = core.run(master, FakeGraph(msgs), "Alice", since=(NOW - datetime.timedelta(days=30)).date().isoformat(), log=lambda *a: None)
    assert rep["rows_added"] == 0 and len(rows(master)) == 3


def test_first_run_needs_since(master):
    with pytest.raises(core.SyncError, match="--since"):
        core.run(master, FakeGraph([]), "Alice", log=lambda *a: None)


def test_free_mail_matches_only_a_known_contact(master):
    rep = run(master, FakeGraph([
        msg("m1", "bruno.private@gmail.com", [ME], ago(3), conv="b1"),                  # a contact: stored
        msg("m2", "stranger@gmail.com", [ME], ago(3), conv="b2"),                       # gmail but unknown: ignored
    ]))
    assert rep["rows_added"] == 1
    # Beta has a lead in each mandate: the mailbox owner's open lead is chosen
    assert rows(master)[0]["Lead ID"] == lead_of(master, "Beta Implants SL")["Lead ID"]


def test_unclear_lead_is_reported_not_stored(master):
    db = mdb.Master(master)
    for l in db.rows["Leads"]:
        db.update("Leads", l, "Owner", "Bob")
    db.save("Alice")
    rep = run(master, FakeGraph([msg("m9", "bruno.private@gmail.com", [ME], ago(2), conv="b9")]))
    assert rep["rows_added"] == 0 and rep["ambiguous"][0]["company_name"] == "Beta Implants SL"


def test_known_thread_decides_the_lead(master):
    db = mdb.Master(master)
    for l in db.rows["Leads"]:
        db.update("Leads", l, "Owner", "Bob")
    db.save("Alice")
    b_lead = lead_of(master, "Beta Implants SL", "Test mandate B")
    db = mdb.Master(master)
    when = core.to_uk(ago(6))
    mdb.run_ops(db, [{"op": "sync-thread", "lead": b_lead["Lead ID"], "channel": "Email", "thread_id": "b-thread", "profile_unchanged": True,
                      "messages": [{"direction": "Out", "date": when.date().isoformat(), "time": when.strftime("%H:%M"), "text": "Opening email"}]}], "Alice")
    db.save("Alice")
    rep = run(master, FakeGraph([msg("m9", "bruno.private@gmail.com", [ME], ago(2), conv="b-thread")]))
    assert rep["rows_added"] == 1 and rows(master)[-1]["Lead ID"] == b_lead["Lead ID"]


def test_message_already_held_is_skipped(master):
    lead = lead_of(master, "Acme Dental GmbH")
    when = core.to_uk(ago(3))
    db = mdb.Master(master)
    mdb.run_ops(db, [{"op": "sync-thread", "lead": lead["Lead ID"], "channel": "Email", "profile_unchanged": True,
                      "messages": [{"direction": "In", "date": when.date().isoformat(), "time": (when + datetime.timedelta(minutes=5)).strftime("%H:%M"),
                                    "text": "Recorded earlier by Claude", "source_id": "outlook-item-123"}]}], "Alice")
    db.save("Alice")
    rep = run(master, FakeGraph([msg("m1", "anna@acme-dental.de", [ME], ago(3))]))
    assert rep["rows_added"] == 0 and rep["skipped"]["already in the master"] == 1


def test_mandate_filter_does_not_mark_the_inbox(master):
    rep = run(master, FakeGraph([msg("m1", "anna@acme-dental.de", [ME], ago(3))]), mandate="Test mandate B")
    assert rep["rows_added"] == 0 and "not marked" in rep["sync_log"]
    assert rows(master, "Sync log") == []


def test_dry_run_writes_nothing(master):
    before = mdb.file_stamp(master)
    rep = run(master, FakeGraph([msg("m1", "anna@acme-dental.de", [ME], ago(3))]), dry_run=True)
    assert rep["rows_added"] == 1 and rep["saved"] is False
    assert mdb.file_stamp(master) == before


def test_master_open_in_excel_is_refused(master):
    lock = os.path.join(os.path.dirname(master), "~$" + os.path.basename(master))
    open(lock, "w").close()
    with pytest.raises(mdb.DBError):
        run(master, FakeGraph([msg("m1", "anna@acme-dental.de", [ME], ago(3))]))


def test_report_file_written(master, tmp_path):
    rep = run(master, FakeGraph([msg("m1", "anna@acme-dental.de", [ME], ago(3))]), report_dir=str(tmp_path / "reports"))
    assert os.path.exists(rep["report_file"])


def test_clean_body_cuts_quotes_signatures_and_disclaimers():
    body = ("Hi Enrico,\n\nYes, Thursday works. <https://track.example.com/x>\n[cid:image001.png@01DA]\n\nBest,\nAnna\n--\nAnna Example | CEO\n"
            "This email and any attachments are confidential and intended solely for the addressee.\n")
    t = clean_body(body)
    assert t.startswith("Hi Enrico") and "Thursday works." in t and "Anna" in t
    assert "confidential" not in t and "track.example.com" not in t and "cid:" not in t and "CEO" not in t
    quoted = "Sounds good.\n\nOn Mon, 7 Dec 2026 at 10:00, Enrico wrote:\n> earlier text"
    assert clean_body("", quoted) == "Sounds good."
    assert clean_body(None, None) is None
    assert clean_body("x" * 5000).endswith("[truncated: the full message is in Outlook]")


def test_client_folders_are_read_and_new_mail_arrives_by_update(master):
    msgs = [msg("m1", ME, ["anna@acme-dental.de"], ago(10), parentFolderId="folder-clients-acme")]
    run(master, FakeGraph(msgs))                                                     # first pass, mail filed in a client folder
    msgs.append(msg("m2", "anna@acme-dental.de", [ME], ago(0, 1), parentFolderId="folder-clients-acme", unique="Yes, let's talk."))
    rep = core.run(master, FakeGraph(msgs), "Alice", log=lambda *a: None)            # later run: only what is new
    assert rep["rows_added"] == 1 and [a["Direction"] for a in rows(master)] == ["Out", "In"]


def test_report_lists_each_message_and_how_it_matched(master):
    rep = run(master, FakeGraph([
        msg("m1", ME, ["anna@acme-dental.de"], ago(5), subject="Intro"),
        msg("m2", "newperson@acme-dental.de", [ME], ago(4), subject="RE: Intro"),
    ]), dry_run=True)
    by = {m["subject"]: m for m in rep["messages"]}
    assert by["Intro"]["matched_by"] == "contact" and by["Intro"]["direction"] == "Out" and by["Intro"]["address"] == "anna@acme-dental.de"
    assert by["RE: Intro"]["matched_by"] == "domain" and by["RE: Intro"]["contact"] is None
    assert by["Intro"]["company"] == "Acme Dental GmbH" and by["Intro"]["lead_choice"]


def test_person_at_two_companies_follows_the_known_thread(master):
    db = mdb.Master(master)
    beta = next(c for c in db.rows["Companies"] if c["Company name"] == "Beta Implants SL")
    db.append("Contacts", {"Company ID": beta["Company ID"], "Name": "Anna Again", "Email": "anna@acme-dental.de"})   # same person filed at both
    db.save("Alice")
    acme = lead_of(master, "Acme Dental GmbH")
    db = mdb.Master(master)
    when = core.to_uk(ago(6))
    mdb.run_ops(db, [{"op": "sync-thread", "lead": acme["Lead ID"], "channel": "Email", "thread_id": "a-thread", "profile_unchanged": True,
                      "messages": [{"direction": "Out", "date": when.date().isoformat(), "time": when.strftime("%H:%M"), "text": "Opening email"}]}], "Alice")
    db.save("Alice")
    rep = run(master, FakeGraph([msg("m1", "anna@acme-dental.de", [ME], ago(2), conv="a-thread")]))
    assert rep["rows_added"] == 1 and rows(master)[-1]["Lead ID"] == acme["Lead ID"]


def test_first_pass_finishes_a_backfill_left_in_progress(master):
    db = mdb.Master(master)
    started = (core.to_uk(ago(2))).strftime("%Y-%m-%d %H:%M")
    mdb.run_ops(db, [{"op": "mark-checked", "inbox": "Outlook", "account": ME, "mode": "Backfill in progress", "up_to": started,
                      "reached": core.to_uk(ago(4)).date().isoformat()}], "Alice")
    db.save("Alice")
    with pytest.raises(core.SyncError, match="in progress"):
        core.run(master, FakeGraph([]), "Alice", log=lambda *a: None)
    rep = run(master, FakeGraph([msg("m1", "anna@acme-dental.de", [ME], ago(10)), msg("m2", "anna@acme-dental.de", [ME], ago(0, 1), conv="c2")]))
    assert rep["first_pass"] and rep["rows_added"] == 2
    log = rows(master, "Sync log")
    assert len(log) == 1 and log[0]["Mode"] == "Update" and str(log[0]["Checked up to"]) > started
    assert str(log[0]["Backfill reached"]) == (NOW - datetime.timedelta(days=30)).date().isoformat()


def test_since_on_a_finished_backfill_rereads_history_without_duplicates(master):
    lead = lead_of(master, "Acme Dental GmbH")
    when = core.to_uk(ago(8))
    db = mdb.Master(master)
    mdb.run_ops(db, [{"op": "sync-thread", "lead": lead["Lead ID"], "channel": "Email", "profile_unchanged": True,
                      "messages": [{"direction": "In", "date": when.date().isoformat(), "time": when.strftime("%H:%M"), "text": "Stored by an earlier pass",
                                    "source_id": "AAMkAD-graph-id"}]}], "Alice")
    mdb.run_ops(db, [{"op": "mark-checked", "inbox": "Outlook", "account": ME, "mode": "Backfill", "up_to": core.to_uk(ago(3)).strftime("%Y-%m-%d %H:%M"),
                      "reached": core.to_uk(ago(20)).date().isoformat()}], "Alice")
    db.save("Alice")
    rep = run(master, FakeGraph([msg("m1", "anna@acme-dental.de", [ME], ago(8)), msg("m2", ME, ["anna@acme-dental.de"], ago(7), conv="c3")]))
    assert not rep["first_pass"] and rep["rows_added"] == 1 and rep["skipped"]["already in the master"] == 1
    assert rows(master, "Sync log")[0]["Mode"] == "Update"


def test_newsletter_from_a_lead_domain_is_not_a_reply(master):
    rep = run(master, FakeGraph([
        msg("m1", "newsletter@acme-dental.de", [ME], ago(6), conv="n1", subject="Our autumn offers"),
        msg("m2", "info@communication.acme-dental.de", [ME], ago(5), conv="n2", subject="Product news"),
    ]))
    assert rep["rows_added"] == 0 and rep["skipped"]["automated sender at a lead's domain"] == 2
    assert lead_of(master, "Acme Dental GmbH")["Stage"] == "To contact"


def test_unknown_person_at_a_company_never_contacted_is_listed_not_stored(master):
    rep = run(master, FakeGraph([msg("m1", "ceo@acme-dental.de", [ME], ago(4), conv="x1", subject="Interested?")]))
    assert rep["rows_added"] == 0 and rep["skipped"]["domain only, company never contacted"] == 1
    assert rep["domain_not_contacted"]["ceo@acme-dental.de"]["company_name"] == "Acme Dental GmbH"
    assert lead_of(master, "Acme Dental GmbH")["Stage"] == "To contact"


def test_unknown_person_counts_once_we_have_written_to_the_company(master):
    rep = run(master, FakeGraph([
        msg("m1", ME, ["ceo@acme-dental.de"], ago(5), conv="x1", subject="Intro"),            # we write first (domain only)
        msg("m2", "assistant@acme-dental.de", [ME], ago(4), conv="x1", subject="RE: Intro"),
    ]))
    assert rep["rows_added"] == 2 and rep["domain_not_contacted"] == {}


def test_known_contact_is_stored_even_before_any_outreach(master):
    rep = run(master, FakeGraph([msg("m1", "anna@acme-dental.de", [ME], ago(3), conv="k1")]))
    assert rep["rows_added"] == 1


def test_is_automated():
    assert core.is_automated("no-reply@x.com") and core.is_automated("microsoft365@communication.microsoft.com")
    assert core.is_automated("newsletter@x.com") and core.is_automated("noreply+tag@x.com") and core.is_automated("microsoft-noreply@microsoft.com")
    assert not core.is_automated("info@smalldental.de") and not core.is_automated("anna@acme-dental.de")
    assert not core.is_automated("bob@email.acme.com", {"email.acme.com"})   # a company whose own domain looks like a mailing domain


def test_preview_writes_a_spreadsheet_and_leaves_the_master_alone(master, tmp_path):
    from openpyxl import load_workbook
    before = mdb.file_stamp(master)
    rep = run(master, FakeGraph([
        msg("m1", ME, ["anna@acme-dental.de"], ago(5), subject="Intro", unique="Dear Anna, we act for a buyer."),
        msg("m2", "anna@acme-dental.de", [ME], ago(4), subject="RE: Intro", unique="Happy to talk next week."),
        msg("m3", "newsletter@acme-dental.de", [ME], ago(3), conv="n1"),
    ]), preview=True, report_dir=str(tmp_path / "reports"))
    assert rep["saved"] is False and mdb.file_stamp(master) == before
    wb = load_workbook(rep["preview_file"])
    assert wb.sheetnames == ["Summary", "Activity", "Leads changed", "Safety check", "Not stored or to check"]
    assert list(wb["Safety check"].values)[1][0] == "Passed"
    acts = list(wb["Activity"].values)
    head = acts[0]
    assert head[0] == "Change" and "Message" in head and "Row check" not in head
    texts = [r[head.index("Message")] for r in acts[1:]]
    assert texts == ["Dear Anna, we act for a buyer.", "Happy to talk next week."]
    assert {r[head.index("Company")] for r in acts[1:]} == {"Acme Dental GmbH"}
    assert all(r[head.index("Contact")] == "Anna Example" for r in acts[1:])
    leads = list(wb["Leads changed"].values)
    assert any(r[3] == "Stage" and r[4] == "To contact" and r[5] == "In conversation" for r in leads[1:])


def _agree_step(path, company, step, days_ahead=5, last_seen_days=2):
    """Record a conversation up to last_seen_days ago, then an agreed next step on the lead (as Claude would)."""
    lead = lead_of(path, company)
    db = mdb.Master(path)
    seen = core.to_uk(ago(last_seen_days))
    mdb.run_ops(db, [{"op": "sync-thread", "lead": lead["Lead ID"], "channel": "Email", "thread_id": "agreed", "profile_unchanged": True,
                      "messages": [{"direction": "In", "date": seen.date().isoformat(), "time": seen.strftime("%H:%M"), "text": "Let's speak on Thursday."}]},
                     {"op": "set-lead", "lead": lead["Lead ID"], "next_action": step,
                      "next_action_date": (NOW + datetime.timedelta(days=days_ahead)).date().isoformat()}], "Alice")
    db.save("Alice")
    return lead["Lead ID"]


def test_older_history_keeps_an_agreed_next_step(master):
    lid = _agree_step(master, "Acme Dental GmbH", "Call Anna Thursday")
    rep = run(master, FakeGraph([msg("m1", ME, ["anna@acme-dental.de"], ago(9), conv="old", unique="Opening email from weeks ago.")]))
    assert rep["rows_added"] == 1
    assert mdb.Master(master).lead[lid]["Next action"] == "Call Anna Thursday"


def test_a_genuinely_new_message_clears_the_agreed_step(master):
    lid = _agree_step(master, "Acme Dental GmbH", "Call Anna Thursday")
    rep = run(master, FakeGraph([msg("m1", "anna@acme-dental.de", [ME], ago(0, 1), conv="agreed", unique="Sorry, need to move our call.")]))
    assert rep["rows_added"] == 1
    assert mdb.Master(master).lead[lid]["Next action"] != "Call Anna Thursday"


# ---------- the safety check

from mailsync import guard  # noqa: E402


def test_safety_check_passes_a_normal_run(master):
    rep = run(master, FakeGraph([msg("m1", ME, ["anna@acme-dental.de"], ago(5)), msg("m2", "anna@acme-dental.de", [ME], ago(4))]))
    assert rep["saved"] and not rep["blocked"] and rep["safety"]["refused"] == []


def _changed(path, edit):
    before, after = mdb.Master(path), mdb.Master(path)
    edit(after)
    return guard.check(before, after, "Outlook", ME)["refuse"]


def test_safety_check_refuses_a_row_that_disappears(master):
    run(master, FakeGraph([msg("m1", ME, ["anna@acme-dental.de"], ago(5))]))
    r = _changed(master, lambda db: db.rows["Activity"].pop())
    assert r and "disappear" in r[0]["what"]


def test_safety_check_refuses_overwriting_a_stored_message(master):
    run(master, FakeGraph([msg("m1", ME, ["anna@acme-dental.de"], ago(5), unique="Original text")]))
    r = _changed(master, lambda db: db.rows["Activity"][0].update({"Message": "Something else"}))
    assert r and r[0]["columns"] == ["Message"]


def test_safety_check_refuses_changing_a_manual_contact_status_or_a_company(master):
    def edit(db):
        db.rows["Contacts"][0].update({"Status": "Do not contact"})
    before, after = mdb.Master(master), mdb.Master(master)
    edit(before)                                         # a person had set "Do not contact"
    after.rows["Contacts"][0].update({"Status": "Replied"})
    assert guard.check(before, after, "Outlook", ME)["refuse"][0]["columns"] == ["Status"]
    r = _changed(master, lambda db: db.rows["Companies"][0].update({"Website": "https://other.example"}))
    assert r and r[0]["sheet"] == "Companies"
    r = _changed(master, lambda db: db.rows["Leads"][0].update({"Owner": "Bob"}))
    assert r and r[0]["columns"] == ["Owner"]


def test_safety_check_allows_forward_contact_status_and_filling_blanks(master):
    def edit(db):
        db.rows["Contacts"][0].update({"Status": "Replied", "Contacted via": "Email"})
    assert _changed(master, edit) == []


def test_safety_check_refuses_touching_another_inbox(master):
    db = mdb.Master(master)
    mdb.run_ops(db, [{"op": "mark-checked", "inbox": "LinkedIn", "account": "Alice", "mode": "Update only",
                      "up_to": core.to_uk(ago(1)).strftime("%Y-%m-%d %H:%M")}], "Alice")
    db.save("Alice")
    r = _changed(master, lambda db: db.rows["Sync log"][0].update({"Notes": "changed"}))
    assert r and "another inbox" in r[0]["what"]


def test_a_refused_run_saves_nothing(master, monkeypatch):
    before = mdb.file_stamp(master)
    monkeypatch.setattr(guard, "check", lambda *a, **k: {"refuse": [{"sheet": "Activity", "what": "test"}], "review": []})
    rep = run(master, FakeGraph([msg("m1", ME, ["anna@acme-dental.de"], ago(5))]))
    assert rep["blocked"] and rep["saved"] is False and mdb.file_stamp(master) == before


# ---------- replies stored by mailsync are marked as not reviewed

def test_new_reply_shows_as_not_reviewed_on_the_lead(master):
    run(master, FakeGraph([msg("m1", ME, ["anna@acme-dental.de"], ago(5), unique="Dear Anna, we act for a buyer."),
                           msg("m2", "anna@acme-dental.de", [ME], ago(4), unique="Happy to talk next week.")]))
    acts = rows(master)
    assert acts[0]["Summary"].startswith("Dear Anna")                                   # our own message: no marker
    assert acts[1]["Summary"] == mdb.UNREVIEWED + "Happy to talk next week."
    lead = lead_of(master, "Acme Dental GmbH")
    assert lead["Reply summary"] == f"New reply {core.to_uk(ago(4)):%d/%m} - not reviewed yet"


def test_a_reply_already_summarised_by_a_person_keeps_its_summary(master):
    lead = lead_of(master, "Acme Dental GmbH")
    when = core.to_uk(ago(4))
    db = mdb.Master(master)
    mdb.run_ops(db, [{"op": "log", "lead": lead["Lead ID"], "type": "Reply", "channel": "Email", "direction": "In",
                      "date": when.date().isoformat(), "summary": "Anna open to a call; wants the buyer's name first", "profile_unchanged": True}], "Alice")
    db.save("Alice")
    rep = run(master, FakeGraph([msg("m2", "anna@acme-dental.de", [ME], ago(4), unique="Happy to talk, but who is the buyer?")]))
    assert rep["rows_completed"] == 1 and rep["safety"]["refused"] == []
    a = rows(master)[0]
    assert a["Summary"] == "Anna open to a call; wants the buyer's name first" and "who is the buyer" in a["Message"]
    assert lead_of(master, "Acme Dental GmbH")["Reply summary"] == "Anna open to a call; wants the buyer's name first"


def test_a_short_summary_someone_wrote_is_never_replaced(master):
    lead = lead_of(master, "Acme Dental GmbH")
    when = core.to_uk(ago(5))
    db = mdb.Master(master)
    mdb.run_ops(db, [{"op": "log", "lead": lead["Lead ID"], "type": "Message", "channel": "Email", "direction": "Out",
                      "date": when.date().isoformat(), "summary": "Enrico sent the NDA"}], "Alice")
    db.save("Alice")
    rep = run(master, FakeGraph([msg("m1", ME, ["anna@acme-dental.de"], ago(5), unique="Hi Anna, please find the NDA attached.")]))
    assert rep["rows_completed"] == 1 and rep["safety"]["refused"] == []
    a = rows(master)[0]
    assert a["Summary"] == "Enrico sent the NDA" and a["Message"].startswith("Hi Anna")


def test_a_stock_placeholder_summary_is_replaced(master):
    lead = lead_of(master, "Acme Dental GmbH")
    when = core.to_uk(ago(5))
    db = mdb.Master(master)
    mdb.run_ops(db, [{"op": "log", "lead": lead["Lead ID"], "type": "Message", "channel": "Email", "direction": "Out",
                      "date": when.date().isoformat(), "summary": "Email sent"}], "Alice")
    db.save("Alice")
    run(master, FakeGraph([msg("m1", ME, ["anna@acme-dental.de"], ago(5), unique="Hi Anna, please find the NDA attached.")]))
    assert rows(master)[0]["Summary"].startswith("Hi Anna")


def test_an_existing_sync_log_note_is_kept(master):
    db = mdb.Master(master)
    mdb.run_ops(db, [{"op": "mark-checked", "inbox": "Outlook", "account": ME, "mode": "Backfill", "notes": "First pass by hand: 217 messages",
                      "up_to": core.to_uk(ago(3)).strftime("%Y-%m-%d %H:%M"), "reached": core.to_uk(ago(20)).date().isoformat()}], "Alice")
    db.save("Alice")
    rep = run(master, FakeGraph([msg("m1", ME, ["anna@acme-dental.de"], ago(1))]))
    assert rep["saved"]
    log = rows(master, "Sync log")[0]
    assert log["Notes"] == "First pass by hand: 217 messages" and log["Mode"] == "Update"


def test_clean_body_cuts_a_signature_after_the_sign_off():
    body = ("Hi Nabhan,\n\nunderstood, thanks for the clarification. Please find attached the NDA.\n\nBest\nEnrico\n\n"
            "Enrico Damioli\ndambro advisory | London\n+44 7700 900000\nwww.example.com\n")
    assert clean_body(body) == "Hi Nabhan,\n\nunderstood, thanks for the clarification. Please find attached the NDA.\n\nBest\nEnrico"
    it = "Buongiorno,\n\nsì, possiamo sentirci giovedì.\n\nCordiali saluti\nMarco Rossi\nAmministratore\nRossi Dental Srl\nVia Roma 1, Milano\n"
    assert clean_body(it).endswith("Cordiali saluti\nMarco Rossi") and "Via Roma" not in clean_body(it)


def test_clean_body_keeps_a_long_message_after_a_thanks():
    body = "Hi,\n\nThanks,\n" + "\n".join(f"Point {i}: details of our position on item {i}." for i in range(1, 15))
    assert "Point 14" in clean_body(body)


def test_clean_body_keeps_a_sign_off_word_inside_a_sentence():
    assert clean_body("Hi Enrico,\nThanks for the call. Best regards to the team.\nAnna") .endswith("Anna")


def test_hand_to_claude_leaves_the_mailbox_to_reply_review(master):
    rep = run(master, FakeGraph([msg("m1", ME, ["anna@acme-dental.de"], ago(5))]), hand_to_claude=True)
    assert rep["saved"]
    log = rows(master, "Sync log")[0]
    assert log["By"] == "Alice" and log["Mode"] == "Update"            # a person's name: the skill reads new mail in a chat
