# The master database

One Excel workbook holds everything Dambro knows about companies, people and outreach, for every mandate. It replaces the per-campaign trackers. This file defines it and is the authority on where each fact is recorded.

## The four tables

| Sheet | One row is | Holds |
|---|---|---|
| Companies | A real company, fund or individual investor, once, for good | In order: ID, name, country, website, domain, LinkedIn page, type (Company, Investor, Individual), category, the **Profile** (what we have learned about the company from our conversations; its first sentence is "Also known as: …" when the company has other names) and Profile as of, then the counts of contacts and open leads, and the companies sharing its website |
| Contacts | A person or a general mailbox at a company | Name, role, email, LinkedIn URL, priority 1 to 3 (order of approach), status |
| Leads | A company under one mandate | The columns below |
| Activity | One thing that happened | Each message, reply, call, meeting, draft and note, with date, time, channel, direction, contact, and for messages the text, subject and the message's ID in its source |

Three more sheets support them: Sync log (how far each inbox has been read), Imports (one row per batch of research added) and Lists (the allowed values, the mandate names and the follow-up settings). Overview and README are for people. Activity, Sync log, Imports and Lists are hidden in Excel (right-click a tab, Unhide, to look); the tool reads and writes them as usual. There is no Existence column: a check that a company is real and trading is recorded as an Activity note with its source (set-company with `source`), and a company that does not exist is closed with outcome Company not found.

The Leads sheet is what people look at, filtered by mandate. It holds values only, no formulas, so it reads the same in Excel, the OneDrive preview or a phone. Its columns, in order:

| Column | Holds | Who writes it |
|---|---|---|
| Lead ID, Company ID | Permanent IDs | the tool |
| Company, Country | Copied from Companies on every save | the tool |
| Mandate, Owner | The buy-side mandate; whose lead it is | import, or a person with `set-lead` |
| Fit | Fit or Not a fit, never blank | a person (or the research grading at import; Fit when nothing says otherwise) |
| Stage | To contact, In conversation, On hold or Closed | the tool, from the messages; On hold and Closed through an outcome |
| LinkedIn, InMail, Email | Yes when we have written to them on that channel, otherwise No. They show which channel is left to try | the tool, from the messages (a person may set Yes for outreach that is not recorded) |
| Reply received | The date of their last reply, call or meeting | the tool |
| Reply summary | One line on that last reply | the tool, from the activity summary. A reply stored by mailsync and not judged yet shows "New reply DD/MM - not reviewed yet" (its activity summary starts with `[not reviewed]`) |
| Next action, Next action date | The next step, telegraphic, and when it is due. A follow-up in a conversation says which of our messages is unanswered ("Follow-up 1/2: Email (our 02/12 message unanswered)") | the tool, unless a person agreed a specific step |
| Waiting on | Whose move it is: Us (they wrote last, or nothing sent yet), Them (we wrote last), Our client (an agreed step waits for S&M, CRTS, Olive Tree…). Blank when On hold or Closed. Sits between Next action and its date | the tool, from the messages and the wording of an agreed step ("Await…", "Wait for…", "Chase S&M…") |
| Outcome | For leads On hold or Closed: one value from the list (below) | a person, with `set-lead`, `log` or `sync-thread` |
| Outcome reason | Why, telegraphic ("no sale before 2028", "client: Spain on hold") | as above |
| Last contact, Revisit on | At the far right: the last message either way; the date to look again at a lead On hold or closed | the tool; a person sets the revisit date |
| Stage since | The day the lead entered its current stage (far right) | the tool |

Companies, Contacts, Activity and Overview also hold values only: names next to IDs, the count of contacts and open leads, and the Overview table are rewritten by the tool on every save. Never type in them.

Rules that follow from this design:

- A company appears once. A second mandate adds a Lead, not a second company.
- A lead is closed, never a company. A refusal under one mandate says nothing about another mandate: the Profile is where what we learned stays available to every mandate.
- Never sort or filter-and-paste Activity, Contacts, Companies or Leads by hand. Every filter covers the whole row, and each Activity row carries a Row check (a fingerprint across the row): if a row no longer matches, the tool refuses to write and `check` reports it. Restore the last good copy from the backups folder; the tool keeps one backup per save (the last 30).
- Activity is append only. A new message or a new reply is a new row, holding only what that message adds (never the quoted thread). Never rewrite an earlier row. The one exception is done by the tool: a row recorded without its text is completed with the text, time and ID when the conversation is read (section "Conversations").
- IDs (C0001, P0001, L0001, A00001) are permanent. Never refer to a position in the sheet.
- Nothing is deleted except the row of a company merged into another: its contacts, leads and activity move to the kept company, its names go into the kept company's "Also known as", an Activity note records the merge, and its row is emptied. Contacts merged into another keep their row, with "Merged into" filled.

## Stage, outcome and fit

| Stage | Meaning |
|---|---|
| To contact | Nobody has replied yet. Whether we have written, and on which channels, is in the LinkedIn, InMail and Email columns. |
| In conversation | They have replied, or we have spoken. |
| On hold | Not now. They asked us to come back later, our client paused it, the conversation stalled with nothing to do for the moment, or an imported lead is waiting for approval. Outcome is "Not now", Outcome reason says why, Revisit on says when to look again. No follow-ups are sent. |
| Closed | Finished. Outcome and Outcome reason say why. |

- Outcome values: **Not now** (puts the lead On hold), and Not a fit, Declined by them, Declined by our client, No response, Do not contact, Company not found, Duplicate, Deal done (each closes it). Give `outcome` with one of these and `reason` with the detail; a text such as "Declined by them: no sale before 2030" is split into the two. Anything else is refused.
- The tool moves a lead from To contact to In conversation when the first reply, call or meeting is recorded. A LinkedIn connection accepted, or an invitation accepted, is not a reply: record it as a Note.
- A lead On hold or Closed reopens only for a message dated after its Stage since (the day it was parked), or, for a lead the tool closed as No response, for any reply newer than our messages. Older history filled in later never reopens it; `sync-thread` lists such replies under `replies_on_parked_lead` so you can judge them. An outcome given in the same `sync-thread` always decides the stage.
- A message or reply without a date (an old tracker summary) shows that something happened, but never decides who owes the next move. A conversation recorded only that way shows "Check thread: no dated messages": read it once and store it with dates.
- Old placeholder rows recorded as InMail are filled by the real Sales Navigator thread even if it is stored as LinkedIn, and the reverse. A new message on a lead that is On hold or Closed reopens it (a message filled in later for an older date does not).
- A reply that says no closes the lead (Declined by them), in the same operation that records the reply. A reply that says not now puts it On hold: outcome Not now, the reason, and `revisit_on`, the date they gave or implied. Reading the reply and judging it is the decision the person running the skill makes; the rest follows from the messages.
- Put a lead On hold also when our client pauses it ("client: Spain on hold") or a conversation has stalled and the user chooses to park it rather than close it. Give a revisit date whenever there is a sensible one, or the lead drops out of every list.
- We may answer a no once (a question, a door left open). That answer does not reopen the lead, and no follow-up is ever sent after a no.
- "Declined by them" is the company or investor we approached. "Declined by our client" is the party we act for.
- Fit is Fit or Not a fit and never blank. It is the mandate's test: use the grading given in the research or by the person, never a guess; when nothing says otherwise the lead is Fit. Older grades are converted (Strong fit becomes Fit). A lead that is Not a fit is usually closed too, with outcome Not a fit.
- Approval for outreach: research imported without the person's approval comes in On hold, outcome Not now, reason "Awaiting approval for outreach". `{"op": "set-lead", "lead": "L0412", "approve": true}` releases it to To contact. Research approved at import (`--approved`) comes in To contact.

## What to do next

The tool works out Stage, the three channel columns, Reply received, Reply summary, Last contact, the Next action with its date and Waiting on from the activity, every time the file is saved. Never write those columns by hand; read them to know what to do.

