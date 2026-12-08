from dataclasses import dataclass

from course.checkpoints import CheckpointSequence
from course.edition import get_edition
from storage import ApiError


@dataclass(frozen=True)
class RunCard:
    run_id: str
    runner_id: str
    edition_id: str
    batch_id: str
    issued_by: str
    checkpoints: CheckpointSequence

    def as_dict(self):
        return {'run_id': self.run_id, 'runner_id': self.runner_id, 'edition_id': self.edition_id,
                'batch_id': self.batch_id, 'issued_by': self.issued_by,
                'checkpoints': list(self.checkpoints.points)}


def store_card(connection, card: RunCard):
    connection.execute(
        '''INSERT INTO cards (run_id, runner_id, edition_id, batch_id, issued_by)
           VALUES (?, ?, ?, ?, ?)''',
        (card.run_id, card.runner_id, card.edition_id, card.batch_id, card.issued_by),
    )


def _restore_card(connection, row) -> RunCard:
    edition = get_edition(connection, row['edition_id'])
    return RunCard(row['run_id'], row['runner_id'], row['edition_id'], row['batch_id'],
                   row['issued_by'], edition.layout.checkpoints)


def load_card(connection, run_id) -> RunCard:
    row = connection.execute('SELECT * FROM cards WHERE run_id = ?', (run_id,)).fetchone()
    if row is None:
        raise ApiError(404, 'unknown_card', f'No original run card {run_id!r}')
    return _restore_card(connection, row)


def find_card_for_runner(connection, batch_id, runner_id) -> RunCard | None:
    row = connection.execute(
        'SELECT * FROM cards WHERE batch_id = ? AND runner_id = ?', (batch_id, runner_id),
    ).fetchone()
    if row is None:
        return None
    return _restore_card(connection, row)


def list_card_ids_for_batch(connection, batch_id) -> tuple[str, ...]:
    rows = connection.execute('SELECT run_id FROM cards WHERE batch_id = ? ORDER BY run_id', (batch_id,))
    return tuple(row['run_id'] for row in rows)
