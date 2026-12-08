from scoring.calculation import calculate_score
from scoring.evidence import require_original_finish
from scoring.penalties import resolve_penalties
from scoring.records import OfficialResult, save_official_result
from storage import identifier


def confirm_result(connection, *, run_id, receipt_id, penalty_codes):
    run_id = identifier(run_id, 'run_id')
    receipt_id = identifier(receipt_id, 'receipt_id')
    evidence = require_original_finish(connection, run_id, receipt_id)
    card = evidence.card
    finish = evidence.finish
    penalties = resolve_penalties(connection, card.edition_id, penalty_codes)
    score = calculate_score(finish.segments, penalties)
    result = OfficialResult(
        run_id=card.run_id,
        runner_id=card.runner_id,
        edition_id=card.edition_id,
        receipt_id=finish.receipt_id,
        segments=tuple(segment.as_dict() for segment in finish.segments),
        penalties=tuple(entry.as_dict() for entry in penalties),
        net_ms=score.net_ms,
        penalty_ms=score.penalty_ms,
        total_ms=score.total_ms,
    )
    return save_official_result(connection, result).as_dict()
