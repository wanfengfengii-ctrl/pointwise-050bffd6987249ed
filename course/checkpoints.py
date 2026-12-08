from dataclasses import dataclass

from storage import ApiError, identifier


@dataclass(frozen=True)
class CheckpointSequence:
    points: tuple[str, str, str]

    def point_at(self, position: int) -> str:
        if not 0 <= position < len(self.points):
            raise IndexError(f'No checkpoint at position {position}')
        return self.points[position]


def validate_checkpoints(value) -> CheckpointSequence:
    if type(value) is not list or len(value) != 3:
        raise ApiError(422, 'invalid_checkpoints', 'Provide start, boundary and finish in order')
    start, boundary, finish = (identifier(point, 'checkpoint') for point in value)
    if len({start, boundary, finish}) != 3:
        raise ApiError(422, 'duplicate_checkpoint', 'Checkpoint identifiers must be distinct')
    return CheckpointSequence((start, boundary, finish))
