# Reply Review (Analyst)

Status: read and record only. Since 11/12/2026 a mailbox kept by mailsync is never read in a chat: its replies are judged from the master (section "Mail kept by mailsync"); used live once, on Vittorio's mailbox. Since 18/11/2026 it stores every conversation in full with one summary per lead, and runs in two modes, a first pass through the whole inbox and routine updates from the last check (section "Two modes"); these have been tested on the database with sample threads only, not yet in a live run on LinkedIn or Outlook. LinkedIn and Sales Navigator review: exercised in earlier live use, and once more on three contacts (the save path was not exercised in that run). Outlook email review (section "Outlook email review"): exercised once, read only, on one contact; otherwise not operationally tested. A complete Reply Review covers LinkedIn, Sales Navigator and Outlook by default.

Read LinkedIn, Sales Navigator and email correspondence, match each conversation to its lead, store every message of it in full in the master database (both directions, with date and time), and update what happens next. The database then holds the whole conversation of each lead, so it can be read there without opening LinkedIn or the mailbox.

Never send messages, emails, connection requests, InMails or follow-ups, never create email drafts, never prepare replies, never select or propose call slots, and never book meetings in this procedure. Replies that the user needs to send are prepared, one at a time, by Guided Reply (procedures/guided-reply.md). Previously contacted companies are the focus.

Channels covered: the regular LinkedIn inbox, the Sales Navigator inbox and the authorised business Outlook mailbox (section "Outlook email review"). Other mailboxes (for example a personal Gmail) are covered only when the person running it names them; the same rules apply to them.

Before starting:

- Apply the shared rules in SKILL.md, section "Rules for every run", including "The master database".
- Load the user configuration (SKILL.md, section "The user and their configuration") for the user's LinkedIn account, mailbox and inbox account names, and the mandate configurations (section "Campaigns and configuration files") for any mandate sent from a different account. The inbox pass covers every mandate; it does not need a configuration per campaign.
- Read references/linkedin-browser.md before the first LinkedIn browser step.

## Mail kept by mailsync

mailsync is a script that runs on each person's Mac and copies the email exchanged with leads into the master, read only (repo `dambro-eng`, folder `mailsync`; the zip is in the shared folder `tools`). A mailbox is kept by mailsync when its Outlook row in `last-checked` has `by` "mailsync". For such a mailbox:

- **Never read the mailbox in a chat.** No searches, no opened messages, no Sent Items check, no `mail-queries`, no first pass, no backfill. Everything it holds about the leads is already in the master, with the text of each message.
- **Judge what it stored.** Run `unreviewed --person "<the person running it>"`. It lists every lead, owned by them or not, with replies that mailsync stored (through their mailbox, or on their own leads) and nobody has judged yet (their summary starts with `[not reviewed]`), each with the new messages in full, the three messages before them, the company profile and the lead's position. For each lead, in one `apply`:
  - `{"op": "review", "activity": "<id>", "summary": "<one line>"}` for every message with `needs_summary`: what it says or asks, as for a reply's summary in section "Store the conversations" ("Open to a call w/c 14 Dec; wants the buyer's name first"). It replaces the marker; the lead's Reply summary follows.
  - the judgement of the newest reply (section "Store the conversations", "Judge the newest reply") with `set-lead`: outcome, reason and revisit_on, or an agreed `next_action` with its date; nothing when the tool's own next step is right;
  - the company profile with `set-company` when the messages teach something about the company (section "The company profile" of the reference), rewritten from the current profile plus the new messages only.
  A lead owned by someone else (`owner` is not the person running it; `came_through` shows whose mailbox the reply arrived in): write the summaries and the profile, but propose the judgement instead of applying it (closing, putting on hold, an agreed step), naming the owner, and apply it only when the user confirms in the chat. The tool's own next step needs nothing.
  Then run `profiles-due --owner "<the person running it>"` for anything else due (a call or meeting logged by hand).
