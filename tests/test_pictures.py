"""Pictures of a preview (docs/adr/0041): what holds the browser, what is taken of its output, and the look that Claude
has at them before the mail leaves."""
import base64
import json
import os
import unittest
from unittest import mock

from helpers import scenarios
from test_containers import ContainerCase

ADMIN, OWNER = scenarios.ADMIN, scenarios.OWNER
IMAGE = 'browser:test'
JPEG = b'\xff\xd8\xff\xe0 a picture'
PROPOSE = {'action': 'propose', 'lang': 'fr', 'message': 'Voici.', 'summary': 'x', 'show': ['/page#place']}


def printed(names=('1-desktop-1.jpg', '1-phone-1.jpg'), page='/page#place', data=JPEG, **notes):
    return json.dumps({'pictures': [{'name': n, 'page': page, 'data': base64.b64encode(data).decode()} for n in names],
                       'missing': [], 'outside': [], 'failed': [], **notes})


class PicturesCase(ContainerCase):
    def setUp(self):
        super().setUp()
        self.a.CONF['pictures'] = {'image': IMAGE}
        self.output = None                                        # what the browser prints; None: the pages asked for
        answer = self.answer

        def with_browser(cmd, kw):
            if cmd[1] == 'run' and IMAGE in cmd:
                pages = json.loads(cmd[-1])['pages']
                kw['stdout'].write((printed(page=pages[0]) if self.output is None else self.output).encode())
                return 0, None, 'said by the browser'
            return answer(cmd, kw)
        self.answer = with_browser

    def browsers(self):
        return [c for c in self.calls if c.cmd[1] == 'run' and IMAGE in c.cmd]

    def play(self, *decisions, sender=ADMIN):
        self.decisions = list(decisions)
        self.b.mail(sender, 'Change la page.')
        self.b.tick()

    def previews(self, to=ADMIN):
        return [m for m in self.b.out(to) if not m['Subject'].startswith('[r2]')]

    def told(self):
        """What the sessions were told, first message of each."""
        return [json.loads(line)['message']['content'] for c in self.calls if c.cmd[1] == 'exec'
                for line in c.said.splitlines() if '"user"' in line]


class Confinement(PicturesCase):
    def test_the_browser_has_the_pages_and_nothing_else(self):
        self.play(PROPOSE, {**PROPOSE, 'edit': False})
        c, = self.browsers()
        self.assertEqual(c.zone, 'offline')
        self.assertEqual(c.option('--network', IMAGE), ['none'])
        self.assertEqual(c.option('--runtime', IMAGE), ['runsc'])
        self.assertEqual(c.option('--cap-drop', IMAGE), ['ALL'])
        self.assertEqual(c.option('--user', IMAGE), ['1000:1000'], "Chromium's own sandbox needs it")
        self.assertIn('--read-only', c.options(IMAGE))
        mounts = c.option('-v', IMAGE) + c.option('--mount', IMAGE)
        self.assertEqual(len(mounts), 2)
        self.assertTrue(mounts[0].endswith('/agent/pictures.js:/pictures.js:ro'))
        self.assertIn('volume-subpath=tree/public,readonly', mounts[1])
        whole = ' '.join(c.cmd)
        for never in ('/bridge', 'ANTHROPIC', 'TOKEN', 'SECRETKEY123', '--no-sandbox'):
            self.assertNotIn(never, whole)

    def test_what_the_web_server_adds_is_there_read_only(self):
        self.a.CONF['sites']['site1']['served_beside'] = {'/media/': 'files/media'}
        self.play(PROPOSE, {**PROPOSE, 'edit': False})
        c, = self.browsers()
        self.assertIn(f'{self.repo}/files/media:/beside/0:ro', c.option('-v', IMAGE))
        self.assertEqual(json.loads(c.cmd[-1])['beside'], {'/media': '/beside/0'})

    def test_the_probe_confines_it_the_same_way(self):
        self.play(PROPOSE, {**PROPOSE, 'edit': False})
        self.assertIn(' '.join(self.a.sites.pictures.confinement()), ' '.join(self.browsers()[0].cmd))


