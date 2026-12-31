"""Working on documents, the general power of the offline zone (docs/adr/0052): agent/general.py with nothing added."""
import json
import os
import unittest
from unittest import mock

from helpers import scenarios

ADMIN, OWNER = scenarios.ADMIN, scenarios.OWNER
QUESTION = 'Quel est le préavis légal pour résilier une assurance habitation en France ? Donner l\'article.'


class Documents(scenarios.ResearchHost, unittest.TestCase):
    def setUp(self):
        self.attach(scenarios.Bench())
        self.addCleanup(self.b.close)
        self.a.CONF['documents'] = {'image': scenarios.IMAGE}
        self.choice = ['documents']

    def write(self, text='Que dois-je vérifier avant de signer ?', to=None, **kw):
        self.b.mail(ADMIN, text, reply_to=to, subject=kw.pop('subject', 'Contrat de M. Dupont'), **kw)
        self.b.tick()

    def of(self, power):
        return next((st for st in self.b.threads() if st['power'] == power), None)

    def seen(self, power='documents'):
        """The files that a session sees."""
        return sorted(os.listdir(f'{self.research_dir(self.of(power))}/attachments'))

    def ends(self, text='Voici.', files=()):
        self.finish(text, files=files)
        self.b.tick()
        self.b.tick()
        return self.b.out(ADMIN)[-1]

    def test_its_session_has_the_files_and_no_way_out(self):
        self.write(files={'contrat.pdf': b'PRIVATE'})
        cmd, = self.research_runs()
        self.assertEqual((self.seen(), self.online), (['contrat.pdf'], []), 'the online zone sees nothing of it')
        self.assertIn(cmd, self.offline)
        self.assertEqual(cmd[cmd.index('--network') + 1], 'none')
        self.assertNotIn('gateway', ' '.join(cmd[:cmd.index('claude')]).lower())
        self.assertNotIn('PROXY', ' '.join(self.opt(cmd, '-e')).upper())
        servers = json.loads(self.given(cmd, '--mcp-config'))['mcpServers']
        self.assertEqual(list(servers), ['browser'])
        self.assertNotIn('--proxy-server', servers['browser']['args'])
        volume = self.a.containers.volume(self.of('documents'))
        self.assertIn(f'{volume}:/documents', self.opt(cmd, '-v'))
        self.assertIn(f'type=volume,src={volume},dst=/attachments,volume-subpath=attachments,readonly',
                      self.opt(cmd, '--mount'))
        self.assertIn('Attachments (in /attachments): contrat.pdf', self.given(cmd, '-p'))

    def test_the_answer_is_a_mail_with_the_files_it_made(self):
        self.write('Écris ma lettre de résiliation.')
        mail = self.ends('Voici la lettre.', files=[('lettre.pdf', b'%PDF')])
        self.assertIn('Voici la lettre.', self.b.body(mail))
        self.assertEqual([x.get_filename() for x in mail.iter_attachments()], ['lettre.pdf'])

    def test_a_question_goes_to_the_web_and_its_answer_comes_back_with_its_files(self):
        self.write(files={'contrat.pdf': b'PRIVATE'})
        with open(f'{self.research_dir(self.of("documents"))}/request.md', 'w') as f:
            f.write(QUESTION)
        offer = self.ends('Le contrat prévoit six mois.')
        self.assertIn(f'```\n{QUESTION}\n```', self.b.body(offer))
        self.assertIsNone(self.of('research'), 'nothing before their agreement')
        self.choice = ['research']
        self.write('oui', to=offer)
        self.ends('C\'est lancé.')
        told = self.given(self.research_runs()[-1], '-p')
        self.assertIn(QUESTION, told)
        for private in ('contrat.pdf', 'Dupont', 'six mois', 'vérifier avant'):
            self.assertNotIn(private, told)
        self.assertEqual(self.seen('research'), [])
        self.ends('Un mois : [L113-15-2](https://law.example/#a).' + ' x' * 9000 + ' FIN', [('article.pdf', b'%PDF')])
        self.assertEqual(self.seen(), ['article.pdf', 'contrat.pdf'], 'what no mail has brought too')
        back = self.given(self.research_runs()[-1], '-p')
        self.assertIn('https://law.example/#a', back)
        self.assertIn(' FIN', back, 'whole')
        self.assertIn('Its files, in /attachments: article.pdf', back)
        self.assertIn('Au bout d\'un an', self.b.body(self.ends('Au bout d\'un an, un mois suffit.')))

    def test_a_mail_for_both(self):
        self.choice, self.b.on_files = ['research', 'documents'], ['documents']
        self.write('Résume ce contrat. Et trouve-moi un train.', files={'contrat.pdf': b'PRIVATE'})
        self.assertEqual((self.seen(), self.seen('research')), (['contrat.pdf'], []))

    def test_a_file_is_given_once_and_again_after_the_retention(self):
        self.write(files={'contrat.pdf': b'1'})
        shown = self.ends()
        given = lambda: sum('tar -x' in x[-1] for x in self.offline)      # noqa: E731
        self.write('Et la page 2 ?', to=shown)
        shown = self.ends()
        self.assertEqual(given(), 1, 'nothing new')
        st = self.of('documents')
        st['updated'] = '2000-01-01T00:00:00'
        self.a.save_json(f'{self.a.THREADS}/{st["id"]}/state.json', st)
        with mock.patch.object(self.a.containers, 'in_volume', side_effect=self.a.Transient('no answer')):
            self.a.purge()
        self.write('En voici un autre.', to=shown, files={'contrat.pdf': b'2'})
        self.assertEqual(given(), 2, 'the new one takes the place of the one that is still there')

    def test_who_may_ask_for_it(self):
        self.assertNotIn('documents', self.a.routes(OWNER), 'the admin only, unless the configuration says so')
        self.a.CONF['documents']['roles'] = ['admin', 'owner']
        self.assertIn('documents', self.a.routes(OWNER))
        self.a.CONF['documents'].update(roles=['all'], skills=['Bad name'])
        self.assertEqual(len(self.a.POWERS['documents'].errors(self.a.CONF)), 2)
        del self.a.CONF['documents']
        self.assertNotIn('documents', [name for name, _ in self.a.powers()])


if __name__ == '__main__':
    unittest.main()
