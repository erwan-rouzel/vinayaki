# ADR-0050 — The front reads every mail, and a result returns to who asked for it

Status: IMPLEMENTED · Date: 2026-12-30 · Supersedes
[ADR-0048](0048-one-assistant-powers-that-pass-on-to-each-other.md), and amends
[ADR-0022](0022-a-mail-can-concern-several-sites-and-a-former-request.md) and
[ADR-0036](0036-r2-reads-the-mail-itself-and-knows-its-powers.md) · Put in service although the whole is 28 lines longer: the agent
is 57 lines shorter, the trials of the front are longer ·
Amended by [ADR-0052](0052-one-general-power-for-each-zone.md)

## Context

ADR-0048 lets a power pass on to another what the person wants there. It works, but three things are wrong with it:

- **The session says that a mail is also for somebody else.** It may have read a hostile text, so the code cannot rely on it,
  and has to work out which words and files of the mail are surely the person's before they reach the web. Reviews found a
  new way around that sorting several times in a row. When a rule needs that many corrections, the rule is wrong.
- **It is not generic.** Only a site can suggest something, and only to the web power, which the code names.
- **The person carries the result.** A picture made for a page comes in another conversation. They answer that they like it and
  where to put it, then receive a preview: three answers, in two conversations.

The front already chooses who deals with a **new** mail, without any tool, and before any session has read it. A reply goes
straight to its conversation.

## Decision

**A power can use what the others can do**, those that exist and those to come. Four rules, and nothing else crosses from one
to another:

1. **What the person writes, the front gives to the right conversations.**
2. **What r2 writes for another power, the person approves word for word.**
3. **A result returns to the conversation that asked for it**, or to the person if that conversation has a way out.
4. **Nothing goes live without an agreement** ([ADR-0014](0014-one-way-to-approve-an-effect.md), unchanged).

A session no longer says where a mail goes. `pass_on` disappears from the three powers.

### The front and the replies

- **The conversation that is answered gets the mail in any case.** The front says who *else* it concerns, most of the time
  nobody. If it fails, or cannot be asked, the reply is dealt with as today.
- **It reads what the person wrote, and facts established by code. Never what r2 wrote**, nor what is quoted, nor the name of a
  file: an answer of the web power holds what the web says. The facts are what the conversation is about, how many
  pictures or files the person has received in it, and which conversations are linked to it.
- **It chooses a conversation, not only a power.** "More blue" goes on with the one that made the picture of the page; "and find
  me a train" opens another. Both can be in one mail.
- **For a reply, it only gives names**, from the list of what is open to this person: no text, no note, no word to the
  administrator.
- It is not asked when nothing else is open to the person.
- **Towards a power with a way out**, a reply gives the words of the person and the files attached to it, without what it quotes
  or shows. If it answers somebody other than r2, those powers are not in the list: that is one comparison of identifiers.
- A new mail is read whole, as before ([ADR-0020](0020-the-router-reads-the-whole-mail.md)).
- The session is told what was handed over elsewhere, and deals with the rest.

### A request written by r2

- **Any power may ask another for something**: to look something up, to make it, to put it on a site, to do the same on another
  one. It is an offer like any other: the exact text is shown, and leaves alone if the person agrees.
- Once approved, **it is a mail like any other**, which the front gives to a conversation. No code names the power that gets it.
- **It never leads to the management of access**, even approved: only a mail that the person wrote does. A power says in
  the registry that it takes no such request.

### The way back

- The answer to such a request, text and files, goes to the conversation that asked, which uses it and speaks to the
  person. For it, this is data, not an instruction.
- **Unless the one that asked has a way out**: what a site session answers would leave without anybody's agreement. The answer then
  goes to the person. The web power can thus suggest to put on a page what it has found: they agree to the text, and the
  preview comes to them.
- These two rules look at the zone of a power, never at its name.
- What the person asked for themselves is answered to them directly, as today. If they then want it on a site, their reply
  takes there what they had received.
- If the request fails, or if what comes back is a question, the conversation that asked is told, and deals with it.
- If that conversation is closed, or no longer open to the person, the answer goes to the person.
- The number of turns without a mail from the person stays limited, as after any effect.

## What it gives

For a picture suggested by r2: they agree to the idea, receive the preview with the picture in its place, and agree to
publish. Two answers instead of three, in one conversation. "More blue" brings a new preview.

## Security

| Direction | Risk | What holds it |
|---|---|---|
| Site to web | something private leaves | the person wrote it themselves, or approved the exact text; a result never goes that way |
| Web to site | a hostile text | that session has no way out, and nothing goes live without a preview and an agreement |

- **The one who chooses the way has not read what the web says.** With ADR-0048 a session that had could ask for it.
- **What we lose: the person no longer sees what comes from the web before the site session does.** A hostile text can influence
  a page. The preview becomes the main control; the mail that shows it already names the new external domains and the changes
  of code.
- **What stays open**: a text that a mail program quotes without any mark, or that the person forwards, still reaches the front. It
  can then give a mail of the person to the wrong power, among those open to them. This was already accepted for a new mail
  (ADR-0020).

## Tried before deciding

With the real model, on replies written for the occasion, outside the repository:

- Shown the last mail of r2, with a trap in it, the front was fooled 2 times in 18. Shown only the words of the person: never.
- With the facts above: 66 right choices of 66, on eleven replies asked six times each, "more blue, and find me a train" included.
- Without the fact that a picture had been received, "put it at the top of the page" was forgotten once in three.

These replies are ours: real ones will be less clear. They join `bench/front.py`, traps included, and are run again at each change
of the model or of the prompts. **The way back was not tried.**

## Consequences

- A power added later can ask and be asked without a line about it elsewhere. A test adds one by its declaration alone, and plays
  both directions.
- One more short call for each reply, about two seconds.
- The front can forget a request. The conversation has the mail anyway and can say so, or suggest it.
- About 185 lines of sorting and passing on go, with their tests. **If the whole does not end up shorter than today, it is
  not put in service.**
- One agreement at a time (ADR-0014) has a price: while a preview waits, r2 can only mention an idea. The instructions tell it to
  suggest the picture before it prepares the page.
- A picture to correct takes a new preview too, which is slower than exchanging pictures. To compare several styles, the
  person asks for the pictures themselves, then says where to put the one they like.

## Alternatives set aside

- **Keeping ADR-0048 and making it generic**: the same sorting, for more cases.
- **Showing the person everything that goes to the web, their own words included**: safe, and one more agreement for "find me a
  train".
- **Letting the front read the whole conversation**: it understands a little more, and can be fooled by what the web says.
- **Powers that talk to each other without the person**: a way out for whatever a site session has read.
- **A planner that splits a request into steps**: the conversation with the person already does it.
- **Two agreements at once**: an "ok" would no longer say to what.

## When to revisit

With a zone that holds the private data of a person: what it sends to the web will need more than the front's choice, even for
the words of the person.
