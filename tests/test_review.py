"""Reviewing replies stored by mailsync: the unreviewed list and the review op."""
import datetime

import pytest

from masterdb import masterdb as mdb
from test_mailsync import FakeGraph, ME, ago, lead_of, msg, rows, run


def stored_reply(master):
    run(master, FakeGraph([msg("m1", ME, ["anna@acme-dental.de"], ago(5), unique="Dear Anna, we act for a buyer."),
                           msg("m2", "anna@acme-dental.de", [ME], ago(4), unique="Happy to talk next week. Who is the buyer?")]))
    return next(a for a in rows(master) if a["Direction"] == "In")


def test_unreviewed_lists_the_reply_with_context(master):
    reply = stored_reply(master)
    res = mdb.unreviewed(mdb.Master(master))
    assert res["leads"] == 1
    item = res["to_review"][0]
    assert item["company"] == "Acme Dental GmbH" and item["stage"] == "In conversation"
    marked = [m for m in item["new"] if m["needs_summary"]]
    assert [m["id"] for m in marked] == [reply["Activity ID"]] and "Who is the buyer?" in marked[0]["text"]
    assert mdb.unreviewed(mdb.Master(master), owner="Bob")["leads"] == 0


def test_review_replaces_the_marker_and_the_lead_follows(master):
    reply = stored_reply(master)
    db = mdb.Master(master)
    mdb.run_ops(db, [{"op": "review", "activity": reply["Activity ID"], "summary": "Open to a call next week; wants the buyer's name"}], "Alice")
    db.save("Alice")
    assert next(a for a in rows(master) if a["Activity ID"] == reply["Activity ID"])["Summary"] == "Open to a call next week; wants the buyer's name"
    assert lead_of(master, "Acme Dental GmbH")["Reply summary"] == "Open to a call next week; wants the buyer's name"
    assert mdb.unreviewed(mdb.Master(master))["leads"] == 0


def test_review_never_replaces_a_summary_someone_wrote_unless_forced(master):
    lead = lead_of(master, "Acme Dental GmbH")
    db = mdb.Master(master)
    mdb.run_ops(db, [{"op": "log", "lead": lead["Lead ID"], "type": "Message", "channel": "Email", "direction": "Out",
                      "date": datetime.date.today().isoformat(), "summary": "Enrico sent the NDA"}], "Alice")
    db.save("Alice")
    aid = rows(master)[-1]["Activity ID"]
    db = mdb.Master(master)
    with pytest.raises(mdb.DBError, match="someone wrote"):
        mdb.run_ops(db, [{"op": "review", "activity": aid, "summary": "Something else"}], "Alice")
    db = mdb.Master(master)
    mdb.run_ops(db, [{"op": "review", "activity": aid, "summary": "NDA sent to Anna", "force": True}], "Alice")


def test_review_can_restore_a_summary_over_the_tools_own_excerpt(master):
    stored_reply(master)
    out = next(a for a in rows(master) if a["Direction"] == "Out")
    assert out["Summary"] == mdb.auto_summary(out["Message"])
    db = mdb.Master(master)
    mdb.run_ops(db, [{"op": "review", "activity": out["Activity ID"], "summary": "Enrico sent the NDA"}], "Alice")
    db.save("Alice")
    assert next(a for a in rows(master) if a["Activity ID"] == out["Activity ID"])["Summary"] == "Enrico sent the NDA"


def test_review_needs_a_real_one_line_summary(master):
    reply = stored_reply(master)
    db = mdb.Master(master)
    for bad in ("", "[not reviewed] still raw", "two\nlines"):
        with pytest.raises(mdb.DBError):
            mdb.run_ops(db, [{"op": "review", "activity": reply["Activity ID"], "summary": bad}], "Alice")


def test_mailsync_marks_its_sync_log_row(master):
    stored_reply(master)
    log = rows(master, "Sync log")[0]
    assert log["By"] == "mailsync"

    assert mdb.last_checked(mdb.Master(master), ME)["inboxes"][0]["by"] == "mailsync"


def test_unreviewed_for_a_person_includes_replies_through_their_mailbox_on_others_leads(master):
    db = mdb.Master(master)
    for l in db.rows["Leads"]:
        db.update("Leads", l, "Owner", "Bob")                    # the lead belongs to someone else
    db.save("Alice")
    db = mdb.Master(master)
    lead = lead_of(master, "Acme Dental GmbH")
    mdb.run_ops(db, [{"op": "sync-thread", "lead": lead["Lead ID"], "channel": "Email", "thread_id": "t", "unreviewed": True, "profile_unchanged": True,
                      "messages": [{"direction": "In", "date": datetime.date.today().isoformat(), "text": "Yes, let's talk."}]}], "Alice")
    db.save("Alice")
    db = mdb.Master(master)
    assert mdb.unreviewed(db, owner="Alice")["leads"] == 0
    res = mdb.unreviewed(db, person="Alice")
    assert res["leads"] == 1 and res["to_review"][0]["came_through"] == ["Alice"]
    assert mdb.unreviewed(db, person="Bob")["leads"] == 1              # and still on the owner's list
    assert mdb.unreviewed(db, person="Carol")["leads"] == 0
