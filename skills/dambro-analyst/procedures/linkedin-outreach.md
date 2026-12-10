# LinkedIn Outreach (Analyst)

Status: authorised for LinkedIn connection requests and Sales Navigator InMails, both sent directly. Connection requests: exercised in earlier live use; the current text has had no live regression test. InMail (added 25/11/2026): new, not operationally tested; on first use, report any interface, credit or verification limitation met instead of assuming success. The mandate aware and approval rules are new and not operationally tested.

Take the approved leads of a mandate from the master database, pick the most senior verified contact on LinkedIn, send the campaign's approved message with a connection request or, where the user chooses it, as an InMail through Sales Navigator with the subject "Confidential opportunity", and record the result in the master database.

Before starting:

- Apply the shared rules in SKILL.md, section "Rules for every run".
- Load the campaign configuration (SKILL.md, section "Campaigns and configuration files").
- Read references/linkedin-browser.md before the first LinkedIn browser step.
- Read references/master-database.md before the first database step.

The user has authorised sending connection requests and InMails directly under this procedure. Do not add approval steps and do not ask him to send manually. The only points where this procedure stops to ask are the ones written below.

## Run selection

Ask only what has not already been supplied by the user or recorded as agreed in the campaign configuration:

1. Which campaign (mandate), and the filter criteria (for example country, fit or named companies).
2. Channel: connection request (the default) or InMail through Sales Navigator.
   - InMail is used only when the user asks for it for the run (for the whole scope, or for named leads or contacts), or when the campaign configuration records it as the agreed channel.
   - InMail message: the same approved template as the connection note, built the same way (section "Send a connection request", bullets Message, Name and Company). Subject: exactly "Confidential opportunity", with nothing added. Use a different subject only if the user or the campaign configuration sets one for that campaign. No attachment unless the user asks for one for the run.
   - One first approach per person: a run sends a person either a connection request or an InMail, never both. A run may use different channels for different leads only where the user says which leads get which.
   - Never silently substitute one channel for the other. If the requested channel cannot be used for a person (for example no InMail credits, InMail not offered on that profile, or "email required" in the Connect dialog), skip that person, record why, and report it. Use the other channel only if the user then asks for it.
3. Message template, if the configuration has no agreed one. A message recorded only as historical (for example an expired event message) is not an agreed template. The template must match the campaign's mandate type (SKILL.md, section "Mandate types and handoff to outreach"): never use an acquisition search message for a sale or fundraising mandate, and never use another campaign's template without the user's agreement.
4. Any run limits (for example "first three then stop"). Otherwise work in batches of 25 and continue without pausing between batches. An InMail run also stops when the InMail credits run out (section "Send an InMail").

Do not ask anything else. Preserve the agreed behaviour below.

## Select leads

- Run `check`, then `queue --mandate "<mandate>"` on the current master database (SKILL.md, section "Saving and verification"). The queue is the list of leads at Stage "To contact", which means approved and not yet contacted. Apply the campaign's filter to it. Never work from a list remembered from an earlier run.
- A lead On hold (including "Awaiting approval for outreach") is not in the queue (read it with `queue --stage "To contact" --fit Fit`). An explicit instruction from the user to contact named companies, a named list or a named campaign scope approves those leads within that scope, with no second approval step: release them with set-lead `"approve": true` before contacting them. It does not cover leads he did not name. Where approval is neither recorded nor given by his instruction for the run, ask once, naming the campaign and the companies, before sending. A missing approval never means approved.
- Within the user-selected scope, process the queue in the order returned, including older unfinished leads and newly approved ones. Restrict the run to new leads only when the user explicitly requests it.
- Before inviting anyone, read what the queue returns for the lead: its contacts with their status, and the leads the same company has under other mandates. Use `show --lead` for the full history where there is any. Nobody gets a second first approach: a contact whose status is Contacted or Replied is not invited or sent an InMail again. The one exception is a contact the user names for an InMail in this run (for example after an unanswered invitation): read the stored history with `show --lead` first, and never send an InMail to someone who already has a conversation in the LinkedIn or Sales Navigator inbox, because answering an existing conversation is Guided Reply, not outreach. Also skip a company whose owners were already contacted through another company in the same mandate (same directors on Companies House or the equivalent official register), and record the reason as a Note.
- For earlier contact under another client's mandate, follow SKILL.md, section "Cross-campaign contacts".
- Apply only exclusions recorded in the database, recorded as agreed in the configuration, or given by the user (SKILL.md, section "Approved lists"). Do not re-screen companies unless the configuration records screening as an active rule for this campaign.

## Find the right person

