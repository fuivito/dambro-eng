# Meeting Coordination (Analyst)

Status: refactored in this release into three separate parts: A (select slots), B (Outlook slot proposal draft) and C (book after acceptance). The scheduling rules, the pending slot rules and the split are new and not yet live tested. The booking rules of Part C are carried over from the earlier text, which was itself not operationally tested. Calendar read and write permissions are unverified until first use. Static validation is not an operational test.

Meeting Coordination has three functions. They are separate, and each runs only as described here.

| Part | Function | What it may do | Runs when |
|---|---|---|---|
| A. Select slots | Selects two available call slots | Reads the calendar and the master database. Creates nothing: no draft, no event, no invitation, no hold. Writes nothing. | The user asks only for slots; Guided Reply calls it; Part B starts with it |
| B. Slot proposal draft | Prepares an Outlook draft that proposes the two slots | Part A, then creates an Outlook draft. Never sends it. | The user asks for Meeting Coordination ("coordinate the meetings", "set up the calls") |
| C. Booking | Creates the calendar event, with its invitation, after the contact clearly accepts a specific slot | Creates the event and sends the invitation to the agreed attendees | The user asks for Meeting Coordination or for the booking of an accepted call |

Before starting:

- Apply the shared rules in SKILL.md, section "Rules for every run", including "Channels and sending authority".
- Load the campaign configuration (SKILL.md, section "Campaigns and configuration files").
- For Parts B and C, read procedures/email-outreach.md, sections "Researching addresses" and "Creating drafts": the same address evidence rules and draft rules apply here.

## Authorisation

- **Part A is read only.** It never creates a draft, a calendar event, an invitation or a tentative hold, and it never writes to the master database. Its output is the two slots, in the chat or to the calling procedure.
- **Calling Part A is not booking.** When Guided Reply (or Part B) calls Part A, nothing else in this procedure is activated. Parts B and C do not run because slots were selected, and the calling procedure never creates an event.
- **Parts B and C** run only when the user asks for Meeting Coordination, or for an explicitly combined workflow that includes it (for example "check replies, then coordinate the meetings"). Reply Review on its own only reads and updates the master database. It never selects slots, prepares proposals, drafts or events (procedures/reply-review.md).
- Part B may create an Outlook draft that proposes slots. The draft is never sent.
- Part C may, after the contact clearly accepts one specific slot, create the calendar event, which also sends the calendar invitation to the agreed attendees. The invitation is a specific exception to the draft only rule for email. It authorises the invitation of the agreed attendees for that event and nothing else. No other email is sent under this procedure.

## Part A: Selecting slots

Select two available 30 minute call slots for one contact. The caller says which contact and any timing the contact asked for.

### Scheduling rules

Each person's scheduling rules are in their user configuration (SKILL.md, section "The user and their configuration"): time zone, call duration, working days, earliest and latest times, breaks, the cut-off after which the earliest eligible date moves a day, the search window, the number of slots and any buffer. Use the rules of the user running the session. If their configuration has none, ask for them and offer to record them; never borrow another person's.

These rules apply whatever the configuration says:

- Take offsets from the time zone, following daylight saving changes, never from a fixed offset. Take the current date and time from the session's clock, never from memory.
- Propose two slots unless the configuration says otherwise. Prefer two different days and two different start times, while keeping any morning preference. These are preferences, not strict requirements. Within them, take the earliest suitable slots.
- Impose no buffer before or after other commitments unless the configuration or the user has explicitly agreed one.
- If the required slots cannot be found, say so and explain the limitation. Never relax a constraint silently. Ask before extending the window or relaxing any rule.

Explicit instructions from the user for a particular meeting override these defaults. A timing the contact asked for (for example "next week" or "after 3pm") narrows the search within the defaults. If it conflicts with the defaults, ask.

### Calendar access and availability

