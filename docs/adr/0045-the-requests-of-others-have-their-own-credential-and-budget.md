# ADR-0045 — The requests of others have their own credential and budget

Status: IMPLEMENTED · Date: 2026-12-29 · Amends [ADR-0005](0005-subscription-token-or-api-key.md)

## Context

r2 can run on a personal subscription or on an API key ([ADR-0005](0005-subscription-token-or-api-key.md)), one for all.
The terms of Claude keep the credential of a personal plan for its holder, and ask for an API key as soon as requests are
served for other people. With one credential for all, opening r2 to somebody would move the admin's own requests to the paid
key too, and one person could use up what all the others need.

## Decision

- **Two accounts.** `claude.others` names an API key for the requests of everybody but the admin. The admin keeps their own
  credential. The person who writes decides, for the session, the front and the judge alike.
- **Each account has its own relays, network and door.** A container of one account cannot reach the credential of the
  other. This does not rest on a parameter that a session could change.
- **Without the key, nobody can be added**, by mail or in the configuration: a configuration that has other people
  on a subscription is refused.
- **An account that fails does not stop the other.** Its mails wait, and those of the other are dealt with.
- **A budget a month for each person** (`limits.monthly_usd_per_person`). r2 adds up what Claude Code says each session has
  cost, and a session cannot start with more than what is left. Whoever has nothing left is told, and so is the admin. The
  admin has no limit.
- **The hard limit is the one set on the key**, at Anthropic. What r2 counts is an estimate at public prices, which a
  session that crashes can miss.
- **The online zone stays the admin's**: web research is refused to others as long as there are two accounts.

## Consequences

- Two more relays run once the key is there, and the probe checks what they open.
- A tenth of the budget is added for the answers to an offer that r2 has made: work that is ready must not be lost for
  want of a few cents. The admin's approval, in the thread of somebody else, has no limit.
- The request of one person can go a little above their budget: it is checked between the steps of a session, and what the
  front and the judge cost is counted after.
- A thread stays on the account of the person who opened it, also when the admin approves its change of code.

## Alternatives set aside

- **An API key for all**: simpler, but the admin would pay twice for their own use.
- **One relay that chooses the credential by a header**: the session writes its requests, so it would choose who pays.
- **A key for each person**: exact limits at Anthropic, but a key to create by hand at each addition.

## When to revisit

If others need web research: it then takes a gateway and relays of their own in the online zone.
