from dataclasses import dataclass

from scoring.records import OfficialResult, list_official_results
from startlist.batches import get_batch_membership


@dataclass(frozen=True)
class BatchReadiness:
    batch_id: str
    members: tuple[str, ...]
    results: tuple[OfficialResult, ...]
    missing_run_ids: tuple[str, ...]


def check_batch_readiness(connection, batch_id) -> BatchReadiness:
    members = get_batch_membership(connection, batch_id)
    results = list_official_results(connection, members)
    scored_ids = {result.run_id for result in results}
    missing = tuple(run_id for run_id in members if run_id not in scored_ids)
    return BatchReadiness(batch_id, members, results, missing)
