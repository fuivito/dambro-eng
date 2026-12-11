#!/usr/bin/env python3
"""masterdb.py: the only supported way to read and write the Dambro master database.

The master is one Excel workbook with the sheets Companies, Contacts, Leads, Activity,
Imports and Lists. Never edit its cells by hand from an agent run: use this script, which
validates every change, allocates IDs, keeps a backup and verifies the save.

Read commands (print JSON, change nothing):
  check       MASTER                          integrity report; exit code 1 if errors
  queue       MASTER --mandate M [--stage "To contact"] [--include-contacted] [--fit Fit] [--limit N]
  profiles-due MASTER [--mandate M] [--owner NAME] [--limit N]   companies whose profile is missing or older than their latest reply
  unreviewed  MASTER [--mandate M] [--owner NAME | --person NAME] [--limit N]   replies stored by mailsync, not judged yet (--person: own leads plus own mailbox)
  todo        MASTER [--mandate M] [--on YYYY-MM-DD] [--limit N]   the work list: our move, follow-ups due, try again
  show        MASTER (--lead L0001 | --company C0001 | --text "name, domain, person, email")
  needs       MASTER [--mandate M] [--stage S ...] [--limit N]    what is missing: contacts, emails, fields
  duplicates  MASTER                          candidate duplicate companies and contacts
  who         MASTER (--email E | --name N | --linkedin URL | --domain D)   which contact, company and lead a message belongs to
  thread      MASTER --lead L                 the stored conversation of a lead, oldest first, with full texts and the company profile
  sync-scope  MASTER [--mandate M] [--owner O] leads whose conversations a backfill should read, live conversations first
  mail-queries MASTER [--owner O] [--mandate M] [--scope contacted|all] [--terms N]   mailbox search queries that find only lead mail
  doctor      MASTER [--user NAME]            setup check: can this session read and write this master, is the tool recent enough
  last-checked MASTER [--account A]           how far each inbox has been read: first pass in progress, or where the next update starts
  plan-import  MASTER INPUT --mandate M --map JSON [--type T] [--sheet NAME] [--header-row N] [--colours JSON] [--decisions JSON] [--out plan.json]
  plan-enrich  MASTER INPUT --map JSON [--sheet NAME] [--decisions JSON] [--out plan.json]
      --map keys: company, company_id, aka, country, website, type, category, company_linkedin,
                  contact_name, role, email, linkedin, note, fit, extras (list of other columns),
                  contacted_linkedin, contacted_inmail, contacted_email, last_contact (outreach already done, per the file),
                  contact ("Name, Role" in one cell; filled means contacted), reply_date, reply_summary, next_action
      --country C  country for rows that have none (a file per country)

Write commands (all or nothing; backup first; verified after saving):
  apply         MASTER OPS.json --by NAME      ops: add-contact, update-contact, log, sync-thread, review, set-lead,
                                               set-company, merge-company, merge-contact, mark-checked
  apply-import  MASTER INPUT --mandate M --map JSON --by NAME [--type T] [--sheet NAME] [--header-row N]
                [--colours JSON] [--decisions JSON] [--approved] [--owner NAME] [--source LABEL]
                [--outcome "Not a fit"] [--update-status]
  apply-enrich  MASTER INPUT --map JSON --by NAME [--sheet NAME] [--decisions JSON] [--source LABEL]
  add-mandate   MASTER --name "Mandate name" --by NAME
  add-owner     MASTER --name "Giovanni" --by NAME
  refresh       MASTER --by NAME               work out Waiting on / Do next / Do by and the no-reply summaries again
  upgrade       MASTER --by NAME               bring an older master to the current structure and labels
"""
import argparse, csv, datetime, difflib, json, os, re, shutil, sys, unicodedata
try:
    from openpyxl import load_workbook
except ImportError:
    print(json.dumps({"error": "this Python has no openpyxl, which the tool needs to read Excel files. Install it with: python3 -m pip install openpyxl "
                               "(add --user, or --break-system-packages, if pip refuses), then run the command again. Nothing was read or written."}))
    sys.exit(2)

SHEETS = {
    "Companies": ["Company ID", "Company name", "Country", "Website", "Domain", "LinkedIn page", "Type", "Category", "Profile", "Profile as of",
                  "Contacts", "Open leads", "Shares website with"],
    "Contacts": ["Contact ID", "Company ID", "Company", "Name", "Role", "Email", "LinkedIn URL", "Type", "Priority (1-3)", "Contacted via", "Status", "Merged into"],
    "Leads": ["Lead ID", "Company ID", "Company", "Country", "Mandate", "Owner", "Fit", "Stage", "LinkedIn", "InMail", "Email", "Reply received", "Reply summary",
              "Next action", "Waiting on", "Next action date", "Outcome", "Outcome reason", "Last contact", "Revisit on", "Stage since"],
    "Activity": ["Activity ID", "Date", "Date exact?", "Lead ID", "Company", "Contact ID", "Contact", "Channel", "Direction", "Type", "Summary", "By",
                 "Time", "Subject", "Message", "Source ID", "Thread ID", "Row check"],
    "Sync log": ["Inbox", "Account", "Checked up to", "Mode", "By", "Updated on", "Notes", "Backfill reached"],
    "Imports": ["Batch ID", "Date", "By", "Source file", "Mandate", "Rows read", "Companies added", "Leads added", "Contacts added", "Matched existing", "Held or skipped", "IDs added"],
}
FORMULAS = {}   # 11 Dec 2026: no formulas in the data sheets. Names, countries and counts are written as values by the tool on every save,
                # so they show in any viewer (OneDrive preview, Numbers, phone) and not only in desktop Excel after a recalculation.
PREFIX = {"Companies": ("C", 4), "Contacts": ("P", 4), "Leads": ("L", 4), "Activity": ("A", 5)}
DATE_COLS = {"Date", "Revisit on", "Next action date", "Last contact", "Reply received", "Updated on", "Backfill reached"}
SYNC_MODES = ("Backfill in progress", "Backfill", "Update only", "Update")   # "Update only": the user chose not to read the inbox's history; updates start from up_to
INBOXES = ["LinkedIn", "Sales Navigator", "Outlook", "Gmail"]
TOOL_VERSION = 20261218          # release date of this tool; the master records the oldest release allowed to write to it
VERSION_LIST = "Minimum tool version"
STAGES = ["To contact", "In conversation", "On hold", "Closed"]   # To contact: no reply yet (contacted or not). In conversation: they replied, or we spoke. Closed: finished, Outcome says why
STAGE_ORDER = {s: i for i, s in enumerate(STAGES)}
HIDDEN_SHEETS = ("Activity", "Sync log", "Imports", "Lists")     # hidden from people (right-click a tab, Unhide, to look); the tool reads and writes them as usual
AWAITING = "Awaiting approval for outreach"     # Outcome reason of imported leads that nobody has approved yet (On hold, Not now)
ENDED = ("On hold", "Closed")          # nothing further to do unless a revisit date arrives or they write again
OUTCOME_STARTS = ["Not now", "Not a fit", "Declined by them", "Declined by our client", "No response", "Do not contact", "Company not found", "Duplicate", "Deal done"]   # the Outcome list; "Not now" puts a lead On hold, every other outcome closes it   # Outcome is free text; these are the usual first words
FITS = ["Fit", "Not a fit"]
CHANNEL_COLS = [("LinkedIn", "LinkedIn"), ("InMail", "InMail"), ("Email", "Email")]   # Leads column, Activity channel
FOLLOWUP_CHANNELS = ["LinkedIn", "InMail", "Email"]    # no reply: one message on each, in this order, then the lead closes as No response
OLD_STAGES = {"To approve": "To contact", "Proposed": "To contact", "Not contacted": "To contact", "Contacted": "To contact", "Waiting for reply": "To contact",
              "Open": "In conversation", "Replied": "In conversation", "In discussion": "In conversation", "Agreement signed": "In conversation", "Introduced": "In conversation",
              "Won": "Closed", "Lost": "Closed", "Excluded": "Closed"}
OLD_FITS = {"Strong fit": "Fit", "Tier 1": "Fit", "Tier 2": "Fit", "Tier 3": "Fit", "Strong": "Fit", "OK": "Fit", "Good fit": "Fit"}
SETTINGS = [("Days between follow-ups", 7), ("Follow-ups in a conversation", 2), ("Answer a reply within (days)", 1)]
PROFILE_MAX = 2500
COMPUTED_ACTION = re.compile(r"^(First message: |Follow-up( \d+/\d+)?: (LinkedIn|InMail|Email)|Reply to |Close: no response|No reply to \d+ follow-ups|Revisit$|Check thread: )")
TOUCH_TYPES = {"Message", "Follow-up", "Reply", "Call", "Meeting"}
UNREVIEWED = "[not reviewed] "   # prefix of a reply's Activity summary written by mailsync from the raw text; reply review replaces it
IGNORED_DOMAINS = {"linkedin.com", "facebook.com", "instagram.com", "gmail.com", "outlook.com", "hotmail.com", "yahoo.com", "google.com", "x.com", "twitter.com", "youtube.com"}
COUNTRY_ALIASES = {"uk": "United Kingdom", "u.k.": "United Kingdom", "great britain": "United Kingdom", "england": "United Kingdom", "scotland": "United Kingdom", "wales": "United Kingdom", "gb": "United Kingdom",
    "deutschland": "Germany", "de": "Germany", "italia": "Italy", "it": "Italy", "espana": "Spain", "es": "Spain", "schweiz": "Switzerland", "suisse": "Switzerland", "svizzera": "Switzerland", "ch": "Switzerland",
    "osterreich": "Austria", "at": "Austria", "nederland": "Netherlands", "the netherlands": "Netherlands", "holland": "Netherlands", "nl": "Netherlands", "usa": "United States", "us": "United States", "u.s.": "United States", "united states of america": "United States",
    "polska": "Poland", "pl": "Poland", "belgique": "Belgium", "belgie": "Belgium", "be": "Belgium", "brasil": "Brazil", "br": "Brazil", "fr": "France", "pt": "Portugal", "ie": "Ireland", "eire": "Ireland"}
LEGAL = r"\b(gmbh|mbh|ag|kg|co|ohg|ug|e\.?k\.?|ltd|limited|llc|llp|plc|inc|corp|corporation|s\.?l\.?u?\.?|s\.?a\.?u?\.?|s\.?r\.?l\.?|s\.?p\.?a\.?|sas|sarl|eurl|b\.?v\.?|n\.?v\.?|lda|unipessoal|sp\.? ?z ?o\.?o\.?|sp\.? ?k\.?|s\.?c\.?|oy|ab|as|aps|kft|s\.?r\.?o\.?|d\.?o\.?o\.?|company|group|holding|holdings)\b"
GENERIC_WORDS = {"ventures", "venture", "capital", "partners", "partner", "investments", "investment", "invest", "equity", "management", "asset", "assets", "fund", "funds",
                 "adviser", "advisers", "advisor", "advisors", "infrastructure", "global", "international", "private"}
EMAIL_RX = re.compile(r"^[A-Za-z0-9._%+\-']+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")


class DBError(Exception):
    pass


def today():
    return datetime.date.today()


def to_date(v, field="date"):
    if v in (None, ""):
        return None
    if isinstance(v, datetime.datetime):
        return v.date()
    if isinstance(v, datetime.date):
        return v
    s = str(v).strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d"):
        try:
            return datetime.datetime.strptime(s[:10], fmt).date()
        except ValueError:
            pass
    raise DBError(f"{field}: '{v}' is not a date (use YYYY-MM-DD)")


