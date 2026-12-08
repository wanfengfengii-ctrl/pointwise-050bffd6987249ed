from dataclasses import dataclass

from storage import ApiError, identifier, integer


@dataclass(frozen=True)
class PenaltyRules:
    entries: tuple[tuple[str, int], ...]

    def amount_for(self, code: str) -> int:
        for candidate, amount in self.entries:
            if candidate == code:
                return amount
        raise ApiError(422, 'unknown_penalty', f'Penalty code {code!r} is absent from this edition')


def validate_penalty_rules(value) -> PenaltyRules:
    if type(value) is not dict:
        raise ApiError(422, 'invalid_penalties', 'Penalties must map codes to milliseconds')
    amounts = []
    for code, amount in value.items():
        code = identifier(code, 'penalty code')
        amount = integer(amount, 'penalty milliseconds')
        if amount < 0:
            raise ApiError(422, 'negative_penalty', f'Penalty {code!r} must be nonnegative')
        amounts.append((code, amount))
    return PenaltyRules(tuple(sorted(amounts)))
