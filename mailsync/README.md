# mailsync

Copies the email exchanged with leads from one Outlook mailbox into the master database, so that Claude never has to
read mailboxes to keep the history. Claude then only judges the new replies (`profiles-due`, reply review).

**Read-only on the mailbox.** It signs in with the `Mail.Read` permission only: it cannot send, move, flag or delete
anything. The only file it changes is the master, through the master's own tool, with the usual backup.

## What a run does

1. Reads the Sync log in the master to know where the last run stopped (the first run reads from `--since`).
2. Lists the headers of every message in that window, in all folders except Deleted Items, Junk, Drafts and Outbox.
3. Keeps only messages exchanged with a contact of a company that has a lead, or with that company's email domain.
   Everything else is skipped without its text being downloaded. Personal addresses (Gmail, Outlook.com…) match only
   when the exact address is a contact in the master. Mail recognised only by the domain (the sender is not a contact)
   counts only from a company we have already written to, and never from a machine sender (noreply@, newsletter@,
   communication.example.com…): otherwise a lead's newsletter would read as a reply. Mail from a person at a company we
   never contacted is listed in the report (possible inbound interest), not stored.
4. Skips messages the master already holds (same message ID, or same lead, direction and day within 15 minutes).
5. Downloads the text of the rest, cuts quoted history, signatures and disclaimers, and stores each message as its
   own row (UK time), grouped by conversation. A reply moves a lead to In conversation as usual. mailsync does not
   judge replies: a new reply's summary starts with `[not reviewed]` and the lead's Reply summary reads "New reply
   DD/MM - not reviewed yet" until Claude's reply review writes the real one. A summary someone already wrote is kept.
6. Runs the safety check (below), marks the mailbox as checked in the Sync log and writes a report to `~/.dambro/reports/`.

## The safety check

Before saving, every run (dry runs and previews too) compares the master about to be written with a fresh read of the
file. mailsync may only add messages, fill in the empty fields of messages already recorded, update the lead fields
the master tool derives from messages, move a contact forward (Not contacted, Contacted, Replied) and mark its own
mailbox in the Sync log. If any row would disappear, a company or another contact field would change, a lead's company,
mandate, owner or fit would change, text already stored would be overwritten, or another inbox's Sync log row would
change, the run saves nothing and prints SAFETY CHECK FAILED with the details. The master tool adds its own guards on
top: it refuses a master open in Excel or changed on disk during the run, keeps a backup of every save in `backups/`,
and re-reads what it wrote before replacing the file.

It lists, without storing anything for them: messages where the lead is unclear (a company with several open leads
owned by others, or a domain shared by several companies of a group), and new addresses at known companies (people not
yet in Contacts). A person who is a contact at two companies (a group and its subsidiary) follows the conversation if it
is already filed under one of them; otherwise the message is stored for both.

The report (`~/.dambro/reports/mailsync-YYYYMMDD-HHMM[-dry].json`) lists every message stored, with its lead, the address
it was recognised by and whether that was a known contact or only the company's domain, so a dry run can be reviewed
before the real one. The terminal shows the same, one line per lead.

## One-off setup by the Microsoft 365 administrator (about 15 minutes)

In the Microsoft Entra admin centre (entra.microsoft.com), signed in as an administrator of dambrolimited.com:

1. **Applications → App registrations → New registration.** Name: `Dambro mailsync`. Supported account types:
   *Accounts in this organizational directory only*. Leave Redirect URI empty. Register.
2. On the app's **Overview**, copy the **Application (client) ID** and the **Directory (tenant) ID**.
3. **Authentication → Advanced settings → Allow public client flows: Yes.** Save.
4. **API permissions → Add a permission → Microsoft Graph → Delegated permissions:** tick `Mail.Read` and `User.Read`.
   Add. Optionally click *Grant admin consent for Dambro* so nobody gets a consent prompt.

No client secret or certificate is needed. One registration serves everyone; each person signs in to their own mailbox.

## Setup on each computer (Mac)

1. Unzip `mailsync.zip` from the shared tools folder, e.g. into `~/dambro-mailsync`. Open Terminal there:
   `cd ~/dambro-mailsync/mailsync-tool`
2. Install the libraries (once): `python3 -m pip install --user -r requirements.txt`
   (If macOS offers to install the developer tools for `python3`, accept. The built-in Python 3.9 is enough.)
3. Create `~/.dambro/config.json` with the two IDs from the administrator, the master's path and your owner name:
   ```json
   {"client_id": "…", "tenant_id": "…",
    "master": "/Users/<you>/Library/CloudStorage/OneDrive-DambroLimited/enrico-vitto/db/Dambro_Master_Database.xlsx",
    "owner": "Enrico"}
   ```
4. Sign in (once): `python3 -m mailsync login`, then open the link it prints and type the code.

## Running it

Close the master in Excel first (the run refuses an open master) and let OneDrive finish syncing.

```
python3 -m mailsync run --since 2025-06-01 --dry-run   # first time: see what would be stored, nothing is written
python3 -m mailsync run --since 2025-06-01 --preview   # the same, plus a spreadsheet of the exact rows and lead changes, in ~/.dambro/reports
python3 -m mailsync run --since 2025-06-01 --hand-to-claude   # fill the history once, then leave new mail to Claude's reply review
python3 -m mailsync run --since 2025-06-01             # first pass: the whole history back to that date
python3 -m mailsync run                                # every day after: only what is new since the last run
python3 -m mailsync run --mandate "Dental buy-side (S&M)"   # only one mandate's leads (the inbox is not marked checked)
```

At the end it prints how many messages were added and the leads with new replies. Then ask Claude to review the
replies: it reads only the new messages from the master, not the mailbox.
