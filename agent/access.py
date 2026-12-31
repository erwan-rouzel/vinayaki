"""Who may use r2, managed by mail: a power of the admin alone (docs/adr/0044).

Claude, in a session without any tool, turns the admin's request into the wanted state of a few people. The code
compares it with the list in force, writes the offer itself, and hands the approved change to the site owner's side,
which checks it again and is the only one that can write the list. No mail can give the role of admin, nor touch the
admin or a site that is not in the configuration.
"""
import json
import re

import budget
import containers
import frame
import mail_in
from base import (
    ACCESS, ADMIN, CONF, MAILBOX, NAME, OWNER, QDONE, QOUT, ROOT, Deferred, given_access, load_json, log, md_code, now,
    parse_json_block, person, prompt, refresh_people, save_json,
    sites_of, tr)
from threads import event, journal, last_mail, request_name, save_thread, told_after, what_is_left

# The same rules are in r2promote.py, which does not take this side's word for them.
ADDRESS = re.compile(r"[a-z0-9][a-z0-9._%+'-]{0,63}@(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}")
NAME_OF_PERSON = re.compile(r"[^\W\d_](?:[^\W\d_]|[ .'’-]){0,59}")
MOST_AT_ONCE = 10
WRITTEN = re.compile(r'[^\s<>"(),;:\[\]]+@[^\s<>"(),;:\[\]]+')


def about():
    return prompt('powers/access')


def errors(conf):
    most = conf['access'].get('max_people') if isinstance(conf['access'], dict) else None
    return [] if isinstance(most, int) and not isinstance(most, bool) and most > 0 else [
        'access.max_people: a whole number']


def routes(sender):
    if person(sender)['role'] != 'admin':
        return {}
    return {ACCESS: (None, ': who may use you: list the people, give or withdraw access to a site, suspend or remove '
                           'somebody')}


def mail(st, m, _target, first_text):
    if st and st['status'] == 'publishing':
        raise Deferred(f'a change of access is being applied in thread {st["id"]}')
    if st is None:
        st = frame.open_thread(m, ACCESS)
    st.update(power=ACCESS, status='idle')
    frame.join(st, m)
    # The addresses that the admin has written themselves: any other in an offer is pointed out to them (terms).
    own = {x.lower().strip(".'") for x in WRITTEN.findall(
        mail_in.own_text(first_text or m.text).split(mail_in.BELOW)[0])}
    st['written'] = sorted({*st.get('written', []), *own})
    save_thread(st)
    text = f'[Facts from the script, not from the person:\n{situation()}]\n\n{first_text or m.text}'
    return st, frame.mail_body(st, f'{OWNER}, the administrator', 'which you cannot open', text, whole=bool(first_text))


def in_config():
    """The people that only the configuration can change: the admin first."""
    return {x: who for x, who in CONF['senders'].items() if not who.get('by_mail')}


def situation():
    fixed = [f'- {x}: {who.get("name", "")}, {who["role"]}, sites: {", ".join(sites_of(who))}'
             for x, who in in_config().items()]
    given = [f'- {x}: {json.dumps(who, ensure_ascii=False)}, about {budget.spent(x):.2f} dollars this month'
             for x, who in given_access().items()]
    limit = f'{budget.limit()} dollars a month each' if budget.limit() is not None else 'none'
    return '\n'.join([
        'The sites: ' + ', '.join(f'{n} ({s["production"]})' for n, s in CONF['sites'].items()),
        'Set in the configuration, which no mail can change:', *fixed,
        'Given access by mail:', *(given or ['- nobody']),
        f'Limit of what the others may spend: {limit}.'])


def session(st):
    """Claude without any tool or file: only its own session is kept."""
    return containers.Session(
        CONF['claude']['image'],
        ['-e', 'CLAUDE_CONFIG_DIR=/claude', '-v', f'{containers.volume(st)}:/claude', '-w', '/tmp'],
        ['--tools', '', '--max-turns', '3'], 600, prompt('access'))


