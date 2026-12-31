"""Several people: one site at a time, what each may spend, whose account of Claude, what is told of a mail that nothing
proves (docs/adr/0045, 0046)."""
import datetime
import os
import time
import unittest
from unittest import mock

from helpers import scenarios

ADMIN, OWNER, OTHER = scenarios.ADMIN, scenarios.OWNER, scenarios.OTHER
REPLY = {'action': 'reply', 'message': 'Fait.'}


class SharingCase(unittest.TestCase):
    def setUp(self):
        self.b = scenarios.Bench()
        self.addCleanup(self.b.close)
        self.a = self.b.a


class OneSite(SharingCase):
    def setUp(self):
        super().setUp()
        self.preview = scenarios.preview_to_ok(self.b, OWNER)
        self.b.mail(OTHER, 'Une autre demande.')
        self.b.tick()

    def waits(self, seconds):
        for name in self.b.inbox():
            os.utime(f'{self.a.INBOX}/{name}', (time.time() - seconds,) * 2)
        self.b.tick()

    def later(self, hours):
        """The former thread, as it will be in some hours."""
        st = self.b.of(OWNER)
        ago = lambda at: (datetime.datetime.fromisoformat(at) - datetime.timedelta(hours=hours)).isoformat()  # noqa: E731
        st['wanted']['since'] = ago(st['wanted']['since'])
        for x in st['messages']:
            x['at'] = ago(x['at'])
        self.a.save_thread(st)

    def test_nobody_is_told_of_a_short_wait(self):
        self.b.tick()
        self.assertEqual((self.b.out(OTHER), len(self.b.out(OWNER))), ([], 1))

    def test_both_are_told_once_and_not_of_each_other(self):
        self.waits(700)
        self.waits(1400)
        (waiting,), (_, asked) = self.b.out(OTHER), self.b.out(OWNER)
        self.assertIn('Une autre modification de https://www.example.org est en cours', self.b.body(waiting))
        self.assertIn('Sans réponse d\'ici 48 heures', self.b.body(asked))
        self.assertIn("En attente d'un accord", self.b.body(asked), 'an "ok" to this mail publishes')
        for mail in (waiting, asked):
            self.assertNotRegex(self.b.body(mail), 'owner@|other@|Owner|Other')

    def test_without_an_answer_the_site_goes_to_who_waits(self):
        self.waits(700)
        self.later(47)
        self.b.tick()
        self.assertEqual(len(self.b.inbox()), 1, 'not yet')
        self.later(2)
        self.b.script = [REPLY]
        self.b.tick()
        self.assertIn('mis ce travail de côté', self.b.body(self.b.out(OWNER)[-1]))
        self.assertIn('refs/r2/kept/', self.a.sites.git('site1', 'for-each-ref'))
        self.b.tick()
        self.assertIn('Fait.', self.b.body(self.b.out(OTHER)[-1]))

    def test_nothing_is_set_aside_once_nobody_waits(self):
        self.waits(700)
        os.remove(f'{self.a.INBOX}/{self.b.inbox()[0]}')
        self.later(60)
        self.b.tick()
        self.assertTrue(self.b.thread()['holding'])
        self.b.mail(OTHER, 'Encore une demande.')
        self.waits(700)
        self.assertEqual(len([m for m in self.b.out(OWNER) if 'besoin de modifier' in self.b.body(m)]), 2, 'asked anew')
        self.assertTrue(self.b.of(OWNER)['holding'])

    def test_an_answer_that_r2_could_not_deal_with_counts(self):
        self.waits(700)
        self.later(60)
        self.b.mail(OWNER, 'ok', reply_to=self.preview)
        with mock.patch.object(self.a.containers, 'ready', lambda account: account != 'others'):
            self.b.tick()
        self.assertEqual(self.b.thread()['status'], 'validation')

    def test_a_mail_server_that_fails_loses_nobody_and_starts_no_delay(self):
        with mock.patch.object(self.a, 'send', side_effect=OSError):
            self.waits(700)
        self.assertEqual(len(self.b.inbox()), 1)
        self.assertIsNone(self.b.thread()['wanted']['since'])
        self.b.tick()
        self.assertIn('besoin de modifier', self.b.body(self.b.out(OWNER)[-1]))
        self.assertTrue(self.b.thread()['wanted']['since'])

    def test_an_owner_does_not_pay_for_an_admin_who_is_slow_to_approve(self):
        with mock.patch.object(self.a.sites, 'admin_only', lambda st, offer: True):
            self.waits(700)
            self.assertFalse([m for m in self.b.out(OWNER) if 'besoin de modifier' in self.b.body(m)])
            self.assertEqual(len([m for m in self.b.out(ADMIN) if 'site awaited' in m['Subject']]), 1)

    def test_the_admin_is_told_even_if_the_owner_was_asked_before(self):
        self.waits(700)
        with mock.patch.object(self.a.sites, 'admin_only', lambda st, offer: True):
            self.b.tick()
        self.assertEqual(len([m for m in self.b.out(ADMIN) if 'site awaited' in m['Subject']]), 1)

    def test_a_mail_about_something_else_does_not_keep_the_site(self):
        self.waits(700)
        self.later(60)
        for targets, status in ((None, 'validation'), ([['site', 'site1', None]], 'validation'),
                                ([['site', 'x', None], ['site', 'site1', None]], 'closed')):
            with self.subTest(targets), mock.patch.object(self.a.containers, 'ready', lambda x: x != 'others'):
                self.b.mail(OWNER, 'Publie la modification.')
                path = f'{self.a.INBOX}/{self.b.inbox()[-1]}'
                if targets:
                    self.a.save_plan(path, {'targets': targets, 'given': [1]})
                self.b.tick()
                self.assertEqual(self.b.of(OWNER)['status'], status)
                os.remove(path)

    def test_who_answers_before_the_work_is_really_set_aside_is_asked_again(self):
        self.waits(700)
        self.later(60)
        with mock.patch.object(self.a.sites, 'release', side_effect=RuntimeError):
            self.b.tick()
        self.assertTrue(self.b.of(OWNER)['wanted']['aside'])
        self.b.script = [REPLY]
        self.b.mail(OWNER, 'Non, garde-le.', reply_to=self.b.out(OWNER)[-1])
        self.b.tick()
        self.assertTrue(self.b.of(OWNER)['holding'])
        self.assertNotIn('aside', self.b.of(OWNER)['wanted'])

    def test_who_could_not_be_told_keeps_the_site_until_they_are(self):
        self.waits(700)
        self.later(60)
        with mock.patch.object(self.a, 'send', side_effect=OSError):
            self.b.tick()
        self.assertTrue(self.b.thread()['holding'])
        self.b.script = [REPLY]
        self.b.tick()
        self.assertIn('mis ce travail de côté', self.b.body(self.b.out(OWNER)[-1]))

    def test_an_answer_gives_more_time(self):
        self.waits(700)
        self.later(47)
        self.b.script = [REPLY]
        self.b.mail(OWNER, 'Je regarde demain.', reply_to=self.preview)
        self.b.tick()
        st = self.b.of(OWNER)
        self.assertFalse(self.a.sites.too_long_wanted(st))

    def test_who_agrees_after_all_is_published(self):
        self.waits(700)
        self.b.approve(self.b.out(OWNER)[-1], OWNER)
        self.assertEqual(len(self.b.queued()), 1)
        self.b.promote()
        self.b.script = [REPLY]
        self.b.tick()
        self.assertIn('Fait.', self.b.body(self.b.out(OTHER)[-1]))