- **When it last ran.** `last-checked` gives the Outlook row's `checked_up_to`. If it is older than this morning, or the user expects a reply that is not in the master, ask the user to run mailsync on their Mac (`cd ~/dambro-mailsync/mailsync-tool && python3 -m mailsync run`) and wait. Do not read Outlook to fill the gap.
- **What it does not cover.** LinkedIn and Sales Navigator are still read in the browser as below. A reply mailsync could not place is listed in its report on the user's Mac (`~/.dambro/reports`): unclear leads, people writing from companies never contacted, new addresses at known companies. If the user shares that list, handle each item as in section "Check conversations" (add a contact with `add-contact`, report a company not in the database); never search the mailbox for them.
- **Corrections.** A summary someone wrote is never replaced: `review` refuses it unless the user asks and you give `"force": true`.

A mailbox without a mailsync row (`by` is a person's name, or there is no Outlook row) is read as described in the rest of this procedure.

**Replies left by a one-off mailsync run.** mailsync can fill a mailbox's history once and hand it back (`--hand-to-claude`): the Outlook row then has the person's name in `by` and is read in the chat from its checkpoint like any other. The replies that run stored still carry `[not reviewed]`. So at the start of every Reply Review, whoever's mailbox it is, run `unreviewed --person "<the person running it>"` and judge what it lists as in "Judge what it stored" above, a batch of about 10 leads per chat (`--limit 10`); then read the inboxes.

## Two modes

Run `last-checked --account "<the person running it>"` first. An Outlook mailbox whose row has `by` "mailsync" is not read at all: go to section "Mail kept by mailsync" for it. For each inbox (LinkedIn, Sales Navigator, Outlook) it says whether the first pass has not started, is in progress (and how far back it has got), or is finished, and then where the next update starts.

**Never read history the database already has.** Two rules decide what to open, whatever the mode:

1. **Per inbox.** If an inbox's first pass has not started or is still in progress, do not start or continue it on your own. Ask the user, in one question: build the history of this inbox now (the first pass below: slow, once), or only update from now on. If they choose update only, record `mark-checked` with mode "Update only" and `up_to` the moment to start from (by default the last date a conversation from that inbox is stored, or today), and go straight to the update. A request such as "review the replies", "what's new", "update the file" is an update, not a first pass: ask only if no inbox is ready for updates.
2. **Per conversation.** `sync-scope` gives each lead's `last_stored_by_channel`. In the inbox list, open a conversation only if its newest message is newer than that; otherwise it is already in the database. Conversations where we wrote last (our own sends) are recorded from the list entry (name, date, first line) without opening them; open only those where they wrote last.

Read LinkedIn and Sales Navigator as page text, never with screenshots. Record each LinkedIn message or InMail in the database in the same session that sends it, so no later run has to open threads to find our own messages.

**First pass** (once per inbox: the inbox is not listed, or is "first pass in progress"). It reads the whole inbox once and fills the database with every Dambro conversation in it.

- For a mailbox, do not walk the inbox: use the targeted searches in section "Reading email at low cost", back to `earliest_outreach`; the rest of this bullet applies to LinkedIn and Sales Navigator. Go through the inbox from the newest conversation to the oldest, back to `earliest_outreach` from `last-checked` (the first outreach recorded in the database; no Dambro conversation is older), or to an earlier date if the user gives one. For a pass already in progress, continue with the conversations older than `backfill_reached`; conversations that arrived since the pass started are read by the first update, not now.
- For each conversation, identify the other person from the list itself (name, headline, company, email address or domain) and run `who` with what is shown. Open and read a conversation only if it matches a contact or a company in the database. Do not open, record or report conversations that match nothing: they are the user's own business. If the list shows something that looks like a Dambro conversation but matches nothing (a mandate's subject line, a reply to one of our messages), list it for the user without opening it.
- For each matched conversation, read the whole thread from its first message and store it with `sync-thread` under the lead it belongs to (section "Store the conversations"). If the company has leads under several mandates, the messages decide which; if they do not, ask. A matched company with a new person writing: add the person with `add-contact` (facts read in the conversation only), then store the thread.
- Work in batches of about 20 stored conversations. After each batch: apply, verify, then record progress with `mark-checked`, mode "Backfill in progress", `reached` the date of the oldest conversation fully processed, and, on the first batch only, `up_to` the moment this first pass started (the tool keeps it for the later batches). Tell the user how far back the pass has got. The next run continues from there.
- When the pass reaches `earliest_outreach` (or the date given), record `mark-checked` with mode "Backfill". The inbox is then ready for updates.
- After the first pass of all three inboxes, run `sync-scope --owner "<the person running it>"`: leads still showing messages without text or a missing summary were not found in these inboxes (for example, contacted from another account). Report them; do not mark them as having no reply.

