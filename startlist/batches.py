from dataclasses import dataclass

from startlist.cards import list_card_ids_for_batch
from storage import ApiError


@dataclass(frozen=True)
class IssueBatch:
    batch_id: str


def find_or_open_batch(connection, batch_id) -> IssueBatch:
    connection.execute(
        'INSERT INTO batches (batch_id) VALUES (?) ON CONFLICT(batch_id) DO NOTHING',
        (batch_id,),
    )
    return IssueBatch(batch_id)


def get_batch_membership(connection, batch_id) -> tuple[str, ...]:
    row = connection.execute('SELECT batch_id FROM batches WHERE batch_id = ?', (batch_id,)).fetchone()
    if row is None:
        raise ApiError(404, 'unknown_batch', f'No issue batch {batch_id!r}')
    return list_card_ids_for_batch(connection, row['batch_id'])
