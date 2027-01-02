# Vinayaki

[![Tests](https://github.com/erwan-rouzel/vinayaki/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/erwan-rouzel/vinayaki/actions/workflows/tests.yml)
[![Release](https://img.shields.io/github/v/release/erwan-rouzel/vinayaki?color=informational)](https://github.com/erwan-rouzel/vinayaki/releases)
[![Python: 3.12+](https://img.shields.io/badge/python-3.12%2B-3776AB?logo=python&logoColor=white)](#tests)
[![Agent: Claude Code](https://img.shields.io/badge/agent-Claude%20Code-D97757)](#how-it-works)
[![Sandbox: gVisor](https://img.shields.io/badge/sandbox-gVisor-darkgreen)](#secure-by-design)
[![Decisions: ADR](https://img.shields.io/badge/decisions-ADR-555)](docs/adr/README.md)
[![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-green)](LICENSE)

> The more constraints one imposes, the more one frees one's self of the chains that shackle the spirit.
> — Igor Stravinsky, *Poetics of Music*

**A personal AI assistant, secure by design, not by prompt.**

You write to it by e-mail, as you would to a capable colleague: check this contract, find me a train, make this picture,
update my website. It does the work with Claude Code, answers by e-mail, and publishes nothing without your "yes".

Any AI agent can be fooled by what it reads: a mail, a web page, a PDF. Vinayaki is designed for that case: code, not the
model, sets the limits of what it can see, reach and do. Within these limits, the model is free.

- **No open port.** It listens on nothing and has no login page. Its only entry is its mailbox, and the model never reads a mail
  unless its sender is proven and allowed.
- **Three things kept apart**: untrusted content, private data and a way out. The Claude session that reads your contract has no
  web. The one that browses the web gets your request, and the files of the mail only if its work is on them.
- **Your "yes" covers what you saw.** It is bound to the exact change or request that the mail showed. A separate judge
  reads your answer, without the rest of the conversation.
- **Written down and tested.** More than 50 rules are [listed](ARCHITECTURE.md#invariants), each with the code that enforces it
  and the tests that fail if it stops holding. So are [the risks that remain](ARCHITECTURE.md#residual-risks).

It runs in production on its author's server, and [one command installs it](#running-it) on yours. In the code, the Unix
users and the technical documents, the project goes by its original name, `r2`.

## What you can ask

There is no app and no command to learn: you write in your own words and your own language. What it can do is divided into
**powers**. For each one, code sets what it may do and what you must approve.

| Power | You write | What it does |
|---|---|---|
| **Documents**, without the web | A contract attached: "What should I check before I sign?" | Reads it, and points to the page behind each remark |
| | "Translate this letter into German, as a PDF" | Sends the file back |
| **The web** | "A direct flight to Vienna on Friday morning, back on Sunday?" | Searches, and puts the link on each fact: this flight, at this price |
| | "Tell me if it falls below 150" | Proposes to check the price regularly (a *watch*). Once you agree, code does it, without the model |
| | A photo attached: "Remove the passers-by" | Edits or makes pictures, with an image model |
| **Your websites** | "On the club's site, add this date to the March workshop" | Changes the page, and sends a preview: a private link, pictures, the list of files |
| | "ok", in reply to the preview | Publishes, then confirms with the links |
| | "Undo yesterday's change" | Prepares the rollback, to approve like anything else |
| **Who may use it**, for the admin | "Give Marie access to the club's site" | Shows what would change, and applies it once you agree |

A mail can concern several powers, and they work together. If a clause of your contract must be checked against the law, you
receive the exact question. Once you agree, only that question goes to the web, and the answer comes back to the conversation
of the contract, with a link to the article.

**What it does not do.** It does not see your mailbox, your calendar or your accounts, and has nothing to pay, book or sign
with. It writes to nobody but the person who wrote to it and its admin, who receives a copy of every answer. It answers in
minutes, not in seconds.

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/architecture.dark.svg">
  <img alt="Architecture: a front door, zones under users of their own, one door of services per zone, the owner of the sites" src="docs/diagrams/architecture.light.svg">
</picture>

Several Unix users share the work, and the operating system is the wall between them.

- **`r2`** reads the mails, keeps the approvals and the credentials, and runs code. It cannot write to the sites, and calls
  the model only without tools: to route a mail, answer a simple one, or read an agreement.
- **The zones** run the sessions of Claude Code, which do the work, each zone under a user that owns nothing else, on gVisor and
  without network. `r2-offline` edits a copy of a site or works on the documents you send, and has no way out. `r2-online`
  browses the web, and has no private data but the request and its files. Each reaches its services, a relay to the Claude API
  first of all, through a door of its own: a session never sees a credential. A third zone, for the
  private data of the admin, is planned (dashed in the diagram).
- **The site owner** owns the sites. Their script, `r2-promote`, takes an approved commit, checks it, rebuilds the site in a
  container without network, then publishes. It never runs, outside a container, a file that r2 could have changed, nor a
  command inside r2's directories.

A **zone** fixes what a session can reach. A **skill** is a text that tells the model how to do something, and gives no right
([ADR-0052](docs/adr/0052-one-general-power-for-each-zone.md)). A new source of timetables, or a new way to work on a document,
is a skill and a line of configuration.

A request for a site, from the mail to the publication:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/mail-flow.dark.svg">
  <img alt="A request, from the mail to the publication" src="docs/diagrams/mail-flow.light.svg">
</picture>

## Secure by design

Code sets a small frame: who is writing, what a container can see and reach, what may be published and on whose consent. Inside
it the model is free: it leads the conversation, decides what to do and writes the mails.
*A solid frame, to give as much freedom as possible* ([ADR-0002](docs/adr/0002-a-solid-frame-to-give-freedom.md)).

### The principles it follows

No one knows yet how to make a model reliably refuse an instruction hidden in what it reads. Vinayaki therefore starts from
what a session *can* do, not from what it is asked to do. Two published rules serve as its reference:

- **The [lethal trifecta](https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/)** (Simon Willison): an agent that
  combines untrusted content, private data and a way to communicate outside can be led to leak that data.
- **The [Agents Rule of Two](https://ai.meta.com/blog/practical-ai-agent-security/)** (Meta) extends it to actions: of
  untrusted input, sensitive access, and changing state or communicating outside, a session gets two at most, or a
  person supervises it.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/principles.dark.svg">
  <img alt="Untrusted input, private data and a way out: each zone has two at most. A task that needs all three takes several steps: a session proposes, a person approves, code acts" src="docs/diagrams/principles.light.svg">
</picture>

Each zone lacks one of the three. These rules are a starting point, not a proof of safety. The project adds its own:

| Principle | Here |
|---|---|
| An instruction is not a guard | What must hold is code; the prompts only describe a goal ([ADR-0002](docs/adr/0002-a-solid-frame-to-give-freedom.md)) |
| Least privilege, held by the operating system | One Unix user per trust zone, and no credential in a session ([ADR-0010](docs/adr/0010-one-unix-user-per-trust-zone.md), [ADR-0004](docs/adr/0004-credential-relay.md)) |
| A person approves an exact effect, not an intention | The "ok" is bound to what the mail showed ([ADR-0003](docs/adr/0003-consent-bound-to-a-commit.md), [ADR-0014](docs/adr/0014-one-way-to-approve-an-effect.md)) |
| Assume the model has been fooled, and verify | Tests script a manipulated model; a probe tries the live zones after each deployment ([ADR-0017](docs/adr/0017-a-probe-of-the-live-zones.md)) |
| Say what is not covered | The [residual risks](ARCHITECTURE.md#residual-risks) are written down |

### No door open to the internet

Vinayaki is a client only: it opens the connections, to its mailbox (IMAP and SMTP over TLS), to the Claude API and to the web.
Nothing on the internet can open one to it.

| What does not exist | What this removes |
|---|---|
| A listening port | Port scans find nothing of it, and a flaw that needs to reach a network service has no service to reach |
| An administration page, an API, a webhook | No password to guess, no session to steal, no forgotten endpoint, no web framework to keep patched |
| Remote configuration | Sites, secrets, zones and limits change on the server only. By mail, the admin can say who may use it, one agreement at a time, and never name another admin ([ADR-0044](docs/adr/0044-access-is-managed-by-mail.md)) |

What remains is one narrow entry, the mail. Anyone can send one. Without a valid DKIM signature aligned on the domain of its
sender, and a sender on the allowlist, it is logged, never answered, and never read by the model.

This reduces the attack surface; it does not make it zero. The code that reads mails handles hostile input, and it, its
libraries, Docker and the kernel still need their security updates. The mail accounts, of the assistant and of the people it
obeys, become what must be protected first, with two-step verification. The web server that shows the
sites, and their previews behind a private link, is exposed like any other. It is not part of the project, and gives no access
to the assistant.

### The barrier against each risk

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/security.dark.svg">
  <img alt="Risks and the barrier against each" src="docs/diagrams/security.light.svg">
</picture>

### What the code enforces

Beyond the rules above, and whatever the model decides:

- **What you approve is rendered apart.** The code writes the terms of an offer at the end of the mail, and nothing that a session
  writes can hide them. What is too long for the mail is attached to it whole.
- **An isolated judge reads your answer.** Publishing needs a reply to the preview of that exact version, or to a later mail
  that recalls it, in which a separate call to the model, with no tool and no memory, finds a clear agreement. It only
  receives your own words and the facts that the code gives it: a "publish now" in a web page never reaches it, and one in a
  forwarded mail is cut out, as far as the mail program marks it.
- **Nothing the model writes runs on the host.** Files that do run on the host are reserved: the assistant cannot change them,
  under any name, even with the admin's approval by mail.
- **Technical changes need the admin.** Outside the content paths, the preview mail shows the changed lines, and only the admin's
  "ok" publishes. The owner's side checks it again.

[ARCHITECTURE.md](ARCHITECTURE.md#invariants) lists all the rules.

## Repository

| Path | Content |
|---|---|
| `agent/r2agent.py` | The mail agent: conversations, sessions, approvals, outgoing mails |
| `agent/mail_in.py`, `threads.py`, `containers.py` | Incoming mail and its authentication; the store of the conversations; the zones, and what confines every container |
| `agent/general.py`, `research.py`, `watches.py` | The work on documents; web research, which adds the web and the watches |
| `agent/sites.py`, `access.py` | Changing websites; who may use the assistant |
| `agent/relay.py`, `gateway.py` | The ways out: to the model, with the credential; to the web, with the keys of the web APIs |
| `agent/prompts/`, `agent/skills/` | What the model is told, a goal and the frame rather than a list of cases; the skills |
| `agent/probe.py` | Checks on the live system, after each deployment, that each zone refuses what it must |
| `promote/r2promote.py` | Publication of approved commits and nightly builds, run by the site owner |
| `config/r2.example.yaml` | Mailbox, people, sites, powers, limits |
| `tests/`, `bench/` | Tests without Docker, network or model; whole conversations against the frame, or replayed with the real model |
| `install/`, `image/`, `systemd/`, `deploy.sh` | The installer; images of the containers; timers; deployment of a change |
| `bricks/` | Narrow services a site can use, such as a contact-form mail relay |
| `docs/` | Decision records, diagrams, deployment, operations |

[ARCHITECTURE.md](ARCHITECTURE.md) describes every module. To take part: [CONTRIBUTING.md](CONTRIBUTING.md). To report a
vulnerability: [SECURITY.md](SECURITY.md).

## Tests

```sh
pip install -r requirements.txt ruff
./check.sh                                 # all the tests, the bench and the lint, at the same time (CI, deploy.sh)
python3 -m unittest discover -s tests      # authentication, containers, relay, promotion, contract, docs
python3 bench/scenarios.py                 # the frame, on scripted threads
```

They need Python 3.12 or later, git and openssl, and take a few minutes at most. (Python 3.11
is refused: its email library damages long Message-IDs, which the consent to publish relies on.) The bench scripts the
model's decisions, including wrong and manipulated ones, and checks what the frame lets through: it is the part
that must hold whatever the model is.

`bench/live.py` replays threads with the real model, in real containers. It is run before any change of the
instructions or of the model, because either is a change of behaviour.

## Running it

On a server with Ubuntu 24.04 or later, or Debian 13, and a mailbox made for the assistant:

```sh
git clone https://github.com/erwan-rouzel/vinayaki.git && cd vinayaki && git checkout v0.3.0
sudo sh install/install.sh
```

It asks a few questions, sets up the users, the zones and the images, checks on the live system that each zone refuses what it
must, then sends you a first mail. [docs/install.md](docs/install.md) says what it needs, what it changes, how to update and how to
remove it. [docs/operations.md](docs/operations.md) says how to run it.

Every setting is in [`config/r2.example.yaml`](config/r2.example.yaml): name and language of the assistant, people, powers, web
APIs, limits, subscription token or API key.

Websites are set up by hand: each needs a git repository, a build command that works without network, and a private preview
address ([docs/deployment.md](docs/deployment.md)). The examples use Hugo.

On authentication to Claude: the configuration accepts an API key or a subscription token
([ADR-0005](docs/adr/0005-subscription-token-or-api-key.md)). A subscription serves its holder only: to open it to other
people, give their requests an API key ([ADR-0045](docs/adr/0045-the-requests-of-others-have-their-own-credential-and-budget.md)).
The API key path is covered by tests, but no request has been served with a real key yet. Check Anthropic's terms for your use.

## Roadmap

Next is a zone for the admin's own data, such as mail and calendar, without any way out. What is planned and not built is at the
end of [ARCHITECTURE.md](ARCHITECTURE.md#evolution). What changed is in the [CHANGELOG](CHANGELOG.md).

## The name

It comes from Vinayaki, the feminine form of Ganesha, known in Indian tradition as the remover of obstacles.

## License

[Apache License 2.0](LICENSE). Copyright 2026 Erwan Rouzel.
