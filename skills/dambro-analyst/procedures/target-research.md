# Target Research (Analyst)

Status: new, not operationally tested. Produces a candidate list only. It never starts outreach.

Turn the information the user provides (documents, company presentations, financial data, preferences, selection parameters) into a relevant list of organisations to contact, and save it as a simple workbook with a campaign configuration beside it.

Before starting:

- Apply the shared rules in SKILL.md, section "Rules for every run". The rule "Approved lists" governs outreach only. It does not limit this procedure: here the task is to screen and select candidates.
- Identify the campaign and read any existing configuration (SKILL.md, section "Campaigns and configuration files").

## Mandate types

Two mandate types are supported. Do not assume every project is an acquisition search. Establish the type from the user's instructions and documents, and ask only if it is genuinely ambiguous.

1. **Acquisition search.** The client wants to acquire companies. Research potential acquisition targets.
2. **Company sale or capital raising.** the user advises a company seeking a buyer or investment. Research potential strategic buyers, financial buyers or investors, as appropriate to the mandate.

Record the mandate type in the configuration. It decides who is researched, how candidates are assessed and which outreach message is allowed later (SKILL.md, section "Mandate types and handoff to outreach").

## Gather and understand the inputs

Read everything the user provides before asking questions. Establish the relevant criteria, which may include:

- Client or company represented.
- Transaction objective: acquisition, sale, minority investment, majority investment or another specified structure.
- Geography.
- Business activities and sector.
- Company size or investment size.
- Strategic fit, investment mandate and relevant transaction history.
- Explicit inclusions and exclusions.
- Desired number of results, if specified.
- Confidentiality limits on what may be disclosed externally.

Ask concise questions only about material missing information. Do not invent thresholds, assume criteria from another campaign, or run a fixed questionnaire when the documents already answer it. If a number of results is not specified, do not invent one: deliver the candidates the research supports and state how many there are and what coverage limits apply.

If documents or instructions conflict, identify the material conflict and settle it with the user before relying on either reading.

## Confidentiality

Use confidential materials only within the authorised task. Do not upload them to external websites. Do not put the client's or the seller's name, or any confidential identifier or fact, into public searches unless the user has explicitly authorised that disclosure. Search on the public criteria (sector, geography, size, mandate type) instead.

## Research and selection

- **Acquisition search:** assess each candidate company against the agreed acquisition criteria.
- **Sale or fundraising:** assess each potential buyer or investor against the company and the transaction: sector, geography, investment size, ownership preference (control or minority), transaction history and other agreed criteria.

Rules:

- Use reliable sources. Distinguish verified facts, estimates and missing information. Never fabricate financial figures, ownership, investment capacity, transaction history or websites.
- An absence of information is not evidence that a criterion is met or failed. If a material uncertainty prevents assessing suitability, do not present the candidate as a confirmed match. Hold it for the user's decision: leave it out of the workbook and list it, with the specific uncertainty, in the configuration and in the completion message.
- Do not assume access to commercial databases or investor databases. Use the public sources that are accessible (company websites, registers, press, regulators). If a criterion such as fund size, ticket size or transaction history cannot be established from accessible sources, treat it as missing information under the rule above and say so.
- Deduplicate by identity, website and ownership context. Distinguish a parent, a subsidiary and an investment fund where relevant, and do not treat them as interchangeable. Where the relevant contact entity matters (for example a fund manager rather than its portfolio company), say which entity is listed.
- Record, in working notes for the run only, why each candidate was selected or rejected, so the completion message can explain the basis. Do not create a research database or a persistent record unless the user asks (SKILL.md, section "The master database").

## Specialist skills

Rules for using them: SKILL.md, section "Specialist skills from plugins". Load the skill with the Skill tool and read its instructions before using it.

