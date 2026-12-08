import json
from dataclasses import dataclass

from storage import ApiError, json_text


@dataclass(frozen=True)
class TimingReceipt:
    operation_id: str
    run_id: str
    point_id: str
    at_ms: int
    response: dict


def load_timing_receipt(connection, operation_id) -> TimingReceipt | None:
    row = connection.execute(
        'SELECT * FROM timing_receipts WHERE operation_id = ?', (operation_id,),
    ).fetchone()
    if row is None:
        return None
    return TimingReceipt(row['operation_id'], row['run_id'], row['point_id'], int(row['at_ms']),
                         json.loads(row['response_json']))


def save_timing_receipt(connection, receipt: TimingReceipt):
    connection.execute(
        '''INSERT INTO timing_receipts (operation_id, run_id, point_id, at_ms, response_json)
           VALUES (?, ?, ?, ?, ?)''',
        (receipt.operation_id, receipt.run_id, receipt.point_id, str(receipt.at_ms), json_text(receipt.response)),
    )


def require_same_timing_request(receipt: TimingReceipt, run_id, point_id, at_ms):
    if (run_id, point_id, at_ms) != (receipt.run_id, receipt.point_id, receipt.at_ms):
        raise ApiError(409, 'timing_operation_conflict', 'Timing operation already has different parameters')
    return receipt.response