def answer(st, out):
    """Claude has chosen an action. Returns why it is not applied, to be told to it, or None."""
    res = parse_json_block(out['result'], 'action') or {}
    action, message = res.get('action'), res.get('message')
    st['lang'] = str(res.get('lang') or st['lang'])[:2]
    log('claude', st['id'], 'access', action)
    refusal = None
    if action == 'withdraw' and not last_mail(st):
        refusal = 'this turn does not come from a mail: only propose and reply are allowed.'
    elif action == 'propose':
        refusal = propose(st, res.get('people'), res.get('show_list') is True)
        aside = res.get('answer')
        if not refusal and isinstance(aside, str) and aside.strip():      # never in the mail of the offer itself
            frame.reply(st, aside, by_session=True)
    elif action == 'suggest':
        refusal = frame.suggest(st, res.get('brief'), str(message or ''))
    elif action == 'apply':
        ok, refusal = frame.approved(st, last_mail(st), asked_by_session=True)
        if ok:                                # said once it is in force: see close
            st['offer']['approved'].update(message=message.strip() if isinstance(message, str) else '',
                                           then=what_is_left(res), listed=res.get('show_list') is True)
            frame.apply_offer(st)
    elif action in ('reply', 'withdraw') and isinstance(message, str) and message.strip():
        if action == 'withdraw':
            st['offer'] = None
        listed = f'\n\n{listing(st["lang"])}' if res.get('show_list') is True else ''
        frame.reply(st, message.rstrip() + listed, by_session=True)
    else:
        return '[r2] Your final answer is not the JSON object of a decision. Send it, with no text around it.'
    journal(st, 'claude', action=action, people=res.get('people'))
    if refusal:
        journal(st, 'frame', action=action, refused=refusal[:600])
        return f'[r2] Action "{action}" not applied. {refusal}\n\nSend the JSON of your new decision.'
    return None


def settle(st):
    if st['status'] != 'publishing':
        st['status'] = 'validation' if st['offer'] else 'idle'


# --- from what Claude says to an offer

def wanted(people):
    """The changes that lead from the list in force to what Claude says of these people: ([change], languages), or
    raises ValueError with what is wrong. A change holds the whole entry, before and after: nothing is left to
    interpret."""
    if not isinstance(people, list) or not 0 < len(people) <= MOST_AT_ONCE:
        raise ValueError(f'"people" is a list of 1 to {MOST_AT_ONCE} people.')
    current, changes, languages = given_access(), [], {}
    for who in people:
        address = str(who.get('address') or '').strip().lower() if isinstance(who, dict) else ''
        if not ADDRESS.fullmatch(address):
            raise ValueError(f'"{address[:80]}" is not a mail address that r2 can take.')
        if address in (ADMIN, MAILBOX['address'].lower()) or address in in_config():
            raise ValueError(f'{address} is set in the configuration: no mail can change it.')
        if address in [c['address'] for c in changes]:
            raise ValueError(f'{address} is given twice.')
        before, after = current.get(address), None
        if who.get('remove') is not True:
            entry = {**(before or {}), **{k: who[k] for k in ('name', 'sites', 'suspended') if k in who}}
            after = checked(address, entry)
        if before != after:
            changes.append({'address': address, 'before': before, 'after': after})
            languages[address] = 'en' if who.get('lang') == 'en' else 'fr' if who.get('lang') == 'fr' else None
    if not changes:
        raise ValueError('this is already how things are: there is nothing to change. Say so (reply).')
    if len(current) + sum(not c['before'] for c in changes) > CONF['access']['max_people']:
        raise ValueError(f'no more than {CONF["access"]["max_people"]} people (access.max_people in the '
                         f'configuration).')
    if any(not c['before'] for c in changes) and not key_ready():
        raise ValueError(
            f'nobody can be added yet: the requests of other people need an API key of Claude. {OWNER} has to create '
            f'it in the Anthropic Console, with a spending limit, and put it in {key_file()} (docs/operations.md). '
            'Explain it.')
    return changes, languages


