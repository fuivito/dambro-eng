---
name: dambro-research-import
description: "Dambro Research Import (team edition, for any Dambro team member): keeps the Dambro master database complete and clean. Imports a research file (CSV, Excel or Google Sheet list of companies, funds or investors, with or without contacts) by mapping its columns, cleaning it, de-duplicating it against the master and against itself, and appending companies, leads and contacts as one recorded batch. Enriches companies and people already in the master, from a file or from research done in the session (contacts, roles, emails, LinkedIn profiles, company details). Finds and merges duplicate companies and contacts. Use whenever someone wants to import, add, load, append, enrich, complete, clean, de-duplicate or merge data in the master database."
---

# Dambro Research Import

Three jobs on the Dambro master database: importing research (the only way companies and leads enter the master), enriching what is already there, and clearing duplicates. Choose the job from the request; an import often ends with an offer to enrich.

The master database is one Excel workbook with the sheets Companies, Contacts, Leads, Activity, Imports and Lists. Read references/master-database.md before the first step: it defines the tables, the stages and the tool.

All paths below are relative to this skill's folder.

## What this skill never does

- It never edits the master by hand, with openpyxl, or by copying rows. Every read and write goes through scripts/masterdb.py.
- It never invents data. A missing website, country, contact or email stays empty. It does not look companies up on the web to fill gaps unless the person asks, and anything found that way is shown to them before the import.
- It never decides a doubtful match alone. Possible duplicates go to the person, at import and in the master.
- It never deletes a row. Duplicates are merged, and the merged row stays as history.
- It never replaces a value already in the master without a verified reason.
- It never contacts anyone and never marks anything as contacted. Importing creates leads; outreach is a separate task.
- It never writes to a copy of the master in place of the original, and never keeps the result in memory or in the chat only.

## Inputs to establish

Ask only for what is missing:

1. **The master database file.** Take its location from the user's configuration: `users/<first name>.md` in the shared Dambro skills folder (the `skills` folder in the shared OneDrive folder `enrico-vitto`), field "Database location", which is the full path on that person's computer. Ask who is running the import if they have not said. If there is no configuration, the location is missing, or no file is there, ask the person, and suggest a file called `Dambro_Master_Database.xlsx` found in the connected folders only for them to confirm. If the configuration is missing or has no database location, find the file as above, confirm it with the person, and offer to record the name and location in their file (copied from `users/_template.md` if it does not exist) once they approve; the other fields are filled in the first time they use Dambro Analyst. Never use another person's path. Never use a file starting with `__` or `~$`, a file in `backups`, or a OneDrive conflict copy. If more than one candidate exists, ask which is the master. Never guess. If the tool says it is older than the master requires, stop and ask for the latest skills from the shared folder.
2. **The research file.** CSV or Excel. If the research is not a table (a PDF, a web page, notes in the chat), first turn it into a CSV with one row per company, using only facts present in the source, show it to the person, and import that file.
3. **The mandate.** Every imported company becomes a lead under one mandate. Run `check` to list the mandates that exist. If the person names a mandate that is not listed, confirm the exact name with them, then add it with `add-mandate`. Never import under a mandate that is only similar.
4. **Approval.** Ask whether the companies are approved for outreach now. If the person does not say yes, the new leads come in On hold (outcome Not now, reason "Awaiting approval for outreach") and outreach does not take them until a person approves them (set-lead `"approve": true`). Leads the file shows as already contacted or replied are never held.
5. **Who is running the import** (the `--by` name, as written in their user configuration) and, if different, who owns the new leads (`--owner`). Both must be names in the Owner list.

## Steps

### 1. Check the master

```
python scripts/masterdb.py check MASTER
```

If it reports errors, stop and show them. Do not import into a database that fails its own check. If it says columns are missing, the file predates this version: tell the person and run `python scripts/masterdb.py upgrade MASTER --by "<name>"` once, then check again.

### 2. Read the research file and build the column map

Files arrive unprocessed: a title and notes above the table, blank rows, several sheets, row colours that mean something, outreach status in free text, totals at the bottom. Do not clean the file by hand first. Read it as it is and let the plan show what the tool found.

Before mapping, look at the whole file:

