# ADR-0049 — Every power knows the skills of the others

Status: IMPLEMENTED · Date: 2026-12-30 · Completes [ADR-0036](0036-r2-reads-the-mail-itself-and-knows-its-powers.md) and
[ADR-0042](0042-pictures-are-a-skill-of-the-online-power.md) ·
Completed by [ADR-0052](0052-one-general-power-for-each-zone.md)

## Context

Every session, and r2's front, is given the description of each power (`agent/prompts/powers/*.md`). What a power can do in
detail is in its *skills*, in the sense of Claude Code: one folder each (`agent/skills/<name>/SKILL.md`), whose `description`
says what it does and when to use it. Only the sessions of the web power see them.

The others get a summary written by hand ("a few specialised sources, such as travel, weather…"), and two texts apart for
pictures and watches. The same thing is written twice, and the summary is wrong as soon as a skill is added. One piece of advice
about pictures ("suggest one rather than draw it by program") is even in the code and in the instructions of the sites.

## Decision

- **Two words, two things.** A *power* is a zone, rights and effects ([ADR-0012](0012-powers-are-code.md)). A *skill* is
  something that a power can do. A new source or tool is a skill, not a power.
- **A power is described by its own text, followed by its skills in force**: the name and the `description` of each, read by the
  code in its `SKILL.md`. There is no other list, and no other format.
- **In force** means what it already means for the session that uses them: declared in the configuration, and with a key if it
  takes one. What is not in force is told to nobody.
- **The `description` is written for two readers**: the session that uses the skill, and the one that thinks of asking for
  it. What a person must know goes there too (the photos to edit are sent to the service of a third party). So does the
  advice on when to think of it.
- **The others see the description, never the manual.** A session asks for a result ("a watercolour of a garden, wide"), not
  for a tool: the power that receives the request chooses.
- `powers/images.md` and `powers/watch.md` go. The limits of watches come from the configuration, which a `SKILL.md` cannot
  hold: they stay a line that the power adds to its own text.

## Consequences

- A free source is known everywhere once its folder exists and its name is in the configuration. An API with a key also takes
  its declaration, as today.
- A source is replaced without a word changed elsewhere.
- **The description of a skill is read by every session and by the front**, those that hold a site included. A skill that comes
  from somebody else is therefore reviewed as code is, its description first.
- Every session reads some 600 tokens more. The session that has the skills reads their descriptions twice.
- A description changed for one reader changes what the other does: `bench/front.py`, and a real research, are run again.
- r2 may suggest too much, now that it knows more. The instructions say when: only if the result would be clearly better.
- The power that changes sites has no skill of this kind. If it gets one, nothing has to be added.

## Alternatives set aside

- **A list of capabilities in the configuration**: a third place to keep up to date.
- **Giving the whole `SKILL.md` to everyone**: long, and of no use to who cannot call the tool.
- **One power for each capability**: a power is a border of trust; pictures, weather and timetables share the same one.