- Acquisition targets: seniority order: owner > founder or co-founder > chairman or president > CEO, MD, GM or country manager > director. Never junior or functional staff (sales, HR, operations, engineering managers, BD) unless they are confirmed statutory directors.
- Potential buyers and investors (sale or fundraising mandates): do not apply the owner and founder hierarchy above. Identify the decision-maker relevant to the transaction, sector, geography and investment size, for example the partner, managing director, head of M&A, corporate development or investment lead responsible for that mandate, sector, region or ticket size. Verify the role and responsibility, and say "role unverified" where it is not confirmed. Do not disclose the seller's identity or confidential details beyond the disclosure rules in the configuration.
- Multinationals and subsidiaries: prefer the head of the local or regional business (country MD, GM ANZ, President APAC); otherwise the group CEO.
- Verify identity: company name, location and website must match the target. Search variants of the name. Similarly named companies elsewhere are not matches.
- UK companies: use Companies House officer pages (find-and-update.company-information.service.gov.uk, company search then /officers) to identify current directors and founders, then search LinkedIn by name. A confirmed director with a technical LinkedIn title is acceptable; say so in the log.
- Prefer founding directors over recently appointed ones. Where the board was recently replaced wholesale or a director works for another group, the company may have been acquired; if verified, flag it to the user before excluding (SKILL.md, section "Approved lists").
- Skip dormant, empty or wrong-identity profiles. Note "role unverified" wherever relevant.
- If several equal directors exist, pick one (prefer a 2nd-degree connection) and say so.
- Search with the Sales Navigator people search page as described in references/linkedin-browser.md, section "Finding people".

## Send a connection request

- Open the person's Sales Navigator lead page, open the overflow menu, choose Connect, and fill the note (references/linkedin-browser.md, section "Connect dialog").
- Message: build it from the campaign's approved template exactly, in the template's language and with its greeting. Replace only the template's placeholders (the person's first name and the company name); keep every other character, apostrophe and line break as approved.
- Name: take the first name from LinkedIn's dialog placeholder ("After X accepts..."). Title-case all-caps or all-lowercase names. Remove honorifics and parentheticals ("Eur Ing Nigel" > Nigel, "Gavin (Jian)" > Gavin, "Simon Sze Kay" > Simon). Check that it matches the expected first name. If it fails, do not send.
- Company: use the trading name.
- Length: read the character limit shown by the actual interface; do not assume a fixed limit. If the completed message exceeds it, apply only the shortening or formatting changes the campaign configuration explicitly permits, in the order it gives (for example a shorter company name, or collapsing blank lines). If none is permitted, or the message still does not fit, do not send: ask the user rather than changing the message's meaning.
- Before clicking Send Invitation, confirm that:
  - the textarea value equals the completed message exactly, matching the approved template apart from the resolved placeholders;
  - every placeholder has been resolved: no bracketed or braced placeholder text, no empty name, no "undefined";
  - the on-screen character counter equals the message length and is within the limit shown.
  If any check fails, cancel and investigate.
- Outcomes:
  - The menu shows the pending label after sending (references/linkedin-browser.md, section "Connect dialog"): sent.
  - Already pending before sending: do not resend; log as already contacted.
  - "Email required" in the dialog: cancel; try the next most senior verified person or log the skip.
  - "You're out of invitations for now" (weekly limit): stop immediately, dismiss the dialog, save all progress, report what remains.
- Pace searches about 4 to 5 seconds apart. On HTTP 429, stop and wait.
- After each batch, open the sent-invitations list (references/linkedin-browser.md, section "Sent invitations") and confirm that every new invite appears. If a profile shows pending but the invite is missing from the sent list, record "delivery unconfirmed". Never withdraw an invite (it blocks re-inviting for about 3 weeks) unless the user asks.

## Send an InMail

Used only when InMail is the channel chosen for the run (section "Run selection"). Interface details are in references/linkedin-browser.md, section "InMail composer".

- Open the person's Sales Navigator lead page and confirm that the name, current company and role match the verified contact.
- Check for an existing conversation: the lead's stored history (`show --lead`) and the Sales Navigator inbox (search the person's name). If a conversation already exists, do not send an InMail: record a Note and list the lead in the report as one for Guided Reply.
- Open the message composer from the lead page and read what it shows before typing: the recipient, whether sending uses an InMail credit (or is free, for example to an Open Profile or a 1st-degree connection), the credits remaining where shown, the subject field and the body limit.
- No credits left, or the composer will not open for this person: send nothing, close the composer, record a Note that says exactly what was shown, and continue with the next lead. If the composer shows that no credits remain, stop the InMail part of the run, save all progress and report what remains.
- Subject: fill exactly "Confidential opportunity" (or the subject the user or configuration set for the campaign). If the composer has no subject field, do not send: record a Note and report it.
- Body: the completed approved message, exactly as for a connection note (same template, same placeholder rules, same Name and Company checks). Fill it with the browser tool's form-input or typing action as one value. Do not press Enter to make line breaks unless it is confirmed that Enter does not send in this composer (references/linkedin-browser.md, section "Message composer"). If line breaks cannot be placed safely, ask the user rather than changing the message.
- Length: read the limits the composer shows for the subject and the body; do not assume fixed limits. If the message does not fit, apply only the shortening the configuration permits, as for a connection note; otherwise do not send and ask the user.
- Before clicking Send, confirm that:
  - the recipient shown in the composer is the verified contact;
  - the subject field equals the approved subject exactly;
  - the body equals the completed message exactly, matching the approved template apart from the resolved placeholders, with every placeholder resolved (no bracketed or braced text, no empty name, no "undefined");
  - any counter shown is within its limit.
  If any check fails, do not send: close or clear the composer and investigate.
