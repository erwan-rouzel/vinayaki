# ADR-0043 — Image models are chosen by written rules

Status: IMPLEMENTED · Date: 2026-12-24 · Amends [ADR-0042](0042-pictures-are-a-skill-of-the-online-power.md)

## Context

ADR-0042 let the session take the latest general image model, so that nothing had to follow Google's releases. The first
request, a very small photo to bring to 4K, came back large but blurred. The latest model kept the defects of the
photo; the premium one of the same family, with the same instructions, did not. The latest is not the best for everything.
The session also judged its result on a reduced view, where the defects did not show.

## Decision

- **The skill names the models in use and says when to take each**, from Google's documentation and from our own trials:
  Nano Banana Pro when the finished quality decides (a poor photo, a portrait, text to read, print), Nano Banana 3 for the
  rest and for what only it can do. The choice stays the model's: these are reasons, not a table applied by code.
- **The rules are dated and changed by hand**, when a model comes or goes. If one no longer exists, the session takes its
  replacement and says so.
- **A picture is judged at full size**, by pieces, before it is sent. ImageMagick is in the research image for that.
- **A defect that shows without knowing the person's taste is corrected before sending.** What matters in the photo (a face,
  a text) is only made from the original, by separate attempts of which the best is kept: a second pass on a generated face
  was seen to add stubble and spots. The background and what was added can be corrected apart, once, and put back in the
  picture. What is left is said. Taste, likeness and choices are for the person, by mail.
- **An API declared as paid is never the source of a watch**: a watch runs for weeks without anybody to see what it spends.
- **The answer names the models that made the pictures**, and what they invented.

## Consequences

- A better model is not used until someone updates the skill: one file, no code.
- A request on a poor photo can take several pictures, and some minutes. One by the premium model costs two to four times more. The calls of a day are limited, not their price.
- The trials behind the rules are few: they are to be corrected as requests show better.

## Alternatives set aside

- **Always the latest model**: what the first request showed to be wrong.
- **Always the premium model**: dearer, without transparency, 8K or long formats.
- **Google's own skills** (`google-gemini/gemini-skills`): made to write programs with the API; they do not say which image
  model suits which request.