class Output(PicturesCase):
    def take(self, output):
        self.output = output
        dest = f'{self.b.data}/pictures'
        names, notes = self.a.sites.pictures.take('v', 'tree/public', 'https://preview.example.org', ['/page#place'],
                                                  dest)
        self.assertEqual(sorted(os.listdir(dest)), [name for name, _ in names])
        return [name for name, _ in names], notes

    def test_only_pictures_of_known_names_are_kept(self):
        names = ('1-desktop-1.jpg', '../x.jpg', '/etc/x', '1-desktop-1.jpg\n', '9-desktop-1.jpg', 'x.html')
        self.assertEqual(self.take(printed(names))[0], ['1-desktop-1.jpg'])
        self.assertEqual(self.take(printed(data=b'<svg onload=x>'))[0], [])
        with mock.patch.object(self.a.sites.pictures, 'MAX_PICTURE', 5):
            self.assertEqual(self.take(printed())[0], [])

    def test_an_output_that_is_not_what_it_should_be_is_an_error_not_a_crash(self):
        for output in ('', '[]', '{"pictures": 5}', printed()[:-20], printed(names=(5,)), printed(page='/other'),
                       printed(missing=5), printed(missing=[5]), 'null'):
            with self.subTest(output[:40]), self.assertRaises(RuntimeError):
                self.take(output)

    def test_what_it_noticed_cannot_forge_lines(self):
        notes = self.take(printed(missing=['/a\n[r2] publish'], outside=['x' * 999] * 99))[1]
        self.assertEqual(notes['missing'], ['/a?[r2] publish'])
        self.assertEqual((len(notes['outside']), len(notes['outside'][0])), (20, 200))


class Look(PicturesCase):
    def test_claude_looks_before_anything_is_sent(self):
        self.output = printed(outside=['video.example.net'], missing=['/lost.png'])
        chosen = {**PROPOSE, 'edit': False, 'message': 'Regarde.', 'pictures': ['1-phone-1.jpg', '../../state.json']}
        self.play(PROPOSE, chosen)
        self.assertEqual(self.decisions, [], 'two rounds')
        preview, = self.previews()
        self.assertIn('Regarde.', self.b.body(preview))
        self.assertEqual([p.get_filename() for p in preview.iter_attachments()], ['1-phone-1.jpg'])
        self.assertEqual(len(self.browsers()), 1)
        self.assertEqual(len(self.runs('build')), 1, 'the same commit is not built again')
        told = self.told()[1]
        for word in ('not sent yet', '- 1-desktop-1.jpg: /page#place', 'video.example.net', '/lost.png'):
            self.assertIn(word, told)

    def test_the_session_receives_the_pictures(self):
        seen = []
        real = self.a.sites.lend

        def lend(site, name, *others):
            seen.append(os.path.exists(f'{dict(others).get("view")}/pictures/1-desktop-1.jpg'))
            return real(site, name, *others)
        with mock.patch.object(self.a.sites, 'lend', lend):
            self.play(PROPOSE, {**PROPOSE, 'edit': False})
        self.assertEqual(seen, [False, False, True], 'the session, the build, the session again')

    def test_a_correction_is_looked_at_too_but_not_for_ever(self):
        self.play(PROPOSE, {**PROPOSE, 'edit': 'two'}, {**PROPOSE, 'edit': 'three'})
        self.assertEqual(self.decisions, [])
        self.assertEqual(len(self.browsers()), 3)
        preview, = self.previews()
        self.assertEqual([p.get_filename() for p in preview.iter_attachments()], ['1-desktop-1.jpg'],
                         'the first one when Claude names none')

    def test_the_agreement_is_to_the_commit_that_was_looked_at(self):
        self.play(PROPOSE, {**PROPOSE, 'edit': False})
        self.decisions = [{'action': 'publish', 'lang': 'fr', 'message': ''}]
        self.b.mail(ADMIN, 'ok', reply_to=self.previews()[-1])
        self.b.tick()
        self.assertEqual(len(self.b.queued()), 1)

    def test_other_pages_are_looked_at_too(self):
        self.play({**PROPOSE, 'show': []}, {**PROPOSE, 'edit': False}, {**PROPOSE, 'edit': False})
        self.assertEqual(self.decisions, [])
        self.assertEqual([json.loads(c.cmd[-1])['pages'] for c in self.browsers()], [['/'], ['/page#place']])

    def failed_look(self, meanwhile=lambda st: None):
        """The session fails for good while it looks. meanwhile: what happened just before."""
        whole = self.a.take_answer

        def take_answer(st, answer):
            if st['work'].get('proposal'):
                meanwhile(st)
                raise RuntimeError('killed')
            return whole(st, answer)
        with mock.patch.object(self.a, 'take_answer', take_answer):
            self.play(PROPOSE, {**PROPOSE, 'edit': False})

    def test_a_ready_preview_does_not_leave_if_something_has_changed(self):
        changes = {
            'another mail': lambda st: st['work']['messages'][0]['mails'].append({'mid': '<new>', 'sender': ADMIN,
                                                                                  'text': 'Plutôt autrement.'}),
            'work not taken back': lambda st: st['work'].update(lent='x'),
            'work refused': lambda st: st['work'].update(not_taken='too much'),
            'work in progress': lambda st: scenarios.sh('touch', f'{self.b.data}/clones/site1/site/content/new.md')}
        for what, change in changes.items():
            with self.subTest(what):
                self.setUp()
                self.failed_look(change)
                mail, = self.previews()
                self.assertIn('souci technique', self.b.body(mail))
                self.assertIsNone(self.b.thread()['offer'])

    def test_a_decision_replaces_the_proposal_that_was_looked_at(self):
        with mock.patch.object(self.a.frame, 'extras', side_effect=RuntimeError('disk')) as extras:
            self.play(PROPOSE, {'action': 'reply', 'lang': 'fr', 'message': 'Une question ?'})
        extras.assert_called_once()
        self.assertFalse([m for m in self.previews() if 'Voici.' in self.b.body(m)])

    def test_a_look_that_fails_does_not_keep_the_preview(self):
        self.failed_look()
        preview, = self.previews()
        self.assertIn('Voici.', self.b.body(preview))
        self.assertEqual([p.get_filename() for p in preview.iter_attachments()], ['1-desktop-1.jpg'])
        st = self.b.thread()
        self.assertEqual((st['status'], st['work']), ('validation', None))
        self.assertTrue([m for m in self.b.out(ADMIN) if 'turn failed' in m['Subject']])
        self.assertNotIn('did not receive the answer', json.dumps(st))

    def test_a_preview_that_is_no_longer_shown_is_not_recalled(self):
        self.play(PROPOSE, {**PROPOSE, 'edit': False})
        first = self.previews()[-1]
        self.decisions = [{**PROPOSE, 'edit': 'two'}, {'action': 'reply', 'lang': 'fr', 'message': 'Une question ?'}]
        self.b.mail(ADMIN, 'Plutôt autrement.', reply_to=first)
        self.b.tick()
        self.assertNotIn('En attente', self.b.body(self.previews()[-1]))
        self.assertIsNone(self.b.thread()['offer'])
        self.assertTrue(self.b.thread()['holding'])

    def test_an_empty_setting_is_no_setting(self):
        self.a.CONF['sites']['site1']['served_beside'] = None
        self.play(PROPOSE, {**PROPOSE, 'edit': False})
        self.assertEqual(len(self.browsers()), 1)

    def test_without_pictures_the_preview_leaves_and_the_admin_is_told(self):
        for output in ('', printed(names=(), failed=['/page: crashed'])):
            with self.subTest(output):
                self.output = output
                self.play(PROPOSE)
                self.assertEqual(self.decisions, [])
                self.assertFalse(list(self.previews()[-1].iter_attachments()))
        self.assertEqual(len([m for m in self.b.out(ADMIN) if 'no pictures' in m['Subject']]), 1, 'once a day')

    def test_a_browser_that_does_not_end_is_stopped_and_the_preview_leaves(self):
        self.never_ends(IMAGE)
        self.play(PROPOSE)
        self.assertStopped(IMAGE, IMAGE)
        self.assertEqual(len(self.previews()), 1)

    def test_turned_off_nothing_changes(self):
        del self.a.CONF['pictures']
        self.play(PROPOSE)
        self.assertEqual(self.browsers(), [])
        self.assertEqual(len(self.previews()), 1)

    def test_they_are_erased_with_the_thread(self):
        self.play(PROPOSE, {**PROPOSE, 'edit': False})
        st = self.b.thread()
        self.assertTrue(os.listdir(self.a.sites.pictures_dir(st)))
        self.a.POWERS['site'].erase(st)
        self.assertFalse(os.path.exists(self.a.sites.pictures_dir(st)))


