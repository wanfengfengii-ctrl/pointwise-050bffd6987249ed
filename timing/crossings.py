from startlist.cards import load_card
from storage import ApiError, identifier, integer
from timing.finish import seal_finish
from timing.progress import append_point, load_progress
from timing.receipts import TimingReceipt, load_timing_receipt, require_same_timing_request, save_timing_receipt
from timing.start import record_start


def record_crossing(connection, *, run_id, operation_id, point_id, at_ms):
    run_id = identifier(run_id, 'run_id')
    operation_id = identifier(operation_id, 'operation_id')
    point_id = identifier(point_id, 'point_id')
    at_ms = integer(at_ms, 'at_ms')

    prior = load_timing_receipt(connection, operation_id)
    if prior is not None:
        return require_same_timing_request(prior, run_id, point_id, at_ms)

    card = load_card(connection, run_id)
    progress = load_progress(connection, run_id)
    if progress.complete:
        raise ApiError(409, 'run_finished', 'The original run already finished')

    if not progress.points:
        updated = record_start(connection, card, progress, operation_id=operation_id,
                               point_id=point_id, at_ms=at_ms)
    else:
        expected = card.checkpoints.point_at(progress.next_position)
        if point_id != expected:
            raise ApiError(409, 'wrong_checkpoint', f'Expected checkpoint {expected!r}')
        if at_ms <= progress.points[-1].at_ms:
            raise ApiError(409, 'non_increasing_time', 'A crossing must be later than the previous point')
        updated = append_point(connection, progress, operation_id=operation_id, point_id=point_id, at_ms=at_ms)

    response = {'run_id': run_id, 'point': updated.points[-1].as_dict()}
    if updated.complete:
        response['finish'] = seal_finish(connection, card, updated).as_dict()
    save_timing_receipt(connection, TimingReceipt(operation_id, run_id, point_id, at_ms, response))
    return response
