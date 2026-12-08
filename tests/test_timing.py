from tests.fixture import ApiTestCase
from timing.progress import load_progress


class TimingTests(ApiTestCase):
    def test_receipt_replay(self):
        edition = self.edition()
        card = self.enrolled_card(edition, '甲')
        started = self.point(card, 'start', 'S', 1000)
        self.point(card, 'boundary', 'M', 5000)
        held = self.hold('POST', '/timings', {
            'run_id': card['run_id'], 'operation_id': 'finish', 'point_id': 'F', 'at_ms': 10000,
        })
        self.reopen()
        replay = held.reissue(self)
        self.assertEqual(replay, held.response)
        self.assertEqual(replay['point'], {'position': 2, 'operation_id': 'finish', 'point_id': 'F', 'at_ms': 10000})
        finish = replay['finish']
        self.assertEqual(finish['run_id'], card['run_id'])
        self.assertEqual(finish['edition_id'], edition['edition_id'])
        self.assertEqual(finish['points'], [
            {'position': 0, 'operation_id': 'start', 'point_id': 'S', 'at_ms': 1000},
            {'position': 1, 'operation_id': 'boundary', 'point_id': 'M', 'at_ms': 5000},
            {'position': 2, 'operation_id': 'finish', 'point_id': 'F', 'at_ms': 10000},
        ])
        self.assertEqual(finish['segments'], [
            {'segment_no': 1, 'from_point': 'S', 'to_point': 'M', 'duration_ms': 4000},
            {'segment_no': 2, 'from_point': 'M', 'to_point': 'F', 'duration_ms': 5000},
        ])
        with self.subTest(scenario='v4.replay_conflict'):
            reply = self.point(card, 'finish', 'F', 10001, status=409)
            self.assertEqual(reply['error'], 'timing_operation_conflict')
            reply = self.point(card, 'fresh-finish', 'F', 10001, status=409)
            self.assertEqual(reply['error'], 'run_finished')
            self.assertEqual(self.point(card, 'start', 'S', 1000), started)
            self.assertEqual(held.reissue(self), replay)
        score = self.confirm(card, finish['receipt_id'])
        self.assertEqual(score['total_ms'], 9000)
        self.assertEqual(score['receipt_id'], finish['receipt_id'])

    def test_out_of_order(self):
        card = self.enrolled_card(self.edition(), '甲')
        self.point(card, 'first', 'M', 5000, status=409)
        self.point(card, 'first', 'S', 1000)
        self.point(card, 'third', 'F', 10000, status=409)
        with self.subTest(scenario='v5.non_increasing_time'):
            for value in (1000, 999):
                reply = self.point(card, 'second', 'M', value, status=409)
                self.assertEqual(reply['error'], 'non_increasing_time')
        for value in (None, True, 5000.0):
            self.point(card, 'second', 'M', value, status=422)
        with self.database.transaction() as connection:
            progress = load_progress(connection, card['run_id'])
            self.assertEqual([(point.point_id, point.at_ms) for point in progress.points], [('S', 1000)])
        self.point(card, 'second', 'M', 5000)
        self.point(card, 'third', 'F', 5000, status=409)
        complete = self.point(card, 'third', 'F', 10000)['finish']
        self.assertEqual([point['point_id'] for point in complete['points']], ['S', 'M', 'F'])
        self.assertEqual([segment['duration_ms'] for segment in complete['segments']], [4000, 5000])

    def test_integer_ticks_remain_exact(self):
        card = self.enrolled_card(self.edition(), '甲')
        start = 10 ** 24
        self.point(card, 'large-start', 'S', start)
        self.reopen()
        self.point(card, 'large-boundary', 'M', start + 3)
        response = self.point(card, 'large-finish', 'F', start + 8)
        self.assertEqual([point['at_ms'] for point in response['finish']['points']],
                         [start, start + 3, start + 8])
        self.assertEqual([segment['duration_ms'] for segment in response['finish']['segments']], [3, 5])
