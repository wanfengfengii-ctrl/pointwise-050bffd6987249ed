from dataclasses import dataclass

from scoring.penalties import PenaltyEntry
from timing.segments import SegmentDuration


@dataclass(frozen=True)
class ScoreBreakdown:
    net_ms: int
    penalty_ms: int
    total_ms: int


def calculate_score(segments: tuple[SegmentDuration, SegmentDuration],
                    penalties: tuple[PenaltyEntry, ...]) -> ScoreBreakdown:
    net = sum(segment.duration_ms for segment in segments)
    penalty = sum(entry.amount_ms for entry in penalties)
    return ScoreBreakdown(net, penalty, net + penalty)
