from course.edition import get_edition
from startlist.batches import find_or_open_batch
from startlist.cards import RunCard, find_card_for_runner, store_card
from startlist.checkin import require_checked_in
from startlist.receipts import IssueReceipt, load_issue_receipt, require_same_issue_request, save_issue_receipt
from storage import identifier


def issue_card(connection, *, edition_id, batch_id, runner_id, operation_id):
    edition_id = identifier(edition_id, 'edition_id')
    batch_id = identifier(batch_id, 'batch_id')
    runner_id = identifier(runner_id, 'runner_id')
    operation_id = identifier(operation_id, 'operation_id')

    prior = load_issue_receipt(connection, operation_id)
    if prior is not None:
        return require_same_issue_request(prior, edition_id, batch_id, runner_id)

    edition = get_edition(connection, edition_id)
    card = find_card_for_runner(connection, batch_id, runner_id)
    if card is None:
        checkin = require_checked_in(connection, runner_id)
        batch = find_or_open_batch(connection, batch_id)
        card = RunCard(f'run:{operation_id}', checkin.runner_id, edition.edition_id,
                       batch.batch_id, operation_id, edition.layout.checkpoints)
        store_card(connection, card)

    response = card.as_dict()
    save_issue_receipt(connection, IssueReceipt(operation_id, edition_id, batch_id, runner_id,
                                                card.run_id, response))
    return response