| Situation | Next action | Due |
|---|---|---|
| To contact, nobody written to yet | First message: LinkedIn (or "First message: send the prepared draft" when a draft is recorded) | now |
| To contact, written to, no reply | Follow-up: the next channel not yet used, in the order LinkedIn, InMail, Email ("Follow-up: Email (no address on file)" when no email is known) | our last message + 7 days |
| To contact, all three channels used, no reply | Close: no response | our last message + 7 days; on that date the tool closes the lead with "No response (LinkedIn, InMail, Email; closed …)" |
| In conversation, they wrote last (or a call or meeting was the last contact) | Reply to <name> | that date + 1 day |
| In conversation, we wrote last (they replied earlier, we answered, nothing since) | Follow-up 1/2: <channel> (our dd/mm message unanswered), then Follow-up 2/2, on the channel of the conversation | our last message + 7 days |
| In conversation, two follow-ups unanswered | No reply to 2 follow-ups (a person decides: close as No response, or wait) | our last message + 7 days |
| On hold, or Closed with a Revisit on date | Revisit | the revisit date |
| A specific step was agreed | That step, in a few words ("Call Anna 17/11 10:30 UK: log outcome") | the agreed date |

- An agreed step is written with `next_action` and `next_action_date` (both required) on `log`, `sync-thread` or `set-lead`. Keep it telegraphic, at most 160 characters. It replaces the computed step until something new happens on the lead: a new message or call clears it unless the same operation gives a new one. With `sync-thread`, only a message newer than everything already recorded for the lead counts as new: filling in older history, or adding the text of a message already recorded, keeps the agreed step.
- The tool refuses an agreed step that reads like one it computes ("Follow-up: Email", "Reply to …"): leave `next_action` out and let it work that out.
- A follow-up in a conversation is written from the thread and checked one by one, never from a template (procedures/follow-up-routine.md in the analyst skill). A follow-up to someone who never replied may be short and standard.
- The gap, the number of conversation follow-ups and the reply time are on the Lists sheet (Setting and Days): Days between follow-ups (7), Follow-ups in a conversation (2), Answer a reply within (days) (1). Run `refresh` after changing them.
- A step is never sent only because it fell due. The channel, the wording and the sending rules of the skill and the campaign still apply, and nothing is sent without the person's approval.
- `todo` lists the day (next section).

## The tool

All reading for selection and all writing go through `scripts/masterdb.py`. Never edit cells of the master by hand, with openpyxl, or through any other route. The tool validates every change against the Lists sheet, gives out IDs, refuses a batch that contains any error (nothing is written), keeps a backup in a `backups` folder beside the master, re-opens the saved file and confirms every change before it replaces the master.

Run it with Python on the master file, reached through the file access method the session offers (SKILL.md, section "Saving and verification"). Only if the user configuration says file access is "staged copy": stage the current master, run the tool on the copy, write the copy back to the original with the method's safeguards, and verify the original. Never leave the result only in a copy.

Read commands print JSON and change nothing:

```
python scripts/masterdb.py check  MASTER
python scripts/masterdb.py doctor MASTER [--user "<name>"]
python scripts/masterdb.py queue  MASTER --mandate "<mandate>" [--stage "To contact"] [--include-contacted] [--fit "Fit"] [--limit 25]
python scripts/masterdb.py todo   MASTER [--mandate "<mandate>"] [--owner "<name>"] [--limit 25]
python scripts/masterdb.py profiles-due MASTER [--mandate "<mandate>"] [--owner "<name>"] [--limit 20]
python scripts/masterdb.py unreviewed MASTER [--mandate "<mandate>"] [--person "<name>" | --owner "<name>"] [--limit 20]
python scripts/masterdb.py show   MASTER --lead L0001
python scripts/masterdb.py show   MASTER --text "name, domain, person or email"
python scripts/masterdb.py needs  MASTER [--mandate "<mandate>"] [--stage "To contact"] [--limit 50]
python scripts/masterdb.py duplicates MASTER
python scripts/masterdb.py sync-scope MASTER [--mandate "<mandate>"] [--owner "<name>"]
python scripts/masterdb.py mail-queries MASTER [--owner "<name>"] [--mandate "<mandate>"] [--scope contacted|all] [--terms 40]
python scripts/masterdb.py last-checked MASTER [--account "<name or mailbox>"]
python scripts/masterdb.py thread MASTER --lead L0001
python scripts/masterdb.py who    MASTER (--email a@b.com | --name "Full Name" | --linkedin URL | --domain b.com)
```

