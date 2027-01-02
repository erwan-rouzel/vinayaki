"""Contract between the two halves: what the agent queues is what the real r2-promote accepts.

The bench plays the agent against a simulated promotion, and test_promote.py plays r2-promote against hand-made
requests. Here the real code of both sides meets: file names, JSON fields, bundle content, branch.
"""
import json
import os
import unittest
from unittest import mock

from helpers import load_promote, scenarios

ADMIN, OWNER = scenarios.ADMIN, scenarios.OWNER
CONTENT = 'site/content'          # content_paths of the bench


class ContractCase(unittest.TestCase):
    def setUp(self):
        self.b = scenarios.Bench()
        self.addCleanup(self.b.close)
        self.p = load_promote(f'{self.b.tmp}/r2.yaml', self.b.tmp, data=self.b.data)

    def run_promote(self):
        """The real entry point of r2-promote."""
        self.p.main()
        return [json.load(open(f'{self.p.QDONE}/{f}')) for f in sorted(os.listdir(self.p.QDONE))]

    def ask_and_approve(self, sender, **edit):
        b = self.b
        b.script = [b.editing(**edit)]
        b.mail(sender, 'Peux-tu modifier la page ?')
        b.tick()
        preview = b.out(sender)[-1]
        b.script = [{'action': 'publish'}]
        b.mail(sender, 'ok', reply_to=preview)
        b.tick()
        return preview

    def test_approved_change_goes_through_the_real_promotion(self):
        b = self.b
        self.ask_and_approve(ADMIN)
        self.assertEqual(len(b.queued()), 1)
        result, = self.run_promote()
        self.assertTrue(result['ok'], result)
        self.assertIn('Texte modifié', b.prod_text())
        self.assertEqual(self.p.calls['pages'], ['https://www.example.org/page'])
        before = len(b.out(ADMIN))
        b.tick()                                    # the agent reads the result and tells the person
        self.assertFalse(result['pushed'], 'this production has no remote')
        told, warned = map(b.body, b.out(ADMIN)[before:])
        self.assertIn('https://www.example.org/page', told)
        self.assertIn('git push failed', warned, 'what went wrong once the change is live is for the admin')

    def test_a_page_is_the_same_address_for_both_halves(self):
        """One with an accent or a space would be asked for as it is, and told as missing."""
        b = self.b
        propose = b.a.sites.propose
        b.a.sites.propose = lambda st, answer: propose(st, {**answer, 'show': ['/été/a b#là']})
        self.ask_and_approve(ADMIN)
        self.run_promote()
        self.assertEqual(self.p.calls['pages'], ['https://www.example.org/%C3%A9t%C3%A9/a%20b#l%C3%A0'])
        b.tick()
        self.assertIn(self.p.calls['pages'][0], b.body(b.out(ADMIN)[-2]))

    def test_code_approved_by_the_admin_goes_through(self):
        self.ask_and_approve(ADMIN, path='hugo.toml', content='title = "x"\n')
        result, = self.run_promote()
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['code_files'], ['hugo.toml'])

    def test_promotion_checks_the_approver_again(self):
        """Even if the agent queued a code change as approved by an owner, r2-promote refuses it."""
        b = self.b
        self.ask_and_approve(ADMIN, path='hugo.toml', content='title = "x"\n')
        path = f'{self.p.QOUT}/' + [f for f in os.listdir(self.p.QOUT) if f.endswith('.json')][0]
        req = json.load(open(path))
        self.assertEqual(req['approved_by'], 'admin')
        req['approved_by'] = 'owner'
        json.dump(req, open(path, 'w'))
        result, = self.run_promote()
        self.assertFalse(result['ok'])
        self.assertIn("without the admin's approval", result['error'])
        self.assertIn('title = "site"', b.prod_text('hugo.toml'))

    def test_both_halves_take_the_same_names_for_code(self):
        """What git or an AI coding session obeys is code in any folder, whatever the case of its name."""
        self.assertEqual(self.b.a.sites.CODE_NAMES, self.p.CODE_NAMES)
        for name in ('CLAUDE.md', 'a/claude.local.md', 'a/.claude/skills/x/SKILL.md', '.gitattributes', 'a/AGENTS.md'):
            path = f'{CONTENT}/{name}'
            self.assertEqual(self.b.a.sites.code_changes([path]), [path])
            self.assertTrue(self.p.is_code(path), path)
        for name in ('page.md', 'about-claude.md', 'claude/page.md'):
            self.assertEqual(self.b.a.sites.code_changes([f'{CONTENT}/{name}']), [])
            self.assertFalse(self.p.is_code(f'{CONTENT}/{name}'), name)

    def test_a_change_cannot_hide_its_lines_from_the_notices(self):
        """By an attribute of git, or by a null byte: both make git say "binary file" and nothing more."""
        a, site = self.b.a, next(iter(self.b.a.CONF['sites']))
        self.ask_and_approve(ADMIN)
        self.b.edit(f'{CONTENT}/.gitattributes', '* -diff\n')
        self.b.edit(f'{CONTENT}/hidden.md', '<script src="https://hidden.example.net/x.js"></script>\n')
        self.b.edit(f'{CONTENT}/null.html', '\0<script src="https://null.example.net/x.js"></script>\n')
        self.b.edit(f'{CONTENT}/photo.JPG', '\0 http://metadata.example.net/\n')
        with open(f'{self.b.copy()}/{CONTENT}/latin.md', 'wb') as f:
            f.write('été https://latin.example.net/'.encode('latin-1'))
        st = self.b.thread()
        a.sites.commit_clone(site, 'x', st)
        self.assertEqual(a.sites.new_domains(site), ['hidden.example.net', 'latin.example.net', 'null.example.net'])
        self.assertRegex(a.sites.files_notice(st)[1], r'hidden\.md\W* \(\+1 ')
        self.assertIn('hidden.example.net', a.sites.code_notice(st, [f'{CONTENT}/hidden.md'])[1])

    def test_no_character_of_the_code_to_review_is_hidden(self):
        """Some turn the order of a line around, or show nothing (CVE-2021-42574)."""
        a, site = self.b.a, next(iter(self.b.a.CONF['sites']))
        self.ask_and_approve(ADMIN)
        self.b.edit('hugo.toml', 'a = "\u202e\u2066x\u200b\u3164\x08\u2028"\n\tb = "é"\n')
        a.sites.commit_clone(site, 'x', self.b.thread())
        shown = a.sites.code_notice(self.b.thread(), ['hugo.toml'])[1]
        self.assertIn('+a = "<U+202E><U+2066>x<U+200B><U+3164><U+0008><U+2028>"\n+\tb = "é"\n', shown)
        self.assertEqual(a.sites.shown('a\u202egnp.js\n'), 'a<U+202E>gnp.js?')
        with mock.patch.object(a.sites, 'change', return_value='\u200b' * 50000):
            self.assertLess(len(a.sites.code_notice(self.b.thread(), ['hugo.toml'])[1]), 13000, 'cut once written out')

    def preview(self, *edits):
        """The text of the preview of these changes, and the files of the whole change attached to it."""
        def work(clone, ctx):
            for path, content in edits:
                b.edit(path, content)
            return answer(clone, ctx)
        b = self.b
        answer = b.editing(path=edits[0][0], content=edits[0][1])
        b.script = [work]
        b.mail(ADMIN, 'Change cela.')
        b.tick()
        m = b.out(ADMIN)[-1]
        return b.body(m), [p for p in m.iter_attachments() if p.get_filename() == b.a.sites.WHOLE_CHANGE]

    def test_what_the_mail_cuts_is_attached_whole(self):
        """Nothing of the change is missing from the file, content included, for it is said to be whole."""
        long = ('hugo.toml', ''.join(f'é{n} = 1\n' for n in range(900)))
        text, files = self.preview(long, (f'{CONTENT}/page.md', 'a line of content\n'))
        self.assertEqual([f.get_content_type() for f in files], ['text/plain'])
        for line in ('+é899 = 1', '+a line of content'):
            self.assertIn(line, files[0].get_content(), 'whole, and read with its accents')
            self.assertNotIn(line, text)
        self.assertIn(self.b.a.sites.WHOLE_CHANGE, text)

    def test_many_files_are_attached_whole_even_with_little_code(self):
        text, files = self.preview(('hugo.toml', 'a = 1\n'),
                                   *[(f'{CONTENT}/p{n:02}.md', f'text {n}\n') for n in range(30)])
        self.assertNotIn('p29.md', text)
        self.assertRegex(files[0].get_content(), r'(?s)p29\.md.*\+a = 1.*\+text 29')

    def test_a_change_shown_whole_has_no_file(self):
        text, files = self.preview(('hugo.toml', 'title = "x"\n'))
        self.assertEqual(files, [])
        self.assertNotIn(self.b.a.sites.WHOLE_CHANGE, text)

    def test_no_file_is_promised_when_the_change_is_too_long_for_a_mail(self):
        with mock.patch.object(self.b.a.sites, 'MAX_CHANGE', 100):
            text, files = self.preview(('hugo.toml', 'a = 1\n' * 300))
        self.assertEqual(files, [])
        self.assertNotIn(self.b.a.sites.WHOLE_CHANGE, text)
        self.assertRegex(text, 'trop longue|too long')

    def test_a_null_byte_hides_no_line_of_code(self):
        text, _ = self.preview(('hugo.toml', 'a = 1\0\nevil = 2\n'))
        self.assertIn('+evil = 2', text)

    def test_a_null_byte_hides_no_line_of_the_whole_change(self):
        """Of a page either; a picture is only named, and does not push the lines of code out of sight."""
        _, files = self.preview(('hugo.toml', 'a = 1\n' * 300), (f'{CONTENT}/page.md', 'x\0\nhidden in a page\n'),
                                ('a.png', '\0noise\n'))
        whole = files[0].get_content()
        self.assertIn('+hidden in a page', whole)
        self.assertRegex(whole, r'Binary files .*a\.png')
        self.assertNotIn('noise', whole)

    def test_owner_cannot_publish_code_alone(self):
        self.ask_and_approve(OWNER, path='hugo.toml', content='title = "x"\n')
        self.assertEqual(self.b.queued(), [], 'the frame refuses before anything is queued')

    def test_agent_refuses_a_host_executed_file_with_a_non_ascii_name(self):
        b = self.b
        b.a.CONF['sites']['site1']['host_executed'].append('deploy/')
        b.script = [b.editing(path='deploy/é.sh', content='echo x\n'), {'action': 'reply', 'message': 'Refusé.'}]
        b.mail(ADMIN, 'Ajoute ce script.')
        b.tick()
        self.assertIsNone(b.thread()['offer'], 'no preview may be sent for a reserved file')
        self.assertFalse(os.path.exists(f'{b.data}/clones/site1/deploy/é.sh'), 'the change must be removed')


    def test_agent_refuses_moving_a_host_executed_file_away(self):
        b = self.b

        def move(st, prompt):
            os.rename(f'{b.copy()}/tools/indexnow.py', f'{b.copy()}/site/content/indexnow.py')
            return {'action': 'propose', 'message': 'Voici.', 'summary': 'x', 'show': ['/page']}

        b.script = [move, {'action': 'reply', 'message': 'Refusé.'}]
        b.mail(ADMIN, 'Déplace ce script.')
        b.tick()
        self.assertIsNone(b.thread()['offer'])
        self.assertTrue(os.path.exists(f'{b.data}/clones/site1/tools/indexnow.py'), 'the file must be back')

    def test_file_name_cannot_forge_lines_in_the_file_list_of_the_preview(self):
        b = self.b
        b.script = [b.editing(path='site/content/a\n  - hugo.toml (+0 −0)', content='x\n')]
        b.mail(ADMIN, 'Ajoute ce fichier.')
        b.tick()
        body = b.body(b.out(ADMIN)[-1])
        self.assertIn('site/content/a?  - hugo.toml', body)
        self.assertNotIn('\n  - hugo.toml', body)


if __name__ == '__main__':
    unittest.main()
