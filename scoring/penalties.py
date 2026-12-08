from dataclasses import dataclass

from course.edition import get_edition
from storage import ApiError, identifier


@dataclass(frozen=True)
class PenaltyEntry:
    code: str
    edition_id: str
    amount_ms: int

    def as_dict(self):
        return {'code': self.code, 'edition_id': self.edition_id, 'amount_ms': self.amount_ms}


def resolve_penalties(connection, edition_id, selected_codes) -> tuple[PenaltyEntry, ...]:
    if type(selected_codes) is not list:
        raise ApiError(422, 'invalid_penalty_codes', 'penalty_codes must be an array')
    codes = sorted({identifier(code, 'penalty code') for code in selected_codes})
    edition = get_edition(connection, edition_id)
    return tuple(PenaltyEntry(code, edition.edition_id, edition.rules.amount_for(code)) for code in codes)
