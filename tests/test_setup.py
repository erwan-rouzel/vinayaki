"""install/setup.py: what it writes from the answers, and what it does with the secrets (docs/adr/0055)."""
import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

import yaml

from helpers import REPO, scenarios

ANSWERS = {'assistant': 'Vinayaki', 'name': 'Zoé "Z": x', 'full_name': 'Zoé # Martin', 'admin': 'Zoe@Example.org',
           'language': 'fr', 'mailbox': 'Bot@example.net', 'imap_host': 'imap.example.net',
           'smtp_host': 'smtp.example.net', 'mailbox_password': 'word-of-the-mailbox', 'claude_auth': 'subscription',
           'claude_credential': 'word-of-claude', 'web': True}


class Setup(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='r2-test-setup-')
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        _, data = scenarios.make_site(self.tmp)
        self.agent = scenarios.load_agent(self.tmp, data)
        self.setup = self.agent.base.load_module('r2_setup', f'{REPO}/install/setup.py')
        os.makedirs(f'{self.tmp}/repo/config')
        shutil.copy(f'{REPO}/config/r2.example.yaml', f'{self.tmp}/repo/config/')
        self.kept = {}

    def run_with(self, **other):
        path, test = f'{self.tmp}/answers.json', other.pop('mailbox_test', mock.Mock())
        with open(path, 'w') as f:
            json.dump({k: v for k, v in {**ANSWERS, **other}.items() if v is not None}, f)
        with mock.patch.object(self.setup, 'try_mailbox', test), \
                mock.patch.object(self.setup, 'try_claude'), \
                mock.patch.object(self.setup.signal, 'signal'), \
                mock.patch.object(self.setup, 'keep_secret', self.kept.__setitem__), \
                mock.patch.object(self.setup.sys, 'argv', ['setup.py', f'{self.tmp}/repo', path]), \
                contextlib.redirect_stdout(io.StringIO()):
            self.setup.main()
        with open(f'{self.tmp}/repo/config/r2.yaml') as f:
            return f.read()

    def test_the_configuration_is_one_that_r2_accepts(self):
        for web in (True, False):
            with self.subTest(web=web):
                conf = yaml.safe_load(self.run_with(web=web))
                self.assertEqual(self.agent.config_errors(conf), [])
                self.assertEqual('research' in conf, web)
                self.assertEqual(conf['senders'], {'zoe@example.org': {'role': 'admin', 'name': ANSWERS['name'],
                                                                       'sites': '*'}})
                self.assertEqual(conf['assistant']['owner_full_name'], ANSWERS['full_name'])

    def test_nobody_and_nothing_of_the_example_is_left(self):
        text = self.run_with()
        for word in ('sam@', 'Sam', 'alex@', 'garden', 'serpapi', 'gemini'):
            self.assertNotIn(word, text)

    def test_the_secrets_go_to_r2_only(self):
        text = self.run_with()
        self.assertEqual(self.kept, {'mailbox-password': ANSWERS['mailbox_password'],
                                     'claude-credential': ANSWERS['claude_credential']})
        for secret in self.kept.values():
            self.assertNotIn(secret, text)
        conf = yaml.safe_load(text)
        self.assertEqual({os.path.basename(conf['mailbox']['password_file']),
                          os.path.basename(conf['claude']['credential_file'])}, set(self.kept))
        self.assertEqual(os.stat(f'{self.tmp}/repo/config/r2.yaml').st_mode & 0o777, 0o600)

    def test_a_secret_of_a_file_is_kept_bare_and_never_shown(self):
        self.run_with(claude_credential='word of-claude\n')
        self.assertEqual(self.kept['claude-credential'], 'wordof-claude')
        with self.assertRaises(self.setup.Wrong) as caught:
            self.setup.try_claude({'claude_auth': 'api_key', 'claude_credential': 'secret\nword'})
        self.assertNotIn('secret', str(caught.exception))

    def test_nothing_is_written_when_the_mailbox_refuses_or_an_answer_is_missing(self):
        refuses = mock.Mock(side_effect=self.setup.Wrong('no'))
        for other in ({'mailbox_test': refuses}, {'mailbox': None}):
            with self.subTest(list(other)), self.assertRaises(SystemExit) as caught:
                self.run_with(**other)
            self.assertEqual(caught.exception.code, 75, 'install.sh starts the former version again')
            self.assertEqual(self.kept, {})
            self.assertFalse(os.path.exists(f'{self.tmp}/repo/config/r2.yaml'))


if __name__ == '__main__':
    unittest.main()
