"""The store of the threads (ADR-0051): one folder for each conversation, with its state, its journal and its files, and
the index of the mails. It reads and writes them, and decides nothing.
"""
import datetime
import json
import os
import secrets
from collections import namedtuple

from base import LANG, THREADS, ends_of, load_json, mask, now, save_json


def index():
    return load_json(f'{THREADS}/index.json', {})


def index_add(mid, tid):
    idx = index()
    idx[mid] = tid
    save_json(f'{THREADS}/index.json', idx)


def load_thread(tid):
    return load_json(f'{THREADS}/{tid}/state.json', None)


def save_thread(st, touch=True):
    """touch: something has happened in this thread, which counts for its delays."""
    if touch:
        st['updated'] = now()
    save_json(f'{THREADS}/{st["id"]}/state.json', st)


def new_thread(sender, subject, power=None, site=None):
    tid = datetime.datetime.now().strftime('%Y%m%d-%H%M%S-') + secrets.token_hex(3)
    os.makedirs(f'{THREADS}/{tid}/attachments', mode=0o700)
    # status, offer, holding: facts held by the script (where the thread stands), not a course of action.
    #   power    : what handles the thread (SITE, RESEARCH), None while r2 does not know; site: its target
    #   status   : new | idle | validation (preview sent) | publishing | done | closed
    #   offer    : the effect that awaits the person's approval, if any (send_offer, approved)
    #   holding  : this thread holds the preprod of the site (work or unpublished commit); one thread at a time
    #   work     : the Claude session at work for this thread, if any (begin, advance)
    #   events   : what happened to the thread that Claude does not know yet (told on the next turn)
    st = {'id': tid, 'sender': sender, 'subject': subject, 'power': power, 'site': site,
          'status': 'new', 'lang': LANG, 'session': None, 'work': None, 'offer': None, 'holding': False, 'events': [],
          'results': [], 'auto_calls': 0, 'messages': [], 'created': now()}
    save_thread(st)
    return st


def all_threads():
    for tid in sorted(os.listdir(THREADS)):
        if not tid.startswith('_') and os.path.isdir(f'{THREADS}/{tid}'):
            st = load_thread(tid)
            if st:
                yield st


def holder(site, exclude=None):
    """The thread that holds the preprod of this site (pending preview, publication in progress, unpublished work)."""
    for st in all_threads():
        if st['site'] == site and st.get('holding') and st['status'] != 'closed' and st['id'] != exclude:
            return st
    return None


def hold(st, held):
    """Whether this thread holds the preprod of its site. Once it does not, nobody waits for it."""
    st['holding'] = held
    if not held:
        st.pop('wanted', None)


def journal(st, kind, **data):
    """Journal of the thread, in order: mails received (in), sent (out), events (event), Claude's decisions
    (claude), refusals by the frame (frame), notes (memory), what came
    with a mail from elsewhere (context). Used to understand afterwards (agent/r2history.py)."""
    rec = {'at': now(), 'kind': kind, **{k: mask(v) if isinstance(v, str) else v for k, v in data.items()}}
    with open(f'{THREADS}/{st["id"]}/journal.jsonl', 'a') as f:
        f.write(json.dumps(rec, ensure_ascii=False) + '\n')


def read_journal(st):
    try:
        return [json.loads(line) for line in open(f'{THREADS}/{st["id"]}/journal.jsonl') if line.strip()]
    except FileNotFoundError:
        return []


def event(st, text, to_session=True):
    """Something happened to the thread outside Claude's session: journaled, and told to Claude on the next turn."""
    journal(st, 'event', text=text)
    if to_session:
        tell_later(st, text)


TOLD, TOLD_IN_ALL = 3000, 40000       # characters: of a mail quoted to Claude, of all that it is told at once
OLDER = '(Older facts were left out: there were too many.)'


def tell_later(st, text):
    """A fact that Claude is told with the next message; the latest ones if there are too many. Before a thread has a
    power it has no session, and nobody knows in which zone its first one will work: nothing is told."""
    if not st['power']:
        return
    events = [e for e in st.get('events') or [] if e != OLDER] + [text]
    kept = len(events)
    while kept > 1 and sum(map(len, events[-kept:])) > TOLD_IN_ALL:
        kept -= 1
    st['events'] = [OLDER] * (kept < len(events) or OLDER in (st.get('events') or [])) + events[-kept:]


def quoted(text, limit=TOLD):
    """A text given to Claude among the facts: it cannot pass for one of them, and holds no key of a preview link."""
    return '\n'.join(f'  > {line}' for line in ends_of(mask(text), limit).splitlines())


# An authenticated mail, as the front door hands it to a power. refs: the messages above it in the conversation;
# answers: the one it replies to directly; text: the sender's new text; replay: already recorded in its thread, read
# again after a transient failure; brief: in words of ours, which they have agreed to; back: the thread to which the
# answer returns, if it is not for the person (docs/adr/0050).
Mail = namedtuple('Mail', 'path raw msg sender role mid refs answers text replay brief back', defaults=(False, None))


def as_record(m):
    return {k: getattr(m, k) for k in ('sender', 'role', 'mid', 'refs', 'answers', 'text', 'brief', 'back')}


def turn_mails(st):
    """The mails that this turn answers, oldest first."""
    return [mail for msg in (st['work'] or {}).get('messages', []) for mail in msg['mails']]


def last_mail(st):
    """The last word of the person in this turn, or None (an event, a brief): only it can approve (docs/adr/0014)."""
    mails = [mail for mail in turn_mails(st) if not mail.get('brief')]
    return Mail(path='', raw=b'', msg=None, replay=False, **mails[-1]) if mails else None


# --- an offer that has been approved, until its outcome

def what_is_left(answer):
    """What Claude still has to do for the same mail once its change is live, in its own words."""
    then = answer.get('then') or ''
    return (then if isinstance(then, str) else json.dumps(then, ensure_ascii=False)).strip()[:TOLD]


def told_after(message, then, sent):
    """What Claude is told of its own words, with the outcome of what they were written for."""
    return ('' if sent or not message else ' Your message, written for a success, was not sent: what it answered '
            'besides is still to be answered.') + (
        f' You had left this to do for the same mail:\n{quoted(then)}' if then else '')


def request_name(st):
    """The approved offer in the queue of r2-promote, and its result."""
    return f'{st["id"]}-{st["offer"]["approved"]["attempt"]}__{st["site"] or st["power"]}'