class Notes(SharingCase):
    def test_what_is_learned_with_the_admin_is_not_shown_to_the_others(self):
        def note(st, prompt):
            with open(f'{self.b.tmp}/volumes/{self.a.sites.work_volume(st)}/memory/x.md', 'w') as f:
                f.write(f'told by {st["sender"]}')
            return REPLY
        seen = []

        def look(st, prompt):
            folder = f'{self.b.tmp}/volumes/{self.a.sites.work_volume(st)}/memory'
            seen.append([open(f'{folder}/{x}').read() for x in os.listdir(folder)])
            return REPLY
        for sender, step in ((ADMIN, note), (OWNER, look), (OWNER, note), (OTHER, look), (ADMIN, look)):
            self.b.script = [step]
            self.b.mail(sender, 'Bonjour')
            self.b.tick()
        self.assertEqual(seen, [[], [f'told by {OWNER}'], [f'told by {ADMIN}']])
        self.assertEqual(os.stat(f'{self.b.data}/memory-shared').st_mode & 0o777, 0o700)


class Budget(SharingCase):
    def setUp(self):
        super().setUp()
        self.a.CONF['limits']['monthly_usd_per_person'] = 5

    def test_a_session_is_counted_once_and_not_what_it_cost_before(self):
        """Claude Code gives the cost of the whole session, what it was before it was resumed included."""
        st = {'sender': OWNER, 'session': 's1'}
        for total, spent in ((1.0, 1.0), (1.0, 1.0), (1.5, 1.5), (None, 1.5)):
            self.a.budget.charge_session(st, total)
            self.assertAlmostEqual(self.a.budget.spent(OWNER), spent)
        self.a.budget.charge_session({**st, 'session': 's2'}, 0.25)
        self.assertAlmostEqual(self.a.budget.spent(OWNER), 1.75)

    def test_who_has_nothing_left_is_told_and_starts_nothing(self):
        self.a.budget.charge(OWNER, 5)
        for text in ('Une demande.', 'Une autre.'):
            self.b.mail(OWNER, text)                       # no decision is planned: Claude must not be called
            self.b.tick()
        said, = self.b.out(OWNER)
        self.assertIn('atteint la limite', self.b.body(said))
        self.assertEqual(len([m for m in self.b.out(ADMIN) if 'budget used up' in m['Subject']]), 1)
        self.assertEqual((self.b.threads(), self.b.inbox()), ([], []))
        self.b.script = [REPLY]
        self.b.mail(OTHER, 'Bonjour')
        self.b.tick()
        self.assertIn('Fait.', self.b.body(self.b.out(OTHER)[-1]))

    def test_who_has_nothing_left_can_still_answer_an_offer(self):
        preview = scenarios.preview_to_ok(self.b, OWNER)
        self.a.budget.charge(OWNER, 5.2)
        self.b.approve(preview, OWNER)
        self.assertEqual(len(self.b.queued()), 1)

    def test_the_reserve_is_for_the_answers_only(self):
        self.b.approve(scenarios.preview_to_ok(self.b, OWNER), OWNER)
        self.assertTrue(self.b.of(OWNER)['answers_offer'])
        self.b.promote()
        self.b.tick()
        self.b.script = [REPLY]
        self.b.mail(OTHER, 'Bonjour')
        self.b.tick()
        self.assertFalse(self.b.of(OTHER)['answers_offer'])

    def test_a_technical_failure_is_not_called_a_used_up_budget(self):
        preview = scenarios.preview_to_ok(self.b, OWNER)
        self.a.budget.charge(OWNER, 5.2)
        self.b.mail(OWNER, 'Une question', reply_to=preview)
        with mock.patch.object(self.a, 'launch', side_effect=RuntimeError):
            self.b.tick()
        self.assertNotIn('atteint la limite', self.b.body(self.b.out(OWNER)[-1]))

    def test_what_is_kept_for_the_answers_has_an_end(self):
        preview = scenarios.preview_to_ok(self.b, OWNER)
        self.a.budget.charge(OWNER, 5.6)
        self.b.mail(OWNER, 'ok', reply_to=preview)
        self.b.tick()
        self.assertEqual(self.b.queued(), [])
        self.assertIn('atteint la limite', self.b.body(self.b.out(OWNER)[-1]))

    def test_the_cost_that_claude_code_tells_is_counted_in_the_thread(self):
        def costly(st, prompt):
            self.b._answers(st, REPLY)
            self.b.sessions[self.a.session_name(st)]['events'][-1]['total_cost_usd'] = 2
            return scenarios.WORKING
        self.b.script = [costly]
        self.b.mail(OWNER, 'Bonjour')
        self.b.tick()
        self.assertEqual((self.a.budget.spent(OWNER), self.a.budget.left(OWNER)), (2, 3))
        self.assertIsNone(self.a.budget.left(ADMIN))


