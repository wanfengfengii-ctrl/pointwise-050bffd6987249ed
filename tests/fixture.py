import tempfile
import unittest
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

from service import Service
from storage import Database


@dataclass(frozen=True)
class HeldResponse:
    method: str
    path: str
    payload: dict
    response: dict

    def reissue(self, fixture):
        return fixture.expect(self.method, self.path, self.payload)


class ApiTestCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='riverbend-test-')
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / 'race.sqlite3'
        self.reopen()

    def reopen(self):
        self.database = Database(self.path)
        self.service = Service(self.database)

    def expect(self, method, path, payload=None, *, status=200):
        actual, response = self.service.request(method, path, payload)
        self.assertEqual(actual, status, response)
        return response

    def hold(self, method, path, payload):
        request = deepcopy(payload)
        return HeldResponse(method, path, request, self.expect(method, path, request))

    def lookup(self, collection, identity, *, status=200):
        return self.expect('GET', '/' + collection + '/' + quote(identity, safe=''), status=status)

    def edition(self, checkpoints=None, penalties=None):
        return self.expect('POST', '/editions', {
            'race_id': 'riverbend-day',
            'checkpoints': ['S', 'M', 'F'] if checkpoints is None else checkpoints,
            'penalties': {'P500': 500} if penalties is None else penalties,
        })

    def checkin(self, runner, checked_in=True):
        return self.expect('POST', '/checkins', {'runner_id': runner, 'checked_in': checked_in})

    def issue(self, edition, runner, *, batch='morning', op=None, status=200):
        operation_id = op if op is not None else f'issue-{batch}-{runner}'
        return self.expect('POST', '/cards', {
            'edition_id': edition['edition_id'], 'batch_id': batch,
            'runner_id': runner, 'operation_id': operation_id,
        }, status=status)

    def enrolled_card(self, edition, runner, *, batch='morning'):
        self.checkin(runner)
        return self.issue(edition, runner, batch=batch)

    def point(self, card, operation_id, point_id, at_ms, *, status=200):
        return self.expect('POST', '/timings', {
            'run_id': card['run_id'], 'operation_id': operation_id, 'point_id': point_id, 'at_ms': at_ms,
        }, status=status)

    def finish(self, card, times=(1000, 5000, 10000)):
        for position, (point_id, at_ms) in enumerate(zip(card['checkpoints'], times, strict=True)):
            response = self.point(card, f'{card["run_id"]}-p{position}', point_id, at_ms)
        return response['finish']

    def confirm(self, card, receipt_id, codes=None, *, status=200):
        return self.expect('POST', '/results', {
            'run_id': card['run_id'], 'receipt_id': receipt_id,
            'penalty_codes': [] if codes is None else codes,
        }, status=status)