- **Sheets.** The plan lists every sheet with its row count (`sheets_in_file`) and reads the first one unless `--sheet` names another. Ask what each sheet means before importing it. A sheet of rejected or excluded companies is imported on its own with `--outcome` (step 5), never as live leads.
- **Header row.** The tool takes the row near the top with the most text labels as the header and reports it (`header_row`). If it picked the wrong row, pass `--header-row N`.
- **Row colours.** The plan counts coloured rows by colour (`row_colours`). Colours only mean something if the author says so. Ask, then pass the meaning with `--colours`, for example `'{"red": "Not a fit", "green": "Fit"}'`. A row marked Not a fit is imported Closed with that outcome. A colour meaning "on hold" maps to nothing in the import; after it, put those leads On hold with set-lead (outcome Not now, a reason, a revisit date).
- **Outreach already done.** If the file says who was already contacted (a "LinkedIn: yes" column, an "Email sent" column, a "Last contact" date), map it (keys below). Importing a contacted company as "To contact" would invite a second approach, so never leave such columns unmapped without asking.
- **Totals, sources and notes** at the bottom are recognised and reported as not imported. A formula cell with no saved value is read as empty; if a whole column comes out empty, ask for the file to be saved again in Excel.
- **One country per file.** When a file is one country's list and has no country column, pass `--country`.
- **Encoding and separators** of CSV files are detected. Dates written as 10/11/2026 are read day first.

Open the file and read its header and the first rows. Match its columns to these keys. Only `company` is required.

