"""The history of a thread, as the owner reads it afterwards (agent/r2history.py)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

from helpers import REPO


class History(unittest.TestCase):
    def test_a_long_mail_is_shown_whole_and_cannot_drive_the_terminal(self):
        with tempfile.TemporaryDirectory(prefix='r2-test-') as data:
            folder = f'{data}/threads/20270101-000000-abcdef'
            os.makedirs(folder)
            with open(f'{folder}/state.json', 'w') as f:
                json.dump({'subject': 'x', 'power': 'research', 'status': 'idle', 'offer': None, 'site': None,
                           'holding': False}, f)
            with open(f'{folder}/journal.jsonl', 'w') as f:
                f.write(json.dumps({'at': '2027-01-01T00:00:00', 'kind': 'out', 'subject': 'Re: x',
                                    'body': 'word ' * 2000 + '\x1b[2J\nthe last line'}) + '\n')
            command = [sys.executable, '-I', f'{REPO}/agent/r2history.py', 'show', os.path.basename(folder), '--text']
            shown = subprocess.run(command, env={'R2_DATA': data}, capture_output=True, text=True, check=True).stdout
        self.assertIn('word ' * 2000, shown)
        self.assertIn('the last line', shown)
        self.assertNotIn('\x1b', shown)


if __name__ == '__main__':
    unittest.main()