- `queue` returns the leads of a mandate at one stage, each with its company, contacts and any leads the same company has under other mandates. With To contact it returns only leads never written to; add `--include-contacted` for the others. Companies marked Do not contact under any mandate are left out.
- `todo` is the day's list. It groups leads by what is owed today: `reply` (they wrote last), `follow_up` (a follow-up is due; `follow_up_kind` says `cold` for a lead that never replied or `conversation`), `due` (an agreed step or a revisit date has arrived), `decide` (all channels or both conversation follow-ups unanswered), and `first_contact`. `--owner NAME` keeps one person's leads. Leads that are only waiting are counted, not listed. Each lead carries its next action, reply fields, the company profile and `profile_state`. This is the cheap way to decide who to follow up and how: read the list and the profiles, and open a thread only for the leads being answered.
- `show --lead` returns the lead with its channels, reply fields, agreed step, the company profile, the same company's leads under other mandates (with their fit and stage), and the full activity history.
- `profiles-due` lists the companies whose profile is missing or older than their latest reply, call or meeting, each with the current profile and only the activity since it was written. It is the worklist for keeping profiles current (section "The company profile").
- `unreviewed` (`--person NAME`: the person's own leads plus replies that came through their mailbox; `--owner` only their leads) lists the leads with replies stored by mailsync and not judged yet (their summary starts with `[not reviewed]`): the new messages in full (`needs_summary` on each one to summarise), the three messages before them, the company profile with its state and the lead's position. It is the reply review worklist for a mailbox kept by mailsync; the mailbox itself is not read.
- `needs` lists what is missing on open leads: companies with no contact, people without an email or a LinkedIn profile, companies without country, website or type. It is the worklist for enrichment.
- `sync-scope` lists the leads whose conversations a backfill should read (everything contacted): leads in conversation first, then closed leads that replied, then leads waiting for a first reply, then closed ones. Each comes with its contacts, the channels and threads already stored, how many stored messages still lack their text, whether they replied, and its profile_state. It also gives each lead's `last_stored` and `last_stored_by_channel`: open a conversation only if its newest message is newer.
- `mail-queries` turns the leads in scope into a few mailbox search queries (company domains, and full addresses on personal domains, up to 40 per query) with `term_leads` to map each hit back to its lead. It is how a mailbox is read without listing it (procedures/reply-review.md, section "Reading email at low cost").
- `last-checked` lists, for each inbox and account, its status: first pass in progress (with `backfill_reached`, how far back it has got) or ready for updates (with `read_from`, where the next update starts, one day before the last check). It also gives `earliest_outreach`, the first outreach recorded in the database, where a first pass stops.
- `thread` returns a lead's stored conversation, oldest first, with full texts and message IDs, and the company profile.
- `who` finds which contact, company and leads a message belongs to, from an email address, a name, a LinkedIn profile or a domain. A personal address (gmail.com and similar) only matches a contact who has that exact address.
- `duplicates` lists candidate duplicate companies (same website, same name, similar name) and contacts (same email, same name at one company). They are candidates, not findings.

`doctor` is the setup check for a person's environment: Python and openpyxl versions, whether the file is there and its folder writable, whether it is open in Excel, whether the structure needs an upgrade, whether the tool is recent enough, and whether the name is in the Owner list. It writes nothing except a test file it removes at once.

The master records, in Lists, the oldest release of the tool allowed to write to it (Minimum tool version). `upgrade` with a newer tool raises it. An older copy of the tool can still read, but refuses to write and says so: install the latest skills from the shared skills folder.

If the tool says the master is missing columns, the file predates the current skills: run `python scripts/masterdb.py upgrade MASTER --by "<name>"` once. It brings the sheets to the current layout, keeps a backup, and moves any old column it drops into Activity notes or the company profile, so nothing is lost.

Write command:

```
python scripts/masterdb.py apply MASTER ops.json --by "<person whose run this is>"
```

`ops.json` is a list of operations, applied in order, all or nothing:

```json
[
 {"op": "add-contact", "company": "C0412", "name": "Anna Rossi", "role": "Owner", "email": null, "linkedin": "https://www.linkedin.com/in/...", "ref": "a"},
 {"op": "log", "lead": "L0412", "contact": "@a", "date": "2026-11-16", "channel": "LinkedIn", "direction": "Out", "type": "Message",
  "summary": "LinkedIn connection request with the approved message"},
 {"op": "log", "lead": "L0415", "contact": "P0040", "date": "2026-11-20", "time": "16:05", "channel": "Email", "direction": "In", "type": "Reply",
  "summary": "Owner open to a call; exit not before 2028", "profile": "Family-owned, founder 67 ...", "next_action": "Call Marco 26/11 10:00 UK", "next_action_date": "2026-11-26"},
 {"op": "log", "lead": "L0413", "type": "Note", "summary": "No LinkedIn connection sent: no company page and no key person found on LinkedIn"},
 {"op": "set-lead", "lead": "L0414", "outcome": "Not a fit", "reason": "Subsidiary of a listed group (company site checked)"},
 {"op": "set-lead", "lead": "L0416", "contacted_inmail": "Yes"},
 {"op": "set-company", "company": "C0413", "type": "Company", "category": "Implant distributor", "source": "company website, imprint page"},
 {"op": "update-contact", "contact": "P0031", "email": "anna.rossi@example.com", "role": "Owner and CEO", "source": "https://example.com/team"},
 {"op": "merge-company", "keep": "C0412", "merge": "C0977", "reason": "same company, confirmed by the user"}
]
```

- `add-contact`: company, and a name or an email. Optional role, linkedin, type ("Person" or "General mailbox"), priority. If the person or address already exists at that company, the existing contact is returned and only its empty fields are filled. `ref` lets a later operation in the same file point to the contact as "@ref".
- `log`: adds one Activity row. lead, type and summary are required; the summary is one line, and for a reply it is what shows as Reply summary. A Message, Follow-up, Reply, Call or Meeting also needs date (YYYY-MM-DD), channel (LinkedIn, InMail, Email, Call, Meeting) and direction; give the time (HH:MM, UK time) whenever the source shows it. A Reply, Call or Meeting also needs `profile` (the company profile rewritten with what is new) or `"profile_unchanged": true` when it taught us nothing (a thank-you, a date confirmed). Add `"date_approximate": true` only when the date is an estimate. The same operation may carry lead fields: stage, outcome, reason, revisit_on, next_action, next_action_date, fit, owner, contacted_linkedin, contacted_inmail, contacted_email.
- `review`: activity, summary (one line), optional force. Writes a stored message's summary: meant for replies stored by mailsync, whose `[not reviewed]` marker it replaces (the lead's Reply summary follows on save). It replaces only a summary the tool wrote (the marker, the message's own opening, a stock placeholder such as "Email sent"); a summary a person wrote is refused unless `"force": true`, given only when the user asks.
- `mark-checked`: inbox ("LinkedIn", "Sales Navigator", "Outlook" or "Gmail"), account (whose LinkedIn, or the mailbox address), mode, up_to ("YYYY-MM-DD HH:MM", local time of the run), optional notes. Mode "Update only" records that the user chose not to read an inbox's history: updates start from up_to.
  - mode "Backfill in progress": a batch of the first pass is stored. Give `reached` (YYYY-MM-DD, the oldest conversation fully processed) and, on the first batch, `up_to` = the moment the first pass started; the tool keeps that moment for later batches. `reached` can only move back.
  - mode "Backfill": the first pass reached the bottom. The marker stays at the moment the first pass started, so the first update also reads what arrived during the pass.
  - mode "Update": `up_to` = the moment this update started. Refused until the first pass is finished, and refused if it would move the marker back.
- `set-lead`: changes lead fields without an activity: fit, owner, outcome and reason (Not now puts the lead On hold, any other outcome closes it), revisit_on, approve (releases a lead waiting for approval), an agreed next_action with next_action_date, and contacted_linkedin, contacted_inmail, contacted_email ("Yes" or "No") for outreach that is not recorded as a message. `lead_summary` and `milestone` no longer exist and are refused.
- `update-contact`: contact, and any of name, role, email, linkedin, type, priority. It fills empty fields. A field that already holds a different value is left as it is and reported under `kept_existing`; add `"overwrite": true` only when the new value was verified and the old one is wrong.
- `set-company`: aka (written as the first sentence of the profile, "Also known as: …"; the tool keeps it when the profile is rewritten and uses it to find duplicates), country, website, type ("Company", "Investor", "Individual"), category (free text), linkedin (the company page), profile (the whole profile, rewritten).
- `merge-company`: keep and merge, two company IDs. Everything of the merged company moves to the kept one: contacts (the same person or address is merged, not doubled), leads and their activity. Where both have a lead under the same mandate, the more advanced lead is kept, the other is closed as Duplicate and its activity moves to the kept lead. Empty fields of the kept company are filled, and the merged name is added to "Also known as".
- `merge-contact`: keep and merge, two contact IDs at the same company.
- `source` on add-contact, update-contact and set-company: where the fact came from (a URL or a document). The tool records it as a Note on a lead of that company. Give it for every fact found by research.

What the tool does by itself, so do not repeat it:

- The first reply, call or meeting moves a lead to In conversation. A new message on a closed lead reopens it. A lead that got no reply on any of the three channels is closed as No response once the gap after the last message has passed.
- It works out the channel columns, Reply received, Reply summary, Last contact and the Next action with its date for every lead on every save.
- It stamps Profile as of whenever a profile is written.
- It updates the contact's Status and "Contacted via".
- Putting a lead On hold or closing it clears its next action unless the same operation sets one; a revisit date brings back "Revisit".
- It writes the company names, countries and counts that other sheets show next to IDs, fills a blank Fit (Fit, or Not a fit for a lead closed as Not a fit or Company not found), and rewrites the Overview.

What the tool refuses:

- An outbound message to a company marked Do not contact (under any mandate).
- A Closed lead without an outcome, an On hold lead whose outcome is not Not now, an outcome not in the list, a value that is not in Lists, a contact that belongs to another company, a date in the future.
- A reply, call or meeting without `profile` or `profile_unchanged`; an agreed next action without a date.
- Moving a stage backwards or reopening a closed lead, unless the operation has `"force": true` and the summary says why.

A refusal is information. Read the message, correct the operation or report the conflict to the person. Do not use force to get past a rule this skill sets.

## Where each kind of fact goes

| What happened | Record |
|---|---|
| A message, connection request, InMail or email verified as sent | `log`, type Message, direction Out, with the contact (an InMail also with `subject` and the Sales Navigator thread URL as `thread_id`) |
| A follow-up to an earlier message, verified as sent | `log`, type Follow-up, direction Out |
| A conversation read in LinkedIn, Sales Navigator or a mailbox | `sync-thread` with every new message, and `profile` when it brings new replies (section "Conversations") |
| A call or meeting that took place | `log`, type Call or Meeting, with a one-line summary and `profile` |
| What we learned about the company (ownership, size, sale intent and timing, conditions, people, what they want from a buyer) | the company `profile`, on the `log` or `sync-thread` that records it, or `set-company` |
| A draft created and not sent | `log`, type Draft, channel and direction Out, summary naming the recipient. It does not change the stage. |
| A check that found nothing, a skip, a research finding | `log`, type Note. No channel or direction. |
| A specific step that was agreed (a call, a document promised, "after the board meeting") | `next_action` with `next_action_date`, telegraphic |
| Slots proposed to a contact and not yet settled | `next_action`: "Await <name>'s slot; then invite", dated a few days on |
| Outreach on a channel that was not recorded as a message | `set-lead` with contacted_linkedin, contacted_inmail or contacted_email "Yes" |
| The company or our client declined, or asked not to be contacted | the `log` or `sync-thread` that records the reply, with the outcome (the lead closes). Why they declined also goes in the profile when it matters beyond this mandate ("won't sell to a competitor") |
| The company is out of criteria, does not exist or is a duplicate | `set-lead` with the outcome (the lead closes) |
| The contact said when to come back | outcome Not now (the lead goes On hold), `reason`, and `revisit_on` |
| How well the company fits the mandate | fit: Fit or Not a fit |
| A fact found by research about a company or person | `set-company`, `add-contact` or `update-contact`, with `source` |
| Two rows are the same company or person, confirmed by a person | `merge-company` or `merge-contact` |
| The company was verified to exist | `set-company` with `source` (recorded as an Activity note); if it does not exist, close the lead with outcome Company not found |
| A person identified for a company | `add-contact`. Only names, roles and addresses that were verified. A proposed or inferred address is a Note until approved. |

Nothing about an interaction is kept anywhere else: not in the campaign configuration, not in another file, not in memory, not in the chat alone. If it is not in Activity, on the Lead or in the Profile, the next run does not know it.

## Adding companies

New companies and new leads enter only through an import batch (`plan-import` then `apply-import`), which de-duplicates against the whole master and records the batch in Imports. Plan first, show the plan, and apply only with the decisions on held rows (see the import steps of the procedure that adds companies). Never add a company row with `apply`, by hand or by copying rows between files.

## Enrichment

Enrichment adds facts to companies and people that are already in the master: a contact person, a role, an email, a LinkedIn profile, a country, a category. It never creates a company or a lead, and never records outreach.

- From a file: `plan-enrich` then `apply-enrich` (same column map as an import, plus `company_id` when the file carries the master's IDs). Rows that match no company are reported, not added.
- From research in a session: collect the facts, then write them with `apply` (`add-contact`, `update-contact`, `set-company`), each with its `source`.
- Only verified facts. A name, role or address is verified when it was read on the company's own site, an official register, the person's own profile, or a document the person supplied. Never guess or construct an email address from a pattern; a proposed address is a Note until a person approves it.
- Enrichment fills empty fields. It does not replace a value without `overwrite` and a reason.

## Duplicates

- At import, the tool holds any row that looks like a company already in the master or like another row of the same file. A person decides each one: `merge:C0123` (it is that company), `same-as:<row>` (it is the same as that row of the file), `new`, or `skip`.
- In the master, run `duplicates`, show the candidates to the person with their leads and contacts, and merge only the pairs the person confirms. Entities of one group often share a website and are different companies: sharing a website is not proof.
- Never merge on similarity alone, and never delete a row to remove a duplicate.

## Conversations

The database keeps every message of every conversation, both directions, each as its own row holding only what that message adds. That is the record a profile can always be rebuilt from. Each message is one Activity row with:

| Field | Content |
|---|---|
| Date, Time | When it was sent, as shown in the source (time as HH:MM, UK time). Give the time for every message, call and meeting whose source shows one: it orders same-day messages |
| Channel, Direction | LinkedIn or Email; In (from them) or Out (from us) |
| Message | The text the sender wrote, and only that: quoted earlier messages and long signatures are cut, because each earlier message is its own row. |
| Subject | The email subject, if any |
| Summary | Not needed for messages: the tool fills it with the opening of the text. Give one only for a row that has no text (an attachment, a voice note). |
| Source ID | The message's own ID in its source (an email's message ID). For LinkedIn, which shows no ID, the tool derives one from the lead, direction, date and text. |
| Thread ID | The conversation it belongs to (an email conversation ID, or the LinkedIn conversation address) |

### The company profile

Each company has one **Profile**: what we have learned about it from our conversations, written so that an AI or a person can judge, without opening any thread, what to do next with it and whether it fits another mandate. **Profile as of** is the moment it was last written. It belongs to the company, not to a lead, so what a company told us under one mandate is there when another mandate comes along: a target that was too small, not ready or wrong for one buyer may be right for another.

Write it as short dated facts, each with its source, for example:

"Family-owned, founder (67) and daughter run it; ~€8m revenue. Open to a sale in 2–3 years, wants the brand kept (call, 17 Nov 2026). Declined S&M: no sale to a direct competitor (email, 3 Dec 2026). Strong in aligners, weak in digital."

- What goes in: ownership and who decides, size, products and markets, sale intent and timing, conditions they set, what they want from a buyer, why they declined, signals (succession, new CEO, PE exit). Only facts read in the conversation or confirmed research, each with its month and source.
- What stays out: where this lead stands and who owes what (that is Stage, Reply summary and Next action), and anything said in confidence about our client.
- **Update it incrementally.** Write the new profile from the current profile plus only the new messages. Never re-read the whole history for a routine update. Keep it one paragraph, under 2,500 characters: when it grows, merge or drop what is superseded and keep the newest fact on each point. A fact that changed stays as its newer version ("not selling (Mar 2026); open to talk (Nov 2026)").
- **When.** Every reply, call or meeting comes with `profile` or `"profile_unchanged": true`; the tool refuses it otherwise.
- **State.** `show`, `todo`, `thread` and `sync-scope` report `profile_state`: `fresh`; `due` (a reply, call or meeting is newer than the profile); `missing` (they replied and no profile was written); or `none` (nobody replied yet). `profiles-due` lists the due and missing ones with only the activity since the last profile, so they can be brought up to date cheaply. A due or missing profile is not a basis for a decision: read the thread.
- **Rebuild** from the whole stored thread (`thread`) only when a profile is missing, looks wrong, or the deal becomes important.

### Recording a conversation

Record a conversation with one `sync-thread` operation per thread, giving every message read in it, oldest or newest first:

```json
[{"op": "sync-thread", "lead": "L1053", "contact": "P0514", "channel": "LinkedIn", "thread_id": "https://www.linkedin.com/messaging/thread/2-ODk3...",
  "profile": "Owner Anna Rossi open to a private conversation, not committed to selling (LinkedIn, Nov 2026).",
  "messages": [
   {"date": "2026-11-05", "time": "09:12", "direction": "Out", "text": "Hi Anna, On behalf of ..."},
   {"date": "2026-11-08", "time": "18:40", "direction": "In",  "text": "Hi the user, happy to have a private conversation ..."}
  ]}]
```
- It is safe to repeat. A message already stored (same Source ID, or same lead, direction, date and text) is skipped; if that stored row has no text yet, the text is added.
- Messages taken from the quoted history of a later email are stored like any other; give their internetMessageId as `source_id` when the search showed it.
- Each row recorded earlier without text is paired with the closest message in the thread (same day and time first); a row with a recorded time is filled only by the message sent at that time.
- A row stored earlier without its text (an import's "contacted before this import", a summary-only reply, a message logged from a tracker) is completed with the real text, date and time instead of being duplicated, but only when it is plausibly the same message:
  - same direction and same channel (an email row is never filled by a LinkedIn message);
  - for an exact date, within 7 days of it;
  - for an estimated date, the message may be up to 21 days earlier than the estimate but at most 7 days later;
  - a row recorded as our opening message, before their first reply, is never filled by one of our messages sent after that reply.
  Otherwise the message is stored as a new row and the earlier row stays as it was. A completed row whose summary only said that something was sent or received gets the opening of the real text as its summary.
- Messages it does not find are added: from them as Reply; from us as Message, or Follow-up when it comes straight after another message of ours.
- It opens or reopens the lead like `log` does, updates Last contact and the contact's status, and on the next save the tool works out whose move it is from the complete conversation.
- When the newest reply is a no, close the lead in the same operation: `outcome` Declined by them and `reason` in their words. When it is a not now, `outcome` Not now (the lead goes On hold), `reason`, and `revisit_on`, the time they gave or implied. It also takes `next_action` and `next_action_date`. When it brings new replies it needs `profile` or `"profile_unchanged": true`.
- Add `"source_id"` to a message when the source shows one (email message IDs). Give `"type"` only to override the default (for example "Call" for a call note in the thread).
- A message whose text cannot be read (an attachment only, a voice note) is recorded with a `summary` that says so and no text, never with invented text.
- One thread belongs to one lead. If a thread mixes two mandates, record it under the mandate it is about and report it.
### How far each inbox has been read

Sync log has one row per inbox and account (for example LinkedIn under the user's first name, Outlook under their mailbox address). The first time, the whole inbox is read once, newest to oldest, back to the first outreach in the database, possibly over several runs: each batch records how far back it got (mode "Backfill in progress", Backfill reached), and the pass ends with mode "Backfill". From then on each run reads only what arrived since the last check (mode "Update", Checked up to), starting from `read_from` in `last-checked`. A run that could not read an inbox completely leaves its row as it was. An inbox with no row has not been started.

### Personal data

- Text is stored as written, including personal details the sender chose to include. The database is shared with everyone who has the folder: do not add messages from unrelated or personal correspondence.