- Click Send once. If the composer stays open or shows an error, do not click again: read the message shown, then check the Sales Navigator inbox for the thread before any retry, so that the person never receives the InMail twice.
- Verify: open the Sales Navigator inbox (references/linkedin-browser.md, section "InMail composer") and confirm that the thread with the person shows the message just sent, with its subject. Note the thread URL, and the credits remaining where shown. If the message cannot be found in the thread, record it as "delivery unconfirmed" and never resend without the user's agreement.
- Pace lead pages and sends about 4 to 5 seconds apart. On HTTP 429, stop and wait.

## Record in the master database

Record with `apply` and one ops file per batch (references/master-database.md). Dates are the user's local date at sending, as YYYY-MM-DD.

- **Sent.** `add-contact` for the person (name, verified role, LinkedIn URL; add a short qualifier to the role such as "per Companies House" where useful), then `log` with type Message, channel LinkedIn, direction Out, that contact, the date and time of sending, the summary "LinkedIn connection request with the approved message", the full text of the note as sent in `message` (read back from the dialog before sending), and no next action: the tool marks LinkedIn Yes and writes the follow-up (InMail, a week later) by itself. Write "role unverified" in the role where it is not confirmed.
- **InMail sent.** `add-contact` as above, then `log` with type Message, channel InMail, direction Out, that contact, the date and time of sending, `subject` "Confidential opportunity" (or the subject used), the summary "Sales Navigator InMail with the approved message" (add "no credit used: Open Profile" or "1st-degree connection" where that is what the composer showed), the full body as sent in `message` (read back from the composer before sending, character for character, so that Reply Review later recognises it in the thread instead of storing it twice), and the Sales Navigator thread URL as `thread_id`. The tool marks InMail Yes and writes the next follow-up (Email) by itself. A Sales Navigator message to a 1st-degree connection is not an InMail: log it with channel LinkedIn.
- **Delivery unconfirmed** (connection request: profile shows pending but the invitation is missing from the sent list; InMail: sent but not found in the thread): log it as sent and say "delivery unconfirmed" in the summary.
- **InMail not possible** (no credits, composer not available, no subject field, existing conversation): send nothing, `log` a Note that says exactly what was shown, and set the lead's next action to the real next step (for example "<user name> to decide: connection request instead of InMail" or "Guided Reply: existing conversation").
- **Already pending before sending.** Do not resend. `log` a Note: "Invitation to <name> already pending before this run". If the database holds no record of that earlier invitation, list the lead in the report for the user.
- **Skipped, lead stays open** (no suitable person found, "email required", the person cannot be invited): `log` a Note that says exactly what was checked and what was not found, and set the lead's next action to the real next step (for example "Candidate for Email Outreach: no key person on LinkedIn"). Add any person identified with `add-contact` even if they could not be invited. Do not write a check that was not done.
- **Ruled out.** Only on an exclusion that is recorded, agreed in the configuration or given by the user: `set-lead` with the outcome (Not a fit, Company not found or Duplicate) and a short reason; the lead closes. Where the configuration makes existence checks part of the campaign, record the result with `set-company` existence.
- **Fit.** Where the configuration defines the test, set fit on the lead (Fit or Not a fit). A company that is not a fit is closed with outcome "Not a fit" and a reason.
- **Held for the user's decision** (possible cross-client duplicate, or a message that does not fit the limit): send nothing, `log` a Note with the reason, set next action to "<user name> to decide: <question>", and list it in the report.
- Leads skipped because no suitable LinkedIn contact was found, and contacts whose invitation or InMail is pending or unanswered, are never contacted through another channel unless the user asks for it (an InMail under this procedure for a named contact, or Email Outreach under procedures/email-outreach.md). The user decides.
- Apply and verify after every batch (SKILL.md, section "Saving and verification"). A request that was sent but could not be recorded is reported with its details, so that it can be recorded and is never sent twice.

## Outreach report

Brief: number sent by channel (connection requests verified in the sent list; InMails verified in the Sales Navigator inbox), InMail credits used and remaining where shown, a table of company, person, role and channel, skips with reasons, leads held for a decision, judgment calls (unusual roles, group-owned targets, substitutes for email-required contacts), anything unconfirmed, and Companies House or web sources as markdown links.
