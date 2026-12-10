# Client Reporting (Analyst)

Status: new, not operationally tested. Tool access and successful execution are unverified until first use.

Convert internal campaign information into a concise, client-facing progress update, prepared for the user's review. The report is a separate deliverable. It never changes the operational trackers.

Before starting:

- Apply the shared rules in SKILL.md, section "Rules for every run", including "Operational trackers and other deliverables" and "Channels and sending authority".
- Load the configuration of every campaign in the reporting scope (SKILL.md, section "Campaigns and configuration files").

## Deliverables

The deliverable follows the client's needs. Supported types:

- Excel report.
- Short presentation.
- One-page update.
- Dashboard or interactive artifact, when the environment supports it.

Do not assume that every client wants the same report, and do not apply one client's format to another. The agreed format, language, scope and conventions are saved in the client's or campaign's configuration, not as universal rules. The section "Worked example" shows what one configuration can record. It is not a default.

## Understand the reporting brief

Use what the configuration and the conversation already provide. Ask only about material missing decisions:

- Client and intended audience.
- Campaigns and geographies included.
- Reporting date (the as-of date) and period.
- Cumulative portfolio update, or activity during the period only.
- Output format and language.
- Required fields or sections.
- Save location and distribution instructions.

When a report format is agreed for the first time, offer to record it in the configuration under a "Reporting" heading, with the fields above. Edit a configuration only with the user's agreement (SKILL.md, section "Reading the configuration"). If a report covers several campaigns, ask which configuration holds the reporting scope and do not merge campaign configurations.

Creating a report does not authorise sending, publishing or sharing it. See "Scheduling and delivery".

## Sources and reconciliation

- Read the master database and the relevant campaign configurations, fresh (SKILL.md, section "Saving and verification"). Use only the leads of the mandates in the reporting scope, with their contacts and activity (`queue` per stage and `show`). Keep clients and mandates separate: a company's leads and history under another mandate never enter the report.
- Do not refresh LinkedIn or Outlook as part of reporting. If the user requests a live refresh, run Reply Review first, apply and verify the database, then report. Otherwise use the recorded information and tell the user about material gaps or uncertain freshness.
- Never imply that a report generated today contains conversations checked today unless that was verified. Distinguish the date the report was prepared from the freshness of the data (SKILL.md, section "Report freshness"). The database file's modified time and the latest recorded reply date do not prove when conversations were checked. If the date of the last reply check cannot be verified, say so to the user and, where it could mislead the client, in a concise neutral caveat in the report.
- A company is one row in the database, so organisations are already deduplicated. Check "Shares website with" for group entities that the client would see as one organisation. If an organisation appears under more than one country, use the placement rule recorded in the configuration. If none is recorded and the placement is genuinely ambiguous, ask the user. Never silently double-count it.

Keep these distinctions in every status:

- Outreach actually sent, versus a draft that has not been sent. A draft is never reported as contact.
- An invitation accepted without a reply, versus a substantive response.
- A call requested, versus a call booked. A call is booked only when the records or the verified event show a confirmed date and time.
- Interest, versus a request for information.

Do not interpret silence as rejection, or a pending invitation as interest. Report only what the records support. If the records do not show a position, say so in plain terms to the user and use neutral client wording (for example "Contacted; awaiting response") only when that is what the records support.

## Separate client reporting from internal tracking

- Do not change the master database to make it resemble the client report. Reporting never writes to it.
- A client report may have several worksheets when the reporting brief requires them.
- Keep these out of the client report unless the configuration specifically requires them and it is appropriate for that client: internal notes, technical problems, inferred email addresses, personal contact details, other clients' or campaigns' information, and any confidential information. For sale or fundraising mandates, follow the campaign's identity disclosure rules.

## Report content

Whatever the format:

