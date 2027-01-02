# Changelog

Notable changes of each published version. The format follows [Keep a Changelog](https://keepachangelog.com/).

## [0.3.0] — 2027-01-02

One command now installs Vinayaki, and updates it.

### Added

- **An installer**: `sudo sh install/install.sh` sets everything up on a blank Ubuntu 24.04 or Debian 13, and updates it later
  ([docs/install.md](docs/install.md), [ADR-0055](docs/adr/0055-one-command-installs-r2-and-updates-it.md)).
- Websites are optional, like the other powers: `sites: {}`.

### Security

- What the preview mail cuts (code beyond 200 lines or 12,000 characters, files beyond 25) is attached to it whole, in `changes.txt`.
  Before, it could only be read on the server.

### Fixed

- A reply to a notice (`agent/notify.py`, or an alert of r2) is read with that notice: r2 no longer asks for a text that it has sent itself
  ([ADR-0054](docs/adr/0054-r2-knows-what-its-notices-said.md)).
- The folder of a conversation no longer fills with what a session only needed for one answer.

### Updating from 0.2.0

- Set up by hand: `./deploy.sh`, as before. The installer also works on such a server in principle, but this was not tried: read
  what it changes first ([docs/install.md](docs/install.md#what-it-changes-on-the-server)).

## [0.2.0] — 2026-12-31

The project is now called **Vinayaki** ([ADR-0053](docs/adr/0053-the-project-is-called-vinayaki-and-its-code-keeps-the-name-r2.md)).
Changing websites has become one power of a personal assistant, which also works on documents, searches the web, makes pictures
and lets its admin say who may use it.

### Security

- **What the model writes can no longer hide what you approve. If you run 0.1.0, update.** A model fooled by what it had read
  could hide a part of an offer, such as the warning that code is changed, or lines of that code: with an open code block, a
  very long line, a very long mail or invisible characters. Code now writes the offer apart from the rest, breaks long lines
  and shows such characters. A mail that a mail program would cut is not sent. A change of code of more than 200 lines is still
  cut, as before, and the mail says so.
- A mail that claims to come from a known person, but that nothing proves, is told to the admin.
- A configuration that serves other people on a personal subscription is refused.

### Added

- **Documents**: read, check, compare, translate or write a contract, an invoice, a letter, a table, in the zone that has no way
  out. What must be looked up is asked to the web power by a question that the person reads and approves, and its answer comes
  back with its sources ([ADR-0052](docs/adr/0052-one-general-power-for-each-zone.md)). New section: `documents`.
- **Pictures**, made or edited on request with Google's image models, by the power that has the web: one skill
  (`agent/skills/images`) and one API in the configuration, off until its key is there. The skill says which model suits which
  request, and the answer names the one used ([ADR-0042](docs/adr/0042-pictures-are-a-skill-of-the-online-power.md),
  [ADR-0043](docs/adr/0043-image-models-are-chosen-by-written-rules.md)).
- **Previews that have been looked at**: before a preview is sent, Claude looks at pictures of the pages, on a computer and on
  a phone, and attaches those that show the change. A browser in a container without network takes them
  ([ADR-0041](docs/adr/0041-a-preview-is-looked-at-before-it-is-sent.md)). New settings: `pictures`, and `served_beside` for a site.
- **Several people**: the admin manages by mail who may use the assistant
  ([ADR-0044](docs/adr/0044-access-is-managed-by-mail.md)). The requests of the others can run on an API key of their own, with
  a monthly budget for each person, which is an estimate
  ([ADR-0045](docs/adr/0045-the-requests-of-others-have-their-own-credential-and-budget.md)).
  Whoever waits for a site is told, and whoever holds it without answering loses it after a time
  ([ADR-0046](docs/adr/0046-several-people-on-one-site.md)). New settings: `access`, `claude.others`,
  `limits.monthly_usd_per_person`, `limits.wanted_site_hours`. Covered by tests, not used by several people yet.
- **Powers that work together**: a mail for a site and for the web goes to both, a reply too. Its files go to the web only if its
  work is on them ([ADR-0052](docs/adr/0052-one-general-power-for-each-zone.md)). Any session can suggest something
  that another power would do better: the person reads the exact request, and once they agree the result returns to the
  conversation that asked ([ADR-0050](docs/adr/0050-the-front-reads-every-mail-and-a-result-returns-to-who-asked.md)). Every
  session knows what the others can do ([ADR-0049](docs/adr/0049-every-power-knows-the-skills-of-the-others.md)).
- Gateway: each web API can have its own limits, for the size of a request (`max_body_mb`) and the time to wait
  (`timeout_seconds`).
- `bench/consent.py` tries the judge of agreements with the real model.

### Changed

- One rule on sources for every power: a fact that counts is itself the link to where it was read, at the exact place (the
  section, the passage, this very flight). The list of sources at the end of a research is gone.
- An agreement that comes with a question, or with one more change, is answered in full: Claude writes the mail that says a
  change is live, and goes on with the rest ([ADR-0047](docs/adr/0047-claude-writes-every-mail-that-answers-somebody.md)).
- The preview mail is shorter: the list of files and the changed lines are at its end. The warning about code is in the
  language of who reads it.
- The agent is split into modules with a border that a test holds: `sites.py`, `general.py`, `threads.py` and others
  ([ADR-0051](docs/adr/0051-changing-sites-is-a-power-in-its-own-file.md)).

### Updating from 0.1.0

- Publish or cancel what waits for an agreement: the state of a conversation has changed.
- Build the image of web research again, and copy it to the Docker of `r2-offline` too, for `pictures` and `documents`.
- If other people than the admin write to the assistant and `claude.auth` is `subscription`, add `claude.others`, and keep only
  `admin` in `research.roles`: the others then have no web and no pictures.
- A custom `assistant.signature` must drop the line that offers to speak to the admin: the code now adds it, for the others only.
- What Claude has noted about each site stays with the admin. The others start without notes.
- A site that is held without an answer now goes to whoever waits for it after 48 hours (`limits.wanted_site_hours`).
- The new powers, the pictures and the management of access are off until their section is in the configuration.

## [0.1.0] — 2026-12-23

First public version: an assistant driven by e-mail, with two powers, website editing and web research.

- Mail agent (`agent/r2agent.py`): senders authenticated by a DKIM signature that covers what is read of the mail, threads,
  several sites in one mail, mails that reach Claude while it works.
- Approvals: every effect is an offer shown by mail, bound to what will be applied, and read by an isolated judge.
- Website editing: Claude Code on a copy of the site, a preview behind a private link, publication of the exact commit.
- Web research: a browser and web APIs through a gateway (`agent/gateway.py`) that holds the keys and limits their use;
  watches approved once, then run by code.
- Zones: each kind of session under its own Unix user, without network, on gVisor, with its own relay to the Claude API
  (`agent/relay.py`). The Claude credential never enters a session. Subscription token or API key.
- Promotion (`promote/r2promote.py`): run by the site owner; checks the approved commit again, builds it in a container
  without network that cannot write the repository, publishes.
- A probe (`agent/probe.py`) that tries on the live system what each zone must refuse.
- Tests without Docker or network (`tests/`), a bench of the frame (`bench/scenarios.py`) and a live bench with the real
  model (`bench/live.py`).
