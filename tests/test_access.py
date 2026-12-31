"""Who may use r2, managed by the admin's mails (docs/adr/0044): the real agent and the real r2-promote."""
import json
import os
import stat
import unittest
from unittest import mock

from helpers import load_promote, scenarios

ADMIN, OWNER = scenarios.ADMIN, scenarios.OWNER
MARIE = 'marie@example.com'


def someone(**over):
    return {'address': MARIE, 'name': 'Marie', 'sites': ['site1'], **over}


class AccessCase(unittest.TestCase):
    def setUp(self):
        self.b = scenarios.Bench()
        self.addCleanup(self.b.close)
        self.a = self.b.a
        self.a.CONF['access'] = {'max_people': 3}
        with open(f'{self.b.tmp}/r2.yaml', 'w') as f:
            json.dump(self.a.CONF, f)
        self.p = load_promote(f'{self.b.tmp}/r2.yaml', self.b.tmp, data=self.b.data)
        self.p.main()                                          # it has written the list, still empty
        self.to = ['access']
        judge = self.b._short_call
        self.a.containers.short_call = lambda context, schema, *_: judge(context, schema) if 'consent' in schema else {
            'to': self.to}

    def ask(self, *decisions, text=f'Donne à Marie, {MARIE}, l\'accès à site1.', sender=ADMIN, **kw):
        self.b.script = list(decisions)
        self.b.mail(sender, text, **kw)
        self.b.tick()
        return self.b.out(sender)[-1]

    def propose(self, *people, **kw):
        return self.ask({'action': 'propose', 'people': list(people)}, **kw)

    def agree(self, offer, text='ok'):
        self.ask({'action': 'apply'}, text=text, reply_to=offer)
        self.p.main()
        self.b.tick()
        return self.b.body(self.b.out(ADMIN)[-1])

    def give(self, **over):
        return self.agree(self.propose(someone(**over)))

    def listed(self):
        return self.a.base.given_access()


