from dataclasses import dataclass

from course.checkpoints import CheckpointSequence, validate_checkpoints
from storage import identifier


@dataclass(frozen=True)
class CourseLayout:
    race_id: str
    checkpoints: CheckpointSequence


def prepare_layout(race_id, checkpoints) -> CourseLayout:
    race_id = identifier(race_id, 'race_id')
    return CourseLayout(race_id, validate_checkpoints(checkpoints))
