# ADR-0048 — One assistant: a power passes on to another what the person wants there

Status: SUPERSEDED by [ADR-0050](0050-the-front-reads-every-mail-and-a-result-returns-to-who-asked.md) ·
Date: 2026-12-30 · Amends [ADR-0022](0022-a-mail-can-concern-several-sites-and-a-former-request.md) and
[ADR-0036](0036-r2-reads-the-mail-itself-and-knows-its-powers.md) · Extends [ADR-0014](0014-one-way-to-approve-an-effect.md)

## Context

Every session knew all the powers of r2, and could use only its own. The rest was left to the person: "send me another mail for
that". A mail about a site and a train was refused. A picture that r2 had made had to be sent back to r2 to be put on a site,
and the session of a site, which knows what picture is missing there, could not suggest to make it.

The wall between the zones is what makes r2 safe ([ADR-0010](0010-one-unix-user-per-trust-zone.md)): a session that holds
a site has no way out, and one that has the web holds nothing private. It has to stay. But the person already carried things
over it, by hand, and safely: they carried only what they had written or read.

## Decision

**What crosses from one zone to another is what the person has written, or has read and wants there. The code carries it for
them.** Never a word that a session gives to another behind their back.

- **Passing on.** A session says that the last mail also asks for something that is not for it, and nothing more: not to whom,
  nor in what words. The front, which has no tool, reads the person's own mails of that conversation and names who deals with it,
  among what is open to them. The mail goes back to the inbox with that plan, and is delivered as any other.
- **Towards the web**: a new mail, made by the code, with the person's own words and the files of that mail. Neither the
  subject, nor a forwarded or attached mail, nor a file that may belong to a mail quoted or forwarded (the picture of a
  preview, for instance): the session is told how many were kept back. What a
  mail quotes can look like anything, so its headers decide: one that answers somebody else does not go there. Its thread never holds more, so that a session started again
  is not told more. The session there is not told what site it comes from.
- **From the web to a site**: the person's mail, and what they had received: the mail that they answer, and the
  files that they had when they wrote. For the
  session of the site it is data, like an attachment. A preview and an agreement follow, as for any change.
- **Suggesting.** The session of a site can offer to have something looked up or made, with the whole request in a *brief*. It is
  an offer like any other: the person reads the brief as it is, shown as plain text without invisible characters, and it
  leaves if they agree, word for word and alone: not the mail that agrees, nor its files. It needs nothing of the site: when another
  thread holds it, the judge alone is enough to start it.
- **A mail for a site and for the web goes to both**, each with its own conversation. When the second needs the result of the
  first, the front gives it to the first alone.
- **The two conversations stay linked**: what comes back goes to the session that already knows the subject.
- **A notice about a site that somebody else needs is written by Claude** for that conversation, by a short call; the text
  written in advance stays for when it cannot be asked, or if its text leaves out a fact.

## Consequences

- "Make a picture for this page" is one exchange: idea, agreement, picture, agreement, preview, agreement, live.
- A session of a site turned by what it reads can put in a brief something of the site. The person reads it before it leaves, and the
  sites are public but for their notes. It can also have the person's own words passed on for nothing.
- A page of the web can put words in a mail that the person then answers, which reaches a session without a way out. It could
  already, by a file that the person sent back.
- A brief can still hide something in words that all look right (a choice of synonyms, a letter of another alphabet). It is short,
  and rare enough for the person to read it.
- A mail for both goes whole to the zone that has the web, forwarded text included, as a mail for a research always did.
- A mail is passed on once by each conversation, and never back to the one it comes from.
- The files of a site are not passed on: to have a picture of a site retouched, the person attaches it.

## Alternatives set aside

- **One session with every tool**: the three together that no zone has.
- **A session that writes to another freely**: a way out for whatever a site session has read, unseen by anybody.
- **Asking the person to agree to their own words**: they have just written them.
- **Telling the web session which sites are theirs**: it has no use for it; the front knows them.
