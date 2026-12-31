# ADR-0044 — Who may use r2 is managed by mail, and kept by the site owner

Status: IMPLEMENTED · Date: 2026-12-29 · Extends [ADR-0014](0014-one-way-to-approve-an-effect.md), amends
[ADR-0037](0037-a-right-withdrawn-is-withdrawn-everywhere.md)

## Context

The people who may write to r2 were lines of the configuration. Adding somebody took a change of a file and a deployment,
and taking a right away took the same, on the day when it is urgent. r2 has no administration page, on purpose. Its mailbox
is the only entry, and it can already prove that a mail comes from the admin and that an effect was agreed to.

Giving access is the most sensitive effect so far: it decides who the next mails are obeyed from.

## Decision

- **A power of its own, `access`, for the admin alone.** Its session has no tool, no file and no web: it reads the mail and
  says in what state the admin wants each person.
- **The code writes the offer.** It compares this state with the list in force and tells exactly what would change. What
  Claude says is not in that mail. An address that the admin did not write themselves, but that a forwarded or quoted
  message holds, is pointed out. The agreement is the usual one: a reply of the admin, read by the isolated judge.
- **The list is kept by the site owner, not by r2.** r2 queues the change, and `r2-promote` checks it again without taking
  r2's word: agreed by the admin, an address in a strict form, sites that exist, a number of people, and the same list as
  when the offer was made. It writes the list in its own home, and a copy that r2 can read but not change.
  While that copy cannot be read, the last one that r2 has read remains in force, and the admin is told;
  without either, r2 does nothing.
- **By mail, one can only give sites to a person.** The admin, r2's mailbox and the people set in the configuration cannot
  be touched, and no role can be given: whoever is added has the role `owner`. An administrator, a site or a limit is still
  set on the server.
- **A right withdrawn stops what is under way at once.** At the next run, the session that works is stopped, unpublished
  work is set aside in git, and the site is free. ADR-0037 waited for the next mail, and for the thread to expire.
- **r2 does not write first.** For somebody new, it gives the admin a text to send: what r2 is, how to write to it, that the
  admin receives a copy, what not to tell it.

## Consequences

- Access can be cut from a phone, in two mails.
- The admin's mailbox now opens more: whoever takes it over could add a person. They could already publish code on every
  site, so this gives no more power over the sites, but it can last unseen: the list is worth reading from time to time.
- Whoever takes over the user `r2` could write a request that says it was agreed to, as for a publication. The checks
  of the other side bound what they gain: no administrator, nobody of the configuration.
- The configuration remains the way for people who must not depend on the queue. Removing its section `access` turns the
  power off, and all that was given by mail with it.

## Alternatives set aside

- **An administration page**: a login, a session and a port, for a few changes a year.
- **r2 changes its own configuration**: the file also says who the admin is and what may be published.
- **The list in r2's own files**: a flaw of r2 would be enough to add anybody, without a trace elsewhere.
- **An agreement by the new person before the access is given**: one more exchange, which proves nothing that the signature
  of their first mail does not.

## When to revisit

If somebody other than the admin has to give access, for the sites that they look after.
