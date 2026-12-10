# LinkedIn browser notes (Analyst)

Implementation hints for the LinkedIn procedures (LinkedIn Outreach, Reply Review and Guided Reply), carried over from the earlier LinkedIn workflow (used in the browser named in the user configuration, signed in to the user's LinkedIn account). A fresh regression test of the current text is pending. The sections "Message composer" and "InMail composer" are new and have not been tested live.

- Use only the browser tools and interaction methods that are actually supported and permitted in the current session (for example reading the page, finding elements, clicking, typing and form input).
- Selectors, URLs and interface labels below are hints. Check them against the current page before relying on them; LinkedIn changes its pages. Adapt to the page, but never weaken the checks in the procedures.
- Do not call LinkedIn's internal APIs, do not recreate removed methods and do not work around any tool or site restriction.
- Quoted interface labels are literal and are matched exactly as written, including their punctuation.

## Tabs and page interaction

- Use two tabs: one for background searches, one for sending.
- Navigating a tab clears any state held in the page. Keep your working notes outside the page.
- Keep each browser action short (under about 40 seconds); for long work, proceed in steps and check results between them.

## Finding people

- Use the Sales Navigator people search page: `https://www.linkedin.com/sales/search/people?query=(keywords%3A<url-encoded terms>)`
- Run queries such as "<company> CEO", "<company> managing director", "<company> founder", "<company> director", keep results whose company matches the target, then rank by title.
- Results load progressively in a narrow pane: scroll the results list in small steps and collect the lead cards (links containing `/sales/lead/`) at each step.
- Short company names can be spell-corrected (for example "Elcon" to "Elecon"). When the person's name is known, search the name instead.
- Pace queries at about 4.5 seconds each.
- Lead page: `https://www.linkedin.com/sales/lead/<id>`

## Connect dialog

- Overflow button: `button[aria-label="Open actions overflow menu"]`; menu item "Connect".
- Note textarea: `#connect-cta-form__invitation` (placeholder "After <Name> accepts..."). Fill it with the browser tool's typing or form-input action, then read the value back and compare it with the intended message.
- Character counter: in earlier use it rendered as a bare number before "Cancel" (older format "N / 300"). Read the counter and the limit the dialog actually shows; do not assume 300 applies.
- Check the dialog for "email is required".
- After sending, reopen the overflow menu and read its first item. In earlier use the pending label was "Connect — Pending".
- If clicking "Send Invitation" leaves the dialog open, re-check the textarea and the counter, click the dialog's own "Send Invitation" button, then reload the lead page and confirm the pending label before recording.

## InMail composer

Used by LinkedIn Outreach (procedures/linkedin-outreach.md, section "Send an InMail") to send a first message through Sales Navigator. These are hints, not tested live: check them against the current page.

- Open the composer from the Sales Navigator lead page with its "Message" button (on some layouts it is in the overflow menu, `button[aria-label="Open actions overflow menu"]`). Confirm that the composer header names the intended person.
- The composer normally has a subject field and a body field, and shows whether the message uses an InMail credit, how many credits remain, or that it is free (Open Profile, 1st-degree connection). Read these from the page; labels change.
- Subject and body may be plain form fields or a rich text box. Use the form-input action where the field accepts it, otherwise the typing action, then read both values back and compare them with the intended text.
- The rules of the section "Message composer" on Enter and line breaks apply to the body: never press a key that could submit.
- Send with the composer's own "Send" button, once.
- Verification: the Sales Navigator inbox (`https://www.linkedin.com/sales/inbox`, filter Sent where available) should show the thread with the person and the message just sent, with its subject. The thread's URL is the one to record. A composer that closed is not evidence that the InMail was sent.

## Sent invitations

- `https://www.linkedin.com/mynetwork/invitation-manager/sent/` (10 per page; click "Load more").

## Inboxes

- Regular LinkedIn inbox: `https://www.linkedin.com/messaging`
- Sales Navigator inbox: `https://www.linkedin.com/sales/inbox`

## Message composer

Used by Guided Reply (procedures/guided-reply.md) to place a prepared reply in an existing conversation. It never sends. These are hints, not tested live: check them against the current page.

- Open the conversation in the inbox where it lives (the regular inbox or the Sales Navigator inbox) and confirm the contact's name and the thread content before touching the composer.
- The composer is a rich text box, not a form field. Find it with the browser tool's find or page reading action, and place the text with the supported typing or input action.
- Never click the Send button, and never press Enter, Ctrl+Enter, Cmd+Enter or any key that submits. Do not run page scripts that submit.
- Some accounts have an option that makes Enter send the message. Before typing, check whether it is on. A line break typed with Enter could then send the message. Use a line break only if it is confirmed safe (for example Shift+Enter, with the option checked). If it cannot be confirmed, write the reply as one paragraph without line breaks, or use the fallback below.
- After inserting, read the composer content back and compare it with the intended text. Report any difference. Do not leave the composer holding text that differs from what the user was told.
- Leave the conversation open and stop. Do not navigate away, switch tabs in that pane or reload while the user is reviewing: an unsent draft may not survive it.
- Fallback: if the composer cannot be populated safely, give the user the reply text and the conversation link, say that nothing was inserted, and wait.
- After the user says the message was sent, reload or reopen the conversation and read the latest outgoing message. An empty composer is not evidence that it was sent.

## Historical note

Until 05/11/2026, people searches used a page script that called a LinkedIn internal search endpoint directly. On 05/11/2026 the session's safety check refused that call, and the method has been removed. The earlier workflow also kept helper scripts in page storage to survive navigation; that method has been removed. Do not recreate either.
