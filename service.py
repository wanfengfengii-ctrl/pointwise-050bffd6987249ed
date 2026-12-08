import argparse
import json
import sqlite3
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote

from course.edition import freeze_edition, get_edition
from scoring.confirmation import confirm_result
from standings.publication import publish_board
from standings.readback import get_board
from startlist.cards import load_card
from startlist.checkin import get_checkin, record_checkin
from startlist.issue import issue_card
from storage import ApiError, Database, identifier, json_text
from timing.crossings import record_crossing


POST_ROUTES = {
    '/editions': (freeze_edition, ('race_id', 'checkpoints', 'penalties')),
    '/checkins': (record_checkin, ('runner_id', 'checked_in')),
    '/cards': (issue_card, ('edition_id', 'batch_id', 'runner_id', 'operation_id')),
    '/timings': (record_crossing, ('run_id', 'operation_id', 'point_id', 'at_ms')),
    '/results': (confirm_result, ('run_id', 'receipt_id', 'penalty_codes')),
    '/boards': (publish_board, ('batch_id', 'board_id')),
}
GET_COLLECTIONS = {
    '/editions': get_edition,
    '/cards': load_card,
    '/boards': get_board,
}


class Service:
    def __init__(self, database):
        self.database = database

    def request(self, method, target, body=None):
        path = target.partition('?')[0]
        try:
            if method == 'POST':
                return 200, self._post(path, body)
            if method == 'GET':
                return 200, self._get(path)
            raise ApiError(405, 'method_not_allowed', 'Use GET or POST')
        except ApiError as error:
            return error.status, error.body
        except sqlite3.OperationalError as error:
            if error.sqlite_errorcode & 255 in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                return 503, {'error': 'database_busy', 'message': 'Retry the request'}
            raise

    def _post(self, path, body):
        route = POST_ROUTES.get(path)
        if route is None:
            raise ApiError(404, 'unknown_route', 'No such request path')
        command, fields = route
        if type(body) is not dict or body.keys() != set(fields):
            raise ApiError(422, 'invalid_fields', 'Expected fields: ' + ', '.join(fields))
        with self.database.transaction(write=True) as connection:
            return command(connection, **body)

    def _get(self, path):
        collection, _, encoded_key = path.rpartition('/')
        query = GET_COLLECTIONS.get(collection)
        if query is None or not encoded_key:
            raise ApiError(404, 'unknown_route', 'No such request path')
        try:
            key = unquote(encoded_key, errors='strict')
        except UnicodeDecodeError as error:
            raise ApiError(422, 'invalid_field', 'Invalid identifier encoding') from error
        identifier(key, 'identifier')
        with self.database.transaction() as connection:
            return query(connection, key).as_dict()


def _unique_fields(pairs):
    values = {}
    for name, value in pairs:
        if name in values:
            raise ValueError(f'Duplicate JSON field: {name}')
        values[name] = value
    return values


def _reject_json_constant(token):
    raise ValueError(f'Invalid JSON number: {token}')


def create_http_server(service, address):
    class Handler(BaseHTTPRequestHandler):
        def _reply(self, status, body):
            encoded = json_text(body).encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(encoded)))
            self.end_headers()
            try:
                self.wfile.write(encoded)
            except (BrokenPipeError, ConnectionResetError):
                # A disconnected client can recover the already committed response.
                return

        def do_GET(self):
            self._reply(*service.request('GET', self.path))

        def do_POST(self):
            try:
                size = int(self.headers.get('Content-Length', ''))
                if size <= 0:
                    raise ValueError('Content-Length must be positive')
                if size > 1_048_576:
                    self._reply(413, {'error': 'request_too_large', 'message': 'JSON exceeds 1 MiB'})
                    return
                raw = self.rfile.read(size)
                if len(raw) != size:
                    raise ValueError('Incomplete request body')
                body = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique_fields,
                                  parse_constant=_reject_json_constant)
            except ValueError:
                self._reply(400, {'error': 'invalid_json', 'message': 'Expected a UTF-8 JSON body'})
                return
            self._reply(*service.request('POST', self.path, body))

    return ThreadingHTTPServer(address, Handler)


def read_sample():
    return json.loads(Path(__file__).with_name('sample_day.json').read_text(encoding='utf-8'))


def initialize_sample(database):
    sample = read_sample()
    with database.transaction(write=True) as connection:
        row = connection.execute(
            'SELECT manifest_json FROM sample_imports WHERE sample_id = ?',
            (sample['sample_id'],),
        ).fetchone()
        if row is not None:
            return json.loads(row['manifest_json'])

        edition = freeze_edition(connection, **sample['edition'])
        cards = []
        for runner in sample['runners']:
            runner_id = runner['runner_id']
            if get_checkin(connection, runner_id) is None:
                record_checkin(connection, runner_id=runner_id, checked_in=True)
            cards.append(issue_card(
                connection, edition_id=edition['edition_id'], batch_id=sample['batch_id'],
                runner_id=runner_id, operation_id=runner['issue_operation'],
            ))
        manifest = {'edition': edition, 'batch_id': sample['batch_id'], 'cards': cards}
        connection.execute(
            'INSERT INTO sample_imports (sample_id, manifest_json) VALUES (?, ?)',
            (sample['sample_id'], json_text(manifest)),
        )
        return manifest