def checked(address, entry):
    name, sites = ' '.join(str(entry.get('name') or '').split()), entry.get('sites')
    if not NAME_OF_PERSON.fullmatch(name):
        raise ValueError(f'{address}: "name" is needed, letters only (at most 60).')
    if not isinstance(sites, list) or not sites:
        raise ValueError(f'{address}: "sites" is a list of at least one site. To take everything away: "remove": true.')
    unknown = [str(x)[:60] for x in sites if x not in CONF['sites']]
    if unknown:
        raise ValueError(f'unknown site: {", ".join(unknown)}. The sites are: {", ".join(CONF["sites"])}.')
    return {'name': name, 'sites': [x for x in CONF['sites'] if x in sites],
            'suspended': entry.get('suspended') is True}


def key_file():
    return containers.credential(containers.account(None))['credential_file']


def key_ready():
    """The requests of the others have a credential of their own (docs/adr/0045)."""
    return containers.claude_auth(containers.account(None)) == 'api_key' and containers.ready(containers.account(None))


def propose(st, people, listed=False):
    try:
        changes, languages = wanted(people)
    except ValueError as e:
        return str(e)
    frame.send_offer(st, 'access', {'changes': changes}, '', languages=languages, listed=listed)
    return None


# --- the effect "access" (what the frame asks of it: Effect, in r2agent.py)

def stands(st, offer):
    current = given_access()
    if any(current.get(c['address']) != c['before'] for c in offer['what']['changes']):
        return 'the list has changed since this offer: propose it again.'
    return ''


def facts(st, offer):
    """For the judge: addresses and sites, not the names, which a session wrote."""
    people = []
    for c in offer['what']['changes']:
        after = c['after']
        state = f'sites {", ".join(after["sites"])}' if after else 'removed'
        people.append(f'{c["address"]}: {"suspended, " if after and after["suspended"] else ""}{state}')
    return (f'{NAME} asked its administrator, the user, to agree to a change of who may use it. For each address, '
            f'the state after the change: {"; ".join(people)}.')


def sites_text(names):
    return ', '.join(CONF['sites'][x]['production'].split('//')[1] if x in CONF['sites'] else x for x in names)


def colon(lang):
    return ' : ' if lang == 'fr' else ': '


def line(change, lang):
    """One change, as the admin reads it."""
    before, after = change['before'], change['after']
    who = f'**{(after or before)["name"]}** ({md_code(change["address"])})'
    if not after:
        return tr({'fr': f'{who} : **supprimer** l\'accès (jusqu\'ici : {sites_text(before["sites"])})',
                   'en': f'{who}: **remove** the access (so far: {sites_text(before["sites"])})'}, lang)
    parts = []
    if not before:
        parts.append(tr({'fr': f'**ajouter**, avec accès à : {sites_text(after["sites"])}',
                         'en': f'**add**, with access to: {sites_text(after["sites"])}'}, lang))
    else:
        for names, words in (
                ([x for x in after['sites'] if x not in before['sites']], {'fr': '**donner** accès à',
                                                                          'en': '**give** access to'}),
                ([x for x in before['sites'] if x not in after['sites']], {'fr': '**retirer** l\'accès à',
                                                                          'en': '**withdraw** the access to'})):
            if names:
                parts.append(f'{tr(words, lang)} {sites_text(names)}')
        if before['name'] != after['name']:
            parts.append(tr({'fr': f'changer le nom (jusqu\'ici : {before["name"]})',
                             'en': f'change the name (so far: {before["name"]})'}, lang))
        parts.append(tr({'fr': 'accès ensuite', 'en': 'access afterwards'}, lang) + colon(lang)
                     + sites_text(after['sites']))
    if after['suspended'] and not (before or {}).get('suspended'):
        parts.append(tr({'fr': '**suspendre** (plus aucune demande acceptée)',
                         'en': '**suspend** (no request is accepted any more)'}, lang))
    elif (before or {}).get('suspended') and not after['suspended']:
        parts.append(tr({'fr': '**rétablir** l\'accès suspendu', 'en': '**restore** the suspended access'}, lang))
    elif after['suspended']:
        parts.append(tr({'fr': 'toujours suspendu', 'en': 'still suspended'}, lang))
    return who + colon(lang) + tr({'fr': ' ; ', 'en': '; '}, lang).join(parts)


