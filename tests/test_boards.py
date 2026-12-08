from tests.fixture import ApiTestCase


class BoardTests(ApiTestCase):
    def test_waits_for_batch(self):
        edition = self.edition()
        first = self.enrolled_card(edition, '甲')
        waiting = self.enrolled_card(edition, '乙')
        outside = self.enrolled_card(edition, '丙', batch='afternoon')
        self.confirm(first, self.finish(first)['receipt_id'])
        self.confirm(outside, self.finish(outside, (1000, 2000, 3000))['receipt_id'])
        request = {'batch_id': 'morning', 'board_id': 'morning-signed'}
        reply = self.expect('POST', '/boards', request, status=409)
        self.assertEqual(reply['error'], 'batch_incomplete')
        self.assertEqual(reply['missing_run_ids'], [waiting['run_id']])
        self.lookup('boards', request['board_id'], status=404)
        self.confirm(waiting, self.finish(waiting)['receipt_id'])
        board = self.expect('POST', '/boards', request)
        with self.subTest(scenario='v7.exact_batch_membership'):
            self.assertCountEqual([row['run_id'] for row in board['rows']], [first['run_id'], waiting['run_id']])
            self.assertNotIn(outside['run_id'], [row['run_id'] for row in board['rows']])
        late = self.enrolled_card(edition, '丁')
        self.assertEqual(self.expect('POST', '/boards', request), board)
        replacement = {'batch_id': 'morning', 'board_id': 'morning-later'}
        self.assertEqual(self.expect('POST', '/boards', replacement, status=409)['missing_run_ids'], [late['run_id']])

    def test_tied_rank_and_readback(self):
        edition = self.edition()
        cards = [self.enrolled_card(edition, runner) for runner in ('A', 'B', 'C')]
        ticks = [(1000, 5000, 10000), (2000, 6500, 11000), (3000, 7000, 12000)]
        finishes = [self.finish(card, points) for card, points in zip(cards, ticks, strict=True)]
        results = [self.confirm(card, finish['receipt_id'], codes)
                   for card, finish, codes in zip(cards, finishes, [[], [], ['P500']], strict=True)]
        request = {'batch_id': 'morning', 'board_id': 'morning-signed'}
        snapshot = self.expect('POST', '/boards', request)
        self.assertEqual([row['total_ms'] for row in snapshot['rows']], [9000, 9000, 9500])
        self.assertEqual([row['rank'] for row in snapshot['rows']], [1, 1, 3])
        self.assertEqual(snapshot['rows'], [dict(result, rank=rank) for result, rank in zip(results, [1, 1, 3], strict=True)])
        self.assertEqual([row['receipt_id'] for row in snapshot['rows']], [finish['receipt_id'] for finish in finishes])
        self.reopen()
        self.assertEqual(self.lookup('boards', snapshot['board_id']), snapshot)
        with self.subTest(scenario='v8.unknown_board'):
            self.lookup('boards', 'not-signed', status=404)
        with self.subTest(scenario='v8.snapshot_after_other_board'):
            other = self.enrolled_card(edition, 'D', batch='afternoon')
            self.confirm(other, self.finish(other, (1000, 1500, 2000))['receipt_id'])
            another = self.expect('POST', '/boards', {'batch_id': 'afternoon', 'board_id': 'other-signed'})
            self.assertEqual([(row['rank'], row['total_ms']) for row in another['rows']], [(1, 1000)])
            self.expect('POST', '/boards', {'batch_id': 'afternoon', 'board_id': snapshot['board_id']}, status=409)
            self.reopen()
            self.assertEqual(self.lookup('boards', snapshot['board_id']), snapshot)
            self.assertEqual(self.lookup('boards', another['board_id']), another)
