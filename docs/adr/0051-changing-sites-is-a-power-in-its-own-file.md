# ADR-0051 — Changing sites becomes a power in its own file

Status: IMPLEMENTED · Date: 2026-12-30 · Amends [ADR-0040](0040-modules-where-there-is-a-border.md)

## Context

`r2agent.py` has 3,665 lines, half of the agent. It holds the frame (mails, threads, sessions, agreements) and one power:
changing sites. Web research and the management of access are each in a file of their own, and see of the frame only a short
list of functions (`frame.py`).

ADR-0040 left the sites in the frame because the two changed together, and was to be looked at again when one changed
without the other. Since then, the last decisions (0047, 0048, and 0050 if it is accepted) are about the frame, and the
code of the sites follows. A reader who wants to check an agreement still goes through git, builds and previews.

Measured on the code of today:

- The sites are 84 functions, about 1,130 lines.
- The frame calls 9 of them by name, outside the registry of powers. This is the easy side.
- **The sites use 51 functions of the frame, of which 32 are not in the list that a power may use** (it has 23 names). A mere
  move would more than double that list: a border in name only.

## Decision

In this order, each step a change without any new behaviour, reviewed and put in service alone:

1. **The store of the threads becomes a module** (`threads`): reading and writing a thread, its journal, the index of the
   mails, going through all of them. It decides nothing and uses only `base`. Powers import it directly, and those names
   leave the list of the frame.
2. **What only the sites use moves with them**, to `sites.py`. The 9 calls go through the registry: a power says what it
   prepares before a turn, what it holds, and what it gives back when a thread ends.
3. **What is left to ask of the frame is looked at before going on.** The list must stay about as short as today, some thirty
   names at most. **If it does not, this record is refused**, and the sites stay where they are.

Agreements, sessions and sending stay in the frame.

## Consequences

- All the powers have the same form. The next one has two examples of a file of its own, and one of a power that holds something.
- The frame, where the rules that protect are, can be read alone: under 2,500 lines.
- `tests/test_modules.py` gets two lines, which say what the new files may use.
- This gives nothing to the person who writes to r2, and moving code has a risk. It comes last, once ADR-0050 has removed
  what it removes: nothing is moved that is about to disappear.
- As ADR-0040 says, these borders are for the reader. What must hold against an attacker is held by the Unix users and the
  zones.

## Alternatives set aside

- **Moving the sites and letting the list of the frame grow**: two files that know everything of each other.
- **Splitting the frame into many modules**: ADR-0040 refused it, for the same reason.
- **Changing nothing**: it works, and remains the choice if step 3 fails.