def lines(changes, lang):
    return '\n'.join(f'- {line(c, lang)}' for c in changes)


def not_written(st, changes):
    """The warning about the new addresses that the admin has not written themselves, or nothing."""
    copied = [c['address'] for c in changes if not c['before'] and c['address'] not in st.get('written', [])]
    if not copied:
        return ''
    return '\n\n' + tr({
        'fr': '⚠ À vérifier : cette adresse ne figure pas dans le texte écrit par l\'administrateur, elle vient d\'un '
              'message transféré ou cité, ou a été déduite : ',
        'en': '⚠ To be checked: this address is not in what the administrator wrote; it comes from a forwarded or '
              'quoted message, or was worked out: '}, st['lang']) + ', '.join(map(md_code, copied))


def terms(st, offer):
    lang, changes = st['lang'], offer['what']['changes']
    new = [c for c in changes if not c['before']]
    text = tr({'fr': '**Changement des accès, à approuver** (établi par le script) :',
               'en': '**Change of access, to be approved** (established by the script):'}, lang)
    text += f'\n\n{lines(changes, lang)}'
    text += not_written(st, changes)
    if new:
        text += '\n\n' + tr({
            'fr': 'Un nouvel utilisateur peut demander des changements sur ces sites et publier seul leurs contenus ; '
                  f'un changement de code attend toujours l\'accord de {OWNER}.',
            'en': 'A new user can ask for changes to these sites and publish their contents alone; a change of code '
                  f'always awaits the approval of {OWNER}.'}, lang)
    if any(c['before'] and (not c['after'] or c['after']['suspended']
                            or set(c['before']['sites']) - set(c['after']['sites'])) for c in changes):
        text += '\n\n' + tr({
            'fr': 'Un accès retiré arrête aussi les demandes en cours sur le site : leur travail non publié est mis de '
                  'côté.',
            'en': 'An access withdrawn also stops the requests under way on the site: their unpublished work is set '
                  'aside.'},
            lang)
    if offer['info'].get('listed'):
        text += '\n\n' + listing(lang)
    return text + '\n\n' + tr({'fr': 'Pour l\'approuver, il suffit de répondre à ce mail en le disant.',
                               'en': 'To approve it, say so in reply to this mail.'}, lang)


def reminder(st, offer):
    lang = st['lang']
    return tr({'fr': "**En attente d'un accord** : ce changement des accès. Pour l'approuver, il suffit de répondre à "
                     'ce mail en le disant.',
               'en': '**Awaiting your approval**: this change of access. To approve it, say so in reply to this mail.'},
              lang) + '\n' + lines(offer['what']['changes'], lang) + not_written(st, offer['what']['changes'])


def apply(st, offer):
    """Queues the change for r2-promote; check_results reads the outcome. Done twice, it is the same request."""
    save_json(f'{QOUT}/{request_name(st)}.json', {
        'kind': ACCESS, 'thread': st['id'], 'summary': 'change of access', 'at': now(),
        'approved_by': offer['approved']['role'], 'changes': offer['what']['changes']})
    st['status'] = 'publishing'
    log('change of access requested', st['id'])
    return frame.PENDING


def check_results():
    frame.check_requests(ACCESS, check_result)


def check_result(st):
    res = load_json(f'{QDONE}/{request_name(st)}.json', None)
    if res is not None:
        close(st, res)


