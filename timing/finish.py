import json
from dataclasses import dataclass

from startlist.cards import RunCard
from storage import ApiError, json_text
from timing.progress import RunProgress, TimedPoint
from timing.segments import SegmentDuration, compute_segments


@dataclass(frozen=True)
class FinishReceipt:
    receipt_id: str
    run_id: str
    edition_id: str
    points: tuple[TimedPoint, ...]
    segments: tuple[SegmentDuration, SegmentDuration]

    def as_dict(self):
        return {'receipt_id': self.receipt_id, 'run_id': self.run_id, 'edition_id': self.edition_id,
                'points': [point.as_dict() for point in self.points],
                'segments': [segment.as_dict() for segment in self.segments]}


def seal_finish(connection, card: RunCard, progress: RunProgress) -> FinishReceipt:
    if progress.run_id != card.run_id or not progress.complete:
        raise ApiError(409, 'incomplete_timing', 'A finish receipt requires all three points on this card')
    receipt = FinishReceipt(f'finish:{card.run_id}', card.run_id, card.edition_id,
                            progress.points, compute_segments(progress.points))
    connection.execute(
        '''INSERT INTO finish_receipts (receipt_id, run_id, edition_id, points_json, segments_json)
           VALUES (?, ?, ?, ?, ?)''',
        (receipt.receipt_id, receipt.run_id, receipt.edition_id,
         json_text([point.as_dict() for point in receipt.points]),
         json_text([segment.as_dict() for segment in receipt.segments])),
    )
    return receipt


def get_finish_receipt(connection, receipt_id) -> FinishReceipt | None:
    row = connection.execute(
        'SELECT * FROM finish_receipts WHERE receipt_id = ?', (receipt_id,),
    ).fetchone()
    if row is None:
        return None
    points = tuple(TimedPoint(**point) for point in json.loads(row['points_json']))
    first, second = (SegmentDuration(**segment) for segment in json.loads(row['segments_json']))
    return FinishReceipt(row['receipt_id'], row['run_id'], row['edition_id'], points, (first, second))
