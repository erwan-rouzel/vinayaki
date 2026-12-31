# ADR-0041 — A preview is looked at before it is sent

Status: IMPLEMENTED · Date: 2026-12-24 · Extends [ADR-0014](0014-one-way-to-approve-an-effect.md) and
[ADR-0018](0018-the-offline-zone.md)

## Context

Claude changed pages without ever seeing them. It read the HTML that the build had made, which does not show two buttons
out of line, a cut title or a menu that covers the text on a phone. The person found it, and wrote again.

A browser is a large program that runs whatever a page holds, scripts included. Added carelessly, it could break the rule
that no zone has untrusted input, private data and a way out ([ADR-0010](0010-one-unix-user-per-trust-zone.md)).

## Decision

- **The code takes the pictures, not the session.** When Claude proposes a change, the script builds the preview, then opens
  the pages that Claude wants shown, in the size of a computer and of a phone, and takes pictures of them.
- **The browser has a container of its own**, in the offline zone, on gVisor, without network. It has no door to the relay
  either, unlike a session, so no way out at all. It holds no credential. It sees the built pages and the public files that
  the web server adds to them, read-only. It is not root, so that Chromium keeps its own sandbox.
- **Every address of the site is answered from its files**, by interception in the browser. This is what makes the pages
  work; what makes them unable to reach anything is that there is no network interface.
- **What comes out is read as hostile**: JPEG files of known names, within limits, are kept, and nothing else.
- **Claude looks, then decides again**: it corrects, or confirms the proposal and names the pictures to attach to the mail.
  At most two looks a turn. The agreement of the person stays bound to the commit, as before.
- **Without pictures the preview leaves all the same**, and the admin is told: what fails while looking
  must not stop a request. For the same reason, a preview that is ready leaves as it was proposed if the look itself fails.
- The image is that of web research, which has the browser already.

## Consequences

- Each new preview costs one more round of the model, and some seconds of browser.
- What a site loads from elsewhere (a video, a map) is blank. Claude is told which hosts, so that it is not taken for a
  defect.
- It is Chromium: a defect that only another browser shows is not seen.
- The image of web research is in two zones. r2 builds it and no longer keeps it, which takes no more disk than before.
- The probe ([ADR-0017](0017-a-probe-of-the-live-zones.md)) checks the browser's container too.

## Alternatives set aside

- **A browser in the session**: Claude could click and scroll. But the session has the door to the relay and runs as root,
  where Chromium has to give up its sandbox.
- **Forbidding the network by a setting of the browser** (a proxy, a list of hosts): a flaw of the browser, or one setting
  forgotten, and it is open.
- **Pictures of the preview address, over the web**: the browser would need a network and the private key of the preview.
- **An image of its own**: smaller, but one more to build, test and keep up to date.

## When to revisit

If Claude often needs to act on a page to check it (open a menu, fill in a form).
