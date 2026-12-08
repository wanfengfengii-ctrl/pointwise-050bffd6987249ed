from scoring.records import get_official_result
from tests.fixture import ApiTestCase


class ResultTests(ApiTestCase):
    def assert_not_confirmed(self, card):
        with self.database.transaction() as connection:
            self.assertIsNone(get_official_result(connection, card['run_id']))

    def test_receipt_belongs_to_card(self):
        edition = self.edition()
        first = self.enrolled_card(edition, '甲')
        second = self.enrolled_card(edition, '乙')
        first_finish = self.finish(first, (1000, 5000, 10000))
        other_finish = self.finish(second, (1200, 3200, 7200))
        reply = self.confirm(first, other_finish['receipt_id'], ['P500'], status=409)
        self.assertEqual(reply['error'], 'foreign_finish')
        self.assert_not_confirmed(first)
        result = self.confirm(first, first_finish['receipt_id'], ['P500'])
        self.assertEqual(result['receipt_id'], first_finish['receipt_id'])
        self.assertEqual([part['duration_ms'] for part in result['segments']], [4000, 5000])
        self.assertEqual((result['net_ms'], result['penalty_ms'], result['total_ms']), (9000, 500, 9500))

    def test_unfinished_card_then_unknown_penalty(self):
        card = self.enrolled_card(self.edition(), '甲')
        with self.subTest(scenario='v6.unfinished_card'):
            rejected = self.confirm(card, 'not-yet-issued', status=409)
            self.assertEqual(rejected['error'], 'finish_not_available')
            self.assert_not_confirmed(card)
        finish = self.finish(card)
        with self.subTest(scenario='v6.unknown_penalty'):
            rejected = self.confirm(card, finish['receipt_id'], ['P999'], status=422)
            self.assertEqual(rejected['error'], 'unknown_penalty')
            self.assert_not_confirmed(card)
        score = self.confirm(card, finish['receipt_id'], ['P500'])
        self.assertEqual(score['total_ms'], 9500)
        self.confirm(card, finish['receipt_id'], [], status=409)
        self.reopen()
        self.assertEqual(self.confirm(card, finish['receipt_id'], ['P500']), score)

    def test_penalty_uses_frozen_edition(self):
        first = self.edition(penalties={'P500': 500, 'P0': 0})
        card = self.enrolled_card(first, '甲')
        new = self.edition(['S', 'N', 'F'], {'P500': 800})
        self.assertNotEqual(new['edition_id'], first['edition_id'])
        picked_up = self.lookup('cards', card['run_id'])
        self.assertEqual(picked_up['checkpoints'], ['S', 'M', 'F'])
        finish = self.finish(picked_up)
        result = self.confirm(card, finish['receipt_id'], ['P500', 'P0', 'P500'])
        self.assertEqual(result['edition_id'], first['edition_id'])
        self.assertEqual(result['penalties'], [
            {'code': 'P0', 'amount_ms': 0, 'edition_id': first['edition_id']},
            {'code': 'P500', 'amount_ms': 500, 'edition_id': first['edition_id']},
        ])
        self.assertEqual(result['total_ms'], 9500)