- **Buyer or investor universe for a sale or capital raising mandate:** `investment-banking:buyer-list`. Use it when the user asks for potential buyers or investors and the universe is not already defined. Take from it the buyer categories (direct competitors, adjacent players, vertical integrators and platform builders; platform investors, add-on buyers and growth equity), the fit assessment against the company and the transaction, the check of recent activity and, for funds, deployment stage, the antitrust flag for direct competitors, and the step of agreeing inclusions and exclusions (with the user). Do not take its multi-tab workbook, tiers, fit columns or contact mapping: the deliverable stays the three-column list below, tiers and rationale stay in the run's working notes unless the user asks, and contact mapping and channel choice belong to outreach after approval. Use the target's revenue, EBITDA or valuation range only if the user supplies them and allows them to guide searches (section "Confidentiality").
- **Sector or market landscape:** `equity-research:sector-overview`. Use it only when the user asks for a sector, market or competitive landscape, or when the selection criteria cannot be set without one. The landscape is a separate document and never replaces or extends the candidate list. Use dated, cited public sources, flag data that may be stale, and leave out its equity investment sections (investment implications, trading ideas). Keep the client's, seller's and target's identity out of the searches.
- Other skills in the same plugins are not used by this procedure. In particular `private-equity:deal-sourcing` is not invoked: it checks Gmail and Slack and drafts founder emails. Its one useful idea, checking for prior contact before outreach, is adapted below to the business Outlook mailbox only (section "Prior contact check"). Founder or contact emails belong to Email Outreach. Discovery follows the rules in this file, and any outreach follows the approval handoff below.

## Prior contact check

Optional, read only, on the business Outlook mailbox. Run it when the user asks to check for existing relationships or prior contact, or when the configuration records it as part of research. If it is not run, the completion message says that prior correspondence was not checked.

- **Mailbox.** Use the mailbox named in the user configuration, through its connector. Verify its identity at run time with the connector's profile lookup and compare it with the configured address (procedures/reply-review.md, section "Outlook email review"). Gmail, Slack, Teams and other mailboxes or chats are not searched. If Outlook is unavailable, say so and do not claim the check was done.
- **Scope.** Only the candidates in this run's list, one at a time. Do not scan the mailbox for other campaigns or read unrelated mail. Never send, draft, reply, forward, label, move or delete anything.
- **Search.** All folders in one pass, by the candidate's website domain and by the organisation's name, adding a named contact if one is known. Apply the search control and the paging rule of Reply Review: confirm that the mailbox is being searched before accepting an empty result, and page to the end or state that more results remain. If the connector refuses a combination of filters, drop the date or the folder filter, not the search.
- **Identity.** A company name can match unrelated organisations or people. Treat a message as relating to the candidate only if its domain, sender or content ties it to that organisation, and report ambiguous matches as unconfirmed.
- **Result per candidate**, in terms of what was verified: either "no correspondence found in the searched folders" (never "new" or "no contact"), or "correspondence found" with the date, direction and a one line factual description taken from the message read. Describe an earlier decline or pass only if a message that was read says so. An empty result does not prove that there was no earlier contact on LinkedIn, by phone or in person.
- **Use.** Findings go to the user in the completion message and the run's working notes only. Do not put them in the research file, the configuration or any client facing document, and do not exclude a candidate because of them: the user decides. Correspondence that belongs to another client or matter is reported in one line as such and its content is not reused (SKILL.md, section "Cross-campaign contacts").

## Standard deliverable

One Excel workbook with one worksheet and exactly these three columns, in this order:

| Name | Country | Website |

- **Name:** the organisation to contact.
- **Country:** its principal headquarters country, unless the user specifies another convention. For multinational organisations, clarify the relevant entity where necessary.
- **Website:** its verified official website. Open or otherwise verify it. Never invent a URL. If no official website can be verified, do not guess: leave the cell empty and say so in the completion message.

Do not add columns for metrics, sources, rankings, fit commentary, outreach or replies unless the user asks. Keep the final spreadsheet simple. Do not create additional worksheets.

The research file is a hand-over file, not a tracker. Nothing about outreach or replies is ever recorded in it. Where a contact person, a role or an address was verified during research, they may be added as further columns (Contact, Role, Email, LinkedIn), one row per person, so that they are imported with the company.

Use the xlsx skill for building the file. Save it only in the folder the user names (section "Campaign configuration").

## Completion message

Short. Cover:

