"""What every part of the agent uses: its configuration, its folders, its log, and a few tools without state.

It reads the configuration when it is imported, and stops the program if the front door cannot work with it.
"""
import contextlib
import datetime
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import unicodedata

import yaml

if sys.version_info < (3, 12):
    # Before 3.12 the email library damages a long Message-ID when it reads a folded header back, and the consent
    # to publish is tied to Message-IDs.
    sys.exit('r2: Python 3.12 or later is required')
ROOT = os.environ.get('R2_ROOT', '/opt/r2')
DATA = os.environ.get('R2_DATA', '/srv/r2')
DRY = os.environ.get('R2_DRY') == '1'       # dry run: no IMAP, no SMTP, DKIM not checked
if DRY == (os.path.realpath(DATA) == '/srv/r2'):
    sys.exit('r2: a dry run (R2_DRY=1) requires an R2_DATA other than /srv/r2, and vice versa')
THREADS = f'{DATA}/threads'
INBOX = f'{THREADS}/_inbox'          # fetched mails, not handled yet (replayed after a transient failure)
REJECTED = f'{THREADS}/_rejected'
CLONES = f'{DATA}/clones'             # the preprod clones, one per site: sessions get a copy (docs/adr/0018)
SERVED = f'{DATA}/work'               # what the web server shows of each preprod: written by serve() only
QOUT = f'{DATA}/queue/out'            # publication requests (r2 → the site owner)
QDONE = f'{DATA}/queue/done'          # results (the site owner → r2)
ALIVE = f'{DATA}/log/alive'           # its date: the last sign of life of the agent
LOG = f'{DATA}/log/r2.log'
CONF = yaml.safe_load(open(os.environ.get('R2_CONFIG', f'{ROOT}/config/r2.yaml')))
PEOPLE = f'{QDONE}/people.json'       # who was given access by mail: written by the site owner only (docs/adr/0044)
LAST_PEOPLE = f'{THREADS}/people.json'                    # the last list that could be read
SITE, RESEARCH, ACCESS = 'site', 'research', 'access'     # the powers of r2 (docs/adr/0012): what handles a thread
SKILLS = f'{ROOT}/agent/skills'       # one folder each, with the SKILL.md of Claude Code (docs/adr/0049)
NAME_RE = re.compile(r'^[a-z][a-z0-9_]{0,30}$')     # names of APIs and connectors


