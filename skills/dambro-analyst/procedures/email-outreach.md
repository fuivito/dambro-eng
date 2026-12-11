# Email Outreach (Analyst)

Status: new, not operationally tested. Prepares Outlook drafts only. Never sends an email. Draft creation permission is unverified until first use.

Research and verify email addresses, and prepare Outlook outreach drafts for approved companies where no suitable contact is available to approach on LinkedIn. The result is a draft in the user's business Outlook mailbox, or labelled text when drafts cannot be saved. The user reviews and sends himself. It never sends an email. For a mailbox kept by mailsync (procedures/reply-review.md, section "Mail kept by mailsync"), Sent Items and the received mail are checked in the master, not in Outlook: an email the user sent, or a reply received, is an Email row of the lead (`thread --lead`) once mailsync has run since; if it is not there, ask the user to run mailsync, then check again.

A contact who replied on LinkedIn or Sales Navigator and asks to be emailed, or asks for the user's address, is not handled here: continuing an existing conversation by email is Guided Reply (procedures/guided-reply.md).

This procedure does not change the direct-send authorisation of LinkedIn Outreach (connection requests and InMails). The draft-only rule applies to email.

Before starting:

- Apply the shared rules in SKILL.md, section "Rules for every run" (including "Channels and sending authority").
- Load the campaign configuration (SKILL.md, section "Campaigns and configuration files").
- Read references/linkedin-browser.md before the first LinkedIn browser step, if the run needs LinkedIn.

## When this procedure applies

Run it only when the user asks for email outreach, in whatever words. It covers two situations:

1. **LinkedIn is unsuitable.** For example, no suitable LinkedIn contact could be found for an approved target, or LinkedIn outreach does not fit the contact or the mandate.
2. **The user explicitly requests email outreach** for the approved rows or entries he names.

A contact who replied on LinkedIn asking to be emailed is a reply to follow up, not cold outreach: it goes to Guided Reply.

Do not treat a pending LinkedIn invitation, an unanswered invitation or message, or any lack of reply as authorisation to contact someone through another channel. LinkedIn Outreach and Reply Review never switch to email by themselves. They report such rows (for example skipped rows) as candidates for email outreach, and the user decides.

## Run selection

Ask only what the user has not supplied and the configuration does not record as agreed:

1. Which campaign (mandate) and which leads.
2. The agreed email text (subject, body, permitted personalisation, attachments), if the configuration has none. Text agreed for another channel, another campaign or another mandate type is not agreed text (section "Before drafting").
3. The routing rule, if a person and a generic company inbox are both possible and the choice is material (section "Researching addresses").

Do not ask anything else.

## Researching addresses

Use relevant sources: the official company website (contact, team and legal pages), other authoritative published sources, and actual correspondence within the authorised scope (SKILL.md, section "Access"). Search and read only for the contacts in scope.

Classify every address by the evidence behind it, and keep the classification for the report and the master database:

| Evidence class | Meaning |
|---|---|
| Supplied by the contact | The contact gave it directly, for example in a LinkedIn message. |
| Published by an authoritative source | Shown by the organisation's own site or another authoritative source. Name the source. |
| Observed in genuine correspondence | Seen in relevant real correspondence, for example a message from that person. Name the message date. |
| Inferred | Guessed or derived from the organisation's email pattern. |

Describe the evidence accurately. Publication or a plausible format does not guarantee that an address works. Never call an address "verified" or "confirmed" unless the evidence class supports it, and never imply deliverability.

Rules:

- Prefer the appropriate person's directly supported address (the first three classes). If none exists, look for a suitable published company address, such as a general contact inbox.
- Do not prepare duplicate messages to both a person and a generic inbox. Follow the campaign's routing rule if one is agreed. Otherwise ask which route to use when the choice is material.
- **Inferred addresses.** Show the user the proposed address and the evidence for the pattern (for example named examples of other addresses at the same domain and where they were seen). Do not create an addressed draft, and do not send anything, unless he explicitly approves that exact address. Until then, record it only as a proposal. Approval of an inferred address does not change its evidence class: it stays "inferred", with the note "approved by the user on dd/mm". After approval the default is still a draft only.
- Do not submit addresses or any confidential data to an external verification service unless the user has authorised it for the run.

## Before drafting

Read the selected campaign configuration, the leads in scope from the master database (fresh, with `show --lead` for their history; SKILL.md, section "Saving and verification"), and relevant existing correspondence and drafts within the authorised scope (Outlook search as in procedures/reply-review.md, section "Outlook email review", including the Drafts folder).

Check that:

- The target or entry is approved for outreach (SKILL.md, section "Mandate types and handoff to outreach"). A missing approval status is not approval.
- The contact and the organisation match the campaign. Never guess identities.
- There is no relevant refusal or instruction not to contact (the lead's stage, outcome and history, LinkedIn conversation if accessible, Outlook).
- A suitable message has not already been sent or drafted: search Sent Items and Drafts, and the lead's activity history.
- The correct business Outlook account is the one connected (verify its identity at run time and compare it with the configuration).
- The subject, body and permitted personalisation are agreed and match the campaign's mandate type. Never reuse another campaign's text without the user's agreement, and never reuse an acquisition search email for a sale or fundraising mandate. A LinkedIn connection note is not an email text unless the configuration says so.
- For sale or fundraising mandates: the agreed confidentiality and identity disclosure rules are followed, and only material the user has authorised for that campaign is attached.

If a check cannot be completed (for example Outlook is unavailable), say which one and do not claim it passed.

Write in the language of the agreed text, following the user's saved email style preferences (SKILL.md, section "Punctuation" for dashes).

## Contacts who asked for an email

Handled by Guided Reply, not by this procedure (procedures/guided-reply.md, section "Email requests"): a contact who asks for the user's email address, asks the user to email a specified address, or asks to be emailed without giving one. If the user asks for Email Outreach for such a contact, point him to Guided Reply. The address evidence classes in the section "Researching addresses" and the draft rules in the section "Creating drafts" apply to Guided Reply as well.

## Creating drafts

- Create drafts only with a supported, authorised Outlook tool, and only when draft creation is available. Do not assume that read access includes permission to create drafts. Never use any send, send-draft, forward or reply-and-send function.
- Check the draft tool's actual fields and permissions at run time (SKILL.md, section "Capabilities at each run"). Use attachments or a signature only if the tool supports them and the user or the configuration authorises them. If a field is missing, never claim it was applied: list the attachment for the user to add by hand, and add no signature text of your own unless the user supplies it. Do not duplicate a signature that the account applies by itself.
- If draft creation is unavailable, provide clearly labelled text (recipient, subject, body, attachments to add) and state plainly that nothing was saved in Outlook.
- Verify each draft that was created: read it back and confirm the mailbox, recipient, subject, body and the authorised attachments only. Report any difference. A draft that is not verified is reported as unverified.
- If a matching draft already exists, do not create another. If an existing draft may have been edited by the user, ask before replacing it.
- Never ask the user to send anything on Analyst's behalf, and never record a draft as sent. The user sends drafts himself. An email he has sent may be recorded as sent once it is verified in Sent Items (section "Updating the sent state").

## Record in the master database

Record with `apply` (references/master-database.md). Keep these states distinct:

| State | Record |
|---|---|
| Email draft created in Outlook | `log`, type Draft, channel Email, direction Out, date, the contact, summary "Email draft created in Outlook, not sent, to <address>" |
| Draft text prepared, not saved in Outlook | `log`, type Draft, summary "Email text prepared, not saved in Outlook, for <address>" |
| Address proposed, awaiting approval | `log`, type Note, summary "Email address proposed (inferred): <address>, awaiting the user's approval". Do not add it to Contacts. |
| Email actually sent | Only when verified later in Sent Items (section "Updating the sent state"): `log`, type Message, channel Email, direction Out, dated with the date it was sent |

- Add the recipient with `add-contact` when the address is verified, with its evidence in the role or in the log summary (for example "published on website"). A general address such as info@ is added with type "General mailbox".
- A draft does not change the stage and is not contact. Set the lead's next action to "<user name>: review and send the email draft".
- Record the result of the existence check, where the configuration makes it part of the campaign, with `set-company` and its `source` (it becomes an Activity note); a company that does not exist is closed with outcome Company not found.

Never record a draft as sent, or a proposed or inferred address as verified. "Sent" requires a message found in Sent Items. Creating a draft is never evidence that an email was sent.

### Updating the sent state

An email that the user sends himself from a draft is recorded as sent once verified. On a later run (when the user asks for an email status update, at the start of a group of companies, or in a combined workflow), take the leads whose history holds a Draft and no later email Message, and search Sent Items for the recipient and subject of each, within the authorised scope. When the message is found, `log` a Message row dated with the date and time it was sent, channel Email; the tool marks Email Yes and writes the next step. The Draft row stays as history. A message that the user edited before sending still counts if the recipient and subject match; say so in the summary. If the message is not found, write nothing and report that it was not found in the searched folders.

Apply and verify (SKILL.md, section "Saving and verification").

## Email outreach report

Brief: the campaign and mailbox; for each contact the address, its evidence class and source; what was done (draft created and verified, text only, or address awaiting approval); rows skipped or held with reasons (existing draft or sent email, refusal, unapproved target, unavailable access); tracker cells changed; anything that could not be checked; and decisions needed from the user. State plainly that nothing was sent.