**Update** (the routine run, for an inbox whose first pass is finished). It reads only what is new.

- Read every conversation with activity on or after `read_from` (one day before the last check; re-reading is safe). In LinkedIn and Sales Navigator, go down the list newest first and stop at the first conversation whose last message is older than `read_from`. In Outlook, list Inbox and Sent Items from `read_from` by sender, recipients, subject and date only. In both, match with `who` and open only what matches, as in the first pass.
- Store each changed conversation (section "Store the conversations"). For the company profile, start from the current profile and the new messages; rebuild it from the whole stored thread (`thread`) only when it is missing or looks wrong.
- When the inbox has been read up to now without failure, record `mark-checked` with mode "Update" and `up_to` the moment its reading started. If it could not be read completely, leave the marker and report it.
- An inbox whose first pass is not finished cannot be updated: continue its first pass instead, and say so.

In either mode:

- The master database is the only record. If the configuration still points to an old tracker, or copies of the master exist in different folders, stop and ask which file is the master before writing.
- If the configuration records that the campaign was sent from a different LinkedIn account, or the sending account is unresolved, check visibility as described in section "Check conversations" before recording anything.

## Channels and coverage

- A complete Reply Review checks all three sources: the regular LinkedIn inbox, the Sales Navigator inbox and the authorised business Outlook mailbox. For a mailbox kept by mailsync, checking it means judging what mailsync stored (section "Mail kept by mailsync"); report when mailsync last ran.
- If the user explicitly restricts the channels (for example "LinkedIn only", "skip Outlook" or "Outlook only"), check only those. Report the others as not checked by instruction. Do not report them as clear.
- If a source is unavailable (not signed in, connector missing, access error), report the limitation, complete the useful checks that are still possible on the other sources, and do not claim complete coverage. Record in the database only what the checks that were completed support (section "Updating the position").

## Check conversations

- Check both the regular LinkedIn inbox and the Sales Navigator inbox (references/linkedin-browser.md, section "Inboxes"), including conversations already marked read. Load enough of each list to cover the period of the run: back to `earliest_outreach` in a first pass, back to `read_from` in an update.
- The inbox marker in Sync log is the only checkpoint. It is set by this procedure and only after a complete read of that inbox. Do not rely on read or unread flags in LinkedIn or Outlook: conversations already marked read are read too. Coverage is only what was read in this run plus what the marker records.
- Open each candidate conversation and read the full thread, from its first message: every message in both directions with its date and time, then what they said, what the user already replied, interest level, questions, conditions, requested materials, proposed dates, and who owes the next step.
- Copy each message's text as it appears. Do not summarise it in place of the text and do not correct it. Where the page shows only a day and no time, give the date alone. Where it shows "Today", "Yesterday" or a weekday, convert it to the date.
- An accepted invitation with no message is not a reply.
- Confirm that the campaign's invites are visible in the account being checked (sent list or invitation threads). If they are not visible in this account (for example because they were sent from another LinkedIn account), report the check as NOT completed; do not record "no reply".
- Report only what was verified: "no conversation found in the checked inboxes" and, where seen, "invitation still pending". A pending invitation is a fact about the invitation. Do not present it as proof that no reply was possible.
- A conversation that matches a lead of another mandate is stored under that lead. Never create a company or a lead from a conversation: a person or company not in the database is reported, not added (new companies enter only by an import).
- Match using name, company, profile and conversation context together. For a sender or profile not obviously in scope, run `who` with the email address, LinkedIn profile or name: use the result only when it points to one open lead. If uncertain, report rather than guess.