def load_module(name, path):
    """A file that also runs alone in a container, loaded here so that both sides apply the same rules."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


GATEWAY_CODE = load_module('r2_gateway', f'{ROOT}/agent/gateway.py')        # its declaration and path rules
WATCH_CODE = load_module('r2_watch_check', f'{SKILLS}/watch/watch_check.py')


MODEL_NAME = 'a name for the option --model of Claude Code (opus, claude-opus-5-6…)'


def is_model(name):
    """Given as the value of an option: a name, not another option. The setting may be missing."""
    return name is None or isinstance(name, str) and re.fullmatch(r'[a-z][a-z0-9.-]*', name) is not None


def front_errors(conf):
    """What the config lacks for the front door; each power checks its own section (config_errors)."""
    errors = [f'{k} missing' for k in ('mailbox', 'admin', 'claude', 'limits', 'senders')
              if not conf.get(k)]
    if not (conf.get('assistant') or {}).get('owner'):
        errors.append('assistant.owner missing')
    if (conf.get('claude') or {}).get('auth', 'subscription') not in ('subscription', 'api_key'):
        errors.append('claude.auth: subscription or api_key')
    for k in ('credential_file', 'image'):
        if not (conf.get('claude') or {}).get(k):
            errors.append(f'claude.{k} missing')
    if not is_model((conf.get('claude') or {}).get('model')):
        errors.append(f'claude.model: {MODEL_NAME}')
    others = (conf.get('claude') or {}).get('others')
    if others is not None and not (isinstance(others, dict) and others.get('auth') == 'api_key'
                                   and others.get('credential_file') and is_model(others.get('model'))):
        errors.append('claude.others: auth: api_key, credential_file, and a model if it is not the same')
    most = (conf.get('limits') or {}).get('monthly_usd_per_person', 1)
    if isinstance(most, bool) or not isinstance(most, (int, float)) or most <= 0:
        errors.append('limits.monthly_usd_per_person: an amount in dollars')
    for sender, who in (conf.get('senders') or {}).items():
        sites = who.get('sites')
        if who.get('role') != 'admin' and not open_to_others(conf):
            errors.append(f'senders.{sender}: a personal subscription serves the admin only (claude.others missing)')
        if who.get('role') not in ('admin', 'owner'):
            errors.append(f'senders.{sender}.role: admin or owner')
        if sites != '*':
            errors += [f'senders.{sender}.sites: unknown site {x}' for x in sites or [None]
                       if x not in (conf.get('sites') or {})]
    return errors


def open_to_others(conf):
    """The requests of people other than the admin have an API key to run on (docs/adr/0045)."""
    claude = conf.get('claude') or {}
    return bool(claude.get('others')) or claude.get('auth', 'subscription') == 'api_key'


def check_config(errors):
    if errors:
        sys.exit('r2: invalid config:\n  ' + '\n  '.join(errors))


check_config(front_errors(CONF))
MAILBOX = CONF['mailbox']
ADMIN = CONF['admin'].lower()

# Who the assistant is and whom it works for (config: assistant). OWNER is the name the administrator goes by,
# as the assistant mentions it in its mails.
ASSISTANT = CONF.get('assistant', {})
NAME = ASSISTANT.get('name', 'r2')
OWNER = ASSISTANT['owner']
OWNER_FULL = ASSISTANT.get('owner_full_name', OWNER)
LANG = ASSISTANT.get('default_language', 'en')       # language of a thread until the correspondent's is known


def tr(texts, lang):
    """The text in this language, or in English."""
    return texts.get(lang, texts['en'])


class Transient(Exception):
    """Transient failure (quota, network): the mail is kept and handled again on the next run."""


class AuthError(Transient):
    """Claude credential refused: alert to the admin, mail kept."""


class OverBudget(RuntimeError):
    """The person has used up what they may spend this month."""


class TimedOut(Transient):
    """Docker, or a container that was waited for, did not answer in time."""


class Deferred(Exception):
    """This mail waits (site held by another thread, publication in progress); the others are handled."""


def log(*a):
    line = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S ') + ' '.join(str(x) for x in a)
    print(line, flush=True)
    with open(LOG, 'a') as f:
        f.write(line + '\n')


NOBODY = {'role': 'none', 'sites': []}


def person(sender):
    """Role, name and sites of who writes. Somebody who has been removed keeps nothing."""
    return CONF['senders'].get(sender, NOBODY)


def sites_of(who):
    return list(CONF['sites']) if who['sites'] == '*' else who['sites']


def shown_people():
    """The list as r2-promote shows it, or None if it cannot be read, which must not be taken for an empty one."""
    try:
        with open(PEOPLE) as f:
            listed = json.load(f)
        if all(isinstance(who['name'], str) and isinstance(who['sites'], list) and isinstance(who['suspended'], bool)
               for who in listed.values()):
            return listed
        log('list of people not read: an entry is not what it should be')
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        log('list of people not read', type(e).__name__, e)
    return None


def last_people():
    """The last list that could be read, or None."""
    try:
        with open(LAST_PEOPLE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def given_access():
    """{address: {name, sites, suspended}}: the people given access by mail, as the site owner wrote them, or as they
    were when it could last be read. Without either, r2 cannot tell who may write, and does nothing: r2-promote writes
    the list again at its next run, unless its own is damaged, and the admin is told after an hour."""
    if not CONF.get('access'):
        return {}
    listed = shown_people()
    if listed is None:
        listed = last_people()
    if listed is None:
        raise RuntimeError(f'the list of the people cannot be read, nor its last copy: {PEOPLE}')
    return listed


def refresh_people():
    """Takes up the list of the people given access by mail: owners of the sites it names, whatever else it says. The
    configuration comes first for an address that is in both."""
    senders = CONF['senders']
    for sender in [x for x, who in senders.items() if who.get('by_mail')]:
        del senders[sender]
    listed = given_access()
    if listed != last_people():
        save_json(LAST_PEOPLE, listed)
    for sender, who in listed.items():
        if sender not in senders and not who['suspended'] and open_to_others(CONF):
            senders[sender] = {'role': 'owner', 'name': who['name'], 'by_mail': True,
                               'sites': [x for x in who['sites'] if x in CONF['sites']]}


def usable_apis():
    """The declared web APIs that have their key: the others are offered nowhere."""
    apis = CONF['research'].get('apis') or {}
    return {name: api for name, api in apis.items() if os.path.exists(api['key_file'])}


def secret(path):
    return open(path).read().replace(' ', '').strip()


def now():
    return datetime.datetime.now().isoformat(timespec='seconds')


def run(cmd, timeout=600, text=True, stdout=subprocess.PIPE, **kw):
    if text:                                  # what git or a build prints is not always UTF-8
        kw.setdefault('errors', 'replace')
    return subprocess.run(cmd, stdout=stdout, stderr=subprocess.PIPE, text=text, timeout=timeout, **kw)


# Shown as nothing, or as a space, though they are letters or marks: they could hold a text that nobody sees.
UNSEEN = re.compile('[\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180f\u2800\u3164\ufe00-\ufe0f\uffa0\ufffc'
                    '\U00016fe4\U0001d159\U000e0000-\U000e0fff]')


def visible(text):
    """A code to review: what shows nothing, or turns the order of the letters around, is written out."""
    def hidden(c):
        return UNSEEN.match(c) or unicodedata.category(c) in ('Cc', 'Cf', 'Zl', 'Zp') and c not in '\n\t'
    return ''.join(f'<U+{ord(c):04X}>' if hidden(c) else c for c in text)


def shown(name):
    """File name as written in a mail: without control characters (a line break in a name would add fake lines
    to a list presented as established by the script)."""
    return visible(re.sub(r'[\x00-\x1f\x7f\ud800-\udfff]', '?', name))


def load_json(path, default):
    try:
        return json.load(open(path))
    except FileNotFoundError:
        return default


def save_json(path, data):
    tmp = path + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def parse_json_block(text, key=None):
    """Last top-level JSON object of the text (Claude puts it at the end, sometimes in a code block).
    With `key`, only an object that contains this key."""
    found, i, text = None, 0, text or ''
    while True:
        i = text.find('{', i)
        if i < 0:
            return found
        try:
            obj, end = json.JSONDecoder().raw_decode(text, i)
        except ValueError:
            i += 1
            continue
        if isinstance(obj, dict) and (key is None or key in obj):
            found = obj
        i = end


_keys = None


def preview_keys():
    """The keys of the private preprod links, read once."""
    global _keys
    if _keys is None:
        _keys = []
        for s in CONF['sites'].values():
            with contextlib.suppress(OSError):
                _keys.append(secret(s['preview_key_file']))
    return [k for k in _keys if k]


def mask(text):
    """Removes the keys of the private preprod links from what is kept (journal)."""
    for k in preview_keys():
        text = text.replace(k, '…')
    return text


def fence(text, least=1):
    """Enough backticks to show this text as code, whatever backticks it contains."""
    return '`' * max(least, max((len(r) for r in re.findall(r'`+', text)), default=0) + 1)


def md_code(text):
    """Text shown as code in Markdown (file names), in a line."""
    f = fence(text)
    return f'{f} {text} {f}' if text.startswith('`') or text.endswith('`') else f'{f}{text}{f}'


def md_block(text, lang=''):
    """Text shown as code in Markdown (diffs), in a block of its own."""
    f = fence(text, 3)
    return f'{f}{lang}\n{text}\n{f}'


def ends_of(text, limit):
    """The start and the end of a long text: what the person adds afterwards comes last."""
    return text if len(text) <= limit else f'{text[:limit // 2]}\n[...]\n{text[-limit // 2:]}'


def fingerprint(text):
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def prompt(name, **values):
    """A text for Claude, of agent/prompts."""
    text = open(f'{ROOT}/agent/prompts/{name}.md').read()
    return text.format(name=NAME, owner=OWNER, owner_full=OWNER_FULL, **values)


def skill_text(name):
    """What a skill does and when to use it: the description of its SKILL.md, the only place where it is written."""
    header = open(f'{SKILLS}/{name}/SKILL.md').read().split('---\n', 2)[1]
    return yaml.safe_load(header)['description']