def strip_accents(s):
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def norm_name(s):
    s = strip_accents(str(s or "").lower())
    s = re.sub(r"\([^)]*\)", " ", s)
    s = re.sub(r"[&+]", " and ", s)
    s = re.sub(LEGAL, " ", s)
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    s = re.sub(r"\b(and|the|de|der|und)\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def core_name(s):
    """Normalised name without generic words, for spotting near-duplicates."""
    n = norm_name(s)
    core = " ".join(w for w in n.split() if w not in GENERIC_WORDS)
    return core or n


def similar_names(a, b):
    """True when two names probably refer to the same organisation."""
    na, nb = norm_name(a), norm_name(b)
    if not na or not nb:
        return False
    if na == nb:
        return True
    ca, cb = core_name(a), core_name(b)
    if ca == cb and len(ca) >= 4:
        return True
    fa, fb = ca.split()[0], cb.split()[0]
    if fa != fb and not (fa in fb or fb in fa) and difflib.SequenceMatcher(None, fa, fb).ratio() < 0.8:
        return False      # the distinctive first word differs: "MES Power Engineering" is not "PSS Power Engineering"
    if len(ca) >= 5 and len(cb) >= 5 and difflib.SequenceMatcher(None, ca, cb).ratio() >= 0.9:
        return True
    short = ca if len(ca) <= len(cb) else cb
    if (len(short) >= 8 or len(short.split()) >= 2) and (ca in cb or cb in ca) and (ca.split()[0] == cb.split()[0]):
        return True
    return False


def norm_fit(v):
    if v in (None, ""):
        return None
    s = re.sub(r"\.0$", "", str(v).strip().lower())
    t = re.match(r"^(?:tier|t)?\s*([123])$", s)
    if t:
        return "Fit"
    return {"strong fit": "Fit", "strong": "Fit", "fit": "Fit", "ok": "Fit", "good fit": "Fit", "green": "Fit", "not a fit": "Not a fit", "no fit": "Not a fit", "no": "Not a fit", "red": "Not a fit"}.get(s, str(v).strip())


def clean_website(v):
    """Return (website, domain, warning)."""
    if v in (None, ""):
        return None, None, None
    s = str(v).strip()
    if " " in s or "." not in s or "@" in s:
        return None, None, f"website '{s}' is not a web address, left blank"
    if not re.match(r"^https?://", s, re.I):
        s = "https://" + s
    d = re.sub(r"^https?://", "", s.lower()).split("/")[0].split("?")[0]
    d = re.sub(r"^www\.", "", d)
    return s, d, None


def clean_country(v):
    if v in (None, ""):
        return None, None
    s = re.sub(r"\s+", " ", str(v)).strip()
    k = strip_accents(s.lower())
    if k in COUNTRY_ALIASES:
        return COUNTRY_ALIASES[k], None
    return (s if s[:1].isupper() else s.title()), None


def safe_text(v):
    """Trim text. Text that starts with = + - @ is written as plain text (see Master.write), never as a formula."""
    if isinstance(v, str):
        v = v.strip()
    return v


def file_stamp(path):
    import hashlib
    st = os.stat(path)
    with open(path, "rb") as fh:
        return (st.st_size, hashlib.sha1(fh.read()).hexdigest())


def required_version(wb):
    ls = wb["Lists"] if "Lists" in wb.sheetnames else None
    if ls is None:
        return None
    for c in ls[1]:
        if str(c.value or "").strip() == VERSION_LIST:
            v = ls.cell(2, c.column).value
            try:
                return int(v)
            except (TypeError, ValueError):
                return None
    return None


def version_guard(required):
    if required and required > TOOL_VERSION:
        raise DBError(f"this copy of the tool (release {TOOL_VERSION}) is older than the master requires (release {required} or later). "
                      "Nothing was written. Install the latest Dambro skills from the shared skills folder, then run again.")


def write_guard(path):
    """Refuse to write to anything that is not the live master, or to a master open in Excel."""
    full = os.path.abspath(path)
    name = os.path.basename(full)
    parts = [p.lower() for p in full.replace("\\", "/").split("/")]
    if name.startswith(("__", "~$")) or ".tmp." in name or "backups" in parts[:-1]:
        raise DBError(f"'{name}' looks like a backup or an old copy, not the live master. Nothing was written. Use Dambro_Master_Database.xlsx in the db folder.")
    folder = os.path.dirname(full)
    try:
        others = os.listdir(folder)
    except OSError:
        others = []
    locks = [o for o in others if o in ("~$" + name, "~$" + name[2:], ".~lock." + name + "#")]
    if locks:
        raise DBError(f"the master is open in Excel (lock file '{locks[0]}' is beside it). Nothing was written. Close the file in Excel on every computer, "
                      "wait for OneDrive to sync, then run again. If nobody has it open, the lock file is left over from a crash and can be deleted.")


class Master:
    def __init__(self, path):
        if not os.path.isfile(path):
            raise DBError(f"master file not found: {path}")
        self.path = path
        self.stamp = file_stamp(path)
        self.wb = load_workbook(path)
        self.required_version = required_version(self.wb)
        self.cols = {}
        self.rows = {}
        self.changes = []
        for name, expected in SHEETS.items():
            if name not in self.wb.sheetnames:
                raise DBError(f"sheet '{name}' is missing from the master. This is not the Dambro master database, or its structure was changed.")
            ws = self.wb[name]
            hdr = {str(c.value).strip(): c.column for c in ws[1] if c.value not in (None, "")}
            missing = [h for h in expected if h not in hdr]
            if missing:
                raise DBError(f"sheet '{name}' is missing the column(s) {missing}. If this master predates the current skills, run: masterdb.py upgrade MASTER --by NAME. Otherwise a column was renamed or deleted, which is not allowed.")
            self.cols[name] = hdr
            recs = []
            idc = hdr[expected[0]]
            for r in range(2, ws.max_row + 1):
                if ws.cell(r, idc).value in (None, ""):
                    continue
                rec = {"_row": r}
                for h in expected:
                    if h in FORMULAS.get(name, {}):
                        continue
                    v = ws.cell(r, hdr[h]).value
                    if isinstance(v, datetime.datetime):
                        v = v.date()
                    if isinstance(v, str):
                        v = v.strip() or None
                    rec[h] = v
                if name == "Companies":         # 12 Dec 2026: no columns of their own (see VIRTUAL)
                    rec["Also known as"] = aka_of(rec.get("Profile"))
                    rec["Merged into"] = None
                    rec["Existence"] = None          # dropped 13 Dec 2026; a verification is noted in Activity with its source
                recs.append(rec)
            self.rows[name] = recs
        self.lists = {}
        ls = self.wb["Lists"]
        for c in ls[1]:
            if c.value:
                vals = []
                for r in range(2, ls.max_row + 1):
                    v = ls.cell(r, c.column).value
                    if v not in (None, ""):
                        vals.append(str(v).strip())
                self.lists[str(c.value).strip()] = vals
        self.index()
        self.misaligned = [a["Activity ID"] for a in self.rows["Activity"] if a.get("Row check") and a["Row check"] != row_check(a)]

    def index(self):
        self.company = {c["Company ID"]: c for c in self.rows["Companies"]}
        self.contact = {c["Contact ID"]: c for c in self.rows["Contacts"]}
        self.lead = {l["Lead ID"]: l for l in self.rows["Leads"]}

    # ---- helpers
    def name_of(self, cid):
        c = self.company.get(cid)
        return c["Company name"] if c else None

    def contacts_of(self, cid):
        return sorted([c for c in self.rows["Contacts"] if c["Company ID"] == cid and not c["Merged into"]], key=lambda c: (c["Priority (1-3)"] or 99))

    def alive(self):
        return [c for c in self.rows["Companies"] if not c["Merged into"]]

    def survivor(self, cid):
        seen = set()
        while cid in self.company and self.company[cid]["Merged into"] and cid not in seen:
            seen.add(cid)
            cid = self.company[cid]["Merged into"]
        return cid

    def source_note(self, cid, text, source, by, lead=None):
        """Record where an enrichment came from, on a lead of the company (if it has one)."""
        if not source:
            return
        leads = [self.lead[lead]] if lead and lead in self.lead else sorted(self.leads_of(cid), key=lambda l: (l["Stage"] in ENDED, l["Lead ID"]))
        if leads:
            self.append("Activity", {"Date": today(), "Date exact?": "Yes", "Lead ID": leads[0]["Lead ID"], "Type": "Note", "Summary": f"Enrichment: {text} (source: {source})", "By": by})

    def leads_of(self, cid):
        return [l for l in self.rows["Leads"] if l["Company ID"] == cid]

    def allowed(self, list_name, value, field):
        if value in (None, ""):
            return
        if value not in self.lists.get(list_name, []):
            raise DBError(f"{field}: '{value}' is not allowed. Use one of {self.lists.get(list_name, [])}")

    def next_id(self, sheet):
        p, w = PREFIX[sheet]
        idh = SHEETS[sheet][0]
        mx = 0
        for r in self.rows[sheet]:
            m = re.match(rf"^{p}(\d+)$", str(r[idh]))
            if m:
                mx = max(mx, int(m.group(1)))
        return f"{p}{mx + 1:0{w}d}"

    def free_row(self, sheet):
        ws = self.wb[sheet]
        idc = self.cols[sheet][SHEETS[sheet][0]]
        used = [r["_row"] for r in self.rows[sheet]]
        r = (max(used) + 1) if used else 2
        while ws.cell(r, idc).value not in (None, ""):
            r += 1
        return r

    def remove(self, sheet, rec):
        """Clear a row (used only for a company merged into another). The row is left empty; the tool ignores empty rows."""
        ws = self.wb[sheet]
        for col in self.cols[sheet].values():
            ws.cell(rec["_row"], col).value = None
        self.changes.append({"sheet": sheet, "row": rec["_row"], "column": SHEETS[sheet][0], "old": rec[SHEETS[sheet][0]], "new": None})
        self.rows[sheet] = [r for r in self.rows[sheet] if r is not rec]
        self.index()

    def write(self, sheet, row, header, value):
        ws = self.wb[sheet]
        cell = ws.cell(row, self.cols[sheet][header])
        value = safe_text(value)
        old = cell.value
        if isinstance(old, datetime.datetime):
            old = old.date()
        cell.value = value
        if isinstance(value, str) and value[:1] in "=+-@":
            cell.data_type = "s"     # text from a message or a note, never a formula
        if header in DATE_COLS and value is not None:
            cell.number_format = "dd-mmm-yy"
        self.changes.append({"sheet": sheet, "row": row, "column": header, "old": old, "new": value})

    def append(self, sheet, values):
        """values: dict header -> value. Allocates the ID, writes the row and its lookup formulas."""
        idh = SHEETS[sheet][0]
        rec = {h: None for h in SHEETS[sheet] if h not in FORMULAS.get(sheet, {})}
        values = dict(values)
        aka = values.pop("Also known as", None) if sheet == "Companies" else None
        values.pop("Source", None)
        values.pop("Existence", None)
        if sheet == "Companies":
            rec["Merged into"] = None
            if aka:
                values["Profile"] = with_aka(values.get("Profile"), aka)
            rec["Also known as"] = aka or None
        rec.update(values)
        if sheet in PREFIX:
            rec[idh] = self.next_id(sheet)
        r = self.free_row(sheet)
        rec["_row"] = r
        ws = self.wb[sheet]
        for h, v in rec.items():
            if h == "_row" or v is None or h not in self.cols[sheet]:
                continue
            self.write(sheet, r, h, v)
        for h, f in FORMULAS.get(sheet, {}).items():
            ws.cell(r, self.cols[sheet][h]).value = f.format(r=r)
        self.rows[sheet].append(rec)
        self.index()
        return rec

    def update(self, sheet, rec, header, value):
        if rec.get(header) == value:
            return
        if sheet == "Leads" and header == "Stage" and "Stage since" in self.cols.get("Leads", {}):
            self.update(sheet, rec, "Stage since", today())     # when the lead entered its current stage
        if sheet == "Companies" and header == "Also known as":     # kept as the first sentence of the profile
            rec[header] = value or None
            self.update(sheet, rec, "Profile", with_aka(rec.get("Profile"), value))
            return
        if sheet == "Companies" and header == "Existence":
            rec[header] = value
            return
        if sheet == "Companies" and header == "Merged into":       # a merged company's row is removed; the merge is noted on the kept company's lead
            self.remove(sheet, rec)
            return
        self.write(sheet, rec["_row"], header, value)
        rec[header] = value

    # ---- saving
    def save(self, by):
        if self.misaligned:
            raise DBError(MISALIGNED_MSG.format(n=len(self.misaligned), rows=", ".join(self.misaligned[:10])))
        if self.changes:
            derive_leads(self)
            fill_row_checks(self)
            write_overview(self)
            full_width_filters(self.wb)
        if not self.changes:
            return {"saved": False, "reason": "nothing to change"}
        write_guard(self.path)
        version_guard(self.required_version)
        changed_msg = ("the master changed on disk while this run was working (someone else saved it, or OneDrive synced a newer version). "
                       "Nothing was written. Run the same command again: it reads the new file and re-checks everything.")
        if file_stamp(self.path) != self.stamp:
            raise DBError(changed_msg)
        folder = os.path.join(os.path.dirname(os.path.abspath(self.path)), "backups")
        os.makedirs(folder, exist_ok=True)
        stem = os.path.splitext(os.path.basename(self.path))[0]
        backup = f"{stem}.{datetime.datetime.now():%Y%m%d-%H%M%S}.xlsx"      # one backup per save
        shutil.copy2(self.path, os.path.join(folder, backup))
        olds = sorted(f for f in os.listdir(folder) if re.match(re.escape(stem) + r"\.\d{8}-\d{6}\.xlsx$", f))
        for f in olds[:-KEEP_BACKUPS]:                                       # keep the last KEEP_BACKUPS; upgrade and named copies are never removed
            try:
                os.remove(os.path.join(folder, f))
            except OSError:
                pass
        try:
            self.wb.calculation.fullCalcOnLoad = True
        except Exception:
            pass
        tmp = self.path + ".tmp.xlsx"
        self.wb.save(tmp)
        check = Master(tmp)  # re-open what was written
        missing = []
        final = {}
        for ch in self.changes:  # a cell changed twice in one run is checked against its last value
            final[(ch["sheet"], ch["row"], ch["column"])] = ch
        for ch in final.values():
            col = ch.get("colidx") or check.cols[ch["sheet"]][ch["column"]]
            v = check.wb[ch["sheet"]].cell(ch["row"], col).value
            nv = ch["new"]
            if isinstance(v, datetime.date):
                v = v.date() if isinstance(v, datetime.datetime) else v
            if isinstance(nv, datetime.date):
                nv = nv.date() if isinstance(nv, datetime.datetime) else nv
            if v != nv:
                missing.append(ch)
        report = check.integrity()
        if missing or report["errors"]:
            os.remove(tmp)
            raise DBError("save aborted, master left untouched. " + json.dumps({"unverified": missing[:5], "errors": report["errors"][:10]}, default=str))
        if file_stamp(self.path) != self.stamp:
            os.remove(tmp)
            raise DBError(changed_msg)
        write_guard(self.path)
        os.replace(tmp, self.path)
        self.stamp = file_stamp(self.path)
        return {"saved": True, "by": by, "backup": os.path.join("backups", backup), "cells_written": len(self.changes), "warnings": report["warnings"][:20]}

    # ---- integrity
    def integrity(self):
        E, W = [], []
        if getattr(self, "misaligned", None):
            E.append(MISALIGNED_MSG.format(n=len(self.misaligned), rows=", ".join(self.misaligned[:10])))
        for sheet in PREFIX:
            idh = SHEETS[sheet][0]
            seen = set()
            for r in self.rows[sheet]:
                if r[idh] in seen:
                    E.append(f"{sheet}: duplicate ID {r[idh]} (row {r['_row']})")
                seen.add(r[idh])
        for c in self.rows["Contacts"]:
            if c["Company ID"] not in self.company:
                E.append(f"Contacts {c['Contact ID']}: company {c['Company ID']} does not exist")
            if c["Email"] and not EMAIL_RX.match(str(c["Email"])):
                W.append(f"Contacts {c['Contact ID']}: email '{c['Email']}' looks invalid")
        pairs = {}
        for l in self.rows["Leads"]:
            if l["Company ID"] not in self.company:
                E.append(f"Leads {l['Lead ID']}: company {l['Company ID']} does not exist")
            for lst, h in (("Stage", "Stage"), ("Fit", "Fit"), ("Mandate", "Mandate")):
                if l[h] and l[h] not in self.lists.get(lst, []):
                    E.append(f"Leads {l['Lead ID']}: {h} '{l[h]}' is not in the allowed list")
            for col, _ in CHANNEL_COLS:
                if l[col] not in (None, "Yes", "No"):
                    E.append(f"Leads {l['Lead ID']}: {col} must be Yes or No (got '{l[col]}')")
            if not l["Stage"]:
                E.append(f"Leads {l['Lead ID']}: Stage is empty")
            err = stage_outcome_error(l["Stage"], l["Outcome"])
            if err:
                E.append(f"Leads {l['Lead ID']}: {err}")
            if l["Outcome"] and l["Outcome"] not in OUTCOME_STARTS:
                E.append(f"Leads {l['Lead ID']}: Outcome '{l['Outcome']}' is not one of {OUTCOME_STARTS} (put the detail in Outcome reason)")
            if not l["Fit"]:
                W.append(f"Leads {l['Lead ID']}: Fit is empty (it is filled on the next save)")
            k = (l["Company ID"], l["Mandate"])
            if str(l["Outcome"] or "").startswith("Duplicate"):
                continue
            if k in pairs:
                E.append(f"Leads {l['Lead ID']}: same company and mandate as {pairs[k]}")
            pairs[k] = l["Lead ID"]
        for a in self.rows["Activity"]:
            if a["Lead ID"] not in self.lead:
                E.append(f"Activity {a['Activity ID']}: lead {a['Lead ID']} does not exist")
            if a["Contact ID"] and a["Contact ID"] not in self.contact:
                E.append(f"Activity {a['Activity ID']}: contact {a['Contact ID']} does not exist")
            for lst, h in (("Channel", "Channel"), ("Direction", "Direction"), ("Activity type", "Type")):
                if a[h] and a[h] not in self.lists.get(lst, []):
                    E.append(f"Activity {a['Activity ID']}: {h} '{a[h]}' is not in the allowed list")
        for c in self.rows["Companies"]:
            if not c["Company name"]:
                E.append(f"Companies {c['Company ID']}: name is empty")
            if c["Existence"] and c["Existence"] not in self.lists.get("Existence", []):
                E.append(f"Companies {c['Company ID']}: Existence '{c['Existence']}' is not in the allowed list")
            if c["Type"] and c["Type"] not in self.lists.get("Company type", []):
                E.append(f"Companies {c['Company ID']}: Type '{c['Type']}' is not in the allowed list")
            if c["Merged into"]:
                if c["Merged into"] not in self.company or c["Merged into"] == c["Company ID"]:
                    E.append(f"Companies {c['Company ID']}: Merged into '{c['Merged into']}' is not a valid company")
                if self.leads_of(c["Company ID"]) or [p for p in self.rows["Contacts"] if p["Company ID"] == c["Company ID"] and not p["Merged into"]]:
                    E.append(f"Companies {c['Company ID']}: merged company still has leads or contacts")
        for p in self.rows["Contacts"]:
            if p["Merged into"] and p["Merged into"] not in self.contact:
                E.append(f"Contacts {p['Contact ID']}: Merged into '{p['Merged into']}' is not a valid contact")
        return {"errors": E, "warnings": W}


# ---------------------------------------------------------------- operations
def stage_outcome_error(stage, outcome):
    if stage == "Closed" and not (outcome or "").strip():
        return "Closed needs an Outcome (Not a fit, Declined by them, Declined by our client, No response, Do not contact, Company not found, Duplicate, Deal done) and a few words of Outcome reason"
    if stage == "Closed" and outcome == "Not now":
        return "'Not now' puts a lead On hold, not Closed"
    if stage == "On hold" and outcome != "Not now":
        return "On hold goes with the Outcome 'Not now' and a reason (e.g. 'exit not before 2028', 'client: Spain on hold')"
    if stage not in ENDED and outcome:
        return f"Outcome '{outcome}' is only for leads that are On hold or Closed"
    return None


def split_outcome(text, reason=None):
    """'Declined by them: no sale before 2030' -> ('Declined by them', 'no sale before 2030'). The kind must be one of OUTCOME_STARTS."""
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    for k in sorted(OUTCOME_STARTS, key=len, reverse=True):
        if t.lower() == k.lower():
            return k, (str(reason).strip() if reason else None)
        if t.lower().startswith(k.lower()) and t[len(k):len(k) + 1] in (":", " ", "(", ",", ";", "-"):
            rest = t[len(k):].strip(" :;,-")
            if rest.startswith("(") and rest.endswith(")"):
                rest = rest[1:-1]
            why = "; ".join(x for x in (rest, str(reason).strip() if reason else "") if x)
            return k, (why or None)
    return None, t


SUMMARY_MAX = 300


def one_line(text, what, limit=SUMMARY_MAX):
    """Short text a person scans in a cell: no line breaks, at most `limit` characters."""
    t = re.sub(r"[ \t]+", " ", str(text or "")).strip()
    if not t:
        return None
    if "\n" in t or "\r" in t:
        raise DBError(f"{what} must be one line, without line breaks")
    if len(t) > limit:
        raise DBError(f"{what} is {len(t)} characters; keep it to one line of at most {limit}")
    return t


def now_stamp():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M")


AKA_RX = re.compile(r"^Also known as: ([^\n]+?)\.(?:\s+|$)")


def aka_of(profile):
    m = AKA_RX.match(str(profile or ""))
    return m.group(1).strip() if m else None


def with_aka(profile, aka):
    """The profile with its first sentence 'Also known as: X.' set to aka (or removed)."""
    body = AKA_RX.sub("", str(profile or ""), count=1).strip()
    aka = str(aka or "").strip().rstrip(".")
    return (f"Also known as: {aka}." + (" " + body if body else "")) if aka else (body or None)


def set_profile(db, company, text, by=None):
    """The company's profile: what we have learned about it from our conversations, for every mandate. Rewritten whole each time."""
    t = str(text or "").strip()
    if not t:
        raise DBError("profile is empty")
    if len(t) > PROFILE_MAX:
        raise DBError(f"profile is {len(t)} characters; keep it under {PROFILE_MAX} (move detail that no longer matters out of it)")
    if company.get("Also known as") and not aka_of(t):
        t = with_aka(t, company["Also known as"])        # the other names stay at the start of the profile
    db.update("Companies", company, "Profile", t)
    db.update("Companies", company, "Profile as of", now_stamp())


def yes_no(v, what):
    if v in (None, ""):
        return None
    t = str(v).strip().lower()
    if t in ("yes", "y", "true", "1", "x"):
        return "Yes"
    if t in ("no", "n", "false", "0", "-"):
        return "No"
    raise DBError(f"{what} must be Yes or No (got '{v}')")


def set_lead_fields(db, lead, op, force=False):
    op = dict(op)
    for gone, use in (("lead_summary", "profile (on the company) or the activity summary"), ("milestone", "the Outcome text or the profile"), ("summary_of_lead", "profile")):
        if gone in op:
            raise DBError(f"{lead['Lead ID']}: '{gone}' no longer exists on leads (10 Dec 2026 layout). Use {use}")
    if op.get("fit"):
        op["fit"] = norm_fit(op["fit"])
    if op.get("stage") in OLD_STAGES:
        op["stage"] = OLD_STAGES[op["stage"]]
    if op.get("outcome"):
        kind, why = split_outcome(op["outcome"], op.get("reason"))
        if not kind:
            raise DBError(f"{lead['Lead ID']}: outcome must be one of {OUTCOME_STARTS} (got '{op['outcome']}'); put the detail in reason")
        op["outcome"], op["reason"] = kind, why
        if "stage" not in op:
            op["stage"] = "On hold" if kind == "Not now" else "Closed"     # Not now puts it on hold; any other outcome closes it
    elif op.get("stage") == "On hold" and lead["Outcome"] != "Not now":
        op["outcome"] = "Not now"
    if op.get("reason"):
        op["reason"] = one_line(op["reason"], f"{lead['Lead ID']}: reason", 200)
    stage = op.get("stage", lead["Stage"])
    outcome = op.get("outcome", lead["Outcome"])
    reason = op.get("reason", lead["Outcome reason"]) if "outcome" in op or "reason" in op else lead["Outcome reason"]
    db.allowed("Stage", stage, "stage")
    db.allowed("Fit", op.get("fit"), "fit")
    db.allowed("Owner", op.get("owner"), "owner")
    if "stage" in op and stage not in ENDED and "outcome" not in op:
        outcome, reason = None, None
    err = stage_outcome_error(stage, outcome)
    if err:
        raise DBError(f"{lead['Lead ID']}: {err}")
    was_ended, ends = lead["Stage"] in ENDED, stage in ENDED
    if "stage" in op and not force and not ends and not was_ended and STAGE_ORDER[stage] < STAGE_ORDER[lead["Stage"]]:
        raise DBError(f"{lead['Lead ID']}: moving back from '{lead['Stage']}' to '{stage}' needs \"force\": true")
    if "stage" in op and was_ended and not ends and not force:
        raise DBError(f"{lead['Lead ID']}: reopening a lead that is {lead['Stage']} needs \"force\": true")
    if "next_action" in op and op["next_action"]:
        na = one_line(op["next_action"], f"{lead['Lead ID']}: next_action", 160)
        if COMPUTED_ACTION.match(na):
            raise DBError(f"{lead['Lead ID']}: '{na}' looks like a step the tool works out itself; leave next_action out, or write the agreed step in other words")
        if not op.get("next_action_date") and not lead["Next action date"]:
            raise DBError(f"{lead['Lead ID']}: an agreed next action needs next_action_date (use today if it is due now)")
        op["next_action"] = na
    if ends and not was_ended:  # a lead on hold or closed has no pending step (a revisit date brings it back)
        for k in ("next_action", "next_action_date"):
            op.setdefault(k, None)
    db.update("Leads", lead, "Stage", stage)
    db.update("Leads", lead, "Outcome", outcome)
    db.update("Leads", lead, "Outcome reason", reason if outcome else None)
    for key, h in (("next_action", "Next action"), ("fit", "Fit"), ("owner", "Owner")):
        if key in op:
            db.update("Leads", lead, h, op[key] or None)
    for key, h in (("revisit_on", "Revisit on"), ("next_action_date", "Next action date")):
        if key in op:
            db.update("Leads", lead, h, to_date(op[key], key) if op[key] else None)
    for key, col in (("contacted_linkedin", "LinkedIn"), ("contacted_inmail", "InMail"), ("contacted_email", "Email")):
        if key in op:
            db.update("Leads", lead, col, yes_no(op[key], key))
    if op.get("needs_review"):
        db.append("Activity", {"Date": today(), "Date exact?": "Yes", "Lead ID": lead["Lead ID"], "Type": "Note", "Summary": "To check: " + str(op["needs_review"]), "By": op.get("by")})


# ---------------------------------------------------------------- follow-up rules
def settings(db):
    ls = db.wb["Lists"]
    cols = {str(c.value).strip(): c.column for c in ls[1] if c.value}
    vals = dict(SETTINGS)
    if "Setting" in cols and "Days" in cols:
        for r in range(2, 61):
            k, v = ls.cell(r, cols["Setting"]).value, ls.cell(r, cols["Days"]).value
            if k in vals and isinstance(v, (int, float)) and v >= 0:
                vals[k] = int(v)
    return [vals[k] for k, _ in SETTINGS]


def ordered_touches(acts):
    """Messages, calls and meetings in the order they happened. An undated entry (an old tracker summary) is placed before every
    dated one, because when it happened is unknown: it can show that they replied, but never who owes the next move."""
    touches = sorted([a for a in acts if a["Type"] in TOUCH_TYPES and a["Direction"] in ("In", "Out")], key=lambda a: a["Activity ID"])
    eff = {}
    for a in touches:
        d = a["Date"] or datetime.date(1900, 1, 1)
        eff[a["Activity ID"]] = d.date() if isinstance(d, datetime.datetime) else d
    order = lambda a: (eff[a["Activity ID"]], str(a.get("Time") or "") if a["Date"] else "", a["Activity ID"])
    touches.sort(key=order)
    return touches, eff


KEEP_BACKUPS = 30
MISALIGNED_MSG = ("Activity rows out of alignment: {n} rows fail their Row check ({rows}). Someone probably sorted or edited the Activity sheet in Excel, "
                  "so messages may sit on the wrong leads. Nothing was written. Restore the last good copy from the backups folder (newest first) "
                  "and check it with 'check' before writing again.")
ROW_CHECK_FIELDS = ("Activity ID", "Lead ID", "Date", "Direction", "Type", "Time", "Subject", "Source ID", "Thread ID")


def row_check(a):
    """A short fingerprint of an Activity row, taken across the whole row (left and right columns), so a sort or a cut-and-paste
    of part of the sheet is detected on the next run."""
    import hashlib
    parts = []
    for h in ROW_CHECK_FIELDS:
        v = a.get(h)
        parts.append(f"{v:%Y-%m-%d}" if hasattr(v, "strftime") else str(v or "").strip())
    parts.append(str(len(str(a.get("Message") or ""))))
    return hashlib.md5("|".join(parts).encode("utf-8")).hexdigest()[:8]


def fill_row_checks(db):
    if "Row check" not in db.cols.get("Activity", {}):
        return
    for a in db.rows["Activity"]:
        db.update("Activity", a, "Row check", row_check(a))


def full_width_filters(wb):
    """Every data sheet's filter covers all its columns, so sorting in Excel always moves whole rows."""
    from openpyxl.utils import get_column_letter
    for n in ("Companies", "Contacts", "Leads", "Activity"):
        if n in wb.sheetnames:
            ws = wb[n]
            ws.auto_filter.ref = f"A1:{get_column_letter(len(SHEETS[n]))}{max(ws.max_row, 2)}"


def after_parked(lead, rec):
    """A message can reopen a lead On hold or Closed only if it is dated after the day the lead was parked (Stage since).
    Older history filled in later never reopens it."""
    if lead.get("Outcome") == "No response":
        return True            # closed by the tool for lack of an answer: an answer we had not yet read always reopens it
    since = lead.get("Stage since")
    if not since or not rec.get("Date"):
        return not since
    d = rec["Date"].date() if hasattr(rec["Date"], "date") else rec["Date"]
    s0 = since.date() if hasattr(since, "date") else since
    return d > s0


def is_newest(db, lead, rec):
    """True when rec is the latest message on the lead (by date, then time), so it can reopen a closed lead.
    A message filled in later for an older date never reopens anything."""
    d = rec.get("Date")
    if not d:
        return False
    for a in db.rows["Activity"]:
        if a is rec or a["Lead ID"] != lead["Lead ID"] or a["Type"] not in TOUCH_TYPES or not a["Date"]:
            continue
        if (a["Date"], str(a.get("Time") or "")) > (d, str(rec.get("Time") or "")):
            return False
    return True


two_way = lambda a: a["Direction"] == "In" or a["Type"] in ("Call", "Meeting")    # they answered, or we spoke


def contact_name(db, a, lead):
    p = db.contact.get(a.get("Contact ID")) if a else None
    if p and p["Name"]:
        return p["Name"]
    known = [c for c in db.contacts_of(lead["Company ID"]) if c["Name"]]
    if len(known) == 1:
        return known[0]["Name"]
    return db.name_of(lead["Company ID"]) or lead["Lead ID"]


def next_step(db, l, acts, cfg):
    """The step the rules give for this lead, as (text, date). Telegraphic, so it reads in a cell.
    To contact: one message per channel, LinkedIn, then InMail, then Email, each after the gap; then 'Close: no response'.
    In conversation: they spoke last, so we reply; we wrote last, so we follow up on the same channel, up to the limit, then a decision.
    Closed: 'Revisit' on the revisit date, if there is one."""
    gap, conv_fu, answer = cfg
    plus = lambda d, n: d + datetime.timedelta(days=n) if d else None
    stage = l["Stage"]
    if stage in ENDED:
        if l["Revisit on"] and l["Outcome"] not in ("Do not contact", "Duplicate"):
            return "Revisit", l["Revisit on"]
        return None, None
    touches, eff = ordered_touches(acts)
    outs = [a for a in touches if a["Direction"] == "Out"]
    if stage == "To contact":
        used = {a["Channel"] for a in outs if a["Channel"]} | {col for col, _ in CHANNEL_COLS if l.get(col) == "Yes"}
        if not used and not outs:
            if any(a["Type"] == "Draft" for a in acts):
                return "First message: send the prepared draft", None
            return "First message: " + FOLLOWUP_CHANNELS[0], None
        last_out = max([eff[a["Activity ID"]] for a in outs] + ([l["Last contact"]] if l["Last contact"] else []), default=None)
        left = [c for c in FOLLOWUP_CHANNELS if c not in used]
        if not left:
            return "Close: no response", plus(last_out, gap)
        nxt = left[0]
        text = f"Follow-up: {nxt}"
        if nxt == "Email" and not any(p["Email"] for p in db.contacts_of(l["Company ID"])):
            text += " (no address on file)"
        return text, plus(last_out, gap)
    # In conversation
    if not touches:
        return "Reply to " + (db.name_of(l["Company ID"]) or l["Lead ID"]), None
    if not any(a["Date"] for a in touches):
        return "Check thread: no dated messages", None   # only old summaries without dates: read the conversation once
    last = touches[-1]
    if two_way(last):
        return "Reply to " + contact_name(db, last, l), plus(eff[last["Activity ID"]], answer)
    k = 0
    for a in reversed(touches):
        if two_way(a):
            break
        k += 1
    ch = last["Channel"] or "Email"
    sent = eff[last["Activity ID"]]
    when = plus(sent, gap)
    since = f"our {sent:%d/%m} message unanswered" if sent and sent.year > 1900 else "our last message unanswered"
    if k <= conv_fu:
        return f"Follow-up {k}/{conv_fu}: {ch} ({since})", when
    return f"No reply to {conv_fu} follow-ups ({since})", when


CLIENT_WORDS = re.compile(r"\b(S&M|Sweden ?& ?Martina|Deborah|Glorianna|CRTS|CR Technology|Riccardo|Claudio|Maria Bitetti|Olive Tree|Loukik|Vincent|our client|the client|client)\b", re.I)


def waiting_on(l, touches):
    """Whose move it is: Us, Them or Our client. Blank for leads On hold or Closed."""
    if l["Stage"] in ENDED:
        return None
    na = str(l["Next action"] or "")
    if na and not COMPUTED_ACTION.match(na):          # an agreed step: read it
        first = re.split(r"[;:]", na)[0]
        if CLIENT_WORDS.match(first) and re.search(r"\b(view|feedback|decision|answer|approval|go-ahead)\b", first, re.I):
            return "Our client"
        if re.search(r"\bwhen\b.*\b(ready|back|available)\b", first, re.I):
            return "Them"
        if re.match(r"^(await|wait|waiting|chase)\b", na, re.I) or re.search(r"\b(they|he|she) (will|to) ", na, re.I):
            return "Our client" if CLIENT_WORDS.search(re.split(r"[;:]", na)[0]) else "Them"
        return "Us"
    if not touches:
        return "Us"                                   # nothing sent yet
    return "Us" if two_way(touches[-1]) else "Them"   # they spoke last, or we wrote last


def short_date(d):
    if not d:
        return "date unknown"
    return d.strftime("%d %b") + ("" if d.year == today().year else d.strftime(" %Y"))


def derive_leads(db):
    """Columns the tool keeps from the history, on every save: LinkedIn / InMail / Email (Yes once we have written there),
    Reply received and Reply summary (the last time they answered, or we spoke), Next action and its date (unless an agreed step is set),
    and the automatic close when the last channel went unanswered."""
    cfg = settings(db)
    by_lead = {}
    for a in db.rows["Activity"]:
        by_lead.setdefault(a["Lead ID"], []).append(a)
    closed = []
    fill_lookups(db)
    for l in db.rows["Leads"]:
        if not l["Fit"]:                              # Fit is never blank: Not a fit only when the lead was closed as such
            db.update("Leads", l, "Fit", "Not a fit" if l["Outcome"] in ("Not a fit", "Company not found") else "Fit")
        acts = by_lead.get(l["Lead ID"], [])
        touches, eff = ordered_touches(acts)
        for col, ch in CHANNEL_COLS:
            v = "Yes" if (l.get(col) == "Yes" or any(a["Direction"] == "Out" and a["Channel"] == ch for a in touches)) else "No"
            db.update("Leads", l, col, v)
        tw = [a for a in touches if two_way(a)]
        if tw:
            last = tw[-1]
            db.update("Leads", l, "Reply received", eff[last["Activity ID"]] if last["Date"] or eff[last["Activity ID"]].year > 1900 else None)
            summ = str(last["Summary"] or "")
            if summ.startswith(UNREVIEWED):           # stored by mailsync, not judged yet: say so instead of showing raw text
                d = eff[last["Activity ID"]]
                summ = f"New reply {d:%d/%m} - not reviewed yet" if d and d.year > 1900 else "New reply - not reviewed yet"
            db.update("Leads", l, "Reply summary", summ[:SUMMARY_MAX] or None)
            if l["Stage"] == "To contact":            # they answered: it is a conversation now
                db.update("Leads", l, "Stage", "In conversation")
        else:
            db.update("Leads", l, "Reply received", None)
            db.update("Leads", l, "Reply summary", None)
        if touches:
            newest = max(eff[a["Activity ID"]] for a in touches)
            if newest.year > 1900 and (not l["Last contact"] or newest > l["Last contact"]):
                db.update("Leads", l, "Last contact", newest)
        cur = l["Next action"]
        agreed = bool(cur) and not COMPUTED_ACTION.match(cur) and l["Next action date"] and l["Stage"] not in ENDED
        if agreed and touches and two_way(touches[-1]) and eff[touches[-1]["Activity ID"]] > l["Next action date"]:
            agreed = False                            # they wrote again after the agreed date: the rules take over
        if agreed:
            db.update("Leads", l, "Waiting on", waiting_on(l, touches))
            continue
        text, when = next_step(db, l, acts, cfg)
        if text == "Close: no response" and when and when <= today():
            tried = ", ".join(c for c in FOLLOWUP_CHANNELS if l.get(c) == "Yes")
            db.update("Leads", l, "Stage", "Closed")
            db.update("Leads", l, "Outcome", "No response")
            db.update("Leads", l, "Outcome reason", f"{tried} unanswered; closed {today():%d/%m/%Y}")
            closed.append(l["Lead ID"])
            text, when = next_step(db, l, acts, cfg)
        db.update("Leads", l, "Next action", text)
        db.update("Leads", l, "Next action date", when)
        db.update("Leads", l, "Waiting on", waiting_on(l, touches))
    db.closed_no_response = closed


def write_overview(db):
    """The Overview sheet as plain values: leads by mandate and stage, written on every save so any viewer shows it."""
    if "Overview" not in db.wb.sheetnames:
        return
    from copy import copy
    ov = db.wb["Overview"]
    body = copy(db.wb["README"].cell(3, 1).font) if "README" in db.wb.sheetnames else None
    title_font = copy(db.wb["README"].cell(5, 1).font) if "README" in db.wb.sheetnames else None
    hf, hfill = copy(db.wb["Companies"].cell(1, 1).font), copy(db.wb["Companies"].cell(1, 1).fill)
    for row in ov.iter_rows():
        for c in row:
            c.value = None
    ov["A1"] = f"Dambro master database: overview as of {datetime.datetime.now():%d/%m/%Y %H:%M} (written by the tool on every save)"
    if title_font:
        ov["A1"].font = title_font
    titles = ["Leads by mandate and stage"] + STAGES + ["Total", "Fit", "Not a fit", "Replied", "Due today or earlier"]
    for k, t in enumerate(titles):
        c = ov.cell(3, 1 + k, t)
        c.font, c.fill = copy(hf), copy(hfill)
    mandates = [m for m in db.lists.get("Mandate", [])] or sorted({l["Mandate"] for l in db.rows["Leads"] if l["Mandate"]})
    t = today()
    rows = []
    for m in mandates + ["All mandates"]:
        L = [l for l in db.rows["Leads"] if m == "All mandates" or l["Mandate"] == m]
        rows.append([m] + [sum(1 for l in L if l["Stage"] == st) for st in STAGES] + [len(L), sum(1 for l in L if l["Fit"] == "Fit"), sum(1 for l in L if l["Fit"] == "Not a fit"),
                    sum(1 for l in L if l["Reply received"]), sum(1 for l in L if l["Next action date"] and l["Next action date"] <= t and l["Stage"] != "Closed")])
    for i, vals in enumerate(rows):
        for k, v in enumerate(vals):
            c = ov.cell(4 + i, 1 + k, v)
            if body:
                c.font = copy(body)
    ov.column_dimensions["A"].width = 32


def fill_lookups(db):
    """The names, countries and counts that other sheets show next to an ID, written as plain values."""
    open_n, cont_n = {}, {}
    for l in db.rows["Leads"]:
        c = db.company.get(l["Company ID"])
        db.update("Leads", l, "Company", c["Company name"] if c else "ID not found")
        db.update("Leads", l, "Country", (c["Country"] if c else None) or None)
        if l["Stage"] != "Closed":
            open_n[l["Company ID"]] = open_n.get(l["Company ID"], 0) + 1
    for p in db.rows["Contacts"]:
        c = db.company.get(p["Company ID"])
        db.update("Contacts", p, "Company", c["Company name"] if c else "ID not found")
        if not p["Merged into"]:
            cont_n[p["Company ID"]] = cont_n.get(p["Company ID"], 0) + 1
    for c in db.rows["Companies"]:
        db.update("Companies", c, "Contacts", cont_n.get(c["Company ID"], 0))
        db.update("Companies", c, "Open leads", open_n.get(c["Company ID"], 0))
    for a in db.rows["Activity"]:
        l = db.lead.get(a["Lead ID"])
        db.update("Activity", a, "Company", (db.name_of(l["Company ID"]) if l else None) or None)
        p = db.contact.get(a["Contact ID"]) if a.get("Contact ID") else None
        db.update("Activity", a, "Contact", (p["Name"] if p else None) or None)


def profile_state(db, c, acts=None):
    """fresh, due (something happened after the profile was written), missing (they have answered and there is no profile), none (nothing to describe yet)."""
    lids = {l["Lead ID"] for l in db.leads_of(c["Company ID"])}
    acts = acts if acts is not None else [a for a in db.rows["Activity"] if a["Lead ID"] in lids]
    tw = [a for a in acts if a["Type"] in TOUCH_TYPES and two_way(a)]
    if not with_aka(c.get("Profile"), None):
        return "missing" if tw else "none"
    asof = str(c.get("Profile as of") or "")
    newest = max([f"{a['Date']:%Y-%m-%d} {str(a.get('Time') or '00:00')[:5]}" for a in tw if a["Date"]] or [""])
    return "due" if newest and newest > asof[:16] else "fresh"


def profiles_due(db, mandate=None, owner=None, limit=0):
    """Companies whose profile must be written or brought up to date, with only what happened since the last profile."""
    res = []
    by_lead = {}
    for a in db.rows["Activity"]:
        by_lead.setdefault(a["Lead ID"], []).append(a)
    for c in db.alive():
        leads = db.leads_of(c["Company ID"])
        if (mandate and not any(l["Mandate"] == mandate for l in leads)) or (owner and not any(l["Owner"] == owner for l in leads)):
            continue
        acts = [a for l in leads for a in by_lead.get(l["Lead ID"], [])]
        st = profile_state(db, c, acts)
        if st not in ("due", "missing"):
            continue
        asof = str(c.get("Profile as of") or "")
        new = sorted([a for a in acts if a["Type"] in TOUCH_TYPES | {"Note"} and (st == "missing" or f"{a['Date']} {a.get('Time') or '00:00'}"[:16] > asof[:16])],
                     key=lambda a: (a["Date"] or datetime.date(1900, 1, 1), str(a.get("Time") or ""), a["Activity ID"]))
        res.append({"company_id": c["Company ID"], "company": c["Company name"], "state": st, "profile": c.get("Profile"), "profile_as_of": asof or None,
                    "leads": [{"lead": l["Lead ID"], "mandate": l["Mandate"], "stage": l["Stage"], "fit": l["Fit"], "outcome": l["Outcome"]} for l in leads],
                    "new_since_profile": [{"id": a["Activity ID"], "lead": a["Lead ID"], "date": a["Date"], "time": a.get("Time"), "channel": a["Channel"], "direction": a["Direction"],
                                           "type": a["Type"], "summary": a["Summary"], "text": (a.get("Message") or "")[:3000] or None} for a in new]})
    res.sort(key=lambda r: (r["state"] != "due", r["company"]))
    return {"companies": len(res), "how_to_use": "For each company, write the new profile from 'profile' plus 'new_since_profile' only (never re-read the whole history), "
            "then save it with set-company {\"profile\": ...}. Keep the profile's sections; move what no longer matters out of it.",
            "due": res[:limit] if limit else res}


def auto_summary(text):
    """The summary sync-thread writes from a message's text when nobody gave one."""
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    return t[:180] + ("…" if len(t) > 180 else "") if t else ""


def op_review(db, op):
    """Write the one-line summary of a stored message. Meant for replies stored by mailsync ([not reviewed]): it replaces only
    a summary the tool wrote (the marker, the message's own opening, or a stock placeholder), never one a person wrote,
    unless "force": true. The lead's Reply summary follows on save."""
    a = next((x for x in db.rows["Activity"] if x["Activity ID"] == op.get("activity")), None)
    if not a:
        raise DBError(f"review: activity '{op.get('activity')}' does not exist")
    new = one_line(op.get("summary"), "review: summary")
    if not new or new.startswith(UNREVIEWED.strip()):
        raise DBError("review: summary is required: one line saying what the message says or asks")
    cur = str(a["Summary"] or "").strip()
    written_by_tool = (not cur or cur.startswith(UNREVIEWED.strip()) or cur == auto_summary(a.get("Message"))
                       or is_generic_summary(cur, strict=True))
    if not written_by_tool and not op.get("force"):
        raise DBError(f"review: {a['Activity ID']} already has a summary someone wrote ('{cur[:80]}'); give \"force\": true only if the user asked to replace it")
    db.update("Activity", a, "Summary", new)
    return {"activity": a["Activity ID"], "lead": a["Lead ID"], "summary_before": cur or None, "summary": new}


def unreviewed(db, mandate=None, owner=None, limit=0, person=None):
    """Leads with replies stored by mailsync and not judged yet ([not reviewed]), with what is needed to judge them:
    the new messages in full, the few before them, the current profile and the lead's position. The mailbox is not read.
    person: the leads this person owns plus those with unreviewed replies that came through their mailbox (By)."""
    by_lead = {}
    for a in db.rows["Activity"]:
        by_lead.setdefault(a["Lead ID"], []).append(a)
    order = lambda a: (a["Date"] or datetime.date(1900, 1, 1), str(a.get("Time") or ""), a["Activity ID"])
    res = []
    for lid, acts in by_lead.items():
        l = db.lead.get(lid)
        if not l or (mandate and l["Mandate"] != mandate) or (owner and l["Owner"] != owner):
            continue
        acts = sorted(acts, key=order)
        marked = [i for i, a in enumerate(acts) if str(a["Summary"] or "").startswith(UNREVIEWED.strip())]
        if not marked:
            continue
        if person and l["Owner"] != person and not any(acts[i].get("By") == person for i in marked):
            continue
        first = marked[0]
        c = db.company[l["Company ID"]]
        view = lambda a, n: {"id": a["Activity ID"], "date": a["Date"], "time": a.get("Time"), "direction": a["Direction"], "channel": a["Channel"],
                             "type": a["Type"], "contact": (db.contact.get(a.get("Contact ID")) or {}).get("Name"), "subject": a.get("Subject"),
                             "summary": a["Summary"], "text": (a.get("Message") or "")[:n] or None}
        res.append({"lead": lid, "company": c["Company name"], "company_id": c["Company ID"], "mandate": l["Mandate"], "owner": l["Owner"],
                    "stage": l["Stage"], "outcome": l["Outcome"], "next_action": l["Next action"], "next_action_date": l["Next action date"],
                    "came_through": sorted({acts[i].get("By") for i in marked if acts[i].get("By")}), "profile": c.get("Profile"), "profile_as_of": c.get("Profile as of"), "profile_state": profile_state(db, c, acts),
                    "before": [view(a, 600) for a in acts[max(0, first - 3):first]],
                    "new": [dict(view(a, 4000), needs_summary=i in marked) for i, a in enumerate(acts) if i >= first],
                    "latest": str(acts[marked[-1]]["Date"])})
    res.sort(key=lambda r: r["latest"], reverse=True)
    return {"leads": len(res), "how_to_use": "For each lead: read 'new' (with 'before' and the profile for context). For every message with "
            "needs_summary, apply review {activity, summary}: one line on what it says or asks. In the same apply, judge the newest reply "
            "(set-lead: outcome, reason, revisit_on, or next_action and next_action_date) and give the profile with set-company when "
            "the messages teach something about the company. Never open the mailbox for these.",
            "to_review": res[:limit] if limit else res}


def todo(db, mandate=None, on=None, limit=0, owner=None):
    """The day's list, read from Next action and its date."""
    on = on or today()
    groups = {"reply": [], "follow_up": [], "due": [], "decide": [], "first_contact": []}
    waiting = undecided = 0
    for l in db.rows["Leads"]:
        if (mandate and l["Mandate"] != mandate) or (owner and l["Owner"] != owner):
            continue
        d, due = l["Next action"] or "", l["Next action date"]
        if not d:
            continue
        is_due = bool(due and due <= on)
        key = None
        if d.startswith("Reply to"):
            key = "reply"
        elif d.startswith("Follow-up"):
            key = "follow_up" if is_due else None
        elif d.startswith(("No reply to", "Close: no response")):
            key = "decide" if is_due else None
        elif d.startswith("First message"):
            if l["Fit"] != "Fit":            # Fit is the approval for outreach; undecided leads wait for a person
                undecided += 1
                continue
            key = "first_contact"
        elif d == "Revisit" or not COMPUTED_ACTION.match(d):
            key = "due" if is_due else None
        if key:
            v = lead_view(db, l)
            if key == "follow_up":
                v["follow_up_kind"] = "conversation" if l["Stage"] == "In conversation" else "cold"
            groups[key].append(v)
        else:
            waiting += 1
    for k in groups:
        groups[k].sort(key=lambda v: str(v["next_action_date"] or "9999"))
    res = {"on": on, "mandate": mandate or "(all)", "owner": owner or "(all)", "counts": {k: len(v) for k, v in groups.items()}, "not_due_yet": waiting, "never_contacted_fit_undecided": undecided,
           "how_to_read": "reply: they spoke last and we owe an answer. follow_up: no answer and the next message is due; cold = they never answered "
                          "(next channel in the order LinkedIn, InMail, Email), conversation = they answered before (write it from the thread, same channel). "
                          "due: an agreed step, or a revisit date, has arrived. decide: all channels or both conversation follow-ups unanswered. "
                          "first_contact: never contacted and Fit = Fit (approved); never-contacted leads with no Fit are only counted."}
    res.update({k: (v[:limit] if limit else v) for k, v in groups.items()})
    return res


def op_add_contact(db, op, refs):
    cid = op.get("company")
    if cid not in db.company or db.company[cid]["Merged into"]:
        raise DBError(f"add-contact: company '{cid}' does not exist or was merged")
    name, email = (op.get("name") or "").strip() or None, (op.get("email") or "").strip() or None
    ctype = op.get("type") or "Person"
    db.allowed("Contact type", ctype, "type")
    if not name and not email:
        raise DBError("add-contact: give a name or an email")
    if email and not EMAIL_RX.match(email):
        raise DBError(f"add-contact: '{email}' is not an email address")
    if ctype == "General mailbox" and not name:
        name = "General mailbox"
    existing = None
    for c in db.contacts_of(cid):
        if email and c["Email"] and c["Email"].lower() == email.lower():
            existing = c
        elif name and c["Name"] and norm_name(c["Name"]) == norm_name(name) and ctype == "Person":
            existing = c
    if existing:
        for key, h in (("name", "Name"), ("role", "Role"), ("email", "Email"), ("linkedin", "LinkedIn URL")):
            v = {"name": name, "email": email}.get(key, op.get(key))
            if v and not existing[h]:
                db.update("Contacts", existing, h, v)
        rec = existing
    else:
        prio = op.get("priority") or (max([c["Priority (1-3)"] or 0 for c in db.contacts_of(cid)] + [0]) + 1)
        rec = db.append("Contacts", {"Company ID": cid, "Name": name, "Role": op.get("role"), "Email": email, "LinkedIn URL": op.get("linkedin"), "Type": ctype, "Priority (1-3)": prio, "Status": "Not contacted"})
    if op.get("ref"):
        refs[op["ref"]] = rec["Contact ID"]
    if op.get("source"):
        db.source_note(cid, f"contact {rec['Contact ID']} {name or email}", op["source"], op.get("by") or "", op.get("lead"))
    return {"contact": rec["Contact ID"], "existing": bool(existing)}


def op_update_contact(db, op):
    p = db.contact.get(op.get("contact"))
    if not p or p["Merged into"]:
        raise DBError(f"update-contact: contact '{op.get('contact')}' does not exist or was merged")
    if op.get("email") and not EMAIL_RX.match(op["email"].strip()):
        raise DBError(f"update-contact: '{op['email']}' is not an email address")
    if "type" in op:
        db.allowed("Contact type", op["type"], "type")
    changed, kept = [], {}
    for key, h in (("name", "Name"), ("role", "Role"), ("email", "Email"), ("linkedin", "LinkedIn URL"), ("type", "Type"), ("priority", "Priority (1-3)")):
        if key not in op or op[key] in (None, ""):
            continue
        v = op[key].strip() if isinstance(op[key], str) else op[key]
        if p[h] in (None, "") or op.get("overwrite") or key == "priority":
            if p[h] != v:
                db.update("Contacts", p, h, v)
                changed.append(h)
        elif str(p[h]).strip().lower() != str(v).lower():
            kept[h] = {"existing": p[h], "offered": v}
    if op.get("source") and changed:
        db.source_note(p["Company ID"], f"contact {p['Contact ID']} {', '.join(changed)}", op["source"], op.get("by") or "", op.get("lead"))
    return {"contact": p["Contact ID"], "changed": changed, "kept_existing": kept}


def merge_contacts(db, keep, dup):
    for h in ("Name", "Role", "Email", "LinkedIn URL"):
        if dup[h] and not keep[h]:
            db.update("Contacts", keep, h, dup[h])
    via = sorted({v.strip() for c in (keep, dup) for v in (c["Contacted via"] or "").split(",") if v.strip()})
    db.update("Contacts", keep, "Contacted via", ", ".join(via) or None)
    rank = {None: 0, "Not contacted": 0, "Contacted": 1, "Replied": 2}
    if rank.get(dup["Status"], 0) > rank.get(keep["Status"], 0):
        db.update("Contacts", keep, "Status", dup["Status"])
    for a in db.rows["Activity"]:
        if a["Contact ID"] == dup["Contact ID"]:
            db.update("Activity", a, "Contact ID", keep["Contact ID"])
    db.update("Contacts", dup, "Merged into", keep["Contact ID"])


def op_merge_contact(db, op):
    keep, dup = db.contact.get(op.get("keep")), db.contact.get(op.get("merge"))
    if not keep or not dup or keep is dup or keep["Merged into"] or dup["Merged into"]:
        raise DBError("merge-contact: give two different existing contacts as keep and merge")
    if keep["Company ID"] != dup["Company ID"]:
        raise DBError(f"merge-contact: {keep['Contact ID']} and {dup['Contact ID']} belong to different companies. Merge the companies first if they are the same company.")
    merge_contacts(db, keep, dup)
    return {"kept": keep["Contact ID"], "merged": dup["Contact ID"]}


def op_merge_company(db, op, by):
    keep, dup = db.company.get(op.get("keep")), db.company.get(op.get("merge"))
    if not keep or not dup or keep is dup or keep["Merged into"] or dup["Merged into"]:
        raise DBError("merge-company: give two different existing companies as keep and merge")
    report = {"kept": keep["Company ID"], "merged": dup["Company ID"], "contacts_moved": [], "contacts_merged": [], "leads_moved": [], "leads_closed_as_duplicate": []}
    for h in ("Country", "Website", "Domain", "Type", "Category", "LinkedIn page"):
        if dup[h] and not keep[h]:
            db.update("Companies", keep, h, dup[h])
    if dup["Existence"] == "Verified" and keep["Existence"] != "Verified":
        db.update("Companies", keep, "Existence", "Verified")
    names = [n for n in [keep["Also known as"], dup["Company name"], dup["Also known as"]] if n]
    aka = []
    for n in "; ".join(names).split(";"):
        n = n.strip()
        if n and norm_name(n) != norm_name(keep["Company name"]) and norm_name(n) not in [norm_name(x) for x in aka]:
            aka.append(n)
    db.update("Companies", keep, "Also known as", "; ".join(aka) or None)
    for p in [p for p in db.rows["Contacts"] if p["Company ID"] == dup["Company ID"] and not p["Merged into"]]:
        twin = None
        for q in db.contacts_of(keep["Company ID"]):
            if (p["Email"] and q["Email"] and p["Email"].lower() == q["Email"].lower()) or (p["Name"] and q["Name"] and p["Type"] == "Person" and norm_name(p["Name"]) == norm_name(q["Name"])):
                twin = q
        db.update("Contacts", p, "Company ID", keep["Company ID"])
        if twin:
            merge_contacts(db, twin, p)
            report["contacts_merged"].append(f"{p['Contact ID']} into {twin['Contact ID']}")
        else:
            db.update("Contacts", p, "Priority (1-3)", max([c["Priority (1-3)"] or 0 for c in db.contacts_of(keep["Company ID"]) if c is not p] + [0]) + 1)
            report["contacts_moved"].append(p["Contact ID"])
    for l in list(db.leads_of(dup["Company ID"])):
        rival = [k for k in db.leads_of(keep["Company ID"]) if k["Mandate"] == l["Mandate"] and not str(k["Outcome"] or "").startswith("Duplicate")]
        db.update("Leads", l, "Company ID", keep["Company ID"])
        if not rival or str(l["Outcome"] or "").startswith("Duplicate"):
            report["leads_moved"].append(l["Lead ID"])
            continue
        a, b = rival[0], l
        winner, loser = (a, b) if STAGE_ORDER[a["Stage"]] >= STAGE_ORDER[b["Stage"]] else (b, a)
        for act in db.rows["Activity"]:
            if act["Lead ID"] == loser["Lead ID"]:
                db.update("Activity", act, "Lead ID", winner["Lead ID"])
        if loser["Last contact"] and (not winner["Last contact"] or loser["Last contact"] > winner["Last contact"]):
            db.update("Leads", winner, "Last contact", loser["Last contact"])
        for h in ("Fit", "Revisit on") + tuple(col for col, _ in CHANNEL_COLS):
            if loser[h] and not winner[h] and winner["Stage"] not in ENDED:
                db.update("Leads", winner, h, loser[h])
        for col, _ in CHANNEL_COLS:
            if loser[col] == "Yes":
                db.update("Leads", winner, col, "Yes")
        for h, v in (("Stage", "Closed"), ("Outcome", "Duplicate"), ("Outcome reason", f"merged into {winner['Lead ID']}"), ("Next action", None), ("Next action date", None)):
            db.update("Leads", loser, h, v)
        report["leads_closed_as_duplicate"].append(f"{loser['Lead ID']} (kept {winner['Lead ID']}, stage {winner['Stage']})")
    if dup.get("Profile"):
        joined = (keep.get("Profile") + "\n\n" if keep.get("Profile") else "") + f"(From merged {dup['Company ID']}) " + dup["Profile"]
        db.update("Companies", keep, "Profile", joined[:PROFILE_MAX])
        db.update("Companies", keep, "Profile as of", max(str(keep.get("Profile as of") or ""), str(dup.get("Profile as of") or "")) or None)
    db.update("Companies", dup, "Merged into", keep["Company ID"])
    db.index()
    refresh_shared(db)
    db.source_note(keep["Company ID"], f"company {dup['Company ID']} ({dup['Company name']}) merged into {keep['Company ID']}", op.get("reason") or "duplicate confirmed by " + by, by)
    return report


def op_log(db, op, refs, by):
    lead = db.lead.get(op.get("lead"))
    if not lead:
        raise DBError(f"log: lead '{op.get('lead')}' does not exist")
    pid = op.get("contact")
    if isinstance(pid, str) and pid.startswith("@"):
        if pid[1:] not in refs:
            raise DBError(f"log: contact reference '{pid}' was not created earlier in this batch")
        pid = refs[pid[1:]]
    contact = None
    if pid:
        contact = db.contact.get(pid)
        if not contact:
            raise DBError(f"log: contact '{pid}' does not exist")
        if contact["Company ID"] != lead["Company ID"]:
            raise DBError(f"log: contact {pid} belongs to {contact['Company ID']}, but lead {lead['Lead ID']} is for {lead['Company ID']}")
    typ, ch, direction = op.get("type"), op.get("channel"), op.get("direction")
    db.allowed("Activity type", typ, "type")
    db.allowed("Channel", ch, "channel")
    db.allowed("Direction", direction, "direction")
    if not typ:
        raise DBError("log: type is required")
    summary = (op.get("summary") or "").strip()
    if not summary:
        raise DBError("log: summary is required")
    if typ in ("Reply", "Call", "Meeting") and not op.get("profile") and not op.get("profile_unchanged"):
        raise DBError(f"log: a {typ} can teach us something about the company, so give profile too (the company profile rewritten with what is new), "
                      "or \"profile_unchanged\": true when it adds nothing (a thank-you, a date confirmed)")
    d = to_date(op.get("date")) if op.get("date") else None
    if typ in TOUCH_TYPES:
        if not ch or not direction:
            raise DBError(f"log: a {typ} needs a channel and a direction")
        if not d:
            raise DBError(f"log: a {typ} needs a date")
    if d and d > today() + datetime.timedelta(days=1) and typ != "Reminder":
        raise DBError(f"log: date {d} is in the future")
    force = bool(op.get("force"))
    if typ in TOUCH_TYPES and direction == "Out" and not force:
        if any(str(l["Outcome"] or "").startswith("Do not contact") for l in db.leads_of(lead["Company ID"])):
            raise DBError(f"log: company {lead['Company ID']} is marked Do not contact")
    exact = "No" if op.get("date_approximate") else ("Yes" if d else None)
    sid = str(op.get("source_id")).strip() if op.get("source_id") else None
    if sid and any(a.get("Source ID") == sid for a in db.rows["Activity"]):
        return {"activity": None, "lead": lead["Lead ID"], "stage": lead["Stage"], "skipped": f"message {sid} is already recorded"}
    rec = db.append("Activity", {"Date": d, "Date exact?": exact, "Lead ID": lead["Lead ID"], "Contact ID": pid, "Channel": ch, "Direction": direction, "Type": typ, "Summary": summary, "By": op.get("by") or by,
                                 "Time": op.get("time"), "Subject": op.get("subject"), "Message": clean_message(op.get("message")), "Source ID": sid, "Thread ID": op.get("thread_id")})
    # automatic consequences
    upd = {k: op[k] for k in ("stage", "outcome", "reason", "revisit_on", "next_action", "next_action_date", "fit", "owner", "needs_review", "lead_summary", "milestone",
                              "contacted_linkedin", "contacted_inmail", "contacted_email") if k in op}
    if typ in TOUCH_TYPES and "next_action" not in upd and lead["Next action date"] and not COMPUTED_ACTION.match(lead["Next action"] or ""):
        upd["next_action"], upd["next_action_date"] = None, None      # something happened: the agreed step is done or replaced, unless a new one is given
    if "stage" not in upd and "outcome" not in upd and typ in TOUCH_TYPES:
        talked = typ in ("Reply", "Call", "Meeting") or direction == "In"
        if lead["Stage"] == "To contact" and talked:
            upd["stage"] = "In conversation"
        elif lead["Stage"] in ENDED and is_newest(db, lead, rec) and after_parked(lead, rec):    # a new message on a parked lead reopens it
            ever = talked or any(two_way(a) for a in db.rows["Activity"] if a["Lead ID"] == lead["Lead ID"] and a["Type"] in TOUCH_TYPES)
            upd["stage"] = "In conversation" if ever else "To contact"
            force = True
    if upd:
        set_lead_fields(db, lead, upd, force)
    if op.get("profile"):
        set_profile(db, db.company[lead["Company ID"]], op["profile"])
    if typ in TOUCH_TYPES and d and (not lead["Last contact"] or d > lead["Last contact"]):
        db.update("Leads", lead, "Last contact", d)
    if contact and typ in TOUCH_TYPES:
        if direction == "Out":
            via = [v.strip() for v in (contact["Contacted via"] or "").split(",") if v.strip()]
            if ch not in via:
                db.update("Contacts", contact, "Contacted via", ", ".join(sorted(via + [ch])))
            if contact["Status"] in (None, "Not contacted"):
                db.update("Contacts", contact, "Status", "Contacted")
        elif contact["Status"] != "Replied":
            db.update("Contacts", contact, "Status", "Replied")
    return {"activity": rec["Activity ID"], "lead": lead["Lead ID"], "stage": lead["Stage"]}


def op_set_company(db, op):
    c = db.company.get(op.get("company"))
    if not c or c["Merged into"]:
        raise DBError(f"set-company: company '{op.get('company')}' does not exist or was merged")
    if "existence" in op:
        db.allowed("Existence", op["existence"], "existence")
        db.update("Companies", c, "Existence", op["existence"])
    if "aka" in op:
        db.update("Companies", c, "Also known as", op["aka"] or None)
    if "type" in op:
        db.allowed("Company type", op["type"], "type")
        db.update("Companies", c, "Type", op["type"] or None)
    if "category" in op:
        db.update("Companies", c, "Category", op["category"] or None)
    if "linkedin" in op:
        db.update("Companies", c, "LinkedIn page", op["linkedin"] or None)
    if "profile" in op:
        set_profile(db, c, op["profile"])
    if op.get("source"):
        db.source_note(c["Company ID"], "company details " + ", ".join(k for k in ("existence", "aka", "type", "category", "linkedin", "country", "website") if k in op), op["source"], op.get("by") or "", op.get("lead"))
    if "country" in op:
        db.update("Companies", c, "Country", clean_country(op["country"])[0])
    if "website" in op:
        w, d, warn = clean_website(op["website"])
        if warn:
            raise DBError("set-company: " + warn)
        db.update("Companies", c, "Website", w)
        db.update("Companies", c, "Domain", d)
        refresh_shared(db)
    return {"company": c["Company ID"]}


def refresh_shared(db):
    by = {}
    for c in db.alive():
        if c["Domain"] and c["Domain"] not in IGNORED_DOMAINS:
            by.setdefault(c["Domain"], []).append(c["Company ID"])
    for c in db.rows["Companies"]:
        others = [x for x in by.get(c["Domain"], []) if x != c["Company ID"]] if (c["Domain"] and not c["Merged into"]) else []
        v = ", ".join(others) or None
        if (c["Shares website with"] or None) != v:
            db.update("Companies", c, "Shares website with", v)


MAX_TEXT = 30000
QUOTE_RX = re.compile(r"^\s*(On .{4,200}wrote:|Il giorno .{4,200}ha scritto:|Am .{4,200}schrieb .{0,80}:|Le .{4,200}a écrit\s*:|El .{4,200}escribió:|-{2,}\s*Original Message\s*-{2,}|-{2,}\s*Messaggio originale\s*-{2,}|_{5,}|From:\s.+|Da:\s.+|De:\s.+|Von:\s.+)\s*$", re.I)


def clean_message(text):
    """Keep only what the sender wrote: drop quoted earlier messages, which are stored as their own rows."""
    if not text:
        return None
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(text))     # characters Excel cannot store
    lines = str(text).replace("\r\n", "\n").replace("\r", "\n").split("\n")
    out = []
    for i, ln in enumerate(lines):
        if QUOTE_RX.match(ln) and i > 0:
            break
        out.append(ln)
    while out and not out[-1].strip():
        out.pop()
    while out and out[-1].lstrip().startswith(">"):
        out.pop()
    t = "\n".join(out).strip()
    t = re.sub(r"\n{3,}", "\n\n", t)
    if len(t) > MAX_TEXT:
        t = t[:MAX_TEXT] + "\n[truncated: the full message is in the source]"
    return t or None


