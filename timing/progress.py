from dataclasses import dataclass


@dataclass(frozen=True)
class TimedPoint:
    position: int
    operation_id: str
    point_id: str
    at_ms: int

    def as_dict(self):
        return {'position': self.position, 'operation_id': self.operation_id,
                'point_id': self.point_id, 'at_ms': self.at_ms}


@dataclass(frozen=True)
class RunProgress:
    run_id: str
    points: tuple[TimedPoint, ...]

    @property
    def next_position(self) -> int:
        return len(self.points)

    @property
    def complete(self) -> bool:
        return self.next_position == 3


def load_progress(connection, run_id) -> RunProgress:
    rows = connection.execute(
        '''SELECT position, operation_id, point_id, at_ms FROM timed_points
           WHERE run_id = ? ORDER BY position''',
        (run_id,),
    )
    points = tuple(TimedPoint(row['position'], row['operation_id'], row['point_id'], int(row['at_ms']))
                   for row in rows)
    return RunProgress(run_id, points)


def append_point(connection, progress: RunProgress, *, operation_id, point_id, at_ms) -> RunProgress:
    point = TimedPoint(progress.next_position, operation_id, point_id, at_ms)
    # Decimal text preserves exact ticks outside SQLite's signed integer range.
    connection.execute(
        '''INSERT INTO timed_points (run_id, position, operation_id, point_id, at_ms)
           VALUES (?, ?, ?, ?, ?)''',
        (progress.run_id, point.position, point.operation_id, point.point_id, str(point.at_ms)),
    )
    return RunProgress(progress.run_id, (*progress.points, point))