| Key | Meaning |
|---|---|
| company | Company name. A name written "Legal name (Brand)" is split into name and also known as. |
| aka | Brand, trading name or former name |
| country | Country of the company. Common variants (UK, Deutschland, España) are standardised. |
| website | Company website. This is the main key for finding duplicates, so map it whenever it exists. |
| contact_name | A person at the company |
| role | That person's role |
| email | That person's email, or a general company address |
| linkedin | That person's LinkedIn profile URL |
| note | A research comment about the company |
| type | Company, Investor or Individual, if the file says so per row. If the whole file is one type, pass `--type` on the command line. |
| category | A free-text classification of the company (for example "Infrastructure fund", "Implant distributor") |
| company_linkedin | The company's LinkedIn page |
| fit | A grading column: "Fit", "Not a fit", or tiers 1, 2, 3 (all three become Fit; "Strong fit" also becomes Fit). Map it only when the grading was made for this mandate. |
| company_id | Enrichment only: the master's Company ID, when the file carries it |
| contacted_linkedin | A column saying the company was already contacted on LinkedIn ("yes", "x", a date). Empty, "no", "-" mean not contacted. |
| contacted_inmail | The same for a Sales Navigator InMail. A column that says "message" for a Sales Navigator message to a connection is LinkedIn, not InMail: ask. |
| contacted_email | The same for email. Map it only when the column is a sent flag, not an address. |
| last_contact | The date of the last contact. It becomes the date of the recorded message, marked as an estimate. |
| contact | One cell holding "Name, Role" of the person contacted (the user's "Sent to"). A filled cell means that person was contacted; the channel is read from the note (LinkedIn unless it says email). |
| reply_date, reply_summary | When they replied and what they said. Each becomes a reply in the history; the lead is In conversation, with Reply received and Reply summary filled and "Reply to <name>" as the next action. A reply date that falls before the outreach because Excel swapped day and month is corrected and reported. |
| next_action | The tracker's next step, copied to the lead's Next action. |
| extras | A list of any other columns worth keeping. They are stored as a research note on the lead, as "column: value". |

Rules for the map:

- Map a column only when you are sure what it holds. If two columns could be the company name, or a column's meaning is unclear, ask.
- Several contacts for one company are several rows with the same company. The import groups them.
- An individual investor is one row with type Individual, with the person's name as the company and again as contact_name. Their LinkedIn profile is the contact's `linkedin`, not `company_linkedin`.
- Outreach status columns are mapped to `contacted_linkedin`, `contacted_inmail`, `contacted_email` and `last_contact`. For each new lead the file marks as contacted, the tool sets that channel to Yes and records one message sent (dated with `last_contact`, marked as an estimate); the lead stays To contact until a reply, and the follow-up goes on the next channel not yet tried, from that date. A contacted company with no date is flagged for review instead of being given a date.
- Free-text status (the user's "Notes/status") goes in `note`. It is kept on the lead as a research note. Replies, refusals and exclusions written in it are not applied by the tool: after the import, read those notes and propose the changes to the person (step 6).
- Tell the person which columns are not being imported.

### 3. Plan the import (changes nothing)

```
python scripts/masterdb.py plan-import MASTER RESEARCH_FILE --mandate "<mandate>" --map '{"company": "Name", "country": "Country", "website": "Website"}' [--type Investor] [--sheet "<sheet name>"] --out plan.json
```

The plan sorts every company in the file into one of these:

| Result | Meaning | What happens on apply |
|---|---|---|
| new-company | No match in the master | Company added, lead added, contacts added |
| new-lead | Company already in the master, no lead under this mandate | Lead added to the existing company, empty fields filled, contacts added |
| already-in-mandate | Company already has a lead under this mandate | Nothing created. New contacts are added, empty company fields are filled. The existing stage stands. |
| held | Possible duplicate: a similar name, the same name with a different website, a website shared by several companies, the same name in another country (often a sister company), or another new row in the same file | Not imported until the person decides |
| blocked | The company is marked Do not contact | Not imported |
| invalid | No usable company name | Not imported |

Matching is by website domain first (when several companies share a domain, by name and then by country among them), then by exact name and country, then by similar name. Rows that match nothing in the master are also compared with each other. It never overwrites a value already in the master.

The plan also reports:

- `already_contacted_per_file`: new leads the file marks as contacted, and how many have no date.
- `file_newer_than_master`: companies already in the master at To contact, never written to, that the file says were contacted. The master is behind the file for these. Show them to the person; with their agreement, `--update-status` records the contact and opens those leads. It never changes a lead that already has history in the master.

### 4. Show the plan and collect decisions

Give the person a short summary: the counts, the columns not imported, every warning, the blocked and invalid rows, the companies already in the master and where they stand (including leads under other mandates), and each held row with its candidates.

For each held row, ask for one decision:

- `"merge:C0123"`: it is that company in the master.
- `"same-as:<row>"`: it is the same company as that row of the file (use the row number the plan showed for the other company). The two rows are imported as one, and the second name is kept as "Also known as".
- `"new"`: it is a different company.
- `"skip"`: leave it out.

When showing a held row, give the person the facts that differ (country, website) as well as the names. Similar names with different countries and websites are often different organisations.

A held row with no decision is not imported. Do not decide for the person, and do not treat silence as "new".

If the plan shows something that looks wrong at scale (most rows held, most rows invalid, the wrong column mapped), stop and fix the map before applying.

### 5. Apply

Close the master in Excel first. Then:

```
python scripts/masterdb.py apply-import MASTER RESEARCH_FILE --mandate "<mandate>" --map '<same map>' --by "<name>" --owner "<name>" --decisions '{"12": "merge:C0123", "15": "new", "18": "skip", "22": "same-as:21"}' [--type Investor] [--sheet "<sheet name>"] [--approved] [--source "<label for the batch>"]
```

- The keys of `--decisions` are the row numbers the plan showed.
- Add `--approved` only if the person approved these companies for outreach: the new leads come in To contact. Without it they come in On hold, awaiting approval. Fit is never blank: the file's grading, or Fit.
- Pass the same `--sheet`, `--header-row`, `--colours` and `--country` as in the plan.
- For a sheet of companies that were rejected or ruled out, add `--outcome` with the reason that applies to the whole sheet ("Not a fit", "Company not found", "Declined by them"...). New leads are then created Closed with that outcome, with the row's note as the reason. Companies already in the master are not changed.
- Add `--update-status` only if the person agreed to bring the master up to date from the file (step 4).
- The tool re-reads the master, re-runs the matching, writes everything or nothing, keeps a backup in a `backups` folder beside the master, re-opens the saved file to confirm every change, and records the batch on the Imports sheet with the IDs it created.

Only if the user configuration says file access is "staged copy" (a cloud session linked to the person's computer): stage the current original immediately before applying, apply to the copy, write it back to the original with the method's safeguards, and verify the original. If the original changed in between, stage it again and re-run the same command. Never run `apply-import` twice on a master that already holds the batch: check the Imports sheet first.

### 6. Read the notes and propose what they imply

Unprocessed trackers record decisions in prose. Typical cases: a "reply" that is only a LinkedIn acceptance (no reply: the follow-up rules apply), a note that our side has already answered (log that message, so it becomes their move), a booked call (set the next action date), a refusal (close it as Declined by them). Other examples: "subsidiary of Henry Schein, exclude", "asked to come back in 2 years", "replied, wants a call". After the import, read the research notes of the new and matched leads and list for the person the changes they imply, as set-lead or log operations (references/master-database.md). Apply only the ones the person confirms. Never infer a reply, a refusal or a date that the note does not state.

### 7. Verify and report

Run `check` on the original, and `show --text` for one or two of the imported companies. For cloud folders such as OneDrive, wait about a minute before re-reading.

Report briefly: the sheet and header row used; the batch ID; companies, leads and contacts added, with their ID ranges; companies matched to existing ones; what was not imported and why (held, blocked, invalid, skipped); the stage the new leads were given; and anything the person still has to decide. Never say the import succeeded unless the verification passed. If it failed, say so and state that the master was left unchanged.

## Enrichment

Enrichment completes companies and people already in the master. It never creates a company or a lead, and never records outreach. Read references/master-database.md, section "Enrichment", first.

### Find what is missing

```
python scripts/masterdb.py needs MASTER --mandate "<mandate>" [--stage "To contact"] [--limit 50]
```

It lists open leads with no contact, people without an email or a LinkedIn profile, companies without country, website or type. Agree the scope with the person before researching: which mandate, which tier, how many companies, and which facts. Do not research a whole mandate when the person asked about a few companies.

### From a file

Use this when the person supplies a file of contacts or company details (an export from a data provider, a list someone researched).

```
python scripts/masterdb.py plan-enrich  MASTER FILE --map '{"company": "Firm", "website": "Site", "contact_name": "Person", "role": "Title", "email": "Email", "linkedin": "Profile"}'
python scripts/masterdb.py apply-enrich MASTER FILE --map '<same map>' --by "<name>" --source "<where the file came from>"
```

- Use `company_id` in the map when the file carries the master's IDs; otherwise rows are matched by website, then by name.
- Rows that match no company are listed as unmatched and are not added. If they should be in the master, import them under a mandate instead.
- Held rows need the same decisions as an import (`merge:C0123` or `skip`).
- Empty fields are filled. A value that differs from what the master holds is left alone and reported under `kept_existing`: show those to the person.

### From research in the session

Use this when the person asks to find the missing people or details.

1. Take the worklist from `needs`, in the agreed scope.
2. For each company, look only at sources that can verify the fact: the company's own website (team, imprint, contact page), an official register, the person's own LinkedIn profile, a document the person supplied. Follow the access limits of the session: a site that blocks automated reading is not worked around.
3. For an acquisition target, the person to find is the owner, founder, chairman or chief executive. For a fund or investor, it is the person responsible for the sector, region or ticket size of the mandate. No more than three people per company, in order of approach.
4. Record only what was read at a source. Never guess, and never build an email address from a pattern. If the role is not confirmed, write "role unverified". An address that is only inferred is not recorded as a contact: report it to the person.
5. Write the batch with `apply`, each fact with its source:

```json
[
 {"op": "add-contact", "company": "C0826", "name": "Anna Rossi", "role": "Partner, infrastructure", "linkedin": "https://www.linkedin.com/in/...", "source": "https://example.com/team"},
 {"op": "update-contact", "contact": "P0031", "email": "anna.rossi@example.com", "source": "https://example.com/contact"},
 {"op": "set-company", "company": "C0826", "country": "Spain", "source": "company website, legal notice"}
]
```

6. Verify with `show` and report: what was added per company, what could not be found, what was left unverified, and anything that conflicts with the master.

## Duplicates already in the master

```
python scripts/masterdb.py duplicates MASTER
```

Show the person each candidate pair or group with the facts that matter: names, countries, websites, contacts, and the leads of each with their stage. Entities of one group often share a website and are different companies, so sharing a website is not proof. For each, the person decides whether they are the same.

Merge only confirmed ones, with `apply`:

```json
[
 {"op": "merge-company", "keep": "C0023", "merge": "C0208", "reason": "same company, confirmed by the user"},
 {"op": "merge-contact", "keep": "P0024", "merge": "P0194"}
]
```

Keep the row with the better history (more contact, the more advanced lead); if unsure, ask. Everything the merged company held moves to the kept row, its names become "Also known as" on the kept company, the merge is noted in Activity, and the merged row is emptied. Report what moved, and any lead that was closed as a duplicate.

## Undoing an import

The Imports sheet lists the IDs each batch created. Undo is manual and deliberate: restore the backup the tool made (the report names it) if nothing was written after the batch; otherwise ask the person before removing anything, because leads from the batch may already have activity.

## Good research files

Tell people who produce research what makes an import clean: one row per company (or per contact); the official website for every company; the country; the legal name with the brand in brackets; verified contacts only; no status columns; no merged cells, titles or totals above or below the table.