class TwoAccounts(SharingCase):
    def refusing(self, sender_refused, error):
        real = self.a.containers.short_call

        def short_call(context, schema, sender=ADMIN):
            if (sender == ADMIN) == (sender_refused == ADMIN):
                raise error('refused')
            return real(context, schema)
        return mock.patch.object(self.a.containers, 'short_call', short_call)

    def test_an_account_that_refuses_does_not_hold_the_mails_of_the_other(self):
        for refused, served in ((OWNER, ADMIN), (ADMIN, OTHER)):
            for error in (self.a.Transient, self.a.AuthError):
                with self.subTest(refused=refused, error=error), self.refusing(refused, error):
                    self.b.mail(refused, 'Première demande.')
                    self.b.mail(served, 'Seconde demande.')
                    self.b.script = [REPLY]
                    self.b.tick()
                    self.assertIn('Fait.', self.b.body(self.b.out(served)[-1]))
                    self.assertEqual(len(self.b.inbox()), 1)
                for name in self.b.inbox():
                    os.remove(f'{self.a.INBOX}/{name}')

    def test_relays_that_do_not_start_make_the_others_wait(self):
        with mock.patch.object(self.a.containers, 'ensure_relays_of_others', side_effect=RuntimeError):
            self.b.mail(OWNER, 'Bonjour')
            self.b.mail(ADMIN, 'Bonjour')
            self.b.script = [REPLY]
            self.b.tick()
        self.assertIn('Fait.', self.b.body(self.b.out(ADMIN)[-1]))
        self.assertEqual((len(self.b.inbox()), os.listdir(self.a.REJECTED)), (1, []))

    def test_without_an_api_key_the_others_wait_and_the_admin_is_told(self):
        os.remove(self.a.CONF['claude']['others']['credential_file'])
        self.b.mail(OWNER, 'Bonjour')
        self.b.tick()
        self.assertEqual((len(self.b.inbox()), self.b.threads()), (1, []))
        self.assertIn('no credential', self.b.out(ADMIN)[-1]['Subject'])


class Unproven(SharingCase):
    def test_the_admin_is_told_of_a_mail_that_nothing_proves_once_a_day(self):
        with mock.patch.object(self.a.mail_in, 'authenticated_sender', lambda raw, msg: (None, 'not signed: to')):
            for sender in (OWNER, OWNER, 'nobody@example.net'):
                self.b.mail(sender, 'Bonjour')
                self.b.tick()
        told, = self.b.out()
        self.assertEqual(told['To'], ADMIN)
        self.assertIn(OWNER, told['Subject'])
        self.assertIn('not signed: to', self.b.body(told))
        self.assertEqual(self.b.threads(), [])


if __name__ == '__main__':
    unittest.main()
