from startlist.cards import RunCard
from storage import ApiError
from timing.progress import RunProgress, append_point


def record_start(connection, card: RunCard, progress: RunProgress, *, operation_id, point_id, at_ms):
    if progress.run_id != card.run_id or progress.points:
        raise ApiError(409, 'invalid_start_progress', 'The original card is not waiting for a start')
    expected = card.checkpoints.point_at(0)
    if point_id != expected:
        raise ApiError(409, 'wrong_checkpoint', f'Expected the start checkpoint {expected!r}')
    return append_point(connection, progress, operation_id=operation_id, point_id=point_id, at_ms=at_ms)
