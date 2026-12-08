from dataclasses import dataclass

from timing.progress import TimedPoint


@dataclass(frozen=True)
class SegmentDuration:
    segment_no: int
    from_point: str
    to_point: str
    duration_ms: int

    def as_dict(self):
        return {'segment_no': self.segment_no, 'from_point': self.from_point, 'to_point': self.to_point,
                'duration_ms': self.duration_ms}


def compute_segments(points: tuple[TimedPoint, ...]) -> tuple[SegmentDuration, SegmentDuration]:
    start, boundary, finish = points
    return (
        SegmentDuration(1, start.point_id, boundary.point_id, boundary.at_ms - start.at_ms),
        SegmentDuration(2, boundary.point_id, finish.point_id, finish.at_ms - boundary.at_ms),
    )