def norm_text(t):
    return re.sub(r"\W+", " ", str(t or "").lower()).strip()[:200]


def fingerprint(lead, direction, d, text):
    import hashlib
    return "fp:" + hashlib.sha1(f"{lead}|{direction}|{d}|{norm_text(text)}".encode()).hexdigest()[:16]


def parse_stamp(raw, what):
    m = re.fullmatch(r"(\d{4}-\d{2}-\d{2})(?:[ T](\d{1,2}:\d{2}))?", str(raw or "").strip())
    if not m:
        raise DBError(f"mark-checked: {what} must be 'YYYY-MM-DD HH:MM' (local time of the run)")
    d = to_date(m.group(1), what)
    if d > today() + datetime.timedelta(days=1):
        raise DBError(f"mark-checked: {what} is in the future")
    return m.group(1) + (" " + m.group(2).zfill(5) if m.group(2) else " 00:00")


def op_mark_checked(db, op, by):
    """Record how far an inbox has been read.
    First pass (whole inbox, newest to oldest, possibly over several runs):
      mode "Backfill in progress": up_to = the moment the first pass started (kept from the first run), reached = the date of
      the oldest conversation fully processed so far; the next run continues below it.
      mode "Backfill": the first pass reached the bottom; the marker stays at the moment the first pass started.
    Later runs: mode "Update", up_to = the moment this run started. Updates need a finished first pass."""
    inbox, account = op.get("inbox"), (op.get("account") or "").strip()
    if inbox not in INBOXES:
        raise DBError(f"mark-checked: inbox must be one of {INBOXES}")
    if not account:
        raise DBError("mark-checked: account is required (whose LinkedIn, or which mailbox address)")
    mode = op.get("mode") or "Update"
    if mode not in SYNC_MODES:
        raise DBError(f"mark-checked: mode must be one of {list(SYNC_MODES)}")
    row = next((r for r in db.rows["Sync log"] if r["Inbox"] == inbox and str(r["Account"]).lower() == account.lower()), None)
    cur_mode = row["Mode"] if row else None
    force = bool(op.get("force"))
    reached = to_date(op["reached"], "reached") if op.get("reached") else None
    if reached and reached > today():
        raise DBError("mark-checked: reached is in the future")
    if mode == "Backfill in progress":
        if cur_mode in ("Backfill", "Update") and not force:
            raise DBError(f"mark-checked: the first pass of {inbox} for {account} is already finished; use mode Update")
        if not reached:
            raise DBError("mark-checked: a first pass in progress needs reached: the date of the oldest conversation fully processed so far")
        top = row["Checked up to"] if cur_mode == "Backfill in progress" and row["Checked up to"] else parse_stamp(op.get("up_to"), "up_to")
        old = row.get("Backfill reached") if cur_mode == "Backfill in progress" else None
        if old and reached > old and not force:
            raise DBError(f"mark-checked: the first pass already reached {old}; reached can only move further back")
    elif mode == "Update only":
        if cur_mode in ("Backfill", "Update", "Update only") and not force:
            raise DBError(f"mark-checked: {inbox} for {account} is already ready for updates")
        top = parse_stamp(op.get("up_to"), "up_to")
        reached = None
    elif mode == "Backfill":
        if cur_mode in ("Backfill", "Update") and not force:
            raise DBError(f"mark-checked: the first pass of {inbox} for {account} is already finished; use mode Update")
        top = row["Checked up to"] if cur_mode == "Backfill in progress" and row["Checked up to"] else parse_stamp(op.get("up_to"), "up_to")
        reached = reached or (row.get("Backfill reached") if row else None)
    else:
        if cur_mode not in ("Backfill", "Update", "Update only"):
            raise DBError(f"mark-checked: {inbox} for {account} has no finished first pass "
                          f"({'in progress, reached ' + str(row.get('Backfill reached')) if cur_mode else 'not started'}); finish it before updates")
        top = parse_stamp(op.get("up_to"), "up_to")
        if str(row["Checked up to"]) > top and not force:
            raise DBError(f"mark-checked: {inbox} for {account} is already checked up to {row['Checked up to']}; moving it back needs \"force\": true")
        reached = row.get("Backfill reached")
    vals = {"Inbox": inbox, "Account": account, "Checked up to": top, "Mode": mode, "By": op.get("by") or by, "Updated on": today(),
            "Notes": (op.get("notes") or "").strip() or (row["Notes"] if row else None), "Backfill reached": reached}
    if row:
        for h, v in vals.items():
            db.update("Sync log", row, h, v)
    else:
        db.append("Sync log", vals)
    return {"inbox": inbox, "account": account, "mode": mode, "checked_up_to": top, "backfill_reached": reached}


