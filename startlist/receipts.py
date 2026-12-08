import json
from dataclasses import dataclass

from storage import ApiError, json_text


@dataclass(frozen=True)
class IssueReceipt:
    operation_id: str
    edition_id: str
    batch_id: str
    runner_id: str
    run_id: str
    response: dict


def load_issue_receipt(connection, operation_id) -> IssueReceipt | None:
    row = connection.execute(
        'SELECT * FROM issue_receipts WHERE operation_id = ?', (operation_id,),
    ).fetchone()
    if row is None:
        return None
    return IssueReceipt(row['operation_id'], row['edition_id'], row['batch_id'], row['runner_id'],
                        row['run_id'], json.loads(row['response_json']))


def save_issue_receipt(connection, receipt: IssueReceipt):
    connection.execute(
        '''INSERT INTO issue_receipts
           (operation_id, edition_id, batch_id, runner_id, run_id, response_json) VALUES (?, ?, ?, ?, ?, ?)''',
        (receipt.operation_id, receipt.edition_id, receipt.batch_id, receipt.runner_id,
         receipt.run_id, json_text(receipt.response)),
    )


def require_same_issue_request(receipt: IssueReceipt, edition_id, batch_id, runner_id):
    if (edition_id, batch_id, runner_id) != (receipt.edition_id, receipt.batch_id, receipt.runner_id):
        raise ApiError(409, 'issue_operation_conflict', 'Issue operation already has different parameters')
    return receipt.response