## Outlook email review

Status: read only. Exercised once, on one contact; otherwise not operationally tested. Only for a mailbox not kept by mailsync (section "Mail kept by mailsync").

Runs by default as part of a complete Reply Review (section "Channels and coverage"). It is skipped only if the user explicitly restricts the channels, in which case the report says the email check was not done by instruction. If Outlook is unavailable, report that; do not assume that no email was sent. When a LinkedIn reply asks to be emailed, this review also establishes whether an email has since been sent (Sent Items) and whether the contact answered. Preparing a reply is Guided Reply (procedures/guided-reply.md), and a new email approach is Email Outreach (procedures/email-outreach.md). Neither is part of this review.

- **Mailbox.** Use the mailbox named in the user configuration, through its connector (Outlook or Gmail; with Gmail, read Inbox and Sent as the Inbox and Sent Items below). Verify its identity at run time with the connector's profile lookup and compare it with the configured address. Report a mismatch and ask. Other mailboxes (for example Gmail) are searched only if the user names them.
- **Read only.** Never send, draft, reply, forward, label, move, delete or mark messages, and never create rules.
- **Scope.** Never list the whole mailbox. Find lead mail with targeted searches, so mail that is not about a lead is never listed, opened, recorded or reported (section "Reading email at low cost").
- **Search.** For a lead that the header pass did not find, or when a LinkedIn reply asks to be emailed, also search all folders in one pass (received and sent, including Sent Items) by the contact's address as recorded or given in their reply, as recipient and as sender; by the contact's domain; by the contact's full name; and by the company name. Also search Junk Email, Deleted Items and Archive by name when the connector supports folder searches (where a folder search cannot be combined with a date and a text query, drop the date). Page through results until the end or state that more remain.
- **Search control.** Before treating an empty result as "none found", confirm that the mailbox is being searched: for example, the newest Sent Items and Inbox entries come back and are current. If they do not, report the check as NOT completed.
- **Read context.** Open every relevant message and read the thread, including quoted text. Establish: whether the user emailed the contact after their reply (compare timestamps with the LinkedIn reply, allowing for time zones); whether the contact responded; what is outstanding and who owes it.
- **Campaign attribution.** Attribute a message to this campaign only if the contact, company, content or an explicit reference ties it to it. Correspondence belonging to another campaign or another matter is reported separately as other or unattributed and is not used for the reply fields, even if it involves the same contact. If it is unclear which campaign a message belongs to, report it and ask.
- **Recording.** As in section "Store the conversations": each email conversation with the contact is one `sync-thread` with channel Email, carrying every message read in it, received and sent, with its subject, date, time and message ID. Record an email only if it was read.
- **Wording.** Say "no message found in the searched folders", never "no email exists". Do not infer a call, a message on another platform or a verbal agreement from silence in the mailbox.

## Reading email at low cost

Hard limits, learned from the S&M backfill of 10/12/2026 (most of its cost was full Outlook emails and retyping long texts):

- Never open a full Outlook email to copy it. Use the search result's preview text; open a full message only for the newest reply of a live conversation that must be judged, and then store only the new part (a few lines), never the quoted thread, signature or disclaimer.
- Never type a long text into an operation. Store at most the first 600 characters of a message and its one-line summary; the source ID keeps the original reachable.
- Leads Closed, or On hold with nothing new: do not store their old messages. Record one dated Note summarising the conversation (who, when, outcome) and move on.
- Work in batches of about 10 leads per session, and start a fresh chat for the next batch (`last-checked` and `sync-scope` show where to continue). A long chat costs more at every step.
- A mailbox kept by mailsync is never read in a chat (section "Mail kept by mailsync"). These limits apply only to a mailbox that mailsync does not keep.