def earliest_outreach(db):
    ds = [a["Date"] for a in db.rows["Activity"] if a["Direction"] == "Out" and a["Type"] in ("Message", "Follow-up") and a["Date"]]
    return min(ds) if ds else None


def last_checked(db, account=None):
    rows = [r for r in db.rows["Sync log"] if not account or str(r["Account"]).lower() == account.lower()]
    first = earliest_outreach(db)
    out = []
    for r in rows:
        item = {"inbox": r["Inbox"], "account": r["Account"], "mode": r["Mode"], "checked_up_to": r["Checked up to"],
                "backfill_reached": r.get("Backfill reached"), "by": r["By"], "updated_on": r["Updated on"], "notes": r["Notes"]}
        if r["Mode"] == "Backfill in progress":
            item["status"] = "first pass in progress"
            item["next"] = (f"ASK THE USER first: continue reading this inbox's history (older than {r.get('Backfill reached')}, back to {first}), "
                            f"or only update from now on (mark-checked mode 'Update only', up_to = the moment to start from). "
                            f"Messages that arrived after {r['Checked up to']} are read by the first update")
        elif r["Checked up to"]:
            start = (to_date(str(r["Checked up to"])[:10], "Checked up to") - datetime.timedelta(days=1)).isoformat()
            item["status"] = "ready for updates" + (" (history of this inbox not read: the user chose update only)" if r["Mode"] == "Update only" else "")
            item["read_from"] = start
            item["next"] = f"update: read every conversation with activity on or after {start}"
        out.append(item)
    return {"inboxes": out, "earliest_outreach": first,
            "how_to_read": "An inbox that is not listed has not been started, and one in progress has not finished its first pass: before reading it, "
                           "ASK THE USER whether to build its history (the first pass reads the whole inbox, newest to oldest, "
                           f"back to the earliest outreach in the database, {first}) or to update only from now (mark-checked mode 'Update only'). "
                           "Updates read from read_from (one day of overlap: re-reading is safe). In either case, never re-read a conversation "
                           "whose last message is not newer than the last message stored for that lead (sync-scope shows it)."}


GENERIC_SUMMARY = re.compile(r"^(contacted|linkedin outreach|email outreach|outreach recorded|email sent|linkedin message|linkedin connection|connection request|"
                             r"follow-up sent|message sent|replied|reply received|inmail)\b", re.I)


def is_generic_summary(text, strict=False):
    """A placeholder summary that says only that something was sent or received (written by an import or a tracker), not what.
    strict: only an empty summary or one of the stock phrases; a short summary someone wrote ("Enrico sent the NDA") is kept."""
    t = str(text or "").strip()
    if strict:
        return not t or bool(GENERIC_SUMMARY.fullmatch(t.rstrip(".")) or re.fullmatch(r"(?i)e-?mail( (in|out|sent|received))?", t))
    return not t or bool(GENERIC_SUMMARY.match(t)) or len(t.split()) <= 5


def placeholder_fits(a, x, channel, first_in):
    """Whether a stored row without text can be the record of message x.
    Same direction and channel. An exact date must agree within 7 days. An estimated date may be up to 21 days late (the message came
    earlier than the estimate) but at most 7 days early, so a later, different message never fills it. An outgoing row recorded before
    the first reply in the conversation is an opener: a message sent after that reply cannot fill it (LinkedIn may show the
    opening note with the same time as the reply, so a tie is allowed)."""
    if a["Direction"] != x["dir"]:
        return False
    fam = lambda c: "LinkedIn" if c in ("LinkedIn", "InMail") else c       # a Sales Navigator thread may have been recorded either way
    if a["Channel"] and channel and fam(a["Channel"]) != fam(channel):
        return False
    if a["Date"] is None:
        return True
    delta = (x["date"] - a["Date"]).days
    if a.get("Date exact?") == "No":
        if not -21 <= delta <= 7:
            return False
    elif abs(delta) > 7:
        return False
    if x["dir"] == "Out" and first_in and a["Date"] < first_in[0] and (x["date"], x["time"] or "") > first_in:
        return False
    if a.get("Time") and x["time"] and (delta != 0 or abs(minutes(a["Time"]) - minutes(x["time"])) > 15):
        return False          # a row with a recorded time is precise: only the message sent at that time (within 15 minutes) fills it
    return True


def minutes(t):
    try:
        h, m = str(t)[:5].split(":")
        return int(h) * 60 + int(m)
    except Exception:
        return 0


def op_sync_thread(db, op, by, refs=None):
    """Record a conversation as read in its source. Idempotent: a message already stored is skipped; a placeholder
    recorded earlier without its text (an import, a summary) is completed instead of duplicated."""
    lead = db.lead.get(op.get("lead"))
    if not lead:
        raise DBError(f"sync-thread: lead '{op.get('lead')}' does not exist")
    ch = op.get("channel")
    db.allowed("Channel", ch, "channel")
    if not ch:
        raise DBError("sync-thread: channel is required (LinkedIn or Email)")
    pid = op.get("contact")
    if isinstance(pid, str) and pid.startswith("@"):
        if not refs or pid[1:] not in refs:
            raise DBError(f"sync-thread: contact reference '{pid}' was not created earlier in this batch")
        pid = refs[pid[1:]]
    if pid:
        p = db.contact.get(pid)
        if not p or p["Company ID"] != lead["Company ID"]:
            raise DBError(f"sync-thread: contact '{pid}' is not a contact of {lead['Company ID']}")
    msgs = op.get("messages") or []
    if not msgs:
        raise DBError("sync-thread: messages is empty")
    clean = []
    for i, mm in enumerate(msgs, 1):
        d = to_date(mm.get("date"), f"message {i} date")
        if not d:
            raise DBError(f"sync-thread: message {i} has no date; read it from the thread")
        if d > today() + datetime.timedelta(days=1):
            raise DBError(f"sync-thread: message {i} is dated in the future ({d})")
        dirn = mm.get("direction")
        if dirn not in ("In", "Out"):
            raise DBError(f"sync-thread: message {i} direction must be In or Out")
        tm = str(mm.get("time") or "").strip() or None
        if tm and not re.fullmatch(r"\d{1,2}:\d{2}", tm):
            raise DBError(f"sync-thread: message {i} time '{tm}' must be HH:MM")
        text = clean_message(mm.get("text"))
        if not text and not mm.get("summary"):
            raise DBError(f"sync-thread: message {i} has no text")
        mm = dict(mm, summary=one_line(mm.get("summary"), f"sync-thread: message {i} summary") if mm.get("summary") else None)
        clean.append({"date": d, "time": tm.zfill(5) if tm else None, "dir": dirn, "text": text, "subject": (mm.get("subject") or "").strip() or None,
                      "sid": (str(mm.get("source_id")).strip() if mm.get("source_id") else None) or fingerprint(lead["Lead ID"], dirn, d, text or mm.get("summary")),
                      "summary": (mm.get("summary") or "").strip() or None, "kind": mm.get("type")})
    clean.sort(key=lambda x: (x["date"], x["time"] or ""))
    known = {a["Source ID"] for a in db.rows["Activity"] if a.get("Source ID")}
    known_fp = {fingerprint(a["Lead ID"], a["Direction"], a["Date"], a["Message"]) for a in db.rows["Activity"] if a["Lead ID"] == lead["Lead ID"] and a.get("Message")}
    placeholders = [a for a in db.rows["Activity"] if a["Lead ID"] == lead["Lead ID"] and a["Type"] in ("Message", "Follow-up", "Reply") and not a.get("Source ID") and not a.get("Message")]
    res = {"lead": lead["Lead ID"], "added": [], "completed": [], "already_recorded": 0}
    # the newest moment already recorded for this lead: only a message after it is news (it overtakes an agreed next step);
    # older history filled in later, or text added to a row already recorded, is not
    newest_before = max([(str(a["Date"])[:10], str(a.get("Time") or "")) for a in db.rows["Activity"]
                         if a["Lead ID"] == lead["Lead ID"] and a.get("Date")] or [("", "")])
    news = False
    prev_dir = None
    ins_sorted = [(x["date"], x["time"] or "") for x in clean if x["dir"] == "In"]
    first_in = min(ins_sorted) if ins_sorted else None
    # pair each placeholder with the closest message (date, then time) across the whole thread, not with the first message that fits
    pairs = []
    for xi, x in enumerate(clean):
        for a in placeholders:
            if placeholder_fits(a, x, ch, first_in):
                dd = abs((a["Date"] - x["date"]).days) if a["Date"] else 99
                tt = abs(minutes(a["Time"]) - minutes(x["time"])) if (a.get("Time") and x["time"] and dd == 0) else 9999
                pairs.append((dd, tt, a["Activity ID"], xi, a))
    pairs.sort(key=lambda p: p[:4])
    assigned, used = {}, set()
    for dd, tt, aid, xi, a in pairs:
        if xi in assigned or aid in used:
            continue
        assigned[xi] = a
        used.add(aid)
    for xi, x in enumerate(clean):
        fp = fingerprint(lead["Lead ID"], x["dir"], x["date"], x["text"] or x["summary"])
        same = next((a for a in db.rows["Activity"] if a.get("Source ID") == x["sid"] and a["Lead ID"] == lead["Lead ID"]), None) if x["sid"] in known else None
        if same is not None and x["text"] and not same.get("Message"):          # recorded earlier from a summary: add the text now
            for h, v in (("Message", x["text"]), ("Time", x["time"]), ("Subject", x["subject"]), ("Thread ID", op.get("thread_id"))):
                if v is not None and not same.get(h):
                    db.update("Activity", same, h, v)
            res["completed"].append(same["Activity ID"])
            prev_dir = x["dir"]
            continue
        if x["sid"] in known or fp in known_fp:
            res["already_recorded"] += 1
            prev_dir = x["dir"]
            continue
        summary = x["summary"] or auto_summary(x["text"])
        if op.get("unreviewed") and x["dir"] == "In":
            summary = UNREVIEWED + summary
        ph = assigned.get(xi)
        if ph and ph in placeholders:
            placeholders.remove(ph)
            for h, v in (("Date", x["date"]), ("Date exact?", "Yes"), ("Time", x["time"]), ("Subject", x["subject"]), ("Message", x["text"]), ("Source ID", x["sid"]),
                         ("Thread ID", op.get("thread_id")), ("Channel", ch)):
                if v is not None:
                    db.update("Activity", ph, h, v)
            if pid and not ph["Contact ID"]:
                db.update("Activity", ph, "Contact ID", pid)
            if is_generic_summary(ph["Summary"], strict=bool(op.get("unreviewed"))):
                db.update("Activity", ph, "Summary", summary)
            elif x["summary"] and not op.get("unreviewed"):          # a summary someone wrote is kept as it is
                db.update("Activity", ph, "Summary", ph["Summary"] + " | " + summary)
            res["completed"].append(ph["Activity ID"])
        else:
            typ = x["kind"] or ("Reply" if x["dir"] == "In" else ("Follow-up" if prev_dir == "Out" else "Message"))
            db.allowed("Activity type", typ, "type")
            rec = db.append("Activity", {"Date": x["date"], "Date exact?": "Yes", "Lead ID": lead["Lead ID"], "Contact ID": pid, "Channel": ch, "Direction": x["dir"],
                                         "Type": typ, "Summary": summary, "By": op.get("by") or by, "Time": x["time"], "Subject": x["subject"], "Message": x["text"],
                                         "Source ID": x["sid"], "Thread ID": op.get("thread_id")})
            res["added"].append(rec["Activity ID"])
            news = news or (str(x["date"]), x["time"] or "") > newest_before
        known.add(x["sid"])
        known_fp.add(fp)
        prev_dir = x["dir"]
    # consequences, as for log
    ins = [x for x in clean if x["dir"] == "In"]
    upd = {}
    stage_before = lead["Stage"]
    new_ins = [a for a in db.rows["Activity"] if a["Activity ID"] in set(res["added"] + res["completed"]) and a["Direction"] == "In"]
    if "lead_summary" in op:
        raise DBError("sync-thread: lead_summary no longer exists (10 Dec 2026 layout). Give profile: the company profile rewritten with what the new messages add")
    if new_ins and not op.get("profile") and not op.get("profile_unchanged"):
        raise DBError(f"sync-thread: new replies were stored for lead {lead['Lead ID']} but profile was not given. Rewrite the company profile from the current profile "
                      "plus the new messages (or pass \"profile_unchanged\": true when they add nothing)")
    reopen = False
    if news:
        if lead["Next action date"] and not COMPUTED_ACTION.match(lead["Next action"] or "") and "next_action" not in op:
            upd["next_action"], upd["next_action_date"] = None, None   # the agreed step is overtaken by the new messages
    if lead["Stage"] == "To contact" and ins:
        upd["stage"] = "In conversation"
    parked_new = [r for r in db.rows["Activity"] if r["Activity ID"] in res["added"] and lead["Stage"] in ENDED and r["Direction"] == "In"]
    if parked_new:
        res["replies_on_parked_lead"] = [{"activity": r["Activity ID"], "date": r["Date"], "reopens": after_parked(lead, r) and is_newest(db, lead, r)} for r in parked_new]
    if False:
        pass
    elif lead["Stage"] in ENDED and res["added"] and any(is_newest(db, lead, r) and after_parked(lead, r) for r in db.rows["Activity"] if r["Activity ID"] in res["added"]):
        ever = bool(ins) or any(two_way(a) for a in db.rows["Activity"] if a["Lead ID"] == lead["Lead ID"] and a["Type"] in TOUCH_TYPES)
        upd["stage"], reopen = ("In conversation" if ever else "To contact"), True       # a new message on a closed lead reopens it
    for k in ("stage", "outcome", "reason", "revisit_on", "next_action", "next_action_date"):
        if k in op:
            upd[k] = op[k]
            if k in ("stage", "outcome"):
                reopen = False
    if "outcome" in op and "stage" not in op:
        upd.pop("stage", None)                     # the outcome decides the stage (On hold or Closed), even if the thread would reopen the lead
    if upd:
        set_lead_fields(db, lead, upd, force=reopen)
    if op.get("profile"):
        set_profile(db, db.company[lead["Company ID"]], op["profile"])
    res["stage_changed"] = lead["Stage"] != stage_before
    newest = clean[-1]["date"]
    if not lead["Last contact"] or newest > lead["Last contact"]:
        db.update("Leads", lead, "Last contact", newest)
    if pid:
        p = db.contact[pid]
        if ins and p["Status"] != "Replied":
            db.update("Contacts", p, "Status", "Replied")
        elif p["Status"] in (None, "Not contacted"):
            db.update("Contacts", p, "Status", "Contacted")
        via = sorted({v.strip() for v in (p["Contacted via"] or "").split(",") if v.strip()} | {ch})
        db.update("Contacts", p, "Contacted via", ", ".join(via))
    res["stage"] = lead["Stage"]
    return res


