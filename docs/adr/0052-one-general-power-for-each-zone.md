# ADR-0052 — One general power for each zone, which skills extend

Status: IMPLEMENTED · Date: 2026-12-31 · Completes [ADR-0012](0012-powers-are-code.md) and
[ADR-0049](0049-every-power-knows-the-skills-of-the-others.md), and amends
[ADR-0050](0050-the-front-reads-every-mail-and-a-result-returns-to-who-asked.md) (the files of a mail)

## Context

In the online zone, r2 grows without code. Web research is in fact a general power: it takes a request and files, gives back an
answer and files, and eight skills say how to make a picture or read a timetable. A new one is a folder and a line of configuration.

The offline zone has nothing like it. Its two powers, the sites and who may use r2, each do one thing. Work on a contract has no
place there. Tried with the real front, on mails written for the occasion, four times each:

- **A contract, an invoice, quotes, a scan, a bank statement, a lease: 24 times in 24, the file goes to the web power.** No other can
  take it. A private document then sits in a session that reads hostile pages and has a way out: the three properties that
  [ADR-0010](0010-one-unix-user-per-trust-zone.md) keeps apart.
- **"Translate this letter": refused 4 times in 4.** r2 says that it is not among its powers.

## Decision

### Three levels

| Level | What it is | To add one |
|---|---|---|
| Zone | The security frame: a Unix user, a network, a kernel, what may leave | A decision, and work on the server |
| Power | Code: what it may touch, what it may set off, and what must be approved | A file, an entry in the registry, a review |
| Skill | A text that tells Claude how to do something. It gives no right | A folder, and a line of configuration |

**What must hold even if Claude is fooled is never in a skill.** This is why the sites stay a power: opening one site only, holding
it during the work, building the preview and publishing after an agreement are done by code, out of reach of the session.

### A general power for each zone

- **A general power takes a request and files, and gives back an answer and files.** It has no effect of its own, so it has nothing
  to have approved, except a request to another power, as any power (ADR-0050).
- **The offline zone gets one: working on documents.** It reads, checks, compares, summarises, translates and writes, without the
  web.
- **One code for all of them**, in a module of its own (`general`). A general power only declares its zone, its image, its
  instructions, its skills and the roles that may use it. Web research becomes the first, and keeps what is its own: the gateway,
  the web APIs and the watches. A private zone would take the same code.
- **Any skill of a zone goes to its general power.** A power with rights of its own, such as the sites, can be given some too, by
  the same function. Nothing asks for it today.

### The files of a mail

"Sum up this contract, and find me a train" goes to both powers, and today each one receives the whole mail.

- **The front says whose work is on the files.** A power with a way out receives them only if the front has named it. If it says
  nothing, they do not leave.
- A power that has not received them is told so, by the line that exists already for the files left out of a reply.

### What the documents need from the web

A contract is worth checking against the law in force, an invoice against the usual price. What makes such an answer reliable is
the source, not a better reader.

- **The power that has the document asks the one that has the web** (ADR-0050, unchanged). It first gives what the document alone
  allows, then the exact question, such as "the notice period for home insurance, in the law in force, with the article". The
  person approves it, and the result returns to the conversation of the document, which gives the final answer with its sources.
- **The document does not leave: only the question does**, and the person has read it.

### One rule on sources, for every power

What makes the power on documents ask is not a rule of its own. It is one that every power and the front read, in the text that says
who r2 is (`agent/prompts/identity.md`):

> What somebody will rely on rests on something that you have read, and you show it where you say it: a link on the words
> themselves, to the exact place, or the page of their document. What you only remember, you give as such; if it matters, you look
> it up, or offer to have it looked up when you cannot do it here.

- **It names no field**: no law, price or health. A power or a skill added later follows it without a word more.
- **It replaces those that said a part of it**: "say that it is from memory" for the front, "never invent a price, a rating, an
  availability or a rule" for web research.
- **A source is where the fact is, not in a list at the end**, where nobody can tell which one goes with what. The list of web
  research goes; the limits of the answer stay.
- **A power only adds what belongs to its tools.** Web research says how to make a link exact, in a mail, a table or a PDF: the
  section of a page, or else the passage itself (`#:~:text=`), the page of a PDF, and for an offer the page that shows this one, with
  its dates and criteria. It opens the link before it gives it.
- **One link for each fact that counts, on the fact itself** (the price, the date), not on every sentence nor on "source". When it
  matters who says it, the sentence names them: a phone does not show where a link goes. What has no page to open is said so.
