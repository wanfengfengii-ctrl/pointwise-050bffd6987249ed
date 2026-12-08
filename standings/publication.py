from standings.eligibility import check_batch_readiness
from standings.ranking import rank_results
from standings.readback import BoardSnapshot, find_board_snapshot
from storage import ApiError, identifier, json_text


def publish_board(connection, *, batch_id, board_id):
    batch_id = identifier(batch_id, 'batch_id')
    board_id = identifier(board_id, 'board_id')
    previous = find_board_snapshot(connection, board_id)
    if previous is not None:
        if previous.batch_id != batch_id:
            raise ApiError(409, 'board_id_conflict', 'The board identifier is already bound to another batch')
        return previous.as_dict()

    readiness = check_batch_readiness(connection, batch_id)
    if readiness.missing_run_ids:
        raise ApiError(409, 'batch_incomplete', 'The batch has unconfirmed runs',
                       missing_run_ids=list(readiness.missing_run_ids))
    rows = tuple(item.as_dict() for item in rank_results(readiness.results))
    board = BoardSnapshot(board_id, readiness.batch_id, rows)
    connection.execute('INSERT INTO boards (board_id, batch_id, rows_json) VALUES (?, ?, ?)',
                       (board.board_id, board.batch_id, json_text(board.rows)))
    return board.as_dict()
