from service import initialize_sample
from startlist.batches import get_batch_membership
from startlist.checkin import get_checkin
from tests.fixture import ApiTestCase


class EditionTests(ApiTestCase):
    def test_card_keeps_frozen_edition(self):
        first = self.edition()
        card = self.enrolled_card(first, '甲')
        second = self.edition(['S', 'N', 'F'], {'P500': 800})
        self.assertNotEqual(first['edition_id'], second['edition_id'])
        self.assertEqual(self.lookup('editions', first['edition_id']), first)
        self.assertEqual(self.lookup('editions', second['edition_id']), second)
        with self.subTest(scenario='v1.original_card_pickup'):
            received = self.lookup('cards', card['run_id'])
            self.assertEqual(received, card)
            self.assertEqual(received['edition_id'], first['edition_id'])
            self.assertEqual(received['checkpoints'], ['S', 'M', 'F'])
        with self.subTest(scenario='v1.issue_replay'):
            self.assertEqual(self.issue(first, '甲'), card)
            self.assertEqual(self.issue(second, '甲', op='pickup-again'), card)
            self.assertEqual(self.issue(second, '甲', op='pickup-again'), card)
            with self.database.transaction() as connection:
                self.assertEqual(get_batch_membership(connection, 'morning'), (card['run_id'],))
        self.issue({'edition_id': 'absent'}, '甲', op='bad-edition', status=404)

    def test_rejects_repeat_checkpoint(self):
        with self.subTest(scenario='v2'):
            reply = self.expect('POST', '/editions', {
                'race_id': 'riverbend-day', 'checkpoints': ['S', 'M', 'M'], 'penalties': {'P500': 500},
            }, status=422)
            self.assertEqual(reply['error'], 'duplicate_checkpoint')
        with self.subTest(scenario='v2.negative_penalty'):
            reply = self.expect('POST', '/editions', {
                'race_id': 'riverbend-day', 'checkpoints': ['S', 'M', 'F'], 'penalties': {'P500': -1},
            }, status=422)
            self.assertEqual(reply['error'], 'negative_penalty')
        for invalid in (None, 0.0, True):
            with self.subTest(invalid=invalid):
                self.expect('POST', '/editions', {
                    'race_id': 'riverbend-day', 'checkpoints': ['S', 'M', 'F'], 'penalties': {'P0': invalid},
                }, status=422)
        self.lookup('editions', 'E1', status=404)
        with self.database.transaction() as connection:
            self.assertEqual(connection.execute('SELECT COUNT(*) FROM editions').fetchone()[0], 0)
        self.assertEqual(self.edition(penalties={'P0': 0})['penalties'], {'P0': 0})


class CardTests(ApiTestCase):
    def test_unregistered_runner(self):
        edition = self.edition()
        original = self.enrolled_card(edition, '甲')
        reply = self.issue(edition, '丙', op='issue-unregistered', status=409)
        self.assertEqual(reply['error'], 'runner_not_checked_in')
        self.assertEqual(self.lookup('cards', original['run_id']), original)
        self.lookup('cards', 'run:issue-unregistered', status=404)
        with self.database.transaction() as connection:
            self.assertEqual(get_batch_membership(connection, 'morning'), (original['run_id'],))
        with self.subTest(scenario='v3.operation_conflict'):
            self.checkin('乙')
            reply = self.issue(edition, '乙', op=original['issued_by'], status=409)
            self.assertEqual(reply['error'], 'issue_operation_conflict')
            self.assertEqual(self.issue(edition, '甲'), original)
        # The failed request did not consume its operation number.
        self.checkin('丙')
        admitted = self.issue(edition, '丙', op='issue-unregistered')
        self.assertEqual(admitted['runner_id'], '丙')

    def test_initialization_preserves_user_data(self):
        first = initialize_sample(self.database)
        original = first['cards'][0]
        self.checkin(original['runner_id'], False)
        self.reopen()
        second = initialize_sample(self.database)
        self.assertEqual(first, second)
        self.assertEqual(self.lookup('cards', original['run_id']), original)
        self.assertEqual(self.issue(first['edition'], original['runner_id'], op=original['issued_by']), original)
        self.issue(first['edition'], original['runner_id'], batch='new-batch', status=409)
        with self.database.transaction() as connection:
            self.assertFalse(get_checkin(connection, original['runner_id']).checked_in)
            self.assertEqual(connection.execute('SELECT COUNT(*) FROM cards').fetchone()[0], 3)
            self.assertEqual(connection.execute('SELECT COUNT(*) FROM editions').fetchone()[0], 1)
            self.assertEqual(connection.execute('SELECT COUNT(*) FROM sample_imports').fetchone()[0], 1)
