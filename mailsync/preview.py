"""A spreadsheet of what a run would store, for checking before the real run (`run --preview`).

It is written to ~/.dambro/reports, never beside the master, and is not a copy of the master: only the rows the run
adds or completes, the lead fields it changes and the mail it leaves out. It uses the master's own column names."""
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from ._mdb import mdb

HEAD = Font(bold=True, color="FFFFFF")
FILL = PatternFill("solid", fgColor="305496")
WIDE = {"Summary": 60, "Message": 90, "Subject": 40, "Company": 28, "Contact": 22, "Source ID": 24, "Thread ID": 18,
        "Before": 40, "After": 40, "Address": 34, "Reason": 44, "Change": 22}


def _sheet(wb, title, headers, rows, first=False):
    ws = wb.active if first else wb.create_sheet()
    ws.title = title
    ws.append(headers)
    for c in ws[1]:
        c.font, c.fill = HEAD, FILL
    for r in rows:
        ws.append([v if not isinstance(v, (list, dict, set)) else str(v) for v in r])
    for i, h in enumerate(headers, 1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = WIDE.get(h, 13)
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=headers[c.column - 1] in ("Message", "Summary", "Before", "After", "Subject"), vertical="top")
    ws.freeze_panes = "A2"
    return ws


def write(path, before_leads, db, added, completed, report):
    wb = Workbook()
    _sheet(wb, "Summary", ["Item", "Value"], [
        ("Mailbox", report["mailbox"]), ("Window (UK time)", f"{report['from'][:16]} to {report['to'][:16]}"),
        ("Messages scanned", report["scanned"]), ("New rows", len(added)), ("Existing rows completed with their text", len(completed)),
        *[(f"Skipped: {k}", v) for k, v in report["skipped"].items()],
        ("Lead unclear, not stored", len(report["ambiguous"])), ("Companies never contacted, not stored", len(report["domain_not_contacted"])),
        ("This file", "A preview only. Nothing was written to the master."),
    ], first=True)

    cols = [h for h in mdb.SHEETS["Activity"] if h != "Row check"]
    acts = {a["Activity ID"]: a for a in db.rows["Activity"]}
    rows = []
    for change, ids in (("New row", added), ("Text added to existing row", completed)):
        for aid in ids:
            a = dict(acts[aid])
            lead = db.lead.get(a.get("Lead ID")) or {}
            a["Company"] = a.get("Company") or lead.get("Company") or db.name_of(lead.get("Company ID"))
            p = db.contact.get(a.get("Contact ID")) if a.get("Contact ID") else None
            a["Contact"] = a.get("Contact") or (p["Name"] if p else None)
            rows.append([change] + [a.get(h) for h in cols])
    rows.sort(key=lambda r: (str(r[cols.index("Company") + 1] or ""), str(r[cols.index("Date") + 1]), str(r[cols.index("Time") + 1] or "")))
    _sheet(wb, "Activity", ["Change"] + cols, rows)

    lrows = []
    for l in db.rows["Leads"]:
        old = before_leads.get(l["Lead ID"])
        if not old:
            continue
        for h in mdb.SHEETS["Leads"]:
            if h in ("Company", "Country"):
                continue
            if str(old.get(h) or "") != str(l.get(h) or ""):
                lrows.append([l["Lead ID"], l.get("Company") or old.get("Company"), l.get("Mandate"), h, old.get(h), l.get(h)])
    _sheet(wb, "Leads changed", ["Lead ID", "Company", "Mandate", "Field", "Before", "After"], lrows)

    nrows = [["Lead unclear", ", ".join(x.get("addresses") or []), x.get("company_name"), x.get("date"), x.get("subject"), x.get("why")]
             for x in report["ambiguous"]]
    nrows += [["Company never contacted", a, x["company_name"], x["first_date"], x["subject"], f"{x['messages']} messages"]
              for a, x in report["domain_not_contacted"].items()]
    nrows += [["Stored, but the address is not a contact yet", a, x["company_name"], None, None, x["lead"]]
              for a, x in report["new_addresses"].items()]
    safety = report.get("safety") or {"refused": [], "lead_changes": []}
    srows = [["REFUSED: nothing would be saved", x.get("sheet"), x.get("row") or ", ".join(x.get("rows") or []), x["what"],
              ", ".join(x.get("columns") or []), str(x.get("before") or ""), str(x.get("after") or "")] for x in safety["refused"]]
    srows += [["Lead change to look at", "Leads", x["lead"], x["note"], x["field"], x["before"], x["after"]]
              for x in safety["lead_changes"] if x.get("note")]
    if not srows:
        srows = [["Passed", None, None, "No existing row removed, nothing already filled in overwritten, no flagged lead change", None, None, None]]
    _sheet(wb, "Safety check", ["Result", "Sheet", "Row", "What", "Columns", "Before", "After"], srows)
    _sheet(wb, "Not stored or to check", ["Reason", "Address", "Company", "Date", "Subject", "Note"], nrows)
    wb.save(path)
    return path