- Put the as-of date clearly in the report (for example above the table or on the first slide) and in the filename. Do not add it as a data column. Show the date of preparation too if it differs from the as-of date. Where an important limitation could mislead the client (for example that reply information was not re-checked for this report), add a concise, neutral caveat as a note line, footnote or slide note, never as an extra data column.
- Include only companies and facts that the authorised records support. Count as contacted only organisations where outreach was actually sent. Do not include uncontacted research candidates, skipped companies or unsent drafts as contacted, unless the configuration defines the report differently.
- Business descriptions: one short, factual line about the actual activity and relevant specialism. No promotional language, generic filler or unsupported claims. Use existing sourced research where available. If it is insufficient, use targeted public research on the company and keep the source references in working notes for the run, without adding report columns. Never invent a description, and never put confidential details about the client or the mandate into public searches.
- Status: concise, factual and understandable to the client. Give the latest recorded position, with a short next step where useful. Do not copy long internal notes or whole conversations. Write it in the agreed report language.
- Fit the content to the page: sensible column widths, wrapped text, readable font sizes. Do not shrink text to an unreadable size.

## Worked example

This is a client specific example, not a universal rule. It shows what a configuration may record. Apply it only to a client whose configuration records it. For CR Technology Systems, the intended audience is Riccardo, who wants a weekly acquisition-origination update. If the configuration does not yet record this format, propose it and confirm it when first configuring the report.

- Format: one Excel workbook with one worksheet for each country in the authorised CR reporting scope.
- Columns on every country worksheet, exactly in this order: Name of the company | Country | Website | Brief summary of the business | Status.
- Scope: the cumulative list of companies actually contacted up to the as-of date. Proposed default, to be confirmed if not already agreed. Uncontacted candidates, skipped companies and unsent drafts are excluded.
- No summary worksheets and no extra columns unless the user asks.
- Brief summary of the business: telegraphic, approximately 8 to 15 words, fewer where enough.
- Status examples (examples only, never facts to insert): "Contacted; awaiting response." "Connection accepted; no substantive reply." "Information requested; presentation to be provided." "Call requested; scheduling in progress." "Call booked for [confirmed date]." "Not interested." "Follow-up requested in [stated month]."
- As-of date: above the table and in the filename. A neutral caveat line, if one is needed, goes beside it and is not a column.

## Other formats

- **Short presentation or one-page update:** select the most useful portfolio facts, developments, next steps and decisions for the audience. Do not reproduce a large tracker in tiny text. Make the file or artifact the client's agreed format requires, using the session's supported authoring capabilities and the relevant skill.
- **Dashboard or interactive artifact:**
  - Use supported authoring capabilities.
  - State whether it is a static snapshot or connected to a verified refresh process. Do not imply automatic updating merely because the result is interactive.
  - Do not publish it, enable external access or change sharing permissions without the user's explicit instruction.
  - If the requested capability is unavailable, explain the limitation and propose an alternative.

## Verification

Before delivering to the user:

- Reconcile the included companies with the leads of the master database in scope, lead by lead, and count them.
- Check country assignments and duplicates.
- Confirm that every status is supported by a record.
- Check the business descriptions for accuracy and brevity.
- Check dates, any totals, readability and formatting by opening the output.
- Report excluded records (for example skipped rows, drafts, uncontacted candidates) and unresolved information.

Do not claim completeness where the master database was inaccessible or its freshness is unknown. State plainly which source was not covered.

## Scheduling and delivery

- A weekly or other reporting preference does not itself create a scheduled task. Scheduling is configured separately, when the user asks.
- Prepare the deliverable for the user's review. Save it in the location the user names. If none is given, ask before saving. An attachment does not reveal or grant write access to its original location (SKILL.md, section "Attached or downloaded files").
- Do not email the report to the client, publish it or share it, unless the user explicitly authorises that action for that report. Preparing an Outlook draft to carry it is Email Outreach territory and stays draft only.

## Client Reporting report

Short message to the user: the report produced and where it is saved; scope and as-of date; counts by worksheet or section; the freshness of the underlying records and any gap; records excluded and why; duplicates or placement questions; anything not covered; decisions needed. Say clearly that nothing was sent, published or shared.