def close(st, res):
    offer, lang = st['offer'], st['lang']
    asked = offer['approved']
    message, then = asked.get('message') or '', asked.get('then') or ''
    refresh_people()
    frame.close_offer(st, ok=bool(res.get('ok')))
    st['status'] = 'idle' if res.get('ok') else 'validation'         # saved once the mail has left: else, tried again
    turn = '[r2] This turn is not triggered by a mail but by the event above. '
    facts = f'\n\n[Facts from the script, not from the person:\n{situation()}]'
    if not res.get('ok'):
        log('change of access failed', st['id'], res.get('error'))
        frame.alert_admin('change of access not applied', f'Thread {st["id"]}: nothing has changed.\n\n'
                          f'{str(res.get("error"))[:500]}\n\n{lines(offer["what"]["changes"], lang)}')
        event(st, 'The change of access could not be applied, nothing has changed. Cause: '
                  f'{str(res.get("error"))[:500]}' + told_after(message, then, sent=False))
        st['turn_due'] = (f'{turn}Tell {OWNER} what happened and what can be done (reply). The offer still stands: '
                          f'their agreement in reply to your mail tries it again.{facts}')
        save_thread(st)
        return
    done = tr({'fr': 'C\'est fait :', 'en': 'Done:'}, lang)
    text = f'{lines(offer["what"]["changes"], lang)}'
    for c in offer['what']['changes']:
        if not c['before'] and not c['after']['suspended']:
            text += '\n\n' + invitation(c, offer['info']['languages'].get(c['address']) or lang, lang)
    if asked.get('listed'):
        text += f'\n\n{listing(lang)}'
    plain = f'{done}\n\n{text}'
    in_force = tr({'fr': 'En vigueur :', 'en': 'In force:'}, lang)
    sent = frame.announce(st, f'{message}\n\n{in_force}\n\n{text}' if message else plain, plain)
    event(st, 'The change of access is in force.' + told_after(message, then, sent))
    if then or message and not sent:
        st['turn_due'] = f'{turn}Do now what is left to do: propose the change, or answer.{facts}'
    save_thread(st)


def invitation(change, theirs, lang):
    """What the admin can send to the person: r2 writes only to those who have written to it."""
    who = change['after']
    limit = budget.limit()
    with open(f'{ROOT}/agent/invitation/{"fr" if theirs == "fr" else "en"}.md') as f:
        text = f.read().strip().format(name=NAME, mailbox=MAILBOX['address'], person=who['name'],
                                       address=change['address'], sites=sites_text(who['sites']))
    head = tr({'fr': f'**À envoyer à {who["name"]}** (je n\'écris jamais en premier à quelqu\'un)',
               'en': f'**To send to {who["name"]}** (I never write to somebody first)'}, lang)
    if limit is not None:
        head += tr({'fr': f'. Limite de ses demandes : environ {limit} $ par mois', 'en': f'. Limit of their requests: '
                    f'about {limit} dollars a month'}, lang)
    return f'---\n{head}{colon(lang).rstrip()}\n\n{text}'


def listing(lang):
    """The people and their access, as they are: by the script, not from memory."""
    rows = [f'- **{who.get("name", x)}** ({md_code(x)}){colon(lang)}' + (
        tr({'fr': 'administrateur, tous les sites', 'en': 'administrator, every site'}, lang) if who['role'] == 'admin'
        else sites_text(sites_of(who))) for x, who in in_config().items()]
    for x, who in given_access().items():
        off = tr({'fr': ' (suspendu)', 'en': ' (suspended)'}, lang) if who['suspended'] else ''
        cost = tr({'fr': f', environ {budget.spent(x):.2f} $ ce mois-ci',
                   'en': f', about {budget.spent(x):.2f} dollars this month'}, lang)
        rows.append(f'- **{who["name"]}** ({md_code(x)}){colon(lang)}{sites_text(who["sites"])}{off}{cost}')
    return tr({'fr': 'Accès en vigueur :', 'en': 'Access in force:'}, lang) + '\n' + '\n'.join(rows)