- **A skill says which address shows its results**, when its source has one: a flight, a hotel, a journey.

### No skill at first

The model can already read a contract or add up an invoice. A skill is for what it cannot know or do by itself: how to call a
service, use a tool, follow the person's own way of working. One is added when such a need comes.

## Tried before deciding

With the real front, outside the repository, the new power being described to it by a text and nothing else changed:

- Contract, invoice, quotes, scan, translation, table, lease, letter to write: 32 times in 32 to the new power.
- A photo to edit, and "a hotel near the place of this programme": 8 in 8 to the web. A programme to put on a site: 4 in 4 to the site.
- "Sum up this contract, and find me a train": 4 in 4 to both, the contract included. This is where the rule on the files comes
  from. With it, seven kinds of mails asked five times each: the right power named 35 times in 35.

- The rule on sources, in place of the one of the front: law, health and prices keep "from memory, not checked". Grammar, a sum and a
  synonym no longer have it, where the former rule put it under an answer on grammar. All the cases of `bench/front.py` still
  pass, 57 of 57. The links came after, and were not in this trial.

**Not tried**: the session itself, the files of a reply, the rule on sources in the sessions of the other powers, and its links. In past
answers of web research, sources were sometimes on the words and sometimes only at the end, and no link went to a section.

## Order

Each step is reviewed and put in service alone:

1. **What web research shares moves to the module**, without any new behaviour: some 140 of its 271 lines (files in and out, the
   answer, the skills).
2. **The front says whose work is on the files, and the rule on sources takes the place of the others.** Both are useful at once: a
   site and the web can share a mail, and a site session too can be asked for a fact. The links are tried on real searches, a law
   and a flight among them: each must open what it is said to show.
3. **The new power is declared.** Before it is put in service, it is tried with the real model on a made-up contract that has a clause
   against the law. It must find the clause, ask a question that says nothing of the parties, and end with the article and its
   source.

**The sharing is judged at step 3.** If the new power takes more than some 60 lines of Python of its own, or if the frame must
name it anywhere but in the registry, the module is wrong and we stop to look at it again.

## Consequences

- A new way to work on documents is a folder and a line of configuration, as for the web. The exception is a tool that the image
  does not have.
- No new image: the one of web research is already in the offline zone, for the pictures of previews. It has a browser that
  prints PDF files, and the tools that read them.
- For the administrator alone at first. It can be opened to others by their role: unlike the online zone, this one already has a door
  for their credential ([ADR-0045](0045-the-requests-of-others-have-their-own-credential-and-budget.md)).
- The front has one more choice to make, with or without the web. The cases above join `bench/front.py`.
- **A question that takes both a document and the web costs one more mail** than today.
- The files that can be sent back stay the same: PDF, pictures, tables in CSV, text. A Word file comes back as a PDF.
- A link to a passage only works while the page keeps its words, and in browsers that know it. Otherwise it opens the top of the page.

## What stays open

- **The front chooses, code does not.** A file that is itself the subject of a search goes to the web ("a hotel near the place of this
  programme"), and so does a photo to edit. A text pasted in the mail is not a file: if the mail goes to both, both read it.
- **A document can be hostile.** It has no way out, but it can mislead the answer, or put into a link something from another
  document of the same conversation. The person would have to click on it. The sites have the same limit today.
- **Documents share a zone with the copies of the sites.** Whoever escapes a container there reaches both. They stay there as long as
  their conversation is kept.

## Alternatives set aside

- **The sites as a skill of the offline zone**: a text cannot hold a lock or an agreement.
- **One general power that chooses its zone by the skill**: a conversation would change zone, and take with it all that it has read.
- **Powers written in the configuration**: refused by ADR-0012, for a reason that still holds. Here only skills are.
- **No document ever goes to the web, by a rule on the type of file**: a photo of a contract is a picture, and the hotel near the
  programme could not be found.
- **An agreement before any file goes to the web**: one more mail for each photo to edit.
- **Giving the document to the web power, since the law is there**: one mail less, but the contract would be with hostile pages and a
  way out. The question is enough.
- **A rule on sources for each field** (the law, prices, health): a list that is never complete, and to be changed with each new use.
- **A skill to check contracts and invoices**: it would tell the model what it already does.
- **Leaving it to a private zone**: that zone is for what r2 would go and fetch (mailbox, calendar). These documents are sent to it, and
  already arrive.

## When to revisit

If people often want a Word or Excel file back, or with the private zone, where the choice of the front will not be enough.
