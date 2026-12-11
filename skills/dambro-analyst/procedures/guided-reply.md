# Guided Reply (Analyst)

Status: new, not yet live tested. Static validation is not an operational test. Message insertion in the LinkedIn and Sales Navigator composers, Outlook draft creation and sent message verification are unverified until first use.

Handle the conversations that need the user's reply, one at a time. For each, prepare a message for the user to review, put it in the right place (the conversation's message composer, or an Outlook draft), and stop. The user edits and sends it himself. Analyst never sends it.

Guided Reply continues an existing conversation. It is not cold outreach. It is separate from Reply Review (procedures/reply-review.md), which reads correspondence and updates the master database without preparing replies, from Email Outreach (procedures/email-outreach.md), which starts email contact with approved companies, and from Meeting Coordination (procedures/meeting-coordination.md), whose slot selection (Part A) it calls when a call has to be arranged.

Before starting:

- Apply the shared rules in SKILL.md, section "Rules for every run", including "Channels and sending authority" and "Confidentiality of deal material".
- Read the selected campaign's configuration (SKILL.md, section "Campaigns and configuration files") and the leads in scope from the master database, fresh.
- Read references/linkedin-browser.md before the first LinkedIn browser step, including its section "Message composer".

## Authorisation and limits

- Analyst never sends. It never clicks Send, never presses Enter or any other key or shortcut that submits a message, and never runs a script or an action that submits it. This holds for LinkedIn, Sales Navigator and Outlook.
- "OK", "good" or any approval of the text is not authorisation to send. The user always sends manually.
- No automatic background monitoring. No scheduled task, loop or polling is created. The procedure runs only when the user asks, and works through one conversation at a time.
- Do not navigate away from the conversation while the user is reviewing the prepared message.
- Do not rely on LinkedIn or Sales Navigator keeping an unsent draft after navigation or a reload.
- If sending cannot be verified, do not record the message as sent.
- If the user explicitly skips a contact, move on without recording an unsent response as sent.
- Calling slot selection does not activate booking: Guided Reply never creates a calendar event, an invitation or a hold.
- Channels: LinkedIn and Sales Navigator by default. Outlook is used only for the email handoff (section "Email requests"), for checking in Sent Items, read only, whether the user has already emailed the contact, and for verifying a sent email. For a mailbox kept by mailsync (procedures/reply-review.md, section "Mail kept by mailsync"), Sent Items and the received mail are checked in the master, not in Outlook: an email the user sent, or a reply received, is an Email row of the lead (`thread --lead`) once mailsync has run since; if it is not there, ask the user to run mailsync, then check again.

## Workflow

### Find the contacts waiting for a reply

1. Use the campaign configuration and the master database (`todo --owner <user>`: the groups reply and due) to know which contacts, leads and conversations are in scope. Do not review every folder or every conversation.
2. Review the LinkedIn and Sales Navigator conversations of those contacts, including conversations already marked as read (references/linkedin-browser.md, section "Inboxes"). Apply the conversation reading, matching and campaign attribution rules of procedures/reply-review.md, section "Check conversations", rather than new ones. Match by name, company, profile and conversation context together. If the match is uncertain, report it and do not prepare a reply.
3. "Unread" and "unanswered" are different. A conversation is waiting for the user when the latest substantive message in the thread is the contact's and calls for a response, and the user has not replied to it. A read conversation can still be unanswered, and an unread one may need nothing.
4. If the last message needs no response (for example a courtesy acknowledgement), do not prepare one. List it as "no reply needed", with the reason, for the user to decide.
5. Replies belonging to other campaigns, or from unmatched contacts, are reported separately and handled only if the user names them.
6. Tell the user briefly the queue: the contacts waiting, and the order. Use the order the user gives. Otherwise take the contact who has been waiting longest first. Then work through the queue one conversation at a time.

### Read the conversation and decide what is needed

1. Open the conversation and read the full thread: what the contact said, what the user has already replied, questions, conditions, requested materials, proposed dates, and who owes the next step.
2. Check whether the user has already replied in the thread. If the conversation involves email, also search Sent Items, read only (procedures/reply-review.md, section "Outlook email review"). If a reply has already been sent, do not prepare another. Report it and move on.
3. Interpret the request: a question to answer, information or materials requested, a call, an email address, or a request to continue by email.

### Prepare the reply

- Write a personalised response, in the language and tone of the conversation and in the user's saved style. Follow SKILL.md, section "Punctuation".
- Add a brief apology for the delay where appropriate, for example when the contact has waited several days. Do not add one when the delay is short.
- Answer what the contact asked, with what the conversation, the master database and the configuration support. Do not invent facts, materials, attachments, commitments or prices. If the reply depends on something only the user can supply, limit the message to what is supported and flag the gap to the user.
- Follow the campaign's approved messages, mandate type and disclosure rules (SKILL.md, section "Mandate types and handoff to outreach"). Never disclose a seller's identity or confidential details beyond what is agreed.
- If a call has to be arranged, use Meeting Coordination, Part A, to obtain two available slots (procedures/meeting-coordination.md), and put them in the reply, each with the weekday, date, start and end time and time zone. Recheck availability immediately before inserting them (Part A, section "Recheck before use"). Do not select slots yourself, and do not book anything.

