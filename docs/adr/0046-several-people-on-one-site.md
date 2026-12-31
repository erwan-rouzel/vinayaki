# ADR-0046 — Several people on one site: nobody waits forever, and notes have an audience

Status: IMPLEMENTED · Date: 2026-12-29 · Amends [ADR-0021](0021-site-memory-stays-claude-codes-own.md)

## Context

A site has one preprod, so one request at a time. With one user this shows little. With several, a preview that nobody answers held the site for two weeks, and whoever wrote next was told
nothing at all. Claude's notes about a site were common to all who look after it, the admin included. And a mail that no
signature proves was refused in silence, which is right for a stranger, but leaves a new user without any explanation.

## Decision

- **Whoever waits is told**, once, after ten minutes, without the name of who holds the site.
- **Whoever holds the site is told that somebody needs it**, once, when r2 waits for their answer. Without a mail from them
  within `limits.wanted_site_hours` (48 by default), the work is set aside in git and the site goes to the next. Each mail
  of theirs gives them the same time again. When the approval awaited is the admin's, the admin is told instead, and the
  holder's time does not run. A site that nobody else needs is held as before.
- **Notes have an audience.** What Claude learns about a site with the admin is kept apart from what it learns with the
  others, who share theirs. A session never sees the notes of the other side.
- **A mail that claims to be from a known person, but that nothing proves, is told to the admin**, at most once a day for
  each address. The sender is told nothing, as they may be anybody.

## Consequences

- The conventions that the admin has given for a site are not known to the sessions of the others. What all must follow
  belongs in the `CLAUDE.md` of the site.
- The repository is still common: whoever looks after a site can have its whole content read to them, git history
  and former drafts included. It must hold nothing that they may not see, which is to be checked before they are added.
- Somebody who forges a known address can cause one notice a day to the admin.

## Alternatives set aside

- **One preprod for each request**: work side by side on one site has to be merged, and somebody has to approve the result.
- **Notes for each person**: what one owner explains about their site would have to be explained again by the next.
- **Answering a mail that nothing proves**: r2 would write to addresses that somebody else chooses.

## When to revisit

If two people often work on the same site in the same week.
