# ADR-0054 — r2 knows what its notices said

Status: IMPLEMENTED · Date: 2027-01-02 · Amends [ADR-0025](0025-one-command-to-tell-the-admin.md)

## Context

ADR-0025 leaves a notice outside any thread, and expected a reply to it to quote its text. But r2 removes what a reply
quotes, because its thread already holds it. For a notice, no thread did: the admin asked what to do about a
notice, and r2 answered in general terms, then asked for the list that it had sent itself.

## Decision

- **r2 keeps a copy of each notice it sends**, under the identifier of the mail. It is erased with the raw mails.
- **A reply of the admin is read with that copy**, by r2's front, and by a power without a way out if the mail is handed to one.
  The front answers about the notice itself.
- **A power with a way out does not receive its text** (only the subject, which the admin's own mail carries). A notice may describe the server and its faults. What has to be looked
  up on the web is written by the admin, in their own words.
- **r2 knows nothing of the programs that send notices**: neither their names, nor the form of their texts, nor what they watch.
  They depend on one command of r2, and r2 on none of them. It explains a notice, and acts on nothing that it speaks of.

## Consequences

- A notice may quote a text from elsewhere (the title of a flaw). It is given as data, to a reader that has no tool or no way out.
- Notices sent before this change have no copy: r2 does not know what they said.
- A question that takes the web needs one more mail.

## Alternatives set aside

- **Reading what the reply quotes**: a mail program may cut or change it, and it disappears from the next replies.
- **Opening a thread for each notice**: most get no reply, and the list of requests would fill with them.
- **A power that maintains the server by mail**: an assistant that reads mails and web pages would hold the rights of the
  administrator. That is what the zones exist to avoid.

## When to revisit

If the admin often needs the web for a notice: an offer that shows the exact question, as between powers
([ADR-0050](0050-the-front-reads-every-mail-and-a-result-returns-to-who-asked.md)).