def who(db, email=None, name=None, linkedin=None, domain=None):
    """Find the contact, company and leads a message belongs to."""
    hits = []
    email = (email or "").strip().lower()
    dom = (domain or (email.split("@")[1] if "@" in email else "")).lower()
    free = dom in IGNORED_DOMAINS or dom.endswith(("gmail.com", "outlook.com", "hotmail.com", "yahoo.com", "icloud.com", "live.com", "me.com"))
    for p in db.rows["Contacts"]:
        if p["Merged into"]:
            continue
        why = None
        if email and p["Email"] and p["Email"].lower() == email:
            why = "same email"
        elif linkedin and p["LinkedIn URL"] and p["LinkedIn URL"].rstrip("/").lower().split("?")[0] == linkedin.rstrip("/").lower().split("?")[0]:
            why = "same LinkedIn profile"
        elif name and p["Name"] and p["Type"] == "Person" and norm_name(p["Name"]) == norm_name(name):
            why = "same name"
        if why:
            hits.append((why, p["Company ID"], p["Contact ID"]))
    if dom and not free:
        for c in db.alive():
            if c["Domain"] and (c["Domain"] == dom or dom.endswith("." + c["Domain"])):
                hits.append(("company website domain", c["Company ID"], None))
    out, seen = [], set()
    for why, cid, pid in hits:
        c = db.company.get(db.survivor(cid))
        if not c or (c["Company ID"], pid) in seen:
            continue
        seen.add((c["Company ID"], pid))
        out.append({"matched_by": why, "contact": pid, "contact_name": db.contact[pid]["Name"] if pid else None, "company_id": c["Company ID"], "company": c["Company name"],
                    "open_leads": [{"lead": l["Lead ID"], "mandate": l["Mandate"], "stage": l["Stage"]} for l in db.leads_of(c["Company ID"]) if l["Stage"] not in ENDED],
                    "ended_leads": [{"lead": l["Lead ID"], "mandate": l["Mandate"], "stage": l["Stage"], "outcome": l["Outcome"]} for l in db.leads_of(c["Company ID"]) if l["Stage"] in ENDED]})
    note = None
    if free and not out:
        note = f"{dom} is a personal mail provider: only an exact contact email can match, and none did"
    return {"query": {"email": email or None, "name": name, "linkedin": linkedin, "domain": dom or None}, "matches": out, "note": note,
            "rule": "Use a match only when it points to one open lead. Several open leads (more mandates) or a name-only match: report it and ask."}


def run_ops(db, ops, by):
    refs, results = {}, []
    for i, op in enumerate(ops, 1):
        kind = op.get("op")
        try:
            if isinstance(op, dict) and "by" not in op:
                op = dict(op, by=by)
            if kind == "add-contact":
                results.append(op_add_contact(db, op, refs))
            elif kind == "update-contact":
                results.append(op_update_contact(db, op))
            elif kind == "merge-contact":
                results.append(op_merge_contact(db, op))
            elif kind == "merge-company":
                results.append(op_merge_company(db, op, by))
            elif kind == "sync-thread":
                results.append(op_sync_thread(db, op, by, refs))
            elif kind == "log":
                results.append(op_log(db, op, refs, by))
            elif kind == "set-lead":
                lead = db.lead.get(op.get("lead"))
                if not lead:
                    raise DBError(f"set-lead: lead '{op.get('lead')}' does not exist")
                force = bool(op.get("force"))
                if op.get("approve"):                 # approved for outreach: an import waiting for approval goes back to work
                    if not (lead["Stage"] == "On hold" and str(lead["Outcome reason"] or "").startswith(AWAITING)):
                        raise DBError(f"set-lead: {lead['Lead ID']} is not waiting for approval (it is {lead['Stage']})")
                    talked = any(two_way(a) for a in db.rows["Activity"] if a["Lead ID"] == lead["Lead ID"] and a["Type"] in TOUCH_TYPES)
                    op = {k: v for k, v in op.items() if k != "approve"}
                    op["stage"], force = ("In conversation" if talked else "To contact"), True
                set_lead_fields(db, lead, op, force)
                results.append({"lead": lead["Lead ID"], "stage": lead["Stage"]})
            elif kind == "set-company":
                results.append(op_set_company(db, op))
            elif kind == "mark-checked":
                results.append(op_mark_checked(db, op, by))
            elif kind == "review":
                results.append(op_review(db, op))
            else:
                raise DBError(f"unknown op '{kind}'. Use add-contact, update-contact, log, sync-thread, review, set-lead, set-company, merge-company, merge-contact or mark-checked")
        except DBError as e:
            raise DBError(f"operation {i} ({kind}): {e}. Nothing was written.")
    return results


# ---------------------------------------------------------------- import
FOOTER_RX = re.compile(r"^(sub-?total|totale?|totals|sum|summa|gesamt|source|sources|fonte|fuente|quelle|note|notes|nota|legend|legenda|prepared by|last updated|updated)\b", re.I)
GENERIC_NAMES = {"info", "office", "general", "generale", "contact", "contatti", "kontakt", "sales", "admin", "reception", "mailbox", "n/a", "na", "-", "?", "tbc", "tbd"}
FALSY = {"", "no", "n", "false", "0", "-", "none", "n/a", "na", "not yet", "not contacted"}


def colour_name(rgb):
    """Name a fill colour the way a person would describe it (Enrico's red / green rows)."""
    if not rgb or not isinstance(rgb, str) or len(rgb) < 6 or rgb in ("00000000", "FFFFFFFF", "FFFFFF"):
        return None
    h = rgb[-6:]
    try:
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except ValueError:
        return None
    import colorsys
    hh, ll, ss = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
    if ss < 0.15 or ll > 0.97:
        return "grey" if ll < 0.95 else None
    d = hh * 360
    return "red" if d < 15 or d >= 330 else "orange" if d < 40 else "yellow" if d < 70 else "green" if d < 170 else "blue" if d < 260 else "purple"


def read_input(path, sheet=None, header_row=None):
    """Read a CSV or a sheet as found: titles above the table, blank rows, hyperlinks and row colours included.
    Returns header, rows (each with its real row number), and meta about what was found."""
    ext = os.path.splitext(path)[1].lower()
    meta = {"sheet": None, "sheets": [], "header_row": None, "encoding": None, "colours": {}}
    grid, links, fills = [], {}, {}
    if ext in (".xlsx", ".xlsm"):
        wb = load_workbook(path, data_only=True)
        meta["sheets"] = [{"name": w.title, "rows": w.max_row} for w in wb.worksheets]
        if sheet and sheet not in wb.sheetnames:
            raise DBError(f"sheet '{sheet}' not found. Sheets in the file: {wb.sheetnames}")
        ws = wb[sheet] if sheet else wb.worksheets[0]
        meta["sheet"] = ws.title
        for r in ws.iter_rows():
            vals = []
            for c in r:
                v = c.value
                if isinstance(v, str) and v.startswith("="):
                    v = None   # a formula with no saved value
                vals.append(v)
                if getattr(c, "hyperlink", None) is not None and c.hyperlink.target:
                    links[(c.row, c.column - 1)] = c.hyperlink.target
                if c.fill is not None and c.fill.fill_type == "solid" and (c.row not in fills) and v not in (None, ""):
                    nm = colour_name(c.fill.fgColor.rgb if c.fill.fgColor.type == "rgb" else None)
                    if nm:
                        fills[c.row] = nm
            grid.append((r[0].row if r else len(grid) + 1, vals))
    else:
        raw = open(path, "rb").read()
        for enc in ("utf-8-sig", "cp1252", "latin-1"):
            try:
                text = raw.decode(enc)
                meta["encoding"] = enc
                break
            except UnicodeDecodeError:
                continue
        try:
            dialect = csv.Sniffer().sniff(text[:8192], delimiters=",;\t|")
        except csv.Error:
            dialect = csv.excel
        import io
        grid = [(i, r) for i, r in enumerate(csv.reader(io.StringIO(text), dialect), 1)]
    filled = lambda vals: [v for v in vals if v not in (None, "") and str(v).strip()]
    grid = [(n, v) for n, v in grid if filled(v)]
    if not grid:
        raise DBError("the input file is empty")
    if header_row:
        pick = [g for g in grid if g[0] == header_row]
        if not pick:
            raise DBError(f"row {header_row} is empty or outside the file")
        hi = grid.index(pick[0])
    else:   # the header is the row near the top with the most text labels (titles and notes above it have one or two)
        best, hi = -1, 0
        for i, (n, vals) in enumerate(grid[:20]):
            labels = [v for v in filled(vals) if isinstance(v, str) and not re.match(r"^https?://|@", v.strip())]
            score = len(labels) if len(labels) >= 2 else 0
            if score > best:
                best, hi = score, i
    hn, hvals = grid[hi]
    meta["header_row"] = hn
    header, seen = [], {}
    for i, h in enumerate(hvals):
        h = re.sub(r"\s+", " ", str(h)).strip() if h not in (None, "") else ""
        if not h:
            h = f"(column {i + 1})"
        if h in seen:
            seen[h] += 1
            h = f"{h} ({seen[h]})"
        else:
            seen[h] = 1
        header.append(h)
    out = []
    for n, vals in grid[hi + 1:]:
        row = {"_n": n, "_links": {}, "_colour": fills.get(n)}
        for i, h in enumerate(header):
            v = vals[i] if i < len(vals) else None
            if isinstance(v, str):
                v = v.strip() or None
            row[h] = v
            if (n, i) in links:
                row["_links"][h] = links[(n, i)]
        if row["_colour"]:
            meta["colours"][row["_colour"]] = meta["colours"].get(row["_colour"], 0) + 1
        out.append(row)
    return header, out, meta


def truthy(v):
    if v in (None, ""):
        return False
    if isinstance(v, (datetime.date, datetime.datetime)):
        return True
    return str(v).strip().lower() not in FALSY


def plan_import(db, path, mandate, mapping, sheet=None, decisions=None, enrich=False, default_type=None, header_row=None, colours=None, default_country=None):
    decisions = {str(k): v for k, v in (decisions or {}).items()}
    mapping = dict(mapping)
    if not enrich and mandate not in db.lists.get("Mandate", []):
        raise DBError(f"mandate '{mandate}' is not in the Lists sheet. Existing mandates: {db.lists.get('Mandate', [])}. Add a new one with add-mandate.")
    db.allowed("Company type", default_type, "--type")
    header, rows, meta = read_input(path, sheet, header_row)
    colours = {str(k).lower(): norm_fit(v) if v != "Not a fit" else "Not a fit" for k, v in (colours or {}).items()}
    for k, v in colours.items():
        if v not in db.lists.get("Fit", []):
            raise DBError(f"--colours: '{v}' for {k} is not one of {db.lists.get('Fit')}")
    allowed_keys = {"company", "company_id", "aka", "country", "website", "type", "category", "company_linkedin", "contact_name", "role", "email", "linkedin", "note", "fit", "extras",
                    "contacted_linkedin", "contacted_inmail", "contacted_email", "last_contact", "contact", "reply_date", "reply_summary", "next_action"}
    extras = mapping.pop("extras", [])
    if not isinstance(extras, list):
        raise DBError("--map: \"extras\" must be a list of column names")
    for col in extras:
        if col not in header:
            raise DBError(f"--map extras: column '{col}' is not in the file. Columns found: {header}")
    bad = [k for k in mapping if k not in allowed_keys]
    if bad:
        raise DBError(f"--map has unknown keys {bad}. Allowed: {sorted(allowed_keys)}")
    if "company" not in mapping and not (enrich and "company_id" in mapping):
        raise DBError("--map must say which column holds the company name, e.g. {\"company\": \"Name\"}" + (" or the company ID, e.g. {\"company_id\": \"Company ID\"}" if enrich else ""))
    for k, col in mapping.items():
        if col not in header:
            raise DBError(f"--map: column '{col}' is not in the file (header found on row {meta['header_row']}). Columns found: {header}. If the header is on another row, pass --header-row.")

    def get(r, k):
        if k not in mapping:
            return None
        v, link = r.get(mapping[k]), r["_links"].get(mapping[k])
        if k in ("website", "linkedin", "company_linkedin") and link and (v in (None, "") or not re.search(r"\.[a-z]{2,}", str(v), re.I)):
            v = link      # the cell shows a label such as "Website"; the address is in the link
        if isinstance(v, (datetime.datetime, datetime.date)) and k != "last_contact":
            v = v.strftime("%Y-%m-%d")
        return str(v).strip() if v not in (None, "") else None

    def as_date(v):
        try:
            return to_date(v) if isinstance(v, (datetime.date, datetime.datetime)) or re.match(r"^\d{1,4}[/.-]\d{1,2}[/.-]\d{1,4}", str(v or "")) else None
        except DBError:
            return None

    def contact_date(r):
        for k in ("last_contact", "contacted_linkedin", "contacted_inmail", "contacted_email"):
            if k in mapping:
                d = as_date(r.get(mapping[k]))
                if d and d <= today():
                    return d
        if "note" in mapping:     # trackers often open the note with the date: "CRTS 05/11: LinkedIn connection request sent"
            mm = re.match(r"^\s*(?:[A-Za-z&]+\s+)?(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\s*:", str(r.get(mapping["note"]) or ""))
            if mm:
                y = int(mm.group(3)) if mm.group(3) else today().year
                y = y + 2000 if y < 100 else y
                try:
                    d = datetime.date(y, int(mm.group(2)), int(mm.group(1)))
                    if d > today():
                        d = datetime.date(y - 1, d.month, d.day)
                    return d
                except ValueError:
                    return None
        return None

    def unswap(d, after):
        """Excel in a US locale turns 08/11 into 11 August. If a date falls before the event it follows and the day/month swap fits, swap it."""
        if not d or not after or d >= after or d.day > 12:
            return d, False
        try:
            s = datetime.date(d.year, d.day, d.month)
        except ValueError:
            return d, False
        return (s, True) if after <= s <= today() else (d, False)
    by_domain, by_name = {}, {}
    for c in db.alive():
        if c["Domain"] and c["Domain"] not in IGNORED_DOMAINS:
            by_domain.setdefault(c["Domain"], []).append(c)
        for nm in [c["Company name"]] + [x for x in (c["Also known as"] or "").split(";")]:
            if nm and norm_name(nm):
                by_name.setdefault(norm_name(nm), []).append(c)
    groups, order = {}, []
    for r in rows:
        name, cid = get(r, "company"), get(r, "company_id")
        if cid:
            cid = db.survivor(cid)
        if cid and cid in db.company and not name:
            name = db.company[cid]["Company name"]
        if cid and cid not in db.company:
            groups[("invalid", r["_n"])] = {"rows": [r["_n"]], "name": name, "action": "invalid", "why": f"company ID '{cid}' is not in the master", "contacts": [], "warnings": []}
            order.append(("invalid", r["_n"]))
            continue
        if not name or name[:1] in "=+@" or len(norm_name(name)) < 2:
            if any(truthy(r.get(c)) for c in mapping.values() if isinstance(c, str)):
                groups[("invalid", r["_n"])] = {"rows": [r["_n"]], "name": name, "action": "invalid", "why": "no usable company name", "contacts": [], "warnings": []}
                order.append(("invalid", r["_n"]))
            continue
        looks_footer = FOOTER_RX.match(name) and not get(r, "website") and (":" in name or len(name.split()) <= 3) and not get(r, "contact") and not get(r, "contact_name")
        if looks_footer or re.fullmatch(r"[\d\s.,%]+", name):
            groups[("invalid", r["_n"])] = {"rows": [r["_n"]], "name": name, "action": "invalid", "why": "looks like a total, source or note line, not a company", "contacts": [], "warnings": []}
            order.append(("invalid", r["_n"]))
            continue
        warnings = []
        site, dom, w = clean_website(get(r, "website"))
        if w:
            warnings.append(w)
        country, _ = clean_country(get(r, "country") or default_country)
        aka = get(r, "aka")
        m = re.match(r"^(.*?)\s*\(([^)]+)\)\s*$", name)
        if m and not aka and not cid:
            name, aka = m.group(1).strip(), m.group(2).strip()
        ctype = get(r, "type") or default_type
        if ctype and ctype not in db.lists.get("Company type", []):
            warnings.append(f"row {r['_n']}: type '{ctype}' is not one of {db.lists.get('Company type')}, left blank")
            ctype = None
        fit = norm_fit(get(r, "fit")) or (colours.get(r["_colour"]) if r["_colour"] else None)
        channels = [ch for ch, k in (("LinkedIn", "contacted_linkedin"), ("InMail", "contacted_inmail"), ("Email", "contacted_email")) if k in mapping and truthy(r.get(mapping[k]))]
        if not channels and "last_contact" in mapping and truthy(r.get(mapping["last_contact"])):
            channels = ["Unknown"]
        if fit and fit not in db.lists.get("Fit", []):
            warnings.append(f"row {r['_n']}: fit '{fit}' is not one of {db.lists.get('Fit')}, left blank")
            fit = None
        key = ("id", cid) if cid else (("d", dom) if dom and dom not in IGNORED_DOMAINS else ("n", norm_name(name), country or ""))
        if key not in groups:
            groups[key] = {"rows": [], "name": name, "aka": aka, "country": country, "website": site, "domain": dom, "type": ctype, "category": get(r, "category"),
                           "company_linkedin": get(r, "company_linkedin"), "fit": fit, "notes": [], "contacts": [], "warnings": [], "company_id": cid,
                           "contacted": [], "contact_date": None, "colour": r["_colour"]}
            order.append(key)
        g = groups[key]
        g["rows"].append(r["_n"])
        g["warnings"] += [x for x in warnings if x not in g["warnings"]]
        g["contacted"] += [c for c in channels if c not in g["contacted"]]
        if channels in ([], ["Unknown"]) and "contact" in mapping and get(r, "contact") and not any(k in mapping for k in ("contacted_linkedin", "contacted_inmail", "contacted_email")):
            nt = str(get(r, "note") or "")
            channels = ["Email" if re.search(r"e-?mail", nt, re.I) and not re.search(r"linkedin", nt, re.I) else "LinkedIn"]
            g["contacted"] = [c for c in g["contacted"] if c != "Unknown"] + [c for c in channels if c not in g["contacted"]]
        elif channels == ["Unknown"] and "contact" in mapping and not get(r, "contact"):
            channels = []          # a date without anyone contacted is not outreach
            g["contacted"] = [c for c in g["contacted"] if c != "Unknown"]
        cd = contact_date(r) if channels else None
        if cd and (not g["contact_date"] or cd > g["contact_date"]):
            g["contact_date"] = cd
        rs, rd = get(r, "reply_summary"), as_date(r.get(mapping["reply_date"])) if "reply_date" in mapping else None
        if rd or rs:
            fixed = False
            if rd:
                rd, fixed = unswap(rd, cd)
                if fixed:
                    g["warnings"].append(f"row {r['_n']}: reply date read as {datetime.date(rd.year, rd.day, rd.month)}, before the outreach on {cd}; taken as {rd} (day and month swapped)")
                elif cd and rd < cd:
                    g["warnings"].append(f"row {r['_n']}: reply date {rd} is before the outreach on {cd}; kept as written, flagged for review")
            g.setdefault("replies", []).append({"date": rd, "summary": rs or "Replied (no summary in the file)", "swapped": fixed})
        if get(r, "next_action"):
            g["next_action"] = get(r, "next_action")
        for f, v in (("country", country), ("website", site), ("domain", dom), ("aka", aka), ("type", ctype), ("category", get(r, "category")), ("company_linkedin", get(r, "company_linkedin")), ("fit", fit)):
            if v and not g.get(f):
                g[f] = v
        if get(r, "note") and get(r, "note") not in g["notes"]:
            g["notes"].append(get(r, "note"))
        kept = "; ".join(f"{col}: {str(r.get(col)).strip()}" for col in extras if r.get(col) not in (None, ""))
        if kept and kept not in g["notes"]:
            g["notes"].append(kept)
        cn, em = get(r, "contact_name"), get(r, "email")
        if not cn and get(r, "contact"):          # "Name, Role" in one cell
            parts = get(r, "contact").split(",", 1)
            cn = parts[0].strip() or None
            if len(parts) > 1 and "role" not in mapping:
                r["_role"] = parts[1].strip()
        if cn and (norm_name(cn) in GENERIC_NAMES or cn.strip().lower() in GENERIC_NAMES):
            cn = None
        if em and not EMAIL_RX.match(em):
            g["warnings"].append(f"row {r['_n']}: '{em}' is not an email address, dropped")
            em = None
        if cn or em or get(r, "linkedin"):
            twin = None
            for c in g["contacts"]:
                if (em and c["email"] and c["email"].lower() == em.lower()) or (cn and c["name"] and norm_name(c["name"]) == norm_name(cn)):
                    twin = c
            if twin:
                for f, v in (("role", get(r, "role")), ("email", em), ("linkedin", get(r, "linkedin"))):
                    if v and not twin[f]:
                        twin[f] = v
            elif cn or em:
                g["contacts"].append({"name": cn, "role": get(r, "role") or r.get("_role"), "email": em, "linkedin": get(r, "linkedin")})
            else:
                g["warnings"].append(f"row {r['_n']}: a LinkedIn URL without a name or email cannot be a contact, dropped")
    items = []
    for key in order:
        g = groups[key]
        if g.get("action") in ("invalid", "held", "skip"):
            items.append(g)
            continue
        match, why, cands = None, None, []
        if g.get("company_id"):
            match, why = db.company[g["company_id"]], "company ID given in the file"
        n = norm_name(g["name"])
        if not match and g["domain"] and g["domain"] in by_domain:
            hits = by_domain[g["domain"]]
            named = [c for c in hits if n and n in [norm_name(x) for x in [c["Company name"]] + (c["Also known as"] or "").split(";") if x.strip()]]
            if len(hits) == 1:
                match, why = hits[0], f"same website domain ({g['domain']})"
            elif len(named) == 1:
                match, why = named[0], f"same website domain and same name ({g['domain']})"
            elif len([c for c in hits if g["country"] and c["Country"] == g["country"]]) == 1:
                match = [c for c in hits if c["Country"] == g["country"]][0]
                why = f"same website domain ({g['domain']}) and the only one in {g['country']}"
            else:
                cands, why = (named or hits), f"website domain {g['domain']} is shared by {len(hits)} companies in the master" + (f", {len(named)} of them with this name" if len(named) > 1 else "")
        if not match and not cands and n in by_name:
            hits = [c for c in by_name[n] if not g["country"] or not c["Country"] or c["Country"] == g["country"]]
            hits = list({c["Company ID"]: c for c in hits}.values())
            clean = [c for c in hits if not (g["domain"] and c["Domain"] and c["Domain"] != g["domain"])]
            if len(clean) == 1 and len(hits) == 1:
                match, why = clean[0], "same name and country, no conflicting website"
            elif hits:
                cands, why = hits, "same name as a company in the master, but a different or ambiguous website"
            elif by_name[n] and not g.get("company_id"):
                cands = list({c["Company ID"]: c for c in by_name[n]}.values())
                why = "same name as a company in the master in another country (a sister company, or the same one)"
        if not match and not cands and n:
            for c in db.alive():
                if g["country"] and c["Country"] and c["Country"] != g["country"]:
                    continue
                for nm in [c["Company name"]] + (c["Also known as"] or "").split(";"):
                    if nm and nm.strip() and (similar_names(g["name"], nm) or (g["aka"] and similar_names(g["aka"], nm))):
                        if c not in cands:
                            cands.append(c)
            if cands:
                why = "similar name to a company in the master"
        rowkey = str(g["rows"][0])
        dec = decisions.get(rowkey)
        if cands and dec:
            if dec == "new":
                cands = []
            elif dec == "skip":
                g.update(action="skip", why="skipped by decision")
                items.append(g)
                continue
            elif dec.startswith("merge:"):
                target = db.company.get(db.survivor(dec[6:]))
                if not target:
                    raise DBError(f"decision for row {rowkey}: company '{dec[6:]}' does not exist")
                match, why, cands = target, f"matched by decision to {target['Company ID']}", []
            elif not dec.startswith("same-as:"):
                raise DBError(f"decision for row {rowkey}: use \"new\", \"skip\", \"merge:C0001\" or \"same-as:<row>\"")
        if cands:
            g.update(action="held", why=why, candidates=[{"id": c["Company ID"], "name": c["Company name"], "aka": c["Also known as"], "country": c["Country"], "domain": c["Domain"]} for c in cands[:5]])
        elif match:
            g["match"] = match["Company ID"]
            g["match_name"] = match["Company name"]
            if enrich:
                g.update(action="enrich", why=why)
            elif any(str(l["Outcome"] or "").startswith("Do not contact") for l in db.leads_of(match["Company ID"])):
                g.update(action="blocked", why=f"{match['Company ID']} is marked Do not contact")
            else:
                same = sorted([l for l in db.leads_of(match["Company ID"]) if l["Mandate"] == mandate], key=lambda l: str(l["Outcome"] or "").startswith("Duplicate"))
                other = [l for l in db.leads_of(match["Company ID"]) if l["Mandate"] != mandate]
                g["other_mandates"] = [{"lead": l["Lead ID"], "mandate": l["Mandate"], "stage": l["Stage"], "outcome": l["Outcome"]} for l in other]
                if same:
                    g.update(action="already-in-mandate", why=f"{why}; lead {same[0]['Lead ID']} exists ({same[0]['Stage']}{', ' + same[0]['Outcome'] if same[0]['Outcome'] else ''})", lead=same[0]["Lead ID"])
                else:
                    g.update(action="new-lead", why=why)
        elif enrich:
            g.update(action="unmatched", why="no company in the master matches; enrichment never creates companies")
        else:
            g.update(action="new-company", why="no match in the master")
        items.append(g)
    # ---- near-duplicates inside the file: only rows that would become new companies can duplicate each other
    fresh = [g for g in items if g["action"] == "new-company"]
    first_row = {str(g["rows"][0]): g for g in items if g["action"] not in ("invalid",)}
    absorbed = []
    for i, b in enumerate(fresh):
        twins = [a for a in fresh[:i] if a["action"] == "new-company" and a not in absorbed
                 and not (a["country"] and b["country"] and a["country"] != b["country"] and norm_name(a["name"]) != norm_name(b["name"]))
                 and not (a["domain"] and b["domain"] and a["domain"] != b["domain"])
                 and (similar_names(a["name"], b["name"]) or (b["aka"] and similar_names(a["name"], b["aka"])) or (a["aka"] and similar_names(a["aka"], b["name"])))]
        if not twins:
            continue
        dec = decisions.get(str(b["rows"][0]))
        if dec == "new":
            continue
        if dec == "skip":
            b.update(action="skip", why="skipped by decision")
        elif dec and dec.startswith("same-as:"):
            a = first_row.get(dec[8:])
            if a is None or a is b:
                raise DBError(f"decision for row {b['rows'][0]}: 'same-as:{dec[8:]}' must name the first row of another company in the file")
            a["rows"] += b["rows"]
            for f in ("country", "website", "domain", "type", "category", "company_linkedin", "fit", "contact_date"):
                if b.get(f) and not a.get(f):
                    a[f] = b[f]
            a["contacted"] += [c for c in b["contacted"] if c not in a["contacted"]]
            if norm_name(b["name"]) != norm_name(a["name"]):
                a["aka"] = "; ".join(x for x in [a.get("aka"), b["name"]] if x)
            a["notes"] += [x for x in b["notes"] if x not in a["notes"]]
            for c in b["contacts"]:
                if not any((c["email"] and x["email"] and c["email"].lower() == x["email"].lower()) or (c["name"] and x["name"] and norm_name(c["name"]) == norm_name(x["name"])) for x in a["contacts"]):
                    a["contacts"].append(c)
            absorbed.append(b)
        else:
            b.update(action="held", why="similar to another new company in this file",
                     candidates=[{"row": a["rows"][0], "name": a["name"], "country": a["country"], "domain": a["domain"]} for a in twins[:5]])
    items = [g for g in items if g not in absorbed]
    counts = {}
    for g in items:
        counts[g["action"]] = counts.get(g["action"], 0) + 1
    used = set(mapping.values()) | set(extras)
    return {"input": os.path.basename(path), "mandate": mandate if not enrich else "(enrichment)", "rows_read": len(rows), "companies_in_file": len(items), "counts": counts,
            "sheet": meta["sheet"], "sheets_in_file": meta["sheets"], "header_row": meta["header_row"], "encoding": meta["encoding"], "row_colours": meta["colours"],
            "colours_applied": colours, "columns_not_imported": [h for h in header if h and h not in used], "items": items}