- The mandate type and the selection basis, in a few lines.
- Key source references, as links where possible.
- Material uncertainties and candidates held for the user's decision.
- The approval status of the list: candidate list, not yet approved for outreach, and whether it was imported into the master database (batch ID, counts, anything held).
- The prior contact check: the result per candidate in the terms above, or that it was not run.
- Limitations. Do not claim comprehensive market coverage unless the research supports it.

## Campaign configuration

Create or update a plain Markdown configuration, normally beside the workbook, named campaign-<client>-<geography or event>.md (SKILL.md, section "Campaigns and configuration files"). Use the same three-part structure (agreed operating instructions, historical information, unresolved or unverified details). The configuration holds instructions, never a list of companies, contacts or run results. It contains:

- Client or company represented.
- Mandate type and transaction objective.
- Agreed research criteria.
- References to the relevant source documents.
- The master database file and the mandate name exactly as written in it. If the mandate is new, add it with `add-mandate` before the import.
- The folder for research files.
- Agreed rules about approval (for example "imports from Target Research are approved by default"), if any. The approval status of each company is on its lead, not in the configuration.
- Agreed confidentiality and outreach constraints, including what may be disclosed and the approved message once there is one.

Identify the destination folder from the user's instructions. If it is missing, ask before saving. An uploaded attachment does not reveal or grant write access to its original location (SKILL.md, section "Attached or downloaded files").

Read the file's existing configuration before changing it, and follow SKILL.md on not editing a configuration without the user's agreement. A configuration created by this procedure is created with his instructions, and he reviews it before outreach starts.

Interpret "project", "campaign", "list" and equivalent references from context.

## Approval and handoff to outreach

- Treat the research output as a candidate list until the user approves it for outreach. Imported candidates are leads On hold with the reason "Awaiting approval for outreach". Record approval when he gives it with set-lead `"approve": true` on the approved leads, and add a Note with the date and his words. A missing approval status never means approved. Do not start outreach merely because research is complete.
- After approval, outreach does not repeat company screening. Its research focuses on finding and verifying the correct decision-maker (procedures/linkedin-outreach.md).
- The outreach approach and the approved message must match the mandate:
  - Acquisition search: an approach about a potential acquisition of the target.
  - Sale or fundraising: an approach about a potential investment or acquisition opportunity.
- Never reuse an acquisition search message for a sale or fundraising mandate. Never reuse another campaign's template without the user's agreement. Do not disclose the seller's identity or confidential details beyond the agreed disclosure rules.
- Approval can be partial. Release only the approved leads; the others stay On hold.

## Adding candidates to the master database

The research file becomes operational only when it is imported into the master database. Do this at the end of Target Research unless the user asks for the file only.

1. Run `plan-import` on the master database with the research file, the mandate name and the column map (references/master-database.md). The map links the file's columns to these keys: company (required), aka, country, website, contact_name, role, email, linkedin, note, type, category, company_linkedin, fit. Held rows need one decision each from the user: "merge:C0123" (that company in the master), "same-as:<row>" (the same company as another row of the file), "new" or "skip". It changes nothing.
2. Tell the user what the plan shows: new companies, companies already in the database (and under which mandates, at which stage), possible duplicates that need his decision, companies marked Do not contact, and rows that cannot be imported.
3. Apply it with `apply-import` and his decisions. Without `--approved`, the new leads come in On hold, awaiting approval. Use `--approved` (they come in To contact) only when the user has approved those entries for outreach in this request.
4. Never add companies to the master database in any other way, and never extend an old tracker.

Rules:

- A company already in the database is not added again. If it has no lead under this mandate, the import creates one; if it has, nothing is created and its existing stage stands.
- Do not re-screen leads that are already approved unless the user asks.
- A company that was closed under this mandate stays closed. Mention it in the completion message with its outcome and revisit date, and let the user decide whether to reopen it.

## Boundaries

This procedure does not send messages, contact anyone, access LinkedIn, create scheduled tasks or install anything. Its only use of Outlook is the read only prior contact check, and it never reads Outlook for replies. It does not research individual decision-makers; that belongs to outreach after approval.