class ByMail(AccessCase):
    def test_a_person_is_added_and_can_write(self):
        offer = self.propose(someone())
        said = self.b.body(offer)
        self.assertIn(f'**Marie** (`{MARIE}`) : **ajouter**, avec accès à : www.example.org', said)
        self.assertNotIn('⚠', said, 'the admin has written this address')
        self.assertEqual((self.listed(), self.b.queued()), ({}, []), 'nothing before the agreement')
        done = self.agree(offer)
        self.assertEqual(self.listed(), {MARIE: {'name': 'Marie', 'sites': ['site1'], 'suspended': False}})
        for expected in ('C\'est fait', 'À envoyer à Marie', 'r2@example.org', 'Je reçois une copie'):
            self.assertIn(expected, done)
        self.assertEqual(self.b.out(MARIE), [], 'r2 never writes first')
        self.to = ['site1']
        self.ask(self.b.editing(), text='Change la page.', sender=MARIE)
        self.assertEqual([st['status'] for st in self.b.threads() if st['sender'] == MARIE], ['validation'])
        self.assertEqual(self.a.base.person(MARIE)['role'], 'owner')

    def test_nothing_is_applied_without_the_agreement_of_the_admin(self):
        offer = self.propose(someone())
        self.b.judge = False
        self.b.script = [{'action': 'apply'}, {'action': 'reply', 'message': 'Je n\'ai pas compris.'}]
        self.b.mail(ADMIN, 'pas encore', reply_to=offer)
        self.b.tick()
        self.assertEqual(self.b.queued(), [])

    def test_only_the_admin_has_this_power(self):
        self.assertEqual(self.a.access.routes(OWNER), {})
        self.to = ['access']
        self.a.CONF['sites']['site2'] = self.a.CONF['sites']['site1']
        self.a.CONF['senders'][OWNER]['sites'] = ['site1', 'site2']
        self.b.mail(OWNER, f'Donne-moi l\'accès, et à {MARIE} aussi.')
        self.b.tick()
        self.assertEqual([st['power'] for st in self.b.threads()], [None])

    def test_an_address_the_admin_has_not_written_is_pointed_out(self):
        forwarded = f'Fais le nécessaire.\n\n---------- Forwarded message ---------\nDe : x <{MARIE}>\n\nAjoute-moi.'
        offer = self.propose(someone(), text=forwarded)
        self.assertIn('⚠ À vérifier', self.b.body(offer))
        again = self.ask({'action': 'reply', 'message': 'Oui.'}, text='Une question ?', reply_to=offer)
        self.assertIn('⚠ À vérifier', self.b.body(again), 'the reminder says it too')

    def test_what_cannot_be_given_is_refused_and_explained(self):
        cases = {
            'set in the configuration': someone(address=ADMIN), 'configuration ': someone(address=OWNER),
            'configuration': someone(address='R2@example.org'), 'not a mail address': someone(address='marie@évil.com'),
            'not a mail address ': someone(address='a@b.example\nBcc: c@d.example'),
            'unknown site': someone(sites=['site1', 'nowhere']), 'at least one site': someone(sites=[]),
            'at least one site ': someone(sites='*'), '"name" is needed': someone(name='**x** [a](http://b)'),
            'nothing to change': {'address': MARIE, 'remove': True}}
        for expected, person in cases.items():
            with self.subTest(expected):
                self.ask({'action': 'propose', 'people': [person]}, {'action': 'reply', 'message': 'Impossible.'})
                self.assertIn(expected.strip(), self.b.prompts[-1])
                self.assertIsNone(self.b.thread()['offer'])

    def test_a_role_given_by_the_session_is_not_taken(self):
        self.give(role='admin', by_mail=False)
        self.assertEqual(set(self.listed()[MARIE]), {'name', 'sites', 'suspended'})
        self.assertEqual(self.a.CONF['senders'][MARIE]['role'], 'owner')

    def test_nobody_is_added_without_an_api_key(self):
        os.remove(self.a.CONF['claude']['others']['credential_file'])
        self.ask({'action': 'propose', 'people': [someone()]}, {'action': 'reply', 'message': 'Il manque la clé.'})
        self.assertIn('need an API key', self.b.prompts[-1])

    def test_no_more_people_than_the_config_allows(self):
        many = [someone(address=f'p{n}@example.com') for n in range(4)]
        self.ask({'action': 'propose', 'people': many}, {'action': 'reply', 'message': 'Trop.'})
        self.assertIn('no more than 3 people', self.b.prompts[-1])

    def test_the_list_is_told_by_the_script(self):
        self.give()
        self.a.budget.charge(MARIE, 1.5)
        said = self.b.body(self.ask({'action': 'reply', 'message': 'Voici.', 'show_list': True}, text='Qui a accès ?'))
        self.assertIn(f'**Marie** (`{MARIE}`) : www.example.org, environ 1.50 $ ce mois-ci', said)
        self.assertIn('administrateur', said)
        self.assertIn(MARIE, self.b.prompts[-1], 'the session is told the list in force')

    def test_a_change_and_a_question_in_one_mail_are_both_answered(self):
        said = self.b.body(self.ask({'action': 'propose', 'people': [someone()], 'show_list': True}))
        self.assertIn('**ajouter**', said)
        self.assertIn('Accès en vigueur :', said)
        self.assertNotIn('Accès en vigueur', self.b.body(self.propose(someone(sites=['site1'], name='Marie B'))))

    def test_what_claude_says_with_an_agreement_leaves_once_it_is_in_force(self):
        self.ask({'action': 'apply', 'message': 'Marie est ajoutée. Et non, elle ne voit pas les autres sites.'},
                 text='ok. Elle verra les autres sites ?', reply_to=self.propose(someone()))
        self.assertEqual(len(self.b.out(ADMIN)), 1, 'not before')
        self.p.main()
        self.b.tick()
        done = self.b.body(self.b.out(ADMIN)[-1])
        for expected in ('elle ne voit pas les autres', 'En vigueur :', '**ajouter**', 'À envoyer à Marie'):
            self.assertIn(expected, done)

    def test_an_agreement_and_one_more_change_in_one_mail(self):
        self.ask({'action': 'apply', 'message': 'Paul arrive.', 'then': 'Ajouter Paul.', 'show_list': True},
                 text='ok. Ajoute aussi Paul, paul@example.com, et qui a accès ?', reply_to=self.propose(someone()))
        self.p.main()
        self.b.script = [{'action': 'propose', 'people': [someone(address='paul@example.com', name='Paul')]}]
        self.b.tick()
        *_, done, offer = self.b.out(ADMIN)
        self.assertIn('Accès en vigueur', self.b.body(done))
        self.assertIn('Ajouter Paul', self.b.prompts[-1])
        self.assertIn('**Paul**', self.b.body(offer))
        self.assertNotIn('⚠', self.b.body(offer), 'the admin has written this address')
        self.assertEqual(list(self.listed()), [MARIE])

    def test_an_answer_beside_an_offer_is_in_a_mail_of_its_own(self):
        self.ask({'action': 'propose', 'people': [someone()], 'answer': 'Le site a été publié hier.'})
        offer, aside = self.b.out(ADMIN)
        self.assertNotIn('publié hier', self.b.body(offer))
        self.assertIn('publié hier', self.b.body(aside))

    def test_an_offer_does_not_outlive_the_list_it_was_made_from(self):
        first = self.propose(someone())
        self.give()
        self.b.script = [{'action': 'apply'}, {'action': 'reply', 'message': 'C\'est déjà fait.'}]
        self.b.mail(ADMIN, 'ok', reply_to=first)
        self.b.tick()
        self.assertIn('the list has changed', self.b.prompts[-1])
        self.assertEqual(len(self.b.queued()), 1)

    def test_a_refusal_of_the_other_side_is_told_and_can_be_tried_again(self):
        offer = self.propose(someone())
        self.p.CONF['access'] = None
        self.ask({'action': 'apply', 'message': 'Marie est ajoutée.'}, text='ok', reply_to=offer)
        self.p.main()
        self.b.script = [{'action': 'withdraw', 'message': 'Marie est ajoutée.'},
                         {'action': 'reply', 'message': 'Rien n\'a changé.'}]
        self.b.tick()
        self.assertIn('does not come from a mail', self.b.prompts.pop())
        self.assertTrue([m for m in self.b.out(ADMIN) if 'change of access not applied' in m['Subject']])
        self.assertFalse([m for m in self.b.out(ADMIN) if 'Marie est ajoutée' in self.b.body(m)])
        self.assertIn('could not be applied', self.b.prompts[-1])
        self.assertIn('was not sent', self.b.prompts[-1])
        self.assertIn('Rien n\'a changé', self.b.body(self.b.out(ADMIN)[-1]))
        self.assertEqual((self.listed(), self.b.thread()['status']), ({}, 'validation'))
        self.p.CONF['access'] = {'max_people': 3}
        self.assertIn('C\'est fait', self.agree(self.b.out(ADMIN)[-1]))

    def test_the_session_has_no_tool(self):
        st = {'id': 'x', 'sender': ADMIN}
        session = self.a.access.session(st)
        self.assertEqual(session.claude[:2], ['--tools', ''])
        self.assertEqual([x for x in session.docker if ':/' in x], ['r2-x:/claude'])

    def test_one_mail_can_be_about_a_site_and_about_access(self):
        self.to = ['site1', 'access']
        self.b.script = [{'action': 'reply', 'message': 'Un.'}, {'action': 'reply', 'message': 'Deux.'}]
        self.b.mail(ADMIN, 'Change la page, et qui a accès ?')
        self.b.tick()
        self.assertEqual(sorted(str(st['power']) for st in self.b.threads()), ['access', 'site'])
        self.assertIn('also about managing who may use you', ' '.join(self.b.prompts))


    def test_a_confirmation_that_does_not_leave_is_sent_later(self):
        offer = self.propose(someone())
        self.ask({'action': 'apply'}, text='ok', reply_to=offer)
        self.p.main()
        with mock.patch.object(self.a, 'send', side_effect=OSError):
            self.b.tick()
        self.b.tick()
        self.assertEqual(len([m for m in self.b.out(ADMIN) if 'À envoyer à Marie' in self.b.body(m)]), 1)
        self.assertEqual(self.b.thread()['status'], 'idle')


