"""What the requests of each person have cost this month (docs/adr/0045).

An estimate, given by Claude Code at the public prices of the API: it holds a person back before the hard limit, which
is the one set on the API key at Anthropic. The admin has no limit here.
"""
import datetime

from base import ADMIN, CONF, THREADS, load_json, save_json

PATH = f'{THREADS}/spending.json'     # {month: {person: dollars}}
KEPT_MONTHS = 13
RESERVE = 0.1                         # share of the limit kept for the answers to an offer


def month():
    return datetime.date.today().isoformat()[:7]


def spent(sender):
    """Dollars, this month."""
    return load_json(PATH, {}).get(month(), {}).get(sender, 0)


def limit():
    return CONF['limits'].get('monthly_usd_per_person')


def left(sender, answer=False):
    """Dollars that this person may still spend this month, or None without a limit. answer: to an offer that r2 has
    made them, which a little more is kept for: the work is done, only their word is missing."""
    if sender == ADMIN or limit() is None:
        return None
    return max(0, limit() * (1 + RESERVE if answer else 1) - spent(sender))


def exhausted(sender, answer=False):
    return left(sender, answer) == 0


def charge(sender, dollars):
    if not isinstance(dollars, (int, float)) or not dollars > 0:
        return
    months = load_json(PATH, {})
    this = months.setdefault(month(), {})
    this[sender] = round(this.get(sender, 0) + dollars, 6)
    save_json(PATH, dict(sorted(months.items())[-KEPT_MONTHS:]))


def charge_session(st, total):
    """total: what Claude Code says of the session. It counts what the session had cost before it was resumed: only what
    is new is added, once, even if the same answer is read again. Returns whether something was: the thread is to be
    saved."""
    before = st.get('cost') or {}
    former = before.get('usd', 0) if before.get('session') == st.get('session') else 0
    if isinstance(total, (int, float)) and total > former:
        charge(st['sender'], total - former)
        st['cost'] = {'session': st.get('session'), 'usd': total}
        return True
    return False
