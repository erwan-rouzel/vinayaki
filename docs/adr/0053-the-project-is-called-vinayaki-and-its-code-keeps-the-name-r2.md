# ADR-0053 — The project is called Vinayaki, and its code keeps the name r2

Status: IMPLEMENTED · Date: 2026-12-31

## Context

r2 was presented as a way to change a website by writing a mail. It now has four powers, and changing websites is one of them: it
is a personal assistant. Two things in its public presentation no longer fit:

- **What it says first.** Its value is not the list of what it can do, which other assistants have too. It is that what
  it can do stays bounded when the model is fooled.
- **Its name.** More than 30,000 repositories on GitHub have "r2" in their name (December 2026), and well-known products bear it.
  Nobody can find this one.

## Decision

- **The public project is called Vinayaki**: the repository, its README, its releases. The name comes from the feminine form of
  Ganesha, known in Indian tradition as the remover of obstacles.
- **It is presented by its security first**: "a personal AI assistant, secure by design, not by prompt".
- **r2 stays its technical name**: the code, the paths, the Unix users, the images, the architecture and the decision records.
- **The name that the assistant signs with is a third thing**, and a setting (`assistant.name`). Whoever runs it chooses it.

## Consequences

- A reader meets two names. The README says so once, at its beginning, and so does ARCHITECTURE.md.
- The decision records are not rewritten: they say r2, as when they were taken.
- GitHub redirects the former address of the repository to the new one.

## Alternatives set aside

- **Renaming the code too**: users, paths, sockets, volumes and queues of a server in service, for a reader who gains nothing.
- **Keeping r2**: short, but impossible to find.
- **Vinayaka**, the better-known form: also a common first name, which about a hundred repositories on GitHub bear exactly, or more.
- **A name that says "assistant"**: many projects share it, and it says nothing of what makes this one different.

## When to revisit

If r2 gets an installer: a new server has no former paths to keep.
