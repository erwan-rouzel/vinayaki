"""install/own_folder.py: rights given by root in a folder where another user can put links."""
import os
import subprocess
import tempfile
import unittest

from helpers import REPO

UID, GID = str(os.getuid()), str(os.getgid())


class OwnFolder(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = os.path.realpath(tmp.name)
        os.makedirs(f'{self.tmp}/real/out', mode=0o700)

    def own(self, path, owner=UID):
        cmd = [f'{REPO}/install/own_folder.py', '750', owner, GID, f'{self.tmp}/{path}']
        r = subprocess.run(cmd, capture_output=True)
        return r.returncode, os.stat(f'{self.tmp}/real/out').st_mode & 0o777

    def test_the_rights_are_set(self):
        self.assertEqual(self.own('real/out'), (0, 0o750))

    def test_no_link_is_followed_wherever_it_is(self):
        os.symlink('real', f'{self.tmp}/queue')
        os.symlink('out', f'{self.tmp}/real/link')
        for path in ('queue/out', 'real/link'):
            self.assertEqual(self.own(path), (1, 0o700), path)

    def test_the_folder_of_someone_else_is_left(self):
        self.assertEqual(self.own('real/out', owner='12345'), (1, 0o700))


if __name__ == '__main__':
    unittest.main()