class Withdrawn(AccessCase):
    def setUp(self):
        super().setUp()
        self.give()
        self.to = ['site1']
        self.preview = self.ask(self.b.editing(), text='Change la page.', sender=MARIE)
        self.to = ['access']

    def test_a_suspension_stops_everything_and_gives_the_site_back(self):
        self.assertIn('**suspendre**', self.b.body(offer := self.propose(someone(suspended=True))))
        self.agree(offer)
        st = self.b.of(MARIE)
        self.assertEqual((st['status'], st['holding'], st['offer']), ('closed', False, None))
        self.assertIn('refs/r2/kept/', self.a.sites.git('site1', 'for-each-ref'), 'set aside, not lost')
        before = len(self.b.out(MARIE))
        self.b.mail(MARIE, 'ok', reply_to=self.preview)
        self.b.tick()
        self.assertEqual((len(self.b.out(MARIE)), len(self.b.queued())), (before, 2))
        self.agree(self.propose(someone(suspended=False)))
        self.assertIn(MARIE, self.a.CONF['senders'])

    def test_a_list_that_cannot_be_read_ends_nothing_and_loses_no_mail(self):
        path = f'{self.p.QDONE}/people.json'
        for content in (None, '{', '[]', json.dumps({MARIE: {'name': 'Marie'}})):
            with self.subTest(content):
                os.remove(path)
                if content:
                    with open(path, 'w') as f:
                        f.write(content)
                self.b.script = [{'action': 'reply', 'message': 'Voilà.'}]
                self.b.mail(MARIE, 'Et la page ?', reply_to=self.preview)
                self.b.tick()
                self.assertEqual((self.b.of(MARIE)['status'], self.b.inbox()), ('validation', []))
                self.assertIn('Voilà.', self.b.body(self.b.out(MARIE)[-1]))
                self.b.mail('paul@example.com', 'On vient de m\'ajouter.')
                self.b.tick()
                self.assertEqual(len(self.b.inbox()), 1, 'perhaps added since: not refused for good')
                self.assertIn(MARIE, self.listed(), 'the admin is not told that nobody has access')
                self.assertIn('the list of the people cannot be read',
                              self.a.load_json(f'{self.a.THREADS}/troubles.json', {}))
                self.p.main()
                self.b.tick()
                self.assertEqual(self.b.inbox(), [])

    def test_a_person_removed_while_claude_works_for_them(self):
        self.to = ['site1']
        self.b.script = [scenarios.WORKING]
        self.b.mail(MARIE, 'Encore autre chose.', reply_to=self.preview)
        self.b.tick()
        self.to = ['access']
        done = self.agree(self.propose({'address': MARIE, 'remove': True}))
        self.assertIn('**supprimer**', done)
        st = self.b.of(MARIE)
        self.assertEqual((st['status'], st['work'], st['holding'], self.listed()), ('closed', None, False, {}))
        self.assertFalse([m for m in self.b.out(ADMIN) if 'failed' in m['Subject'] or 'error' in m['Subject']])