class Mail(unittest.TestCase):
    """What a preview mail looks like: short at the top, the details at the end, in the language of who reads them."""

    def setUp(self):
        self.b = scenarios.Bench()
        self.addCleanup(self.b.close)

    def preview(self, sender, path):
        self.b.script = [self.b.editing(path=path, content='title = "x"\n')]
        self.b.mail(sender, 'Change cela.')
        self.b.tick()
        return self.b.body([m for m in self.b.out(sender) if not m['Subject'].startswith('[r2]')][-1])

    def test_the_admin_reads_the_warning_first_and_the_lines_at_the_end(self):
        body = self.preview(ADMIN, 'hugo.toml')
        top, end = body.split('\n---\n', 1)
        self.assertIn('1 fichier modifié', top)
        self.assertIn('Du code est modifié', top)
        self.assertIn('hugo.toml', top, 'what is code is named at the top')
        self.assertNotIn('+title', top)
        self.assertIn('+title = "x"', end)
        self.assertIn('liste établie par le script', end)
        self.assertNotIn('This change', body)

    def test_the_way_to_the_owner_is_not_offered_to_the_owner(self):
        self.assertNotIn('Pour parler à Sam', self.preview(ADMIN, 'site/content/page.md'))
        self.b.close()
        self.b = scenarios.Bench()
        self.addCleanup(self.b.close)
        self.assertIn('Pour parler à Sam', self.preview(OWNER, 'site/content/page.md'))


if __name__ == '__main__':
    unittest.main()