def apply_import(db, plan, by, approved=False, owner=None, source=None, enrich=False, outcome=None, update_status=False):
    batch = f"{'ENR' if enrich else 'IMP'}-{datetime.datetime.now():%Y%m%d-%H%M%S}"
    stage = "To contact"          # 10 Dec 2026: no approval stage; Fit says whether a company is worth contacting
    db.allowed("Owner", owner, "owner")
    status_moved = []
    db.allowed("Owner", by, "--by")
    added = {"companies": [], "leads": [], "contacts": []}
    filled, kept = [], []
    for g in plan["items"]:
        if g["action"] not in ("new-company", "new-lead", "already-in-mandate", "enrich"):
            continue
        fields = (("Country", g["country"]), ("Website", g["website"]), ("Domain", g["domain"]), ("Type", g["type"]), ("Category", g["category"]), ("LinkedIn page", g["company_linkedin"]))
        if g["action"] == "new-company":
            c = db.append("Companies", {"Company name": g["name"], "Also known as": g["aka"], "Existence": "Not checked", **{h: v for h, v in fields}})
            cid = c["Company ID"]
            added["companies"].append(cid)
        else:
            cid = g["match"]
            c = db.company[cid]
            for h, v in fields:
                if v and not c[h]:
                    db.update("Companies", c, h, v)
                    filled.append(f"{cid}.{h}")
                elif v and h != "Domain" and str(c[h]).strip().lower().rstrip("/") != str(v).strip().lower().rstrip("/") and not (h == "Website" and clean_website(c[h])[1] == g["domain"]):
                    kept.append({"company": cid, "field": h, "existing": c[h], "offered": v})
            if g["aka"] and not c["Also known as"] and norm_name(g["aka"]) != norm_name(c["Company name"]):
                db.update("Companies", c, "Also known as", g["aka"])
                filled.append(f"{cid}.Also known as")
        lid = None
        if g["action"] in ("new-company", "new-lead"):
            fit, oc, st = g["fit"], outcome, stage
            if approved and not fit and not oc:
                fit = "Fit"        # approved for outreach: Fit is the approval
            if fit == "Not a fit" and not oc:
                oc = "Not a fit"
            why = None
            if oc:
                kind, why0 = split_outcome(oc)
                if not kind:
                    raise DBError(f"--outcome must be one of {OUTCOME_STARTS}")
                oc, st = kind, ("On hold" if kind == "Not now" else "Closed")
                why = "; ".join(x for x in [why0] + list(g["notes"]) if x)[:200] or None
            if not fit:
                fit = "Not a fit" if oc in ("Not a fit", "Company not found") else "Fit"
            if not oc and not approved and not g.get("contacted") and not g.get("replies"):
                oc, st, why = "Not now", "On hold", AWAITING + (f" (batch {batch})" if batch else "")
            l = db.append("Leads", {"Company ID": cid, "Mandate": plan["mandate"], "Fit": fit, "Stage": st, "Outcome": oc, "Outcome reason": why, "Owner": owner})
            added["leads"].append(l["Lead ID"])
            lid = l["Lead ID"]
        elif g["action"] == "already-in-mandate":
            lid = g["lead"]
        for ct in g["contacts"]:
            generic = bool(ct["email"] and not ct["name"] and re.match(r"^(info|office|contact|kontakt|hello|sales|admin|mail|biuro|geral)\b", ct["email"], re.I))
            before = len(db.changes)
            res = op_add_contact(db, {"company": cid, "name": ct["name"], "role": ct["role"], "email": ct["email"], "linkedin": ct["linkedin"], "type": "General mailbox" if generic else "Person"}, {})
            if not res["existing"]:
                added["contacts"].append(res["contact"])
            elif len(db.changes) > before:
                filled.append(f"{res['contact']} (contact fields)")
        person, fresh, movable = None, False, False
        if lid and g.get("contacted"):
            lead = db.lead[lid]
            fresh = g["action"] in ("new-company", "new-lead") and lead["Stage"] == "To contact"
            movable = g["action"] == "already-in-mandate" and update_status and lead["Stage"] == "To contact" and not any(
                a["Lead ID"] == lid and a["Direction"] == "Out" and a["Type"] in TOUCH_TYPES for a in db.rows["Activity"])
            if fresh or movable:
                if g["contacts"]:
                    want = g["contacts"][0]
                    for p in db.contacts_of(cid):
                        if (want["email"] and p["Email"] and p["Email"].lower() == want["email"].lower()) or (want["name"] and p["Name"] and norm_name(p["Name"]) == norm_name(want["name"])):
                            person = p["Contact ID"]
                            break
                if person:
                    p = db.contact[person]
                    via = sorted({v.strip() for v in (p["Contacted via"] or "").split(",") if v.strip()} | {c for c in g["contacted"] if c != "Unknown"})
                    db.update("Contacts", p, "Contacted via", ", ".join(via) or None)
                    if p["Status"] in (None, "Not contacted"):
                        db.update("Contacts", p, "Status", "Contacted")
                for ch in g["contacted"]:
                    db.append("Activity", {"Date": g["contact_date"], "Date exact?": "No" if g["contact_date"] else None, "Lead ID": lid, "Contact ID": person,
                                           "Channel": None if ch == "Unknown" else ch, "Direction": "Out", "Type": "Message", "By": by,
                                           "Summary": f"Contacted{'' if ch == 'Unknown' else ' on ' + ch} before this import, as recorded in {source or plan['input']}"
                                                      + ("" if g["contact_date"] else "; date not recorded")})
                for ch in g["contacted"]:
                    col = {"LinkedIn": "LinkedIn", "InMail": "InMail", "Email": "Email"}.get(ch)
                    if col:
                        db.update("Leads", lead, col, "Yes")
                if g["contact_date"] and (not lead["Last contact"] or g["contact_date"] > lead["Last contact"]):
                    db.update("Leads", lead, "Last contact", g["contact_date"])
                if not g["contact_date"]:
                    db.append("Activity", {"Date": today(), "Date exact?": "Yes", "Lead ID": lid, "Type": "Note", "By": by,
                                           "Summary": "To check: contacted before import, date unknown; confirm the date or the next step"})
                if movable:
                    status_moved.append(lid)
        if lid and g.get("replies") and (g["action"] in ("new-company", "new-lead") or (update_status and g["action"] == "already-in-mandate" and not any(a["Lead ID"] == lid and a["Direction"] == "In" for a in db.rows["Activity"]))):
            lead = db.lead[lid]
            person = person if g.get("contacted") and (fresh or movable) else None
            for rp in g["replies"]:
                db.append("Activity", {"Date": rp["date"], "Date exact?": ("No" if rp["swapped"] else "Yes") if rp["date"] else None, "Lead ID": lid, "Contact ID": person,
                                       "Channel": (g["contacted"][0] if g.get("contacted") and g["contacted"][0] != "Unknown" else None), "Direction": "In", "Type": "Reply", "By": by,
                                       "Summary": rp["summary"]})
            if lead["Stage"] == "To contact":
                db.update("Leads", lead, "Stage", "In conversation")
            dates = [rp["date"] for rp in g["replies"] if rp["date"]]
            if dates and (not lead["Last contact"] or max(dates) > lead["Last contact"]):
                db.update("Leads", lead, "Last contact", max(dates))
            if not dates:
                db.append("Activity", {"Date": today(), "Date exact?": "Yes", "Lead ID": lid, "Type": "Note", "By": by,
                                       "Summary": "To check: reply recorded in the file without a date; confirm when they replied"})
            if person:
                db.update("Contacts", db.contact[person], "Status", "Replied")
        if lid and g.get("next_action") and g["action"] in ("new-company", "new-lead") and db.lead[lid]["Stage"] not in ENDED:
            db.append("Activity", {"Date": today(), "Date exact?": "Yes", "Lead ID": lid, "Type": "Note", "By": by, "Summary": f"Next action in the file ({batch}): {g['next_action']}"[:SUMMARY_MAX]})
        if g["notes"] and g["action"] != "already-in-mandate":
            label = "Enrichment note" if enrich else "Research note"
            for note in g["notes"]:
                if lid:
                    db.append("Activity", {"Date": today(), "Date exact?": "Yes", "Lead ID": lid, "Type": "Note", "Summary": f"{label} ({batch}): {note}", "By": by})
                else:
                    db.source_note(cid, note, batch, by)
    refresh_shared(db)
    c = plan["counts"]
    ids = "; ".join(f"{k} {v[0]} to {v[-1]}" for k, v in added.items() if v) or "none"
    db.append("Imports", {"Batch ID": batch, "Date": today(), "By": by, "Source file": source or plan["input"], "Mandate": plan["mandate"], "Rows read": plan["rows_read"],
                          "Companies added": len(added["companies"]), "Leads added": len(added["leads"]), "Contacts added": len(added["contacts"]),
                          "Matched existing": c.get("new-lead", 0) + c.get("already-in-mandate", 0) + c.get("enrich", 0),
                          "Held or skipped": c.get("held", 0) + c.get("skip", 0) + c.get("blocked", 0) + c.get("invalid", 0) + c.get("unmatched", 0), "IDs added": ids})
    return {"batch": batch, "lead_stage": None if enrich else (outcome and "Closed") or stage, "added": {k: len(v) for k, v in added.items()}, "ids": ids,
            "blanks_filled": filled, "kept_existing": kept, "existing_leads_moved_to_waiting_for_reply": status_moved}


# ---------------------------------------------------------------- duplicates, gaps, upgrade
def find_duplicates(db):
    alive = db.alive()
    def brief(c):
        return {"id": c["Company ID"], "name": c["Company name"], "aka": c["Also known as"], "country": c["Country"], "domain": c["Domain"], "contacts": len(db.contacts_of(c["Company ID"])),
                "leads": [f"{l['Lead ID']} {l['Mandate']}: {l['Stage']}{' / ' + l['Outcome'] if l['Outcome'] else ''}" for l in db.leads_of(c["Company ID"])]}
    by_dom, by_nm = {}, {}
    for c in alive:
        if c["Domain"] and c["Domain"] not in IGNORED_DOMAINS:
            by_dom.setdefault(c["Domain"], []).append(c)
        by_nm.setdefault((norm_name(c["Company name"]), c["Country"] or ""), []).append(c)
    same_domain = [{"domain": d, "companies": [brief(c) for c in v]} for d, v in by_dom.items() if len(v) > 1]
    same_name = [{"name": k[0], "country": k[1], "companies": [brief(c) for c in v]} for k, v in by_nm.items() if len(v) > 1 and k[0]]
    seen = {tuple(sorted(c["Company ID"] for c in v)) for v in list(by_dom.values()) + list(by_nm.values()) if len(v) > 1}
    similar = []
    for i, a in enumerate(alive):
        for b in alive[i + 1:]:
            if a["Country"] and b["Country"] and a["Country"] != b["Country"]:
                continue
            if a["Domain"] and a["Domain"] == b["Domain"]:
                continue
            if similar_names(a["Company name"], b["Company name"]) and tuple(sorted((a["Company ID"], b["Company ID"]))) not in seen:
                similar.append({"companies": [brief(a), brief(b)]})
    contacts = []
    by_email = {}
    for p in db.rows["Contacts"]:
        if p["Merged into"]:
            continue
        if p["Email"]:
            by_email.setdefault(p["Email"].lower(), []).append(p)
    for e, v in by_email.items():
        if len(v) > 1:
            contacts.append({"why": "same email", "email": e, "contacts": [{"id": p["Contact ID"], "company": p["Company ID"], "name": p["Name"]} for p in v]})
    for c in alive:
        ps = [p for p in db.contacts_of(c["Company ID"]) if p["Type"] == "Person" and p["Name"]]
        for i, p in enumerate(ps):
            for q in ps[i + 1:]:
                if norm_name(p["Name"]) == norm_name(q["Name"]):
                    contacts.append({"why": "same name at the same company", "contacts": [{"id": x["Contact ID"], "company": x["Company ID"], "name": x["Name"], "email": x["Email"]} for x in (p, q)]})
    return {"note": "Candidates only. Group entities often share a website legitimately. Nothing is merged until a person decides.",
            "counts": {"same_domain": len(same_domain), "same_name_and_country": len(same_name), "similar_name": len(similar), "contacts": len(contacts)},
            "same_domain": same_domain, "same_name_and_country": same_name, "similar_name": similar, "contacts": contacts}


def find_gaps(db, mandate=None, stages=None, limit=0):
    res = {"mandate": mandate or "(all)", "leads_considered": 0, "no_contact": [], "contact_without_email": [], "contact_without_linkedin": [], "company_missing_fields": []}
    for l in db.rows["Leads"]:
        if (mandate and l["Mandate"] != mandate) or l["Stage"] in ENDED or (stages and l["Stage"] not in stages):
            continue
        c = db.company[l["Company ID"]]
        res["leads_considered"] += 1
        base = {"lead": l["Lead ID"], "company_id": c["Company ID"], "company": c["Company name"], "country": c["Country"], "website": c["Website"], "fit": l["Fit"], "stage": l["Stage"]}
        ps = db.contacts_of(c["Company ID"])
        if not ps:
            res["no_contact"].append(base)
        for p in ps:
            if p["Type"] == "Person" and not p["Email"]:
                res["contact_without_email"].append({**base, "contact": p["Contact ID"], "name": p["Name"], "role": p["Role"]})
            if p["Type"] == "Person" and not p["LinkedIn URL"]:
                res["contact_without_linkedin"].append({**base, "contact": p["Contact ID"], "name": p["Name"], "role": p["Role"]})
        miss = [h for h in ("Country", "Website", "Type") if not c[h]]
        if miss:
            res["company_missing_fields"].append({**base, "missing": miss})
        pass
    res["counts"] = {k: len(v) for k, v in res.items() if isinstance(v, list)}
    if limit:
        for k, v in res.items():
            if isinstance(v, list):
                res[k] = v[:limit]
    return res


LAYOUT_MARKER = "How to read a lead (layout of 15 Dec 2026)"
LAYOUT_README = [
    "Each lead is one company for one mandate. Read the Leads sheet from left to right: Mandate and Owner, Fit, Stage, where we wrote (LinkedIn, InMail, Email), their last reply, the Next action, Waiting on and the action's date, the Outcome and its reason; Last contact and Revisit on are at the far right.",
    "Fit: Fit or Not a fit, never blank.",
    "Stage: To contact (no reply yet, whether or not we have written), In conversation (they replied, or we spoke), On hold (not now: they asked us to come back later, or our client paused it), Closed (finished).",
    "Outcome, for leads On hold or Closed: Not now (On hold), or Not a fit, Declined by them, Declined by our client, No response, Do not contact, Company not found, Duplicate, Deal done (Closed). Outcome reason says why, in a few words.",
    "LinkedIn, InMail, Email: Yes once we have written to them on that channel, so you can see which channel is still untried.",
    "Reply received and Reply summary: the date and a one-line summary of their last reply, or of the last call.",
    "Next action and Next action date: what to do next, in a few words. The tool works it out on every save. No reply yet: one message per channel, in the order LinkedIn, InMail, Email, each 7 days after the last (Lists: Days between follow-ups); when the last one goes unanswered, the lead closes as No response. They wrote last: 'Reply to <name>' within a day. We wrote last in a conversation (they replied before, we answered, nothing since): up to 2 follow-ups on the same channel, saying which message of ours is unanswered, then 'No reply to 2 follow-ups' for you to decide. A LinkedIn connection accepted, or an invitation accepted, is not a reply.",
    "Waiting on: whose move it is. Us (they wrote last, or nothing sent yet), Them (we wrote last), Our client (we are waiting for S&M, CRTS, Olive Tree...). Blank when On hold or Closed.",
    "A step agreed with them (a call, something to send by a date) is written in Next action with its date and replaces the rule until something new happens on the lead.",
    "Revisit on: for a lead On hold (or closed with a date to come back), the date to look again; Next action shows 'Revisit' on that day. A new message from them reopens the lead.",
    "Companies: one row per company. The sheets Activity, Sync log, Imports and Lists are hidden; right-click any tab and choose Unhide to look at them, but never type in them.",
    "Companies, Profile: other names of the company come first ('Also known as: ...'), then what we have learned about the company from every conversation, for any mandate (business, size, owner and decision maker, sale intent and timing, conditions, signals). Claude rewrites it from the current profile plus each new reply or call, never from the whole history. Profile as of says when it was last written.",
    "Activity holds every message, call and note, with date and time. Do not type in Company, Country, LinkedIn, InMail, Email, Reply received, Reply summary or Next action: the tool keeps them. Sync log records how far each inbox has been read.",
]
OLD_README_STARTS = ("How to read a lead (layout of 14 Dec 2026)", "Each lead is one company for one mandate. Read the Leads sheet from left to right: Mandate and Owner, Fit, Stage, where we wrote (LinkedIn, InMail, Email), their last reply, the Next action and its date", "How to read a lead (layout of 13 Dec 2026)", "Next action and Next action date: what to do next", "How to read a lead (layout of 12 Dec 2026)", "Each lead is one company for one mandate. Read the Leads sheet from left to right: Mandate and Owner,", "Companies, Profile: other names", "How to read a lead (layout of 11 Dec 2026)", "Fit: Fit or Not a fit, never blank", "Outcome, for leads On hold or Closed", "Revisit on: for a lead On hold",
                     "Companies: one row per company", "How to read a lead (layout of 10 Dec 2026)", "Each lead is one company for one mandate. Read the Leads sheet from left to right: Mandate, Fit,",
                     "Fit: Fit or Not a fit (the row", "Stage: To contact (no reply yet", "LinkedIn, InMail, Email: Yes once", "Reply received and Reply summary:", "Next action and Next action date:",
                     "A step agreed with them", "Revisit on: for a closed lead", "Companies, Profile: what we have learned", "Activity holds every message, call and note",
                     "How to read a lead (simplified 30 Nov 2026)", "Conversations (added 18 Nov 2026)", "Stage says where the lead is", "Closed always has an Outcome", "Milestone is a label",
                     "Waiting on, Do next and Do by", "1. They wrote last", "2. We wrote last", "3. A Next action date", "A reply that says no closes", "Every email and LinkedIn message is one Activity row",
                     "Each lead has one Summary", "Leads that never replied get their Summary", "Sync log records, for each inbox", "How to read a lead (labels revised 17 Nov 2026)")


def doctor(path, user=None):
    """Setup check for a person's environment: can this session use this master? Reads only, except a one-byte test file
    that is created and removed at once to prove the folder is writable."""
    import platform, openpyxl
    rep = {"tool_version": TOOL_VERSION, "python": platform.python_version(), "openpyxl": openpyxl.__version__, "path": os.path.abspath(path)}
    problems, notes = [], []
    if sys.version_info < (3, 8):
        problems.append("Python 3.8 or later is needed")
    if not os.path.isfile(path):
        problems.append("no file at this path: check the database location in the user configuration")
        rep.update(ready=False, problems=problems)
        return rep
    name = os.path.basename(path)
    try:
        write_guard(path)
    except DBError as e:
        problems.append(str(e))
    folder = os.path.dirname(os.path.abspath(path))
    probe = os.path.join(folder, f".dambro-write-test-{os.getpid()}")
    try:
        with open(probe, "w") as fh:
            fh.write("x")
        os.remove(probe)
        rep["folder_writable"] = True
    except OSError as e:
        rep["folder_writable"] = False
        problems.append(f"the folder of the master cannot be written from this session ({e.strerror}): connect the folder with write access")
    try:
        wb = load_workbook(path, read_only=True)
    except Exception as e:
        problems.append(f"the file cannot be opened as an Excel workbook ({type(e).__name__}); if it is a cloud placeholder, make it available offline")
        rep.update(ready=False, problems=problems)
        return rep
    missing = []
    for sheet, cols in SHEETS.items():
        if sheet not in wb.sheetnames:
            missing.append(f"sheet {sheet}")
            continue
        have = {str(c.value).strip() for c in next(wb[sheet].iter_rows(min_row=1, max_row=1)) if c.value}
        missing += [f"{sheet}: {c}" for c in cols if c not in have]
    req = None
    if "Lists" in wb.sheetnames:
        it = wb["Lists"].iter_rows(values_only=True)
        head = [str(h).strip() if h else "" for h in next(it)]
        rows = list(it)
        col = lambda h: [r[head.index(h)] for r in rows if h in head and r[head.index(h)] not in (None, "")]
        owners = col("Owner")
        rep["owners"] = owners
        vals = col(VERSION_LIST)
        req = int(vals[0]) if vals and str(vals[0]).isdigit() else None
        if user and user not in owners:
            problems.append(f"'{user}' is not in the Owner list of the master: add it with add-owner before writing")
    wb.close()
    rep["required_tool_version"] = req
    if req and req > TOOL_VERSION:
        problems.append(f"this tool (release {TOOL_VERSION}) is older than the master requires ({req}): install the latest skills from the shared folder")
    if missing:
        notes.append("the master needs upgrade (missing: " + ", ".join(missing[:8]) + ("…" if len(missing) > 8 else "") + "); run upgrade once, then doctor again")
    rep["missing_structure"] = missing
    rep["ready"] = not problems and not missing
    rep["problems"], rep["notes"] = problems, notes
    return rep


