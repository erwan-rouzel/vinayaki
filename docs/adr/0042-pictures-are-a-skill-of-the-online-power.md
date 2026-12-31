# ADR-0042 — Pictures are a skill of the power that has the web

Status: IMPLEMENTED · Date: 2026-12-24 · Completes [ADR-0007](0007-one-gateway-out-to-the-web.md) and
[ADR-0008](0008-sources-declared-by-hand.md) ·
Amended by [ADR-0043](0043-image-models-are-chosen-by-written-rules.md) ·
Completed by [ADR-0049](0049-every-power-knows-the-skills-of-the-others.md)

## Context

People want pictures from r2: one made from a description, a photo to retouch, several to combine. Claude makes none
itself; Google's image models (Nano Banana) do, through an API with a key, paid by the picture. New models come out every
few months, and Google has no name that always means the latest one for images.

## Decision

- **No new power.** A power is a zone, a role and effects of its own ([ADR-0012](0012-powers-are-code.md)): pictures need
  nothing that web research does not have. They are a skill (`agent/skills/images`) and an API declared in the
  configuration.
- **The power that has the web is described by its goal**: fulfil the request, with the web and the tools at hand. A
  request can mix both ("find the opening hours and make a poster"). Sources and limits are due when an answer rests on
  facts, not under a picture.
- **No rule tells making from editing.** The model reads the mail, decides, and looks at the result before sending it.
- **The model chooses the image model**: it reads Google's list, and its documentation when the names are not enough, and
  takes the latest. No image model is named in the configuration or in the code.
- **The gateway takes two more settings for each API**, the size of a request and the time to wait, with a ceiling in the
  code. The defaults stay as low as before for the others.
- Pictures are offered to people only when the API is declared and has its key.

## Consequences

- A new image model is used without any change here, unlike the Claude model
  ([ADR-0035](0035-the-model-is-named-in-the-configuration.md)): nothing that protects r2 depends on it, and the person
  sees the picture. A change of the API itself takes a change of the skill.
- For the first time a key of the gateway spends money. The calls of the day are limited, not their price: a session that
  was turned can ask for the dearest pictures, or for another model of the same API. A spend cap at the provider is the
  second limit.
- The photos and the text of the request go to a second provider. The skill asks it not to store them; nothing enforces it.
- A site session has no way out, so it cannot make a picture. The person asks for the picture, then writes a new mail about
  the site with the picture attached.

## Alternatives set aside

- **A power of its own**: the same zone and the same rights, one more choice for the front, and a thread keeps its power:
  a request that mixes research and pictures would fit neither.
- **A fixed model in the configuration**: one more thing to follow, and to change at each release.
- **Code that picks the highest version**: the list has no dates and the names change shape from one release to the next.
- **The image API in the zone of the sites**: useful, but it changes a trust boundary. The provider can search the web and
  may fetch addresses for the model, which would be a way out: it takes a relay that reads each request, as for Claude
  ([ADR-0011](0011-one-relay-per-zone-no-server-tool.md)), and a record of its own.

## When to revisit

If people often want a picture made for a site, or before pictures are opened to others than the admin.