def _expect(service, method, path, payload=None, *, status=200):
    received, response = service.request(method, path, payload)
    if received != status:
        raise RuntimeError(f'{method} {path}: expected {status}, got {received}: {response}')
    return response


def _require_equal(actual, expected, what):
    if actual != expected:
        raise RuntimeError(f'{what}: expected {expected!r}, got {actual!r}')


def demo():
    sample = read_sample()
    with tempfile.TemporaryDirectory(prefix='riverbend-demo-') as temporary:
        path = Path(temporary) / 'race.sqlite3'
        database = Database(path)
        manifest = initialize_sample(database)
        api = Service(database)
        finished = []
        for card, runner in zip(manifest['cards'], sample['runners'], strict=True):
            card_path = '/cards/' + quote(card['run_id'], safe='')
            _require_equal(_expect(api, 'GET', card_path), card, 'picked up card')
            for position, (point_id, at_ms) in enumerate(zip(card['checkpoints'], runner['at_ms'], strict=True)):
                request = {'run_id': card['run_id'], 'operation_id': f'{runner["issue_operation"]}:p{position}',
                           'point_id': point_id, 'at_ms': at_ms}
                response = _expect(api, 'POST', '/timings', request)
            if not finished:
                # Hold the successful finish response while reopening the service.
                held_response = response
                api = Service(Database(path))
                response = _expect(api, 'POST', '/timings', request)
                _require_equal(response, held_response, 'finish response after reopen')
            finished.append(response['finish'])

        observed_segments = [[s['duration_ms'] for s in finish['segments']] for finish in finished]
        expected_segments = [[4000, 5000], [4500, 4500], [4000, 5000]]
        _require_equal(observed_segments, expected_segments, 'segment times')
        publish = {'batch_id': sample['batch_id'], 'board_id': sample['board_id']}
        for number, (finish, runner) in enumerate(zip(finished, sample['runners'], strict=True)):
            _expect(api, 'POST', '/results', {'run_id': finish['run_id'], 'receipt_id': finish['receipt_id'],
                                              'penalty_codes': runner['penalty_codes']})
            if number == 1:
                rejected = _expect(api, 'POST', '/boards', publish, status=409)
                _require_equal(rejected['missing_run_ids'], [finished[2]['run_id']], 'missing competitor')

        board = _expect(api, 'POST', '/boards', publish)
        board_path = '/boards/' + quote(sample['board_id'], safe='')
        readback = _expect(Service(Database(path)), 'GET', board_path)
        _require_equal(readback, board, 'board after reopen')
        expected_rows = [[9000, 1], [9000, 1], [9500, 3]]
        actual_rows = [[row['total_ms'], row['rank']] for row in readback['rows']]
        _require_equal(actual_rows, expected_rows, 'official totals and ranks')
        _require_equal([(row['run_id'], row['receipt_id']) for row in readback['rows']],
                       [(finish['run_id'], finish['receipt_id']) for finish in finished], 'board provenance')
        print('POINTWISE_SCENARIO ' + json_text({
            'case_id': 'v8',
            'input': {'checkpoints': sample['edition']['checkpoints'], 'penalties': sample['edition']['penalties'],
                      'runners': sample['runners']},
            'expected': expected_segments,
            'actual': observed_segments,
            'downstream_expected': expected_rows,
            'downstream_actual': actual_rows,
            'code_paths': ['timing/segments.py', 'scoring/calculation.py', 'standings/ranking.py',
                           'standings/readback.py'],
            'oracle': 'Adjacent hand-calculated millisecond differences, plus 500 for the third runner; rank is one plus the strict predecessor count.',
        }))


def main():
    parser = argparse.ArgumentParser(description='Riverbend slalom race service')
    commands = parser.add_subparsers(dest='command', required=True)
    init = commands.add_parser('init', help='load the sample start list')
    init.add_argument('--db', required=True)
    serve = commands.add_parser('serve', help='serve the JSON API')
    serve.add_argument('--db', required=True)
    serve.add_argument('--host', default='127.0.0.1')
    serve.add_argument('--port', type=int, default=8765)
    commands.add_parser('demo', help='run the complete sample race')
    args = parser.parse_args()
    if args.command == 'demo':
        demo()
        return
    database = Database(args.db)
    if args.command == 'init':
        print(json_text(initialize_sample(database)))
        return
    with create_http_server(Service(database), (args.host, args.port)) as server:
        print(f'Listening on http://{args.host}:{server.server_port}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return


if __name__ == '__main__':
    main()