def relayout_leads(wb, done):
    """10 Dec 2026: rebuild the Leads sheet in the new column order, moving every value to its new home.
    Returns notes to add to Activity and profile seeds for Companies (written once the file is a valid master)."""
    from openpyxl.utils import get_column_letter
    from openpyxl.styles import PatternFill
    from openpyxl.formatting.rule import FormulaRule
    from openpyxl.worksheet.datavalidation import DataValidation
    from copy import copy
    ws = wb["Leads"]
    have = [str(c.value).strip() if c.value not in (None, "") else None for c in ws[1]]
    if have[:len(SHEETS["Leads"])] == SHEETS["Leads"] and all(h is None for h in have[len(SHEETS["Leads"]):]):
        return [], {}
    cols = {}
    for idx, h in enumerate(have, 1):          # a header typed twice: keep the column that holds data
        if not h:
            continue
        filled = sum(1 for r in range(2, ws.max_row + 1) if ws.cell(r, idx).value not in (None, ""))
        if h not in cols or filled > cols[h][1]:
            cols[h] = (idx, filled)
    get = lambda r, h: (ws.cell(r, cols[h][0]).value if h in cols else None)
    acts = wb["Activity"]
    ah = {str(c.value).strip(): c.column for c in acts[1] if c.value}
    talked = set()
    for r in range(2, acts.max_row + 1):
        lid = acts.cell(r, ah["Lead ID"]).value
        if lid and (acts.cell(r, ah["Direction"]).value == "In" or acts.cell(r, ah["Type"]).value in ("Call", "Meeting")):
            talked.add(lid)
    stamp = datetime.date.today().strftime("%d/%m/%Y")
    recs, notes, seeds = [], [], {}
    n = {"in_conversation": 0, "to_contact": 0, "outcomes_merged": 0, "notes_moved": 0, "undated_actions_moved": 0, "profile_seeds": 0}
    for r in range(2, ws.max_row + 1):
        lid = get(r, "Lead ID")
        if lid in (None, ""):
            continue
        stage = get(r, "Stage")
        if stage == "Open":
            stage = "In conversation" if lid in talked else "To contact"
        else:
            stage = OLD_STAGES.get(stage, stage)
        if stage == "To contact" and lid in talked:
            stage = "In conversation"
        n["in_conversation" if stage == "In conversation" else "to_contact" if stage == "To contact" else "x"] = n.get("in_conversation" if stage == "In conversation" else "to_contact" if stage == "To contact" else "x", 0) + 1
        fit = get(r, "Fit")
        fit = OLD_FITS.get(fit, fit) if fit else None
        oc, why = get(r, "Outcome"), get(r, "Outcome reason")
        outcome = reason = None
        if stage in ENDED:
            kind, rest = split_outcome(oc, why)
            if not kind:                              # free text with no known kind: keep it all as the reason
                kind, rest = ("Not now" if stage == "On hold" else "Declined by them" if oc else None), "; ".join(str(x) for x in (oc, why) if x) or None
                if not kind:
                    kind, rest = "Not a fit", "no reason recorded"
            if kind == "Not now" or (kind in ("Declined by them",) and re.search(r"\btiming\b|come back|approach(ed)? again|in (a couple of|~?\d+) years|later|not now|for now", str(rest or ""), re.I)):
                kind, stage = "Not now", "On hold"
            if kind == "No response" and rest:
                rest = rest.replace("closed", "closed").strip()
            outcome, reason = kind, (str(rest)[:200] if rest else None)
            n["outcomes_merged"] += 1
        na, nad = get(r, "Next action"), get(r, "Next action date")
        if na and COMPUTED_ACTION.match(str(na)):      # worked out by the tool: recomputed on the next save
            na, nad = None, None
        if na and not nad:
            notes.append((lid, f"Next action noted before {stamp}: {na}", None))
            n["undated_actions_moved"] += 1
            na = None
        if na and stage in ENDED and na != "Revisit":
            na, nad = None, None
        note = get(r, "Original note (verbatim)")
        if note:
            notes.append((lid, "Tracker note, moved from the Leads sheet: " + re.sub(r"\s+", " ", str(note))[:240], str(note)))
            n["notes_moved"] += 1
        rv = get(r, "Needs review")
        if rv:
            notes.append((lid, f"To check: {rv}", None))
        summ, ms = get(r, "Summary"), get(r, "Milestone")
        if (summ and not str(summ).startswith(("No reply yet:", "Closed without a reply:"))) or ms:
            seeds.setdefault(get(r, "Company ID"), []).append((get(r, "Mandate"), summ if summ and not str(summ).startswith(("No reply yet:", "Closed without a reply:")) else None, ms, get(r, "Summary as of")))
        if not fit:
            fit = "Not a fit" if outcome in ("Not a fit", "Company not found") else "Fit"
        rec = {"Stage since": get(r, "Stage since") or (today() if stage in ENDED else None),
               "Lead ID": lid, "Company ID": get(r, "Company ID"), "Mandate": get(r, "Mandate"), "Fit": fit, "Stage": stage, "Outcome": outcome, "Outcome reason": reason,
               "Next action": na, "Next action date": nad, "Revisit on": get(r, "Revisit on"), "Owner": get(r, "Owner"), "Last contact": get(r, "Last contact")}
        for new, olds in (("LinkedIn", ("LinkedIn", "Linkedin")), ("InMail", ("InMail",)), ("Email", ("Email", "Mail"))):
            v = next((get(r, o) for o in olds if get(r, o) not in (None, "")), None)
            rec[new] = "Yes" if str(v or "").strip().lower() in ("yes", "y", "x", "true") else "No"
        for h in ("Reply received", "Reply summary"):
            rec[h] = get(r, h)
        recs.append(rec)
    n["profile_seeds"] = len(seeds)
    idx = wb.sheetnames.index("Leads")
    head = wb["Companies"].cell(1, 1)
    hfont, hfill, halign = copy(head.font), copy(head.fill), copy(head.alignment)
    wb.remove(ws)
    ws = wb.create_sheet("Leads", idx)
    widths = {"Lead ID": 8, "Company ID": 8, "Company": 30, "Country": 13, "Mandate": 22, "Owner": 10, "Fit": 10, "Stage": 15, "LinkedIn": 9, "InMail": 8, "Email": 8,
              "Reply received": 12, "Reply summary": 55, "Waiting on": 11, "Outcome": 20, "Outcome reason": 40, "Last contact": 12, "Next action": 48, "Next action date": 12, "Revisit on": 11, "Stage since": 11}
    for ci, h in enumerate(SHEETS["Leads"], 1):
        c = ws.cell(1, ci, h)
        c.font, c.fill, c.alignment = copy(hfont), copy(hfill), copy(halign)
        ws.column_dimensions[get_column_letter(ci)].width = widths.get(h, 14)
    pos = {h: i for i, h in enumerate(SHEETS["Leads"], 1)}
    for ri, rec in enumerate(recs, 2):
        for h, v in rec.items():
            if v in (None, ""):
                continue
            if isinstance(v, datetime.datetime):
                v = v.date()
            cell = ws.cell(ri, pos[h], v)
            if h in DATE_COLS:
                cell.number_format = "dd-mmm-yy"
    last = len(recs) + 1
    L = get_column_letter(len(SHEETS["Leads"]))
    ws.freeze_panes = "D2"
    ws.auto_filter.ref = f"A1:{L}{max(last, 2)}"
    ls = wb["Lists"]
    heads = {str(c.value).strip(): get_column_letter(c.column) for c in ls[1] if c.value}
    for lst, h in (("Stage", "Stage"), ("Fit", "Fit"), ("Owner", "Owner"), ("Mandate", "Mandate"), ("Outcome", "Outcome"), ("Yes/No", "LinkedIn"), ("Yes/No", "InMail"), ("Yes/No", "Email")):
        if lst in heads:
            col = get_column_letter(pos[h])
            dv = DataValidation(type="list", formula1=f"=Lists!${heads[lst]}$2:${heads[lst]}$60", allow_blank=True)
            ws.add_data_validation(dv)
            dv.add(f"{col}2:{col}5000")
    done.append(f"Leads: sheet rebuilt in the new column order ({len(recs)} leads: {n['in_conversation']} In conversation, {n['to_contact']} To contact; "
                f"{n['outcomes_merged']} outcomes split into Outcome and Outcome reason; {n['notes_moved']} tracker notes, {n['undated_actions_moved']} undated next actions and the review flags moved to Activity as notes; "
                f"{n['profile_seeds']} company profiles started from the old lead summaries)")
    return notes, seeds


def relayout_companies(wb, done):
    """12 Dec 2026: Companies in the new column order, without Also known as (now the first sentence of the profile), Source and Merged into
    (a merged company's row is removed). Nothing else changes."""
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation
    from copy import copy
    ws = wb["Companies"]
    have = [str(c.value).strip() if c.value not in (None, "") else None for c in ws[1]]
    want = SHEETS["Companies"]
    if have[:len(want)] == want and all(h is None for h in have[len(want):]):
        return
    col = {h: i for i, h in enumerate(have, 1) if h}
    get = lambda r, h: ws.cell(r, col[h]).value if h in col else None
    recs, aka_n, merged = [], 0, []
    for r in range(2, ws.max_row + 1):
        cid = get(r, "Company ID")
        if cid in (None, ""):
            continue
        if get(r, "Merged into"):
            merged.append(f"{cid} into {get(r, 'Merged into')}")
            continue
        rec = {h: get(r, h) for h in want}
        aka = get(r, "Also known as")
        if aka and not aka_of(rec.get("Profile")):
            rec["Profile"] = with_aka(rec.get("Profile"), aka)
            aka_n += 1
        recs.append(rec)
    head = ws.cell(1, 1)
    hfont, hfill, halign = copy(head.font), copy(head.fill), copy(head.alignment)
    widths = {"Company ID": 9, "Company name": 34, "Country": 14, "Website": 28, "Domain": 22, "LinkedIn page": 26, "Existence": 14, "Type": 11, "Category": 24,
              "Profile": 80, "Profile as of": 15, "Contacts": 9, "Open leads": 10, "Shares website with": 18}
    idx = wb.sheetnames.index("Companies")
    wb.remove(ws)
    ws = wb.create_sheet("Companies", idx)
    for ci, h in enumerate(want, 1):
        c = ws.cell(1, ci, h)
        c.font, c.fill, c.alignment = copy(hfont), copy(hfill), copy(halign)
        ws.column_dimensions[get_column_letter(ci)].width = widths.get(h, 16)
    for ri, rec in enumerate(recs, 2):
        for ci, h in enumerate(want, 1):
            v = rec.get(h)
            if v in (None, "") or (isinstance(v, str) and v.startswith("=")):
                continue
            ws.cell(ri, ci, v)
    ws.freeze_panes = "C2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(want))}{max(len(recs) + 1, 2)}"
    ls = wb["Lists"]
    heads = {str(c.value).strip(): get_column_letter(c.column) for c in ls[1] if c.value}
    for lst, h in (("Company type", "Type"),):
        if lst in heads:
            L = get_column_letter(want.index(h) + 1)
            dv = DataValidation(type="list", formula1=f"=Lists!${heads[lst]}$2:${heads[lst]}$60", allow_blank=True)
            ws.add_data_validation(dv)
            dv.add(f"{L}2:{L}5000")
    done.append(f"Companies: columns reordered; Also known as moved into the profile ({aka_n} companies); Source, Merged into and Existence removed"
                + (f"; merged rows removed: {', '.join(merged)}" if merged else ""))


def upgrade(path, by):
    """Bring an older master to the current structure and labels. Safe to run twice."""
    from openpyxl.worksheet.datavalidation import DataValidation
    from openpyxl.utils import get_column_letter
    from copy import copy
    stamp0 = file_stamp(path)
    wb = load_workbook(path)
    version_guard(required_version(wb))
    done = []
    pending_notes, pending_seeds = [], {}
    relayout_companies(wb, done)
    for sheet, cols in SHEETS.items():
        if sheet not in wb.sheetnames:
            ref_ws = wb["Imports"]
            ws = wb.create_sheet(sheet, index=wb.sheetnames.index("Imports"))
            for i, h in enumerate(cols, 1):
                cell = ws.cell(1, i, h)
                ref = ref_ws.cell(1, 1)
                cell.font, cell.fill, cell.alignment = copy(ref.font), copy(ref.fill), copy(ref.alignment)
                ws.column_dimensions[get_column_letter(i)].width = 40 if h == "Notes" else 18
            ws.freeze_panes = "A2"
            done.append(f"{sheet}: sheet added")
        ws = wb[sheet]
        if sheet in ("Leads", "Companies"):
            continue                  # rebuilt as a whole (Companies above, Leads below once the lists are right)
        have = [str(c.value).strip() for c in ws[1] if c.value not in (None, "")]
        for h in cols:
            if h not in have:
                col = ws.max_column + 1
                cell = ws.cell(1, col, h)
                ref = ws.cell(1, 1)
                cell.font, cell.fill, cell.alignment = copy(ref.font), copy(ref.fill), copy(ref.alignment)
                ws.column_dimensions[get_column_letter(col)].width = 26 if h == "Do next" else 60 if (sheet, h) == ("Leads", "Summary") else 14 if sheet == "Leads" else 22
                if h in DATE_COLS:
                    for r in range(2, ws.max_row + 1):
                        ws.cell(r, col).number_format = "dd-mmm-yy"
                have.append(h)
                done.append(f"{sheet}: added column '{h}'")
    ls = wb["Lists"]
    heads = {str(c.value).strip(): c.column for c in ls[1] if c.value}

    def set_list(name, values, keep_existing=False):
        col = heads.get(name)
        if not col:
            col = ls.max_column + 1
            cell = ls.cell(1, col, name)
            ref = ls.cell(1, 1)
            cell.font, cell.fill = copy(ref.font), copy(ref.fill)
            ls.column_dimensions[get_column_letter(col)].width = 44 if name == "Setting" else 26
            heads[name] = col
        current = [ls.cell(r, col).value for r in range(2, 2 + len(values))]
        if keep_existing:
            changed = False
            for i, v in enumerate(values):
                if ls.cell(2 + i, col).value in (None, ""):
                    ls.cell(2 + i, col).value = v
                    changed = True
            if changed:
                done.append(f"Lists: {name} filled")
        elif current != values or ls.cell(2 + len(values), col).value not in (None, ""):
            for r in range(2, 61):
                ls.cell(r, col).value = values[r - 2] if r - 2 < len(values) else None
            done.append(f"Lists: {name} set to {values}")
        return col

    set_list("Stage", STAGES)
    set_list("Outcome", OUTCOME_STARTS)
    set_list("Fit", FITS)
    chans = [v for v in ([ls.cell(r, heads["Channel"]).value for r in range(2, 61)] if "Channel" in heads else []) if v]
    if "InMail" not in chans:
        set_list("Channel", ["Email", "LinkedIn", "InMail"] + [c for c in chans if c not in ("Email", "LinkedIn", "InMail")])
    if "Yes/No" not in heads:
        set_list("Yes/No", ["Yes", "No"])
    if "Milestone" in heads:                   # 10 Dec 2026: milestones were dropped
        for r in range(1, 61):
            ls.cell(r, heads["Milestone"]).value = None
        heads.pop("Milestone")
        done.append("Lists: Milestone removed")
    tcol = set_list("Company type", ["Company", "Investor", "Individual"])
    old_settings = [ls.cell(r, heads["Setting"]).value for r in range(2, 2 + len(SETTINGS))] if "Setting" in heads else None
    set_list("Setting", [k for k, _ in SETTINGS])
    set_list("Days", [v for _, v in SETTINGS], keep_existing=old_settings == [k for k, _ in SETTINGS])
    pending_notes, pending_seeds = relayout_leads(wb, done)
    from openpyxl.formatting.formatting import ConditionalFormattingList
    if len(wb["Leads"].conditional_formatting):
        wb["Leads"].conditional_formatting = ConditionalFormattingList()
        done.append("Leads: row colours removed")
    ws = wb["Companies"]
    ccol = get_column_letter([c.column for c in ws[1] if c.value == "Type"][0])
    L = get_column_letter(tcol)
    if not any(f"Lists!${L}$2" in str(dv.formula1) for dv in ws.data_validations.dataValidation):
        dv = DataValidation(type="list", formula1=f"=Lists!${L}$2:${L}$60", allow_blank=True)
        ws.add_data_validation(dv)
        dv.add(f"{ccol}2:{ccol}5000")
        done.append("Companies: dropdown added to Type")
    hidden = [n for n in HIDDEN_SHEETS if n in wb.sheetnames and wb[n].sheet_state != "hidden"]
    if hidden:
        wb.active = wb.sheetnames.index("Leads")
        for n in wb.sheetnames:
            wb[n].sheet_view.tabSelected = (n == "Leads")
        for n in hidden:
            wb[n].sheet_state = "hidden"
        done.append(f"Sheets hidden (the tool still uses them): {', '.join(hidden)}")
    rd = wb["README"]
    if not any(str(c.value) == LAYOUT_MARKER for c in rd["A"] if c.value):
        for c in rd["A"]:
            if str(c.value or "").startswith(OLD_README_STARTS + ("Closed means rejected",)):
                c.value = None
        r = rd.max_row + 2
        for k, t in enumerate([LAYOUT_MARKER] + LAYOUT_README):
            cell = rd.cell(r + k, 1, t)
            cell.font = copy(rd.cell(5, 1).font if k == 0 else rd.cell(3, 1).font)
            cell.alignment = copy(rd.cell(3, 1).alignment)
        done.append("README: lead rules rewritten for the 15 Dec 2026 layout")
    lsv = wb["Lists"]
    vcol = next((c.column for c in lsv[1] if str(c.value or "").strip() == VERSION_LIST), None)
    if vcol is None:
        vcol = lsv.max_column + 1
        cell = lsv.cell(1, vcol, VERSION_LIST)
        cell.font, cell.fill = copy(lsv.cell(1, 1).font), copy(lsv.cell(1, 1).fill)
        lsv.column_dimensions[get_column_letter(vcol)].width = 22
    cur = required_version(wb)
    if not cur or cur < TOOL_VERSION:
        lsv.cell(2, vcol, TOOL_VERSION)
        done.append(f"Lists: minimum tool version set to {TOOL_VERSION}")
    ov = wb["Overview"]
    if False:          # since 11 Dec 2026 the Overview holds values written on every save (write_overview)
        for row in ov.iter_rows():
            for c in row:
                c.value = None
        body, head = copy(wb["README"].cell(3, 1).font), (copy(wb["Companies"].cell(1, 1).font), copy(wb["Companies"].cell(1, 1).fill))
        lcol = {h: get_column_letter(SHEETS["Leads"].index(h) + 1) for h in SHEETS["Leads"]}
        mcol_letter = get_column_letter(heads["Mandate"])
        ov["A1"] = "Dambro master database: overview (formulas; they update when the file is opened in Excel)"
        ov["A1"].font = copy(wb["README"].cell(5, 1).font)
        titles = ["Leads by mandate and stage"] + STAGES + ["Total", "Fit", "Not a fit", "Replied", "Agreed steps or replies due"]
        for k, t in enumerate(titles):
            c = ov.cell(3, 1 + k, t)
            c.font, c.fill = head
        M, ST, FT, RR, NA, ND = lcol["Mandate"], lcol["Stage"], lcol["Fit"], lcol["Reply received"], lcol["Next action"], lcol["Next action date"]
        for k in range(15):
            r = 4 + k
            ov.cell(r, 1, f'=IF(Lists!${mcol_letter}${2 + k}="","",Lists!${mcol_letter}${2 + k})').font = body
            for si, stg in enumerate(STAGES):
                ov.cell(r, 2 + si, f'=IF($A{r}="","",COUNTIFS(Leads!${M}:${M},$A{r},Leads!${ST}:${ST},"{stg}"))').font = body
            ov.cell(r, 2 + len(STAGES), f'=IF($A{r}="","",COUNTIF(Leads!${M}:${M},$A{r}))').font = body
            ov.cell(r, 3 + len(STAGES), f'=IF($A{r}="","",COUNTIFS(Leads!${M}:${M},$A{r},Leads!${FT}:${FT},"Fit"))').font = body
            ov.cell(r, 4 + len(STAGES), f'=IF($A{r}="","",COUNTIFS(Leads!${M}:${M},$A{r},Leads!${FT}:${FT},"Not a fit"))').font = body
            ov.cell(r, 5 + len(STAGES), f'=IF($A{r}="","",COUNTIFS(Leads!${M}:${M},$A{r},Leads!${RR}:${RR},"<>"))').font = body
            ov.cell(r, 6 + len(STAGES), f'=IF($A{r}="","",COUNTIFS(Leads!${M}:${M},$A{r},Leads!${ND}:${ND},"<="&TODAY(),Leads!${ST}:${ST},"<>Closed"))').font = body
        ov.column_dimensions["A"].width = 32
        for k in range(2, 12):
            ov.column_dimensions[get_column_letter(k)].width = 15
        done.append("Overview: rebuilt as a table of mandates by stage")
    structural = bool(done)
    folder = os.path.join(os.path.dirname(os.path.abspath(path)), "backups")
    backup = None
    if structural:
        write_guard(path)
        if file_stamp(path) != stamp0:
            raise DBError("the master changed on disk during the upgrade. Nothing was written. Run upgrade again.")
        os.makedirs(folder, exist_ok=True)
        backup = f"{os.path.splitext(os.path.basename(path))[0]}.before-upgrade-{datetime.datetime.now():%Y%m%d-%H%M%S}.xlsx"
        shutil.copy2(path, os.path.join(folder, backup))
        try:
            wb.calculation.fullCalcOnLoad = True
        except Exception:
            pass
        tmp = path + ".tmp.xlsx"
        wb.save(tmp)
        rep = Master(tmp).integrity()
        if rep["errors"]:
            os.remove(tmp)
            raise DBError("upgrade aborted, master left untouched: " + "; ".join(rep["errors"][:10]))
        if file_stamp(path) != stamp0:
            os.remove(tmp)
            raise DBError("the master changed on disk during the upgrade. Nothing was written. Run upgrade again.")
        os.replace(tmp, path)
    db = Master(path)
    for lid, summary, message in pending_notes:
        db.append("Activity", {"Date": today(), "Date exact?": "Yes", "Lead ID": lid, "Type": "Note", "Summary": summary[:SUMMARY_MAX], "Message": message, "By": by})
    for cid, items in pending_seeds.items():
        c = db.company.get(cid)
        if not c or c.get("Profile"):
            continue
        lines = [f"[{m}] " + "; ".join(x for x in (sm, f"Milestone: {ms}" if ms else None) if x) for m, sm, ms, _ in items]
        asof = max([a for *_, a in items if a] or [None], key=lambda d: d or datetime.date(1900, 1, 1))
        db.update("Companies", c, "Profile", ("Started from the old lead summaries; to be rewritten from the conversations.\n" + "\n".join(lines))[:PROFILE_MAX])
        db.update("Companies", c, "Profile as of", (asof.strftime("%Y-%m-%d") + " 00:00") if asof else None)
    moved = 0
    rx = re.compile(r"\bin-?mail\b|via sales navigator|sales navigator (inbox|message)", re.I)
    for a in db.rows["Activity"]:
        if a["Channel"] == "LinkedIn" and rx.search(str(a["Summary"] or "")) and not re.search(r"regular linkedin", str(a["Summary"] or ""), re.I):
            db.update("Activity", a, "Channel", "InMail")
            moved += 1
    if moved:
        done.append(f"Activity: {moved} LinkedIn messages recognised as InMail (Sales Navigator)")
    if pending_notes:
        done.append(f"Activity: {len(pending_notes)} notes added (tracker notes, undated next actions, review flags)")
    if structural:
        derive_leads(db)              # rewrite names, counts and the Overview in the rebuilt sheets
    res = db.save(by)
    if res.get("saved"):
        done.append(f"Leads: channel columns, last reply and next actions worked out ({res['cells_written']} cells); closed as No response: {len(getattr(db, 'closed_no_response', []))}")
    if not done:
        return {"upgraded": False, "reason": "already at the current structure"}
    return {"upgraded": True, "by": by, "backup": os.path.join("backups", backup) if backup else res.get("backup"), "changes": done}


