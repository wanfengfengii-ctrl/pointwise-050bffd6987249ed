from dataclasses import dataclass

from scoring.records import OfficialResult


@dataclass(frozen=True)
class RankedResult:
    rank: int
    result: OfficialResult

    def as_dict(self):
        return {'rank': self.rank, **self.result.as_dict()}


def rank_results(results) -> tuple[RankedResult, ...]:
    ordered = sorted(results, key=lambda result: (result.total_ms, result.run_id))
    ranked = []
    previous_total = None
    rank = 0
    for position, result in enumerate(ordered, start=1):
        if result.total_ms != previous_total:
            rank = position
            previous_total = result.total_ms
        ranked.append(RankedResult(rank, result))
    return tuple(ranked)