A mailbox read message by message costs far more than the conversations are worth: each reply repeats the whole thread below it, and listing a mailbox returns about 1,000 tokens per email. Read this way instead, in a first pass and in updates alike:

1. **Search only for lead mail.** Run `mail-queries MASTER --owner "<the person running it>"` (add `--scope all` to include leads not contacted yet). It returns a few search queries, each covering up to 40 company domains or personal addresses ("participants:domain OR ..."), and `term_leads`, which maps each term back to its leads. Run each query with the mail connector's search: in Outlook as the query alone, with no folder (searching all folders, sent mail included), and with `afterDateTime` set to `read_from` in an update; in Gmail as `from:term OR to:term`. Page each query to the end.
2. **Group the hits into threads** by subject (ignoring Re:, RE:, Fw:) and counterpart. Drop automated mail (no-reply senders, calendar acceptances without text, newsletters).
3. **Use the search result first.** Each hit carries the opening of the message as plain text. When the message's own text visibly ends inside it (a sign-off, then a quote header such as "From:" or "On ... wrote:", or nothing more), that is the full text: store it without opening the message.
4. **Open one message per thread: the newest.** Its quoted history holds the earlier messages. Split it into messages, oldest first: each quote header gives the sender (direction In or Out), date and time; the text is the block under it without signature and disclaimer. Give each message its `source_id` when the search showed it (the internetMessageId), so another person's pass over the same thread does not duplicate it.
5. **Open an older message only when needed:** the quoted history is cut short, a message in the search results is missing from it, or the thread forked (replies to different messages).
6. **Skip what is stored.** `sync-scope` shows the threads and message counts already stored per lead; a thread with no message newer than the stored ones is not opened.
7. Record each thread with one `sync-thread` (section "Store the conversations"). Rows recorded earlier from a summary are completed with the text, not duplicated.

In LinkedIn and Sales Navigator, open only conversations whose list entry shows a message from the other person or that belong to a lead that has replied, and read each conversation once as page text, not with screenshots. Conversations where only our note was sent are already recorded from the outreach run.

For a large first pass, work lead group by lead group in this order: open leads that replied, closed leads that replied, then the rest; record progress with `mark-checked` after each batch (section "Two modes").

## Store the conversations

Read references/master-database.md, section "Conversations", before the first write.

For each conversation read, one `sync-thread` operation:

- **lead** and **contact**: the lead it belongs to and the person writing on their side (add them with `add-contact` first if they are not yet a contact).
- A LinkedIn connection that was accepted without a message is not a reply: record it with `log` as a Note, not in `sync-thread`.
- **channel**: InMail for a Sales Navigator conversation that began with our InMail; LinkedIn for any other LinkedIn or Sales Navigator conversation; Email for a mailbox. A contact with both a LinkedIn and an email conversation has two threads: one operation each.
- **thread_id**: the conversation's address in LinkedIn or Sales Navigator, or the email conversation ID.
- **messages**: every message in the conversation not yet stored, both directions, as read: date, time (UK time), direction (In from them, Out from the user or whoever wrote on our side), the text that message adds (not the quoted thread), and for email the subject and the message ID as `source_id`. The LinkedIn invitation note counts as the first message Out. For a reply, give a one-line `summary` too: it is what the Leads sheet shows as Reply summary ("Open to a call w/c 14 Dec; wants the buyer's name first").
- **profile**, required when the operation brings new replies: the company profile rewritten from the current profile (`show` returns it) plus what the new messages teach about the company: ownership and who decides, size, sale intent and timing, conditions, what they want from a buyer, why they declined, people and roles ("role unverified" where not verified). Short dated facts with their source, facts from the messages only (references/master-database.md, "The company profile"). When the new messages teach nothing about the company (a thank-you, a date confirmed), give `"profile_unchanged": true` instead.

The tool skips what is already stored, completes rows stored earlier without text, adds the rest, and refuses the operation if it brings new replies without profile or profile_unchanged. Report its counts. Never record a message that was not read in the source, and never write text that is not in the message.

