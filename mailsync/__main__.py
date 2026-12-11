"""python3 -m mailsync login | run

  login   sign in to the mailbox once (device code); the token is cached in ~/.dambro
  run     copy new email for the leads into the master

Settings come from ~/.dambro/config.json, environment variables or flags:
  {"client_id": "...", "tenant_id": "...", "master": "/path/to/Dambro_Master_Database.xlsx", "owner": "Enrico"}"""
import argparse
import os
import sys
import warnings
from collections import OrderedDict

# macOS's built-in python3 is linked to LibreSSL; urllib3 warns about it on every run although HTTPS works.
warnings.filterwarnings("ignore", message=".*urllib3 v2 only supports OpenSSL.*")

from . import __version__  # noqa: E402
from .core import SyncError, run  # noqa: E402
from .graph import Auth, GraphClient, GraphError, load_config  # noqa: E402

HOME = os.path.join(os.path.expanduser("~"), ".dambro")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="mailsync", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=os.path.join(HOME, "config.json"))
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("login", help="sign in to the mailbox (once)")
    r = sub.add_parser("run", help="copy new email for the leads into the master")
    r.add_argument("--master", help="path of Dambro_Master_Database.xlsx")
    r.add_argument("--owner", help="whose mailbox this is, as in the Owner list (e.g. Enrico)")
    r.add_argument("--since", help="first pass only: how far back to read, YYYY-MM-DD")
    r.add_argument("--mandate", help="store only email for leads of this mandate (the inbox is then not marked as checked)")
    r.add_argument("--dry-run", action="store_true", help="show what would be stored, write nothing")
    r.add_argument("--preview", action="store_true", help="a dry run that also writes a spreadsheet of the rows it would store, in ~/.dambro/reports")
    r.add_argument("--hand-to-claude", action="store_true",
                   help="after this run, Claude's reply review reads this mailbox's new mail in a chat (no daily mailsync runs needed)")
    a = ap.parse_args(argv)
    cfg = load_config(a.config)
    for k in ("client_id", "tenant_id"):
        if not cfg.get(k):
            sys.exit(f"Missing {k}: put it in {a.config} or set DAMBRO_{k.upper()}. See mailsync/README.md.")
    try:
        auth = Auth(cfg["client_id"], cfg["tenant_id"], os.path.join(HOME, "msal_cache.json"))    # contacts Microsoft
        if a.cmd == "login":
            auth.token(interactive=True)
            me = GraphClient(lambda: auth.token(interactive=False)).me()
            print(f"Signed in as {me['address']}. Read-only access to mail; nothing can be sent or changed.")
            return
        master, owner = a.master or cfg.get("master"), a.owner or cfg.get("owner")
        if not master or not owner:
            sys.exit("Give --master and --owner (or put them in the config file).")
        client = GraphClient(lambda: auth.token(interactive=False))
        rep = run(master, client, owner, since=a.since, mandate=a.mandate, dry_run=a.dry_run, preview=a.preview, hand_to_claude=a.hand_to_claude,
                  internal_domains=cfg.get("internal_domains") or ("dambrolimited.com",), report_dir=os.path.join(HOME, "reports"))
    except (SyncError, GraphError) as e:
        sys.exit(f"Stopped: {e}")
    except Exception as e:                                  # the master tool's own refusals (DBError) and anything unexpected
        if type(e).__module__.startswith(("requests", "urllib3")) or isinstance(e, (ConnectionError, TimeoutError)):
            sys.exit("Stopped, nothing was saved: Microsoft could not be reached. Check the internet connection (and any VPN), then run it again.")
        sys.exit(f"Stopped, nothing was saved: {e}")
    print_matches(rep.get("messages") or [])
    safety = rep.get("safety") or {}
    if rep.get("blocked"):
        print(f"\nSAFETY CHECK FAILED - nothing was saved. {len(safety['refused'])} problems, listed in the report:")
        for x in safety["refused"][:10]:
            print(f"  {x.get('sheet')} {x.get('row', '')}: {x['what']} {x.get('columns', x.get('rows', ''))}")
    else:
        print(f"\nSafety check passed: no existing row removed, nothing already filled in overwritten.")
    flagged = [x for x in safety.get("lead_changes", []) if x.get("note")]
    if flagged:
        print(f"{len(flagged)} lead changes to look at:")
        for x in flagged:
            print(f"  {x['lead']} {x['company']}: {x['field']} '{x['before']}' -> '{x['after']}' ({x['note']})")
    print(f"\n{'DRY RUN - nothing saved. ' if rep['dry_run'] else ''}{rep['rows_added']} messages added, {rep['rows_completed']} completed, "
          f"{rep['skipped']['already in the master']} already in the master.")
    if rep["leads_with_new_replies"]:
        print(f"{len(rep['leads_with_new_replies'])} leads have new replies to judge:")
        for x in rep["leads_with_new_replies"]:
            print(f"  {x['lead']}  {x['company']}  ({x['mandate']}, latest {x['latest']})")
    if rep["ambiguous"]:
        print(f"{len(rep['ambiguous'])} messages not stored because the lead was unclear (see the report).")
    if rep["new_addresses"]:
        print(f"{len(rep['new_addresses'])} addresses at known companies are not contacts yet (see the report).")
    if rep.get("domain_not_contacted"):
        print(f"{len(rep['domain_not_contacted'])} addresses wrote from companies we never contacted (not stored; see the report):")
        for a, x in rep["domain_not_contacted"].items():
            print(f"  {a}  ({x['company_name']}, {x['messages']} messages, first {x['first_date']})")
    if rep["errors"]:
        print(f"{len(rep['errors'])} conversations refused by the master tool (see the report).")
    print(f"Sync log: {rep['sync_log']}{' (not saved)' if not rep['saved'] else ''}")
    print(f"Report: {rep.get('report_file')}")
    if rep.get("preview_file"):
        print(f"Preview spreadsheet: {rep['preview_file']}")
    if rep.get("blocked"):
        sys.exit(1)


def print_matches(messages):
    """One line per lead: messages in and out, and how the company was recognised (contact address or company domain)."""
    by_lead = OrderedDict()
    for m in messages:
        g = by_lead.setdefault(m["lead"], {"company": m["company"], "In": 0, "Out": 0, "how": set(), "first": m["date"], "last": m["date"]})
        g[m["direction"]] += 1
        g["how"].add(m["matched_by"])
        g["last"] = max(g["last"], m["date"])
        g["first"] = min(g["first"], m["date"])
    if not by_lead:
        return
    print(f"\nMessages to store, by lead ({len(by_lead)} leads):")
    for lead, g in by_lead.items():
        print(f"  {lead}  {(g['company'] or '')[:40]:<40}  {g['In']:>3} in {g['Out']:>3} out  {g['first'][:10]} to {g['last'][:10]}"
              f"  by {'/'.join(sorted(g['how']))}")


if __name__ == "__main__":
    main()
