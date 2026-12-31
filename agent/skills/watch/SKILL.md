---
name: watch
description: Keep watch on a price or an availability - one request to a web API, replayed regularly, and a mail to the person when an offer appears, a price falls below a threshold, or a result changes. Proposed with the answer to a research, it starts once the person agrees, and stops on its end date or as soon as they ask. Use when the answer is "not available yet", "too expensive for now", or when they ask to be told when something changes. Only what can be queried automatically can be watched.
---

# Proposing a watch

A watch is run by r2's code, without you: the same request at a fixed interval, the same extraction, a condition. You
propose; you never start it. Not for things that need judgement at each run (reading news, comparing quality): a watch
only compares values.

## How

1. Find a request whose JSON response contains what matters, and test it now: an API of the gateway (see its
   skill). Pages, other addresses and connectors cannot be watched.
2. Write the watch in `/research/watch.json`:

```json
{
  "title": "Hôtel du Parc, Porto, 14–16 mai 2027, 2 adultes, sous 200 € le séjour",
  "source": {"api": "liteapi", "method": "POST", "path": "/v3.0/hotels/rates",
             "body": {"hotelIds": ["lp12345"], "checkin": "2027-05-14", "checkout": "2027-05-16",
                      "occupancies": [{"adults": 2}], "currency": "EUR", "guestNationality": "FR"}},
  "items": "data[*].roomTypes[*].rates[*]",
  "label": ["name", "boardName", "cancellationPolicies.refundableTag"],
  "value": "retailRate.total[0].amount",
  "where": [{"path": "maxOccupancy", "op": ">=", "value": 2}],
  "alert": {"when": "below", "threshold": 200},
  "every_minutes": 60,
  "until": "2027-05-13",
  "link": "https://www.booking.com/searchresults.fr.html?ss=Hotel+do+Parque+Porto&checkin=2027-05-14&checkout=2027-05-16&group_adults=2"
}
```

- `source`: `{"api", "method", "path", "query", "body"}` (`body`: an object, with POST only) for an API of the gateway (no key: the gateway adds
  it).
- `items`: path of the items in the response (`[*]` goes through a list); `label`: paths, relative to an item,
  that name it in the alert; `value`: path of its number (a price), needed for `below`; `where`: filters on an
  item (`op`: `==`, `!=`, `>=`, `<=`, `>`, `<`, `contains`).
- `alert.when`: `available` (an item appears; also told when they are all gone), `below` (the lowest value goes
  under `threshold`), `changed` (the items differ from the previous run).
- `every_minutes`: not more often than useful, within the limits given with your powers; the gateway's daily limit of the API is shared with
  every other use, so r2 refuses a watch that would take more than a quarter of it. `until`: the last day.
  `link`: where the person sees or books it, criteria filled in. Title in the language
  of the request.
3. Test it: `python3 /plugins/r2/skills/watch/watch_check.py --test /research/watch.json`. It shows
   what would be extracted now. Correct it until the items are the right ones.
4. In your answer, say in a sentence what you propose to watch and why. r2 adds below your answer the exact terms
   (interval, end, condition) and asks the person to confirm by replying. If r2 cannot accept the watch, it says
   so instead.

Only one proposal per answer, a request to another power included: the last file written counts. Leave no `watch.json` if you propose nothing.