Then set the position (section "Updating the position"):

- **Next action** on the lead: leave it to the tool (it writes "Reply to <name>" when they wrote last, or the next follow-up) unless something specific was agreed. Then give `next_action`, telegraphic, at most 160 characters ("Call Anna 17/11 10:30 UK", "Send 3y accounts to client once received"), with `next_action_date`. What an Outlook review established that is not a message goes in a Note.
- **Judge the newest reply.** This is the one decision Reply Review makes, and it goes in the same operation that stores the reply:
  - **Engaged** (a question, interest, a request, a call): leave the lead open. The tool moves it to In conversation and writes "Reply to <name>".
  - **No** (not interested, not selling, not working with intermediaries, not a fit for them): close it with outcome "Declined by them" and the reason in a few of their words. Close it even if we answered once to leave the door open: that answer is recorded but does not reopen the lead, and no follow-up is sent after a no. A request not to be contacted again closes it with "Do not contact".
  - **Later** ("in two years", "after the summer"): put it On hold with outcome "Not now", the reason, and revisit_on, the date they gave or implied. Put the timing in the profile too: another mandate may need it.
  - **Unclear:** leave it open and say in Next action what the user must decide.
  Report every lead closed this way in the run report, with their words, so the user can reverse it. An accepted invitation with no message changes nothing.
- **Stage.** The tool moves the lead to In conversation on the first reply and works out the next step from the complete conversation. A new message on a closed lead reopens it. A signed agreement or an introduction is recorded as a Note only on a verified event.

Guidance for an agreed next action (telegraphic): call wanted > "Propose times" / "Confirm their 12/12 15:00 slot" (slots are selected by Meeting Coordination, Part A, and proposed through Guided Reply or Meeting Coordination, Part B, only when the user requests it; Reply Review itself selects and proposes nothing); information requested > list exactly what to send; conditional interest > address the stated conditions; follow up later > "<user name>: follow up" with the stated timing as next action date; referral > "<user name>: review and contact <person>" (add the person as a contact, do not contact them); waiting on them > "Await their response"; ambiguous > state the decision the user must make. Never record a call as booked without confirmation in the thread.

### Updating the position

Activity rows are history and are never edited. The lead's stage, next action and dates describe the current position and are updated:

- Update them when a verified later message, or the user's own response or completed action, changes the situation (update Next action to the real current step).
- When rewriting Next action, carry forward anything still open from the earlier value and the conversation, so that no commitment is lost.
- A check with no new message writes nothing about replies. It never resets a lead to "no reply" and never moves a stage back.
- A message stored earlier that cannot be found in the source now (deleted, another account) stays in the database. Report it; do not remove it.
- Preserve pending slot information. When Next action holds slots recorded as pending (procedures/meeting-coordination.md, section "Pending slots"), keep them whenever Next action is updated. Change or release them only on verified evidence: the contact's later message (an acceptance commits one slot and releases the other, a clear decline of both releases both), the user's instruction, or the passing of the slot's time. Never release a slot on silence, and never drop slot details because the rest of the field is being rewritten.
- If the database and the conversation disagree (for example a reply recorded that cannot be found), do not overwrite: add a Note with what was verified and ask the user.

Apply and verify (SKILL.md, section "Saving and verification").

## Reply review report

A short chat summary (the database holds the detail): for a mailbox kept by mailsync, when it last ran and the replies judged (leads, closed or put on hold, next steps set, profiles updated); for each other inbox, the mode (first pass or update) and its marker before and after the run (or why it was not moved), for a first pass how far back it has got, conversations read, messages added, messages completed (rows that had no text) and messages already stored, leads whose position changed, what was checked in this run (inboxes, conversations re-read, number of contacts; for an Outlook review also the mailbox, the folders and queries searched, and what was not searched), number of new or changed replies, actions needing the user (table), conversations or campaigns that could not be checked, unmatched or out-of-scope replies, conflicts held for the user, and files not updated. Only a completed check counts as a successful check; state any gaps in coverage plainly.
