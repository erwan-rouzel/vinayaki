# ADR-0047 — Claude writes every mail that answers somebody

Status: IMPLEMENTED · Date: 2026-12-30 · Completes [ADR-0002](0002-a-solid-frame-to-give-freedom.md) and
[ADR-0014](0014-one-way-to-approve-an-effect.md)

## Context

Somebody answered a preview with an agreement and a request in the same mail. They received "It's live", the links, and
nothing else. Claude had read the question. But its message was thrown away whenever it chose to publish, and a sentence
written in advance left in its place, because only the script knows when a change is really live. One more change asked in the
same mail would have been lost in the same way, without a word. A change of who may use r2 had the same defect.

A decision is one action, but a mail is rarely one request.

## Decision

- **Claude writes the mail that follows an agreement, and the script holds it back until it is true.** The message of a
  `publish`, or of an `apply`, is kept with the agreement and sent once r2-promote has reported the success. The script adds
  the links, or the exact changes. After a failure it is not sent: Claude is told so, and answers again. A message that can
  never leave is replaced by the script's own: the outcome must reach the person, and the site must be free again.
- **What is left to do comes back to Claude** (`then`): once the change is live, or in force, a turn begins on it, in the same
  session. No mail triggers that turn, so it can propose or answer, never publish or apply.
- **The offer of a change of access stays written by code alone.** What else the mail asked is answered in another mail.
- **A decision of the front that cannot be applied is told to it once**, before a sentence written in advance is used.
- **An agreement followed by another request is an agreement.** The judge took "publish it. And also add…" for a reservation. It
  is now told the difference: what must be done first, or be part of it, still holds the agreement back, and so does any doubt.
  `bench/consent.py` asks the real model about both kinds.
- **A text written in advance is for a notice**, when no answer is due (a site awaited, a watch, a limit reached), or
  when Claude cannot be reached.

## Consequences

- One mail as before, and no more calls, except when something is left to do.
- The message is written a minute or two before it is sent. It says what Claude knows then; the links and the fact that it is
  live are the script's.
- The turn that does the rest takes the preprod again at once: somebody else who waits for the site waits for it too.

## Alternatives set aside

- **Two mails, the answer at once and "it's live" afterwards**: the answer would often speak of a page that is not there yet.
- **A turn of Claude after each publication**: always up to date, but one more call for each "ok", and nothing said for as long
  as Claude cannot be reached.
- **Several actions in one decision**: an order to define, and failures halfway.
- **Handing one mail to a site and to the web research at the same time**: still refused
  ([ADR-0022](0022-a-mail-can-concern-several-sites-and-a-former-request.md)); it would send what is said about a site to
  the zone that has a way out.