### Put the reply in place and stop

1. For a LinkedIn or Sales Navigator reply: open the correct conversation (confirm the contact's name and the thread content, and which inbox it is in) and insert the response directly into its message composer (references/linkedin-browser.md, section "Message composer"). Read the composer back and compare it with the intended text.
2. Never click Send and never press Enter to submit. Leave the conversation open and stop, so that the user can edit and send the message himself.
3. Tell the user: the contact and channel, the text as inserted, the slots offered if any (and that they are not recorded as pending until the message is verified as sent), and anything he needs to decide. Then wait.
4. If the composer cannot be populated safely, provide the reply text and the link to the conversation, say that nothing was inserted, and wait for the user to send manually.
5. Do not navigate away, and do not start the next contact, while the user is reviewing.

### After the user confirms sending

1. Wait for the user to say "sent" or "next" in the chat. Nothing else counts, and silence is not a signal.
2. Verify that the outgoing message appears in the correct conversation: reload or reopen the conversation and read the latest outgoing message. An empty composer alone is not evidence that the message was sent. For an email, verify the message in Sent Items (recipient, subject and body).
3. Read the final message actually sent, including any edits the user made.
4. If the message is verified: update the master database from the final message (section "Updating the master database"), then go to the next contact in the queue.
5. If it cannot be verified: record nothing as sent and say so plainly. After "sent", tell the user and ask whether to check again or skip. After "next", tell the user, record nothing as sent, list the contact as unresolved, and continue with the next contact as he asked.
6. If the user explicitly skips the contact, record nothing as sent and move on.

### Updating the master database

Record with `apply` (references/master-database.md), under the rules of procedures/reply-review.md, sections "Store the conversations" and "Updating the position":

- Record the verified outgoing message with `sync-thread` on its conversation, giving its date, time, direction Out, its full text exactly as sent (read back from the conversation, not from the draft). Include any messages of theirs in the thread that are not yet stored, with `profile` (or `"profile_unchanged": true`) if any are new. The tool skips what is already there, and then writes the next step itself (a follow-up a week after our message).
- Set an agreed next action only if something specific is pending beyond waiting for their answer (for example "Send teaser once NDA signed"), with its date. Otherwise leave it to the tool.
- If the sent message proposed call slots, record both, as in the final message, as pending in Next action, in the format and under the rules of procedures/meeting-coordination.md, section "Pending slots". Do not record slots from unsent text.
- A new incoming message from the contact is stored the same way, under the Reply Review rules.
- Text that was only inserted in a composer or saved as a draft is not a message. An Outlook draft is a Draft row; unsent composer text is not recorded.
- Apply and verify (SKILL.md, section "Saving and verification"). Report a failed or unverified save as such.

## Email requests

When the contact's message is about email, these cases belong to Guided Reply because they continue an existing conversation. They are not cold Email Outreach.

**A. The contact asks for the user's email address.** Prepare a LinkedIn or Sales Navigator reply that gives enrico.damioli@dambrolimited.com, and insert it in the composer as above.

**B. The contact asks the user to email a specified address.** Prepare a draft in the authorised business Outlook mailbox, addressed to the address the contact supplied (evidence class "Supplied by the contact", procedures/email-outreach.md, section "Researching addresses"; copy it exactly from the conversation). Refer naturally to the LinkedIn exchange, for example "Following our exchange on LinkedIn", in the language of the conversation, and respond substantively to the request the contact made in the conversation. Do not repeat the original pitch.

**C. The contact asks to be emailed without giving an address.** Use a verified address already available in the authorised records or in the conversation (the evidence classes "Supplied by the contact" or "Observed in genuine correspondence", or one published by an authoritative source and already recorded). If none exists, prepare a LinkedIn or Sales Navigator reply that asks for the address. Never guess or infer an address, and do not research one under this procedure.

For the Outlook replies (cases B and C when an address exists):

- Create the draft only as procedures/email-outreach.md, section "Creating drafts", allows: check the draft tool's actual capabilities at run time, read the draft back to verify the mailbox, recipient, subject and body, create no duplicate if a matching draft already exists, and add attachments or a signature only if the tool supports them and the user authorises them.
- If draft creation is unavailable, provide the recipient, the subject and the body, and state clearly that no Outlook draft was saved.
- If call options are needed, use Meeting Coordination, Part A, and put the two slots in the draft.
- The user reviews and sends the email manually. Do not navigate away or start the next contact meanwhile.
- After the user says "sent" or "next", verify the email in Sent Items before updating the master database or going on. If it cannot be verified, record nothing as sent.
- When the email proposes slots, record both slots as pending from the message actually sent.
- Check Outlook first for an email already sent to the contact after their message. If one exists, do not draft another.

## Guided Reply report

A short chat message at the end of the queue, or when the user stops: the campaign; the contacts in the queue and what happened to each (replied and verified, not verified, skipped, no reply needed, could not be inserted); for each verified reply the channel and the slots now pending; tracker cells changed and whether the save was verified; conversations or sources that could not be checked; unmatched or out of scope conversations; and decisions needed from the user. State plainly that Analyst sent nothing, and that anything not verified as sent was not recorded as sent.
