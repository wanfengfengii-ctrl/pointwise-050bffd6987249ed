from dataclasses import dataclass

from startlist.cards import RunCard, load_card
from storage import ApiError
from timing.finish import FinishReceipt, get_finish_receipt


@dataclass(frozen=True)
class OriginalRunEvidence:
    card: RunCard
    finish: FinishReceipt


def require_original_finish(connection, run_id, receipt_id) -> OriginalRunEvidence:
    card = load_card(connection, run_id)
    receipt = get_finish_receipt(connection, receipt_id)
    if receipt is None:
        raise ApiError(409, 'finish_not_available', 'A complete finish receipt is required')
    if (receipt.run_id, receipt.edition_id) != (card.run_id, card.edition_id):
        raise ApiError(409, 'foreign_finish', 'The finish receipt belongs to another original run')
    return OriginalRunEvidence(card, receipt)
