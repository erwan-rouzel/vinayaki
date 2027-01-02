#!/usr/bin/python3
"""Asks what r2 needs to start, tries it, and writes config/r2.yaml (run by install.sh, as the owner).

    setup.py <folder of the repository> [<answers.json>]

Everything that is not asked comes from config/r2.example.yaml. The two secrets go straight to r2's own folder: they are
neither shown, nor in the configuration, nor on a command line. With a file of answers, nothing is asked: its keys are
those of QUESTIONS below, and it holds the two secrets, so it is for whoever calls this to erase it.
"""
import contextlib
import getpass
import imaplib
import json
import os
import re
import signal
import smtplib
import ssl
import subprocess
import sys
import urllib.error
import urllib.request

import yaml

SECRETS = '/home/r2/.r2'
ADDRESS = re.compile(r'[a-z0-9._%+-]+@[a-z0-9-]+(\.[a-z0-9-]+)+')
HOSTS = {'gmail.com': 'gmail.com', 'googlemail.com': 'gmail.com', 'fastmail.com': 'fastmail.com'}
QUESTIONS = ('assistant', 'name', 'full_name', 'admin', 'language', 'mailbox', 'imap_host', 'smtp_host',
             'mailbox_password', 'claude_auth', 'claude_credential', 'web')


class Wrong(Exception):
    """An answer that does not work: why, for the person."""


def ask(text, default='', right=lambda x: True, wrong='This is not right.'):
    while True:
        said = input(f'{text}{f" [{default}]" if default else ""}: ').strip() or default
        if said and right(said):
            return said
        print(f'  {wrong}' if said else '  An answer is needed.')


def try_mailbox(a):
    """Reads and sends by the same doors as r2: IMAP with TLS, SMTP with TLS on port 465. Nothing is read nor sent."""
    try:
        with contextlib.closing(smtplib.SMTP_SSL(a['smtp_host'], 465, timeout=30,
                                                 context=ssl.create_default_context())) as s:
            s.login(a['mailbox'], a['mailbox_password'])
        m = imaplib.IMAP4_SSL(a['imap_host'], ssl_context=ssl.create_default_context(), timeout=30)
        m.login(a['mailbox'], a['mailbox_password'])
        m.logout()
    except (smtplib.SMTPAuthenticationError, imaplib.IMAP4.error) as e:
        raise Wrong('the mailbox refuses this password. Most providers want an application password, and IMAP turned '
                    f'on in the settings of the mailbox ({type(e).__name__})') from e
    except (OSError, smtplib.SMTPException) as e:
        raise Wrong(f'the mail server does not answer as expected: {e}') from e
    except ValueError:                         # its text would show a part of the password
        raise Wrong('the password holds characters that a mail server does not take') from None


def try_claude(a):
    """The credential is tried on a call that costs nothing (the list of the models)."""
    shown = {'x-api-key': a['claude_credential']} if a['claude_auth'] == 'api_key' else {
        'Authorization': f'Bearer {a["claude_credential"]}', 'anthropic-beta': 'oauth-2025-04-20'}
    request = urllib.request.Request('https://api.anthropic.com/v1/models', headers={
        **shown, 'anthropic-version': '2023-06-01'})
    try:
        urllib.request.urlopen(request, timeout=30).close()
    except urllib.error.HTTPError as e:
        if e.code == 401:                     # anything else is for the probe to judge, later on
            raise Wrong('Anthropic refuses it') from e
    except ValueError:                        # its text would show the credential
        raise Wrong('it holds characters that no credential has') from None
    except OSError as e:
        raise Wrong(f'Anthropic cannot be reached: {e}') from e


def questions():
    a, is_address = {}, lambda x: ADDRESS.fullmatch(x.lower())
    yes_no = {'y': True, 'yes': True, 'n': False, 'no': False}
    print('\nWho is it for?')
    a['name'] = ask('Your first name')
    a['full_name'] = ask('Your full name', a['name'])
    a['admin'] = ask('Your e-mail address (you will write from it)', right=is_address, wrong='An address is needed.')
    a['language'] = ask('Language of the assistant until it knows yours (en, fr)', 'en', lambda x: x in ('en', 'fr'),
                        'en or fr.')
    a['assistant'] = ask('Name of the assistant', 'Vinayaki')
    print('\nIts mailbox: an address of its own, which nobody else uses.')
    while True:
        a['mailbox'] = ask('Address of the assistant',
                           right=lambda x: is_address(x) and x.lower() != a['admin'].lower(),
                           wrong='An address is needed, other than yours.')
        host = a['mailbox'].lower().split('@')[1]
        host = HOSTS.get(host, host)
        a['imap_host'] = ask('IMAP server', f'imap.{host}')
        a['smtp_host'] = ask('SMTP server (port 465)', f'smtp.{host}')
        a['mailbox_password'] = hidden('Application password of this mailbox')
        if works('The mailbox', try_mailbox, a):
            break
    print('\nClaude. "api_key": a key of the Claude API, paid by use. "subscription": the token that `claude '
          "setup-token` gives,\nfor your own use of your own plan only: check Anthropic's terms.")
    while True:
        a['claude_auth'] = ask('api_key or subscription', 'api_key', lambda x: x in ('api_key', 'subscription'),
                               'api_key or subscription.')
        a['claude_credential'] = hidden('Key or token')
        if works('The credential', try_claude, a):
            break
    a['web'] = yes_no[ask('\nMay it search the web, in a zone that sees nothing else? (y/n)', 'y',
                          lambda x: x in yes_no, 'y or n.')]
    return a