# ---------------------------------------------------------------- read views
def mail_queries(db, mandate=None, owner=None, scope="contacted", per_query=40):
    """Search terms that find only mail with lead companies, grouped into a few mailbox queries.
    One term per company domain; for a contact on a personal or shared domain (gmail, outlook...), the full address.
    'contacted' covers leads with any recorded contact (written to, in conversation, or closed after outreach); 'all' adds leads not contacted yet."""
    acts = {}
    for a in db.rows["Activity"]:
        if a["Type"] in TOUCH_TYPES:
            acts.setdefault(a["Lead ID"], []).append(a)
    terms = {}
    for l in db.rows["Leads"]:
        if (mandate and l["Mandate"] != mandate) or (owner and l["Owner"] != owner):
            continue
        if scope == "contacted" and not acts.get(l["Lead ID"]) and l["Stage"] != "In conversation" and not any(l[col] == "Yes" for col, _ in CHANNEL_COLS):
            continue
        if str(l["Outcome"] or "").startswith(("Duplicate", "Not a fit", "Company not found")) and not acts.get(l["Lead ID"]):
            continue
        c = db.company.get(l["Company ID"]) or {}
        dom = (c.get("Domain") or "").lower().strip()
        if dom and dom not in IGNORED_DOMAINS:
            terms.setdefault(dom, set()).add(l["Lead ID"])
        for p in db.contacts_of(l["Company ID"]):
            e = (p["Email"] or "").lower().strip()
            if not e or "@" not in e:
                continue
            d = e.split("@", 1)[1]
            if d in IGNORED_DOMAINS or d != dom:
                terms.setdefault(d if d not in IGNORED_DOMAINS else e, set()).add(l["Lead ID"])
    keys = sorted(terms)
    per_query = max(1, per_query)
    queries = [" OR ".join(f"participants:{t}" for t in keys[i:i + per_query]) for i in range(0, len(keys), per_query)]
    return {"terms": len(keys), "queries": queries, "term_leads": {t: sorted(v) for t, v in sorted(terms.items())},
            "how_to_use": "Outlook: run each query with outlook_email_search (query only, no folder; add afterDateTime=read_from for an update) and page to the end. "
                          "Gmail: use the same terms as 'from:t OR to:t'. Match each hit back to its lead with term_leads (a term with several leads: decide from the content, or ask)."}


def lead_view(db, l, with_activity=False):
    c = db.company.get(l["Company ID"], {})
    v = {"lead": l["Lead ID"], "company_id": l["Company ID"], "company": c.get("Company name"), "aka": c.get("Also known as"), "country": c.get("Country"), "website": c.get("Website"),
         "existence": c.get("Existence"), "type": c.get("Type"), "category": c.get("Category"), "linkedin_page": c.get("LinkedIn page"), "mandate": l["Mandate"], "fit": l["Fit"], "stage": l["Stage"],
         "contacted": {col: l[col] for col, _ in CHANNEL_COLS}, "reply_received": l["Reply received"], "reply_summary": l["Reply summary"], "waiting_on": l["Waiting on"],
         "next_action": l["Next action"], "next_action_date": l["Next action date"], "agreed_step": bool(l["Next action"] and not COMPUTED_ACTION.match(l["Next action"])),
         "last_contact": l["Last contact"], "outcome": l["Outcome"], "outcome_reason": l["Outcome reason"], "revisit_on": l["Revisit on"], "owner": l["Owner"],
         "profile": c.get("Profile"), "profile_as_of": c.get("Profile as of"), "profile_state": profile_state(db, c) if c else None,
         "contacts": [{"id": p["Contact ID"], "name": p["Name"], "role": p["Role"], "email": p["Email"], "linkedin": p["LinkedIn URL"], "type": p["Type"], "priority": p["Priority (1-3)"], "status": p["Status"]} for p in db.contacts_of(l["Company ID"])],
         "other_mandates": [{"lead": o["Lead ID"], "mandate": o["Mandate"], "stage": o["Stage"], "fit": o["Fit"], "outcome": o["Outcome"]} for o in db.leads_of(l["Company ID"]) if o["Lead ID"] != l["Lead ID"]]}
    if with_activity:
        v["activity"] = [{"id": a["Activity ID"], "date": a["Date"], "time": a.get("Time"), "exact": a["Date exact?"], "contact": a["Contact ID"], "channel": a["Channel"], "direction": a["Direction"], "type": a["Type"],
                          "summary": a["Summary"], "by": a["By"], "has_text": bool(a.get("Message")), "source_id": a.get("Source ID"), "thread_id": a.get("Thread ID")}
                         for a in db.rows["Activity"] if a["Lead ID"] == l["Lead ID"]]
    return v


def out(obj):
    print(json.dumps(obj, indent=1, default=str, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser(description="Dambro master database tool")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("check"); p.add_argument("master")
    p = sub.add_parser("queue"); p.add_argument("master"); p.add_argument("--mandate", required=True); p.add_argument("--stage", default="To contact"); p.add_argument("--fit"); p.add_argument("--limit", type=int, default=0)
    p.add_argument("--include-contacted", action="store_true", help="with To contact: also leads already written to (by default only those never contacted)")
    p = sub.add_parser("profiles-due"); p.add_argument("master"); p.add_argument("--mandate"); p.add_argument("--owner"); p.add_argument("--limit", type=int, default=0)
    p = sub.add_parser("unreviewed"); p.add_argument("master"); p.add_argument("--mandate"); p.add_argument("--owner"); p.add_argument("--person"); p.add_argument("--limit", type=int, default=0)
    p = sub.add_parser("duplicates"); p.add_argument("master")
    p = sub.add_parser("who"); p.add_argument("master"); p.add_argument("--email"); p.add_argument("--name"); p.add_argument("--linkedin"); p.add_argument("--domain")
    p = sub.add_parser("thread"); p.add_argument("master"); p.add_argument("--lead", required=True)
    p = sub.add_parser("sync-scope"); p.add_argument("master"); p.add_argument("--mandate"); p.add_argument("--owner")
    p = sub.add_parser("mail-queries"); p.add_argument("master"); p.add_argument("--mandate"); p.add_argument("--owner"); p.add_argument("--scope", default="contacted", choices=["contacted", "all"]); p.add_argument("--terms", type=int, default=40)
    p = sub.add_parser("last-checked"); p.add_argument("master"); p.add_argument("--account")
    p = sub.add_parser("doctor"); p.add_argument("master"); p.add_argument("--user")
    p = sub.add_parser("needs"); p.add_argument("master"); p.add_argument("--mandate"); p.add_argument("--stage", action="append"); p.add_argument("--limit", type=int, default=0)
    p = sub.add_parser("upgrade"); p.add_argument("master"); p.add_argument("--by", required=True)
    for name in ("plan-enrich", "apply-enrich"):
        p = sub.add_parser(name); p.add_argument("master"); p.add_argument("input"); p.add_argument("--map", required=True); p.add_argument("--sheet"); p.add_argument("--decisions"); p.add_argument("--header-row", type=int)
        if name == "plan-enrich":
            p.add_argument("--out")
        else:
            p.add_argument("--by", required=True); p.add_argument("--source")
    for name in ("todo", "due"):
        p = sub.add_parser(name); p.add_argument("master"); p.add_argument("--mandate"); p.add_argument("--on"); p.add_argument("--limit", type=int, default=0); p.add_argument("--owner")
    p = sub.add_parser("refresh"); p.add_argument("master"); p.add_argument("--by", required=True)
    p = sub.add_parser("show"); p.add_argument("master"); p.add_argument("--lead"); p.add_argument("--company"); p.add_argument("--text")
    for name in ("plan-import", "apply-import"):
        p = sub.add_parser(name); p.add_argument("master"); p.add_argument("input"); p.add_argument("--mandate", required=True); p.add_argument("--map", required=True); p.add_argument("--sheet"); p.add_argument("--decisions")
        p.add_argument("--header-row", type=int); p.add_argument("--colours"); p.add_argument("--outcome"); p.add_argument("--update-status", action="store_true"); p.add_argument("--country")
        if name == "plan-import":
            p.add_argument("--out")
        else:
            p.add_argument("--by", required=True); p.add_argument("--approved", action="store_true"); p.add_argument("--owner"); p.add_argument("--source")
        p.add_argument("--type")
    p = sub.add_parser("apply"); p.add_argument("master"); p.add_argument("ops"); p.add_argument("--by", required=True)
    p = sub.add_parser("add-mandate"); p.add_argument("master"); p.add_argument("--name", required=True); p.add_argument("--by", required=True)
    p = sub.add_parser("add-owner"); p.add_argument("master"); p.add_argument("--name", required=True); p.add_argument("--by", required=True)
    a = ap.parse_args()
    try:
        if a.cmd == "upgrade":
            out(upgrade(a.master, a.by))
            return
        if a.cmd == "doctor":
            out(doctor(a.master, a.user))
            return
        db = Master(a.master)
        if a.cmd == "duplicates":
            out(find_duplicates(db))
        elif a.cmd == "who":
            out(who(db, a.email, a.name, a.linkedin, a.domain))
        elif a.cmd == "thread":
            l = db.lead.get(a.lead)
            if not l:
                raise DBError(f"lead '{a.lead}' does not exist")
            acts = sorted([x for x in db.rows["Activity"] if x["Lead ID"] == a.lead], key=lambda x: (x["Date"] or datetime.date(1900, 1, 1), str(x.get("Time") or ""), x["Activity ID"]))
            out({"lead": a.lead, "company": db.company[l["Company ID"]]["Company name"], "mandate": l["Mandate"], "stage": l["Stage"],
                 "profile": db.company[l["Company ID"]].get("Profile"), "profile_as_of": db.company[l["Company ID"]].get("Profile as of"), "profile_state": profile_state(db, db.company[l["Company ID"]]),
                 "contacts": [{"id": p["Contact ID"], "name": p["Name"], "email": p["Email"], "linkedin": p["LinkedIn URL"]} for p in db.contacts_of(l["Company ID"])],
                 "messages": [{"id": x["Activity ID"], "date": x["Date"], "time": x.get("Time"), "direction": x["Direction"], "channel": x["Channel"], "type": x["Type"],
                               "summary": x["Summary"], "text": x.get("Message"), "source_id": x.get("Source ID"), "thread_id": x.get("Thread ID"),
                               "placeholder_without_text": x["Type"] in ("Message", "Follow-up", "Reply") and not x.get("Message")} for x in acts]})
        elif a.cmd == "mail-queries":
            out(mail_queries(db, a.mandate, a.owner, a.scope, a.terms))
        elif a.cmd == "sync-scope":
            res = []
            for l in db.rows["Leads"]:
                if (a.mandate and l["Mandate"] != a.mandate) or (a.owner and l["Owner"] != a.owner):
                    continue
                c = db.company[l["Company ID"]]
                acts = [x for x in db.rows["Activity"] if x["Lead ID"] == l["Lead ID"] and x["Type"] in ("Message", "Follow-up", "Reply")]
                if not acts and not any(l[col] == "Yes" for col, _ in CHANNEL_COLS):
                    continue          # never contacted
                res.append({"lead": l["Lead ID"], "company": c["Company name"], "domain": c["Domain"], "mandate": l["Mandate"], "stage": l["Stage"], "owner": l["Owner"],
                            "contacts": [{"id": p["Contact ID"], "name": p["Name"], "email": p["Email"], "linkedin": p["LinkedIn URL"]} for p in db.contacts_of(c["Company ID"])],
                            "channels": sorted({x["Channel"] for x in acts if x["Channel"]}), "messages_stored": len(acts),
                            "messages_without_text": sum(1 for x in acts if not x.get("Message")), "threads": sorted({x["Thread ID"] for x in acts if x.get("Thread ID")}),
                            "replied": any(x["Direction"] == "In" for x in acts), "profile_state": profile_state(db, c),
                            "last_stored": max([f"{x['Date']:%Y-%m-%d} {str(x.get('Time') or '')[:5]}".strip() for x in acts if x["Date"]] or [None]),
                            "last_stored_by_channel": {ch: max(f"{x['Date']:%Y-%m-%d} {str(x.get('Time') or '')[:5]}".strip() for x in acts if x["Date"] and x["Channel"] == ch)
                                                       for ch in sorted({x["Channel"] for x in acts if x["Channel"] and x["Date"]})}})
            res.sort(key=lambda r: (0 if r["stage"] == "In conversation" else 1 if r["replied"] else 2 if r["stage"] == "To contact" else 3, -r["messages_without_text"], r["lead"]))
            out({"leads": len(res), "with_placeholders_to_complete": sum(1 for r in res if r["messages_without_text"]),
                 "profiles_missing_or_due": sum(1 for r in res if r["profile_state"] in ("missing", "due")),
                 "order": "leads in conversation first, then closed leads that replied, then leads written to and waiting, then closed ones",
                 "rule": "open a conversation only if its newest message (shown in the inbox list) is newer than last_stored_by_channel for that lead; otherwise it is already in the database",
                 "scope": res})
        elif a.cmd == "last-checked":
            out(last_checked(db, a.account))
        elif a.cmd == "needs":
            out(find_gaps(db, a.mandate, a.stage, a.limit))
        elif a.cmd in ("plan-enrich", "apply-enrich"):
            mapping = json.loads(open(a.map).read() if os.path.isfile(a.map) else a.map)
            decisions = json.loads(open(a.decisions).read() if a.decisions and os.path.isfile(a.decisions) else (a.decisions or "{}"))
            plan = plan_import(db, a.input, None, mapping, a.sheet, decisions, enrich=True, header_row=a.header_row)
            brief = {k: plan[k] for k in ("input", "rows_read", "companies_in_file", "counts", "columns_not_imported")}
            brief["needs_decision"] = [{"row": g["rows"][0], "name": g["name"], "why": g["why"], "candidates": g["candidates"]} for g in plan["items"] if g["action"] == "held"]
            brief["unmatched"] = [{"row": g["rows"][0], "name": g["name"]} for g in plan["items"] if g["action"] == "unmatched"]
            brief["invalid"] = [{"row": g["rows"][0], "why": g["why"]} for g in plan["items"] if g["action"] == "invalid"]
            brief["warnings"] = [w for g in plan["items"] for w in g.get("warnings", [])]
            if a.cmd == "plan-enrich":
                if a.out:
                    json.dump(plan, open(a.out, "w"), indent=1, default=str, ensure_ascii=False)
                brief["will_enrich"] = [{"row": g["rows"][0], "name": g["name"], "company": g["match"], "matched_as": g["match_name"], "why": g["why"], "contacts_in_file": len(g["contacts"])} for g in plan["items"] if g["action"] == "enrich"][:200]
                out(brief)
            else:
                res = apply_import(db, plan, a.by, source=a.source, enrich=True)
                res["not_applied"] = brief["needs_decision"] + brief["unmatched"] + brief["invalid"]
                res["save"] = db.save(a.by)
                out(res)
        elif a.cmd == "check":
            rep = db.integrity()
            open_ = [l for l in db.rows["Leads"] if l["Stage"] not in ENDED]
            rep["info"] = {"companies": len(db.rows["Companies"]), "contacts": len(db.rows["Contacts"]), "leads": len(db.rows["Leads"]), "activity": len(db.rows["Activity"]),
                           "profiles_missing_or_due": sum(1 for c in db.alive() if profile_state(db, c) in ("missing", "due")),
                           "mandates": db.lists.get("Mandate", []), "owners": db.lists.get("Owner", []),
                           "tool_version": TOOL_VERSION, "required_tool_version": db.required_version}
            if db.required_version and db.required_version > TOOL_VERSION:
                rep["errors"].insert(0, f"this tool (release {TOOL_VERSION}) is older than the master requires ({db.required_version}): install the latest skills before writing")
            out(rep)
            sys.exit(1 if rep["errors"] else 0)
        if a.cmd == "queue":
            dnc = {l["Company ID"] for l in db.rows["Leads"] if str(l["Outcome"] or "").startswith("Do not contact")}
            fit = norm_fit(a.fit) if a.fit else None
            a.stage = OLD_STAGES.get(a.stage, a.stage)
            sel = [l for l in db.rows["Leads"] if l["Mandate"] == a.mandate and l["Stage"] == a.stage and l["Company ID"] not in dnc and (not fit or l["Fit"] == fit)
                   and (a.stage != "To contact" or a.include_contacted or not any(l[col] == "Yes" for col, _ in CHANNEL_COLS))]
            if a.mandate not in db.lists.get("Mandate", []):
                raise DBError(f"mandate '{a.mandate}' not found. Existing: {db.lists.get('Mandate', [])}")
            out({"mandate": a.mandate, "stage": a.stage, "total": len(sel), "leads": [lead_view(db, l) for l in (sel[:a.limit] if a.limit else sel)]})
        elif a.cmd in ("todo", "due"):
            out(todo(db, a.mandate, to_date(a.on) if a.on else None, a.limit, getattr(a, "owner", None)))
        elif a.cmd == "refresh":
            derive_leads(db)
            out({"refreshed": True, "closed_no_response": getattr(db, "closed_no_response", []), "save": db.save(a.by)})
        elif a.cmd == "profiles-due":
            out(profiles_due(db, a.mandate, a.owner, a.limit))
        elif a.cmd == "unreviewed":
            out(unreviewed(db, a.mandate, a.owner, a.limit, a.person))
        elif a.cmd == "show":
            if a.lead:
                if a.lead not in db.lead:
                    raise DBError(f"lead '{a.lead}' does not exist")
                out(lead_view(db, db.lead[a.lead], True))
            else:
                if a.company:
                    cs = [db.company[db.survivor(a.company)]] if a.company in db.company else []
                else:
                    t = norm_name(a.text or ""); raw = (a.text or "").lower()
                    cs = [c for c in db.alive() if (t and (t in norm_name(c["Company name"]) or t in norm_name(c["Also known as"] or ""))) or (raw and c["Domain"] and raw in c["Domain"])]
                    for p in db.rows["Contacts"]:
                        if not p["Merged into"] and raw and ((p["Name"] and raw in p["Name"].lower()) or (p["Email"] and raw in p["Email"].lower())) and db.company.get(p["Company ID"]) not in cs:
                            cs.append(db.company[p["Company ID"]])
                out({"matches": len(cs), "companies": [{"company_id": c["Company ID"], "company": c["Company name"], "aka": c["Also known as"], "country": c["Country"], "domain": c["Domain"], "existence": c["Existence"],
                                                         "leads": [lead_view(db, l, len(cs) == 1) for l in db.leads_of(c["Company ID"])]} for c in cs[:25]]})
        elif a.cmd in ("plan-import", "apply-import"):
            mapping = json.loads(open(a.map).read() if os.path.isfile(a.map) else a.map)
            decisions = json.loads(open(a.decisions).read() if a.decisions and os.path.isfile(a.decisions) else (a.decisions or "{}"))
            colours = json.loads(open(a.colours).read() if a.colours and os.path.isfile(a.colours) else (a.colours or "{}"))
            plan = plan_import(db, a.input, a.mandate, mapping, a.sheet, decisions, default_type=a.type, header_row=a.header_row, colours=colours, default_country=a.country)
            if a.cmd == "plan-import":
                if a.out:
                    json.dump(plan, open(a.out, "w"), indent=1, default=str, ensure_ascii=False)
                brief = {k: plan[k] for k in ("input", "sheet", "sheets_in_file", "header_row", "encoding", "row_colours", "colours_applied", "mandate", "rows_read", "companies_in_file", "counts", "columns_not_imported")}
                brief["already_contacted_per_file"] = {"new_leads": sum(1 for g in plan["items"] if g.get("contacted") and g["action"] in ("new-company", "new-lead")),
                                                       "without_a_date": sum(1 for g in plan["items"] if g.get("contacted") and not g.get("contact_date") and g["action"] in ("new-company", "new-lead"))}
                stale = []
                for g in plan["items"]:
                    if g["action"] == "already-in-mandate" and g.get("contacted") and db.lead.get(g.get("lead")) and db.lead[g["lead"]]["Stage"] == "To contact" and not any(db.lead[g["lead"]][col] == "Yes" for col, _ in CHANNEL_COLS):
                        stale.append({"row": g["rows"][0], "name": g["name"], "lead": g["lead"], "master_stage": db.lead[g["lead"]]["Stage"], "file_says": "contacted via " + ", ".join(g["contacted"])})
                brief["file_newer_than_master"] = stale
                brief["replies_in_file"] = {"companies": sum(1 for g in plan["items"] if g.get("replies")), "without_a_date": sum(1 for g in plan["items"] for rp in g.get("replies", []) if not rp["date"]),
                                            "dates_swapped_back": sum(1 for g in plan["items"] for rp in g.get("replies", []) if rp["swapped"])}
                brief["needs_decision"] = [{"row": g["rows"][0], "name": g["name"], "country": g["country"], "domain": g["domain"], "why": g["why"], "candidates": g["candidates"]} for g in plan["items"] if g["action"] == "held"]
                brief["blocked"] = [{"row": g["rows"][0], "name": g["name"], "why": g["why"]} for g in plan["items"] if g["action"] == "blocked"]
                brief["invalid"] = [{"row": g["rows"][0], "why": g["why"]} for g in plan["items"] if g["action"] == "invalid"]
                brief["already_in_mandate"] = [{"row": g["rows"][0], "name": g["name"], "why": g["why"]} for g in plan["items"] if g["action"] == "already-in-mandate"]
                brief["in_other_mandates"] = [{"row": g["rows"][0], "name": g["name"], "company": g["match"], "other": g["other_mandates"]} for g in plan["items"] if g.get("other_mandates")]
                brief["warnings"] = [w for g in plan["items"] for w in g.get("warnings", [])]
                out(brief)
            else:
                res = apply_import(db, plan, a.by, a.approved, a.owner, a.source, outcome=a.outcome, update_status=a.update_status)
                res["not_imported"] = [{"row": g["rows"][0], "name": g.get("name"), "action": g["action"], "why": g["why"]} for g in plan["items"] if g["action"] in ("held", "blocked", "invalid", "skip")]
                res["save"] = db.save(a.by)
                out(res)
        elif a.cmd == "apply":
            ops = json.load(open(a.ops, encoding="utf-8"))
            if not isinstance(ops, list) or not ops:
                raise DBError("the ops file must be a non-empty JSON list")
            results = run_ops(db, ops, a.by)
            out({"results": results, "save": db.save(a.by)})
        elif a.cmd == "add-owner":
            name = a.name.strip()
            if not re.fullmatch(r"[A-Za-zÀ-ÿ' .-]{2,40}", name):
                raise DBError(f"owner '{name}' is not a plain name")
            if name in db.lists.get("Owner", []):
                raise DBError(f"owner '{name}' already exists")
            ls = db.wb["Lists"]
            col = [c.column for c in ls[1] if c.value == "Owner"][0]
            r = 2
            while ls.cell(r, col).value not in (None, ""):
                r += 1
            ls.cell(r, col).value = name
            db.changes.append({"sheet": "Lists", "row": r, "column": "Owner", "colidx": col, "old": None, "new": name})
            out({"owner": name, "save": db.save(a.by)})
        elif a.cmd == "add-mandate":
            ls = db.wb["Lists"]
            col = [c.column for c in ls[1] if c.value == "Mandate"][0]
            if a.name in db.lists["Mandate"]:
                raise DBError(f"mandate '{a.name}' already exists")
            r = 2
            while ls.cell(r, col).value not in (None, ""):
                r += 1
            ls.cell(r, col).value = a.name
            db.changes.append({"sheet": "Lists", "row": r, "column": "Mandate", "colidx": col, "old": None, "new": a.name})
            out({"mandate": a.name, "save": db.save(a.by)})
    except DBError as e:
        out({"error": str(e)})
        sys.exit(2)


if __name__ == "__main__":
    main()