- Use the calendar named in the user configuration and any other calendars it or the user explicitly designates for conflict checking. If the calendar to use is ambiguous, ask once, and record the agreed choice in the user configuration only with the user's agreement.
- Reading availability and creating events need different permissions. Verify which capabilities the session actually has (for example from the connector's granted permissions) instead of assuming that read access includes write access. Part A needs read access only.
- Check actual availability for the whole window, including recurring and all day events. Do not assume that an unreadable period is free. Busy, tentative and out of office commitments all block a slot. An all day event blocks the day unless the calendar marks it as free. Where availability is uncertain, flag it and do not offer that slot.
- If the calendar cannot be read at all, Part A cannot select slots. Say so, and do not offer unverified slots.
- Never disclose the titles or details of private events to the contact.

### Pending slots in the selection

Slots already proposed to other contacts are not available, even when Outlook shows them as free. Apply the section "Pending slots" below: read the pending slots recorded in the authorised campaign trackers in scope, and exclude every interval that overlaps one of them.

### Recheck before use

Recheck availability immediately before a slot is inserted in a message composer or an Outlook draft is created: repeat the calendar check and the pending slot check for the chosen slots, confirm that no slot is in the past, and replace any slot that is no longer available by running Part A again. The calling procedure is responsible for this recheck.

### Output of Part A

For each of the two slots: the weekday, the date, the start and end time, and the time zone, for example "<weekday> dd/mm/yyyy, hh:mm to hh:mm GMT". Show the contact's local time too when their time zone is reliably established (stated by them, or an unambiguous single zone location), and only then. Also state: the earliest eligible date and the window used; the calendars and trackers that were checked; any tracker or calendar that could not be checked (incomplete coverage); any ambiguous pending proposal that was flagged; and that no draft, event, invitation or hold was created.

## Pending slots

A pending slot is a call slot that the user has proposed to a contact in a message that has been sent, and that has not yet been accepted, declined or released. These records are internal scheduling exclusions. Do not create tentative Outlook holds or invitations to reserve proposed slots.

### Recording

- Once a message is verified as sent, record both proposed slots as pending. Verification means the message is found in the sent conversation or in Sent Items (procedures/guided-reply.md, section "After the user confirms sending"; procedures/email-outreach.md, section "Updating the sent state" for email). For a mailbox kept by mailsync (procedures/reply-review.md, section "Mail kept by mailsync"), Sent Items and the received mail are checked in the master, not in Outlook: an email the user sent, or a reply received, is an Email row of the lead (`thread --lead`) once mailsync has run since; if it is not there, ask the user to run mailsync, then check again.
- Record the slots that appear in the final message actually sent, including any change the user made to them.
- Do not reserve slots from unsent drafts or from text that was only prepared. A draft proposal is not a pending slot.
- Persist pending slots in the lead's Next action in the master database (procedures/reply-review.md, section "Store the conversations"), with a set-lead or log operation. Preserve the other information in the field. Nothing else stores slots.
- Use one readable format, with the dates, the start and end times and the time zone: "Slots pending: <Ddd> dd/mm/yyyy hh:mm to hh:mm <time zone>; <Ddd> dd/mm/yyyy hh:mm to hh:mm <time zone> (proposed dd/mm by <LinkedIn, Sales Navigator or email>)".

### Exclusion

- Exclude both pending slots from proposals to other contacts.
- Exclude any overlapping call interval, not only an identical start time. Adjacent slots are allowed unless an agreed buffer applies.
- A slot that has been committed (below) is excluded in the same way until it is booked, after which the calendar itself blocks it.

### Coverage

- Check the pending slots across the whole master database, for every mandate: read the Next action of all open leads fresh (`todo` and `queue` per stage, or `show`). Slots are the user's time, so the check is not limited to the selected mandate.
- If the master database is unavailable, say so and disclose that coverage is incomplete.
- Consider proposals already recorded in free text, even when they lack the format above. If necessary, verify their details against the actual sent messages. Do not ignore them because of their format.
- If an existing proposal is ambiguous (for example a day without a time, or a date that cannot be read), flag the uncertainty and ask the user before offering a slot that could conflict with it.

### Changes of state

- **One slot accepted.** The accepted slot becomes committed and the other is released. Record: "Slot committed (accepted dd/mm, booking not yet created): <slot>". Booking is the separate step of Part C.
- **Both declined.** Release both. Record: "Slots released dd/mm (declined)".
- **Counter proposal.** A reply that proposes other times without clearly declining the slots leaves both pending. Flag it for the user.
- **No reply.** Future proposed slots remain pending until the user explicitly releases them.
- **Past slots.** A slot whose time has passed expires. It is no longer an exclusion and is never offered again. It may be noted as expired the next time the field is updated.
- A state change is recorded only on verified evidence: the contact's message, the user's instruction, or the date for expiry. Never release a slot on silence.

## Identify genuine call requests (Parts B and C)

Read the relevant conversation (LinkedIn, Sales Navigator and Outlook, as in procedures/reply-review.md, section "Check conversations") and the campaign configuration.

A genuine request is a contact who says they want a call or meeting, asks for times, or proposes a time. These are not genuine requests: a general expression of interest, "let me know more", a request to send information, a request to be emailed (a conversation that continues by email is Guided Reply, procedures/guided-reply.md), or a referral to someone else. When it is unclear, report it with the wording used and do not propose slots.

Establish:

- The participant and their exact email address. An address supplied by the contact or found in genuine correspondence counts. An inferred address needs the user's approval under procedures/email-outreach.md. Never invent an address.
- The purpose of the call.
- Any requested timing, time zone, additional attendees and meeting format.
- Whether the user has already proposed times or booked a meeting: check Sent Items, Drafts, the calendar and the pending slots for the same contact. If times were already proposed, do not propose again. Wait for the contact's answer.

Do not invent an attendee address or a time zone. A country alone may not identify a time zone. Ask when an ambiguity affects scheduling.

## Part B: Slot proposal draft

Run Part A, then prepare a concise Outlook draft to the contact offering the two slots.

- Write it from the current conversation, not from a generic cold outreach template, in the language of the conversation and in the user's saved email style.
- Give each slot with the weekday, date, start and end time, and an explicit time zone.
- Do not send the draft. The email rules in procedures/email-outreach.md apply: draft only, authorised mailbox, read back to verify, no duplicate if an equivalent proposal already exists, and labelled text instead if Outlook drafts cannot be created (stating that nothing was saved in Outlook).
- If the conversation took place on LinkedIn and no usable email address exists, do not draft an addressed email. Provide the proposal as labelled text for the user, and say that an attendee address is still needed before an event can be created. A reply to a LinkedIn conversation that the user wants to send there is prepared by Guided Reply.
- Do not create tentative holds for the slots. Do not word the draft as if the times were booked or held in the calendar. Respect the campaign's confidentiality and disclosure rules in the text.
- The slots in an unsent draft are not pending (section "Pending slots"). Tell the user so in the report. They become pending only when the sent message is verified.
- Recheck availability immediately before creating the draft (section "Recheck before use").

## Part C: Booking after acceptance

An event is created only when a specific date and time has been established by both sides: the user offered it (one of the proposed slots, a time he instructed, or a time his sent message confirms) and the contact clearly accepted it. If the contact proposes a time of their own and the user has not confirmed it, that is a proposal, not an acceptance: check the time against the calendar and the pending slots, and prepare a draft that confirms it or offers alternatives. Do not create an event.

When the contact clearly accepts one specific date and time:

1. Match the acceptance to the correct conversation and proposal.
2. Confirm the date, time zone, duration, participant addresses and agreed meeting format. Additional attendees are added only if the contact or the user asked for them.
3. Recheck availability immediately before creating the event, applying any agreed buffer. The pending record of this contact's own accepted slot is not a conflict.
4. Search the calendar for an existing matching event, to avoid duplicates.
5. If the slot is still free and every detail is unambiguous, create the event in the authorised calendar without asking the user for another approval.

Rules:

- If the slot is no longer free, do not book it and do not choose another time for the contact. Prepare alternative slots in a draft (Part B).
- If the meeting format is missing, ask the user whether to use Teams, a phone call or another agreed format. Never invent a meeting link or a phone number. For an online meeting, use the calendar's supported capability to generate the link when that format is agreed. A phone number must come from the conversation or from the user.
- The event title and body must be neutral and follow the campaign's disclosure rules: no confidential facts, no client or seller identity beyond what is agreed, nothing from other campaigns.
- Do not automatically reschedule or cancel any existing event under this procedure.
- If calendar write or invitation capability is unavailable, report the limitation, provide the proposed event details (date, time zone, duration, attendees, format) and do not claim that a booking exists.
- After the booking is verified, the other slot of the proposal is released if it is still recorded as pending.

### Verification

Read the created event back and verify: the calendar, the date, the time zone and the duration, the attendees, the location or the supported online link, and the invitation status where it can be observed.

Keep three things apart in the report: the event was created, the invitation was submitted, and the attendees accepted. Never say that the contact accepted the invitation merely because the event exists. Report anything that could not be observed.

## Master database

Record with `apply` (references/master-database.md).

- Update the lead's Next action with the current scheduling step, preserving the pending slot information it holds (section "Pending slots"). Examples: "<user name>: review and send the draft proposing two slots (draft created dd/mm in Outlook, slots not reserved)", "Slots pending: ... (proposed dd/mm by email)", "Slot committed (accepted dd/mm, booking not yet created): ...", or "Call booked for dd/mm/yyyy at hh:mm (Europe/London), invitation sent, acceptance not yet observed". Set next action date to the date of the booked call or of the earliest pending slot.
- A slot proposal saved as an Outlook draft is a Draft row. A proposal found in Sent Items or in the sent conversation is a Message row, direction Out. Never record a draft as sent.
- The contact's acceptance is an incoming message: a Reply row, under procedures/reply-review.md. The user's outgoing proposal and the creation of the event are never recorded as replies.
- A booked call does not change the stage; set the Next action date to the date of the call. When the call has taken place and the user confirms it, `log` it with type Call or Meeting, a one-line summary of what was agreed, and the company `profile` rewritten with what the call taught us about the company (from the user's account only).
- Apply and verify (SKILL.md, section "Saving and verification").

## Meeting Coordination report

Brief: which part ran; the contacts handled; the calendar, master database and mailbox used and any that could not be checked; for each contact the finding (genuine request or not), the two slots with time zones and the draft status, or the event created and its verification; availability that could not be established; ambiguous pending proposals; limitations (for example write access missing); tracker cells changed; and decisions needed from the user. State plainly that proposed slots are not reserved in Outlook, that slots in unsent drafts are not pending, that nothing was sent except any calendar invitation created with an event, and what the invitation status shows.
