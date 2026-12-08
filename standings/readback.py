import json
from dataclasses import dataclass

from storage import ApiError


@dataclass(frozen=True)
class BoardSnapshot:
    board_id: str
    batch_id: str
    rows: tuple[dict, ...]

    def as_dict(self):
        return {'board_id': self.board_id, 'batch_id': self.batch_id, 'rows': list(self.rows)}


def find_board_snapshot(connection, board_id) -> BoardSnapshot | None:
    row = connection.execute('SELECT * FROM boards WHERE board_id = ?', (board_id,)).fetchone()
    if row is None:
        return None
    return BoardSnapshot(row['board_id'], row['batch_id'], tuple(json.loads(row['rows_json'])))


def get_board(connection, board_id) -> BoardSnapshot:
    board = find_board_snapshot(connection, board_id)
    if board is None:
        raise ApiError(404, 'unknown_board', f'No signed board {board_id!r}')
    return board