def bare(secret):
    """Without spaces, which Google shows in its own, nor the end of a line that a file may hold."""
    return ''.join(secret.split())


def hidden(text):
    while True:
        if said := bare(getpass.getpass(f'{text} (not shown): ')):
            return said
        print('  An answer is needed.')


def works(what, attempt, a):
    try:
        attempt(a)
    except Wrong as e:
        print(f'  {what}: {e}. Once more.')
        return False
    return True


def configuration(a, example):
    """The configuration of these answers: what is not asked is that of the example, without its sites, its people (who
    are given access to a site), nor what takes a key that nobody has given."""
    conf = {k: example[k] for k in ('mailbox', 'assistant', 'admin', 'claude', 'limits', 'pictures',
                                    'research', 'documents', 'senders', 'content_paths', 'sites')}
    admin, mailbox = a['admin'].lower(), a['mailbox'].lower()
    conf['mailbox'] = {
        'address': mailbox, 'imap_host': a['imap_host'], 'smtp_host': a['smtp_host'],
        'password_file': f'{SECRETS}/mailbox-password', 'message_id_domain': mailbox.split('@')[1],
        'display_name': {'en': f"{a['assistant']} · {a['name']}'s assistant",
                         'fr': f"{a['assistant']} · assistant de {a['name']}"}}
    conf['assistant'] = {'name': a['assistant'], 'owner': a['name'], 'owner_full_name': a['full_name'],
                         'default_language': a['language']}
    conf['admin'] = admin
    conf['claude'] = {**example['claude'], 'auth': a['claude_auth'], 'credential_file': f'{SECRETS}/claude-credential'}
    conf['senders'] = {admin: {'role': 'admin', 'name': a['name'], 'sites': '*'}}
    conf['sites'] = {}
    conf['research'] = {**example['research'], 'apis': {}}
    if not a['web']:
        del conf['research']
    return conf


def keep_secret(name, value):
    subprocess.run(['sudo', '-n', '-u', 'r2', 'sh', '-c', 'umask 077; cat > "$1"', 'sh', f'{SECRETS}/{name}'],
                   input=value, text=True, check=True, cwd='/')


def answers():
    """Those of the file named, or of the person: each one tried."""
    if len(sys.argv) <= 2:
        return questions()
    with open(sys.argv[2]) as f:
        a = json.load(f)
    if missing := [x for x in QUESTIONS if x not in a]:
        raise Wrong(f'answers missing: {", ".join(missing)}')
    for secret in ('mailbox_password', 'claude_credential'):
        a[secret] = bare(a[secret])
    try_mailbox(a)
    try_claude(a)
    return a


def main():
    repo = sys.argv[1]
    path = f'{repo}/config/r2.yaml'
    signals = signal.SIGHUP, signal.SIGINT, signal.SIGTERM
    for s in signals:
        signal.signal(s, signal.default_int_handler)
    try:
        a = answers()
        with open(f'{repo}/config/r2.example.yaml') as f:
            conf = configuration(a, yaml.safe_load(f))
    except (Wrong, KeyboardInterrupt, EOFError, OSError, json.JSONDecodeError) as e:
        print(f'\nERROR: {str(e) or "stopped"}. Nothing is written.')
        sys.exit(75)                           # what install.sh reads: the former configuration is whole
    for s in signals:                          # the secrets and the configuration go together
        signal.signal(s, signal.SIG_IGN)
    with open(os.open(f'{path}.new', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w') as f:
        f.write('# Configuration of r2, written by install/setup.py. All the settings: see r2.example.yaml\n'
                '# After a change: sudo sh install/install.sh\n')
        yaml.safe_dump(conf, f, sort_keys=False, allow_unicode=True, width=120)
    keep_secret('mailbox-password', a['mailbox_password'])
    keep_secret('claude-credential', a['claude_credential'])
    os.replace(f'{path}.new', path)            # whole, or not at all
    print(f'\nWritten: {path}')


if __name__ == '__main__':
    main()
