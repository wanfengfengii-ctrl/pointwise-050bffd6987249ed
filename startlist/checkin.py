from dataclasses import asdict, dataclass

from storage import ApiError, identifier


@dataclass(frozen=True)
class RunnerCheckIn:
    runner_id: str
    checked_in: bool


def get_checkin(connection, runner_id) -> RunnerCheckIn | None:
    row = connection.execute(
        'SELECT checked_in FROM checkins WHERE runner_id = ?', (runner_id,),
    ).fetchone()
    if row is None:
        return None
    return RunnerCheckIn(runner_id, bool(row['checked_in']))


def record_checkin(connection, *, runner_id, checked_in):
    runner_id = identifier(runner_id, 'runner_id')
    if type(checked_in) is not bool:
        raise ApiError(422, 'invalid_field', 'checked_in must be a boolean')
    connection.execute(
        '''INSERT INTO checkins (runner_id, checked_in) VALUES (?, ?)
           ON CONFLICT(runner_id) DO UPDATE SET checked_in = excluded.checked_in''',
        (runner_id, int(checked_in)),
    )
    return asdict(RunnerCheckIn(runner_id, checked_in))


def require_checked_in(connection, runner_id) -> RunnerCheckIn:
    checkin = get_checkin(connection, runner_id)
    if checkin is None or not checkin.checked_in:
        raise ApiError(409, 'runner_not_checked_in', f'Runner {runner_id!r} is not checked in')
    return checkin
