import http.client
import json
from contextlib import contextmanager
from threading import Thread
from urllib.parse import quote

from service import create_http_server, initialize_sample, read_sample
from tests.fixture import ApiTestCase


@contextmanager
def running_http(service):
    with create_http_server(service, ('127.0.0.1', 0)) as server:
        thread = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.02}, daemon=True)
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join()


class DayTests(ApiTestCase):
    def exchange(self, port, method, path, payload=None, *, status=200):
        client = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
        try:
            body = None if payload is None else json.dumps(payload).encode('utf-8')
            client.request(method, path, body=body, headers={'Content-Type': 'application/json'})
            response = client.getresponse()
            decoded = json.loads(response.read())
            self.assertEqual(response.status, status, decoded)
            return decoded
        finally:
            client.close()

    def test_full_day_over_http(self):
        sample = read_sample()
        manifest = initialize_sample(self.database)
        finishes = []
        with running_http(self.service) as port:
            replacement = self.exchange(port, 'POST', '/editions', {
                'race_id': manifest['edition']['race_id'], 'checkpoints': ['S', 'N', 'F'],
                'penalties': {'P500': 800},
            })
            self.assertNotEqual(replacement['edition_id'], manifest['edition']['edition_id'])
            for index, (card, runner) in enumerate(zip(manifest['cards'], sample['runners'], strict=True)):
                picked = self.exchange(port, 'GET', '/cards/' + quote(card['run_id'], safe=''))
                self.assertEqual(picked['checkpoints'], ['S', 'M', 'F'])
                self.assertEqual(picked['edition_id'], manifest['edition']['edition_id'])
                for position, (point_id, at_ms) in enumerate(zip(picked['checkpoints'], runner['at_ms'], strict=True)):
                    submitted = {'run_id': picked['run_id'], 'operation_id': f'day-{index}-{position}',
                                 'point_id': point_id, 'at_ms': at_ms}
                    result = self.exchange(port, 'POST', '/timings', submitted)
                if index == 0:
                    held_submission, held_finish = submitted, result
                finishes.append(result['finish'])
        self.assertEqual([[segment['duration_ms'] for segment in finish['segments']] for finish in finishes],
                         [[4000, 5000], [4500, 4500], [4000, 5000]])

        self.reopen()
        with running_http(self.service) as port:
            self.assertEqual(self.exchange(port, 'POST', '/timings', held_submission), held_finish)
            publish = {'batch_id': manifest['batch_id'], 'board_id': sample['board_id']}
            for index, (finish, runner) in enumerate(zip(finishes, sample['runners'], strict=True)):
                result = self.exchange(port, 'POST', '/results', {
                    'run_id': finish['run_id'], 'receipt_id': finish['receipt_id'],
                    'penalty_codes': runner['penalty_codes'],
                })
                self.assertEqual(result['total_ms'], [9000, 9000, 9500][index])
                if index == 1:
                    rejected = self.exchange(port, 'POST', '/boards', publish, status=409)
                    self.assertEqual(rejected['missing_run_ids'], [finishes[2]['run_id']])
            board = self.exchange(port, 'POST', '/boards', publish)
            self.assertEqual([(row['total_ms'], row['rank']) for row in board['rows']],
                             [(9000, 1), (9000, 1), (9500, 3)])
            self.assertEqual([(row['run_id'], row['receipt_id']) for row in board['rows']],
                             [(finish['run_id'], finish['receipt_id']) for finish in finishes])
            self.assertEqual(board['rows'][2]['penalties'], [
                {'code': 'P500', 'amount_ms': 500, 'edition_id': manifest['edition']['edition_id']},
            ])
        self.reopen()
        with running_http(self.service) as port:
            self.assertEqual(self.exchange(port, 'GET', '/boards/' + quote(sample['board_id'], safe='')), board)
