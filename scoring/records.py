import json
from dataclasses import dataclass

from storage import ApiError, json_text


@dataclass(frozen=True)
class OfficialResult:
    run_id: str
    runner_id: str
    edition_id: str
    receipt_id: str
    segments: tuple[dict, ...]
    penalties: tuple[dict, ...]
    net_ms: int
    penalty_ms: int
    total_ms: int

    def as_dict(self):
        return {'run_id': self.run_id, 'runner_id': self.runner_id, 'edition_id': self.edition_id,
                'receipt_id': self.receipt_id, 'segments': [dict(item) for item in self.segments],
                'penalties': [dict(item) for item in self.penalties], 'net_ms': self.net_ms,
                'penalty_ms': self.penalty_ms, 'total_ms': self.total_ms}


def _decode_result(encoded) -> OfficialResult:
    values = json.loads(encoded)
    values['segments'] = tuple(values['segments'])
    values['penalties'] = tuple(values['penalties'])
    return OfficialResult(**values)


def save_official_result(connection, result: OfficialResult) -> OfficialResult:
    previous = get_official_result(connection, result.run_id)
    if previous is not None:
        if previous != result:
            raise ApiError(409, 'result_already_confirmed', 'The official result is already fixed')
        return previous
    connection.execute(
        'INSERT INTO official_results (run_id, receipt_id, result_json) VALUES (?, ?, ?)',
        (result.run_id, result.receipt_id, json_text(result.as_dict())),
    )
    return result


def get_official_result(connection, run_id) -> OfficialResult | None:
    row = connection.execute('SELECT result_json FROM official_results WHERE run_id = ?', (run_id,)).fetchone()
    if row is None:
        return None
    return _decode_result(row['result_json'])


def list_official_results(connection, run_ids) -> tuple[OfficialResult, ...]:
    results = []
    for run_id in run_ids:
        result = get_official_result(connection, run_id)
        if result is not None:
            results.append(result)
    return tuple(results)