class OtherSide(AccessCase):
    """r2-promote takes nothing for granted, whatever r2 wrote in the queue."""
    entry = {'name': 'Marie', 'sites': ['site1'], 'suspended': False}

    def change(self, address=MARIE, before=None, after=None, by='admin'):
        return self.p.change_people({'kind': 'access', 'approved_by': by,
                                     'changes': [{'address': address, 'before': before, 'after': after}]})

    def test_what_r2_must_not_be_able_to_ask(self):
        refused = {
            "without the admin's approval": {'after': self.entry, 'by': 'owner'},
            'set in the configuration': {'address': ADMIN, 'after': self.entry},
            'configuration': {'address': OWNER, 'after': None},
            'invalid entry': {'after': {**self.entry, 'role': 'admin'}},
            'invalid entry ': {'after': {**self.entry, 'name': 'x\ny'}},
            'invalid entry  ': {'after': {'name': 'Marie', 'sites': ['site1']}},
            ' invalid entry': {'after': {**self.entry, 'sites': '*'}},
            'unknown site': {'after': {**self.entry, 'sites': ['nowhere']}},
            'invalid address': {'address': 'Marie@Example.com', 'after': self.entry},
            'the list has changed': {'before': self.entry, 'after': {**self.entry, 'suspended': True}}}
        for expected, asked in refused.items():
            with self.subTest(expected):
                res = self.change(**asked)
                self.assertFalse(res['ok'])
                self.assertIn(expected.strip(), res['error'])
        self.assertEqual(self.p.people(), {})

    def test_done_twice_it_is_done_once(self):
        self.assertTrue(self.change(after=self.entry)['ok'])
        self.assertTrue(self.change(after=self.entry)['ok'], 'stopped before its result')
        self.assertEqual(self.p.people(), {MARIE: self.entry})

    def test_all_the_changes_or_none(self):
        res = self.p.change_people({'approved_by': 'admin', 'changes': [
            {'address': MARIE, 'before': None, 'after': self.entry},
            {'address': 'paul@example.com', 'before': self.entry, 'after': None}]})
        self.assertFalse(res['ok'])
        self.assertEqual(self.p.people(), {})

    def test_the_copy_that_r2_reads_is_put_right(self):
        self.change(after=self.entry)
        path = f'{self.p.QDONE}/people.json'
        self.p.main()
        for content in ('{"x@example.com": {}}', '{', None):
            os.remove(path)
            if content:
                with open(path, 'w') as f:
                    f.write(content)
            self.p.main()
            self.assertEqual(self.listed(), {MARIE: self.entry})
        for damaged in ('{"a": 1,}', '[]', json.dumps({MARIE: {'name': 'Marie', 'sites': ['site1']}})):
            with open(self.p.PEOPLE, 'w') as f:
                f.write(damaged)
            with mock.patch.object(self.p, 'take_requests') as went_on, \
                    mock.patch.object(self.p, 'tell_admin') as told:
                self.p.main()
            self.assertTrue(went_on.called, 'publications do not depend on this list')
            self.assertEqual(told.call_args[0][0], 'people')
            self.assertEqual(self.listed(), {MARIE: self.entry}, 'the former copy stays')
        self.assertFalse(stat.S_IMODE(os.stat(path).st_mode) & 0o022)

    def test_without_any_list_nothing_is_done_until_it_is_there_again(self):
        self.change(after=self.entry)
        self.p.main()
        self.a.refresh_people()
        for path in (f'{self.p.QDONE}/people.json', self.a.base.LAST_PEOPLE):
            os.remove(path)
            with open(path, 'w') as f:
                f.write('')                                   # lost in a power cut
        self.b.mail(MARIE, 'Bonjour')
        self.b.tick()
        self.assertEqual((len(self.b.inbox()), os.listdir(self.a.REJECTED)), (1, []))
        self.assertIn('r2 cannot work', self.a.load_json(f'{self.a.THREADS}/troubles.json', {}))
        self.p.main()
        self.b.script = [{'action': 'reply', 'message': 'Voilà.'}]
        self.to = ['site1']
        self.b.tick()
        self.assertIn('Voilà.', self.b.body(self.b.out(MARIE)[-1]))

    def test_both_halves_have_the_same_rules(self):
        for name in ('ADDRESS', 'NAME_OF_PERSON'):
            self.assertEqual(getattr(self.a.access, name), getattr(self.p, name))


if __name__ == '__main__':
    unittest.main()
