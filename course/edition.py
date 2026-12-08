import json
from dataclasses import dataclass

from course.checkpoints import CheckpointSequence
from course.layout import CourseLayout, prepare_layout
from course.rules import PenaltyRules, validate_penalty_rules
from storage import ApiError, json_text


@dataclass(frozen=True)
class Edition:
    edition_id: str
    layout: CourseLayout
    rules: PenaltyRules

    def as_dict(self):
        return {'edition_id': self.edition_id, 'race_id': self.layout.race_id,
                'checkpoints': list(self.layout.checkpoints.points), 'penalties': dict(self.rules.entries)}


def freeze_edition(connection, *, race_id, checkpoints, penalties):
    layout = prepare_layout(race_id, checkpoints)
    rules = validate_penalty_rules(penalties)
    # Allocation and insertion use the caller's immediate write transaction.
    sequence = connection.execute('SELECT COALESCE(MAX(rowid), 0) + 1 FROM editions').fetchone()[0]
    edition = Edition(f'E{sequence}', layout, rules)
    connection.execute(
        '''INSERT INTO editions (rowid, edition_id, race_id, checkpoints_json, penalties_json)
           VALUES (?, ?, ?, ?, ?)''',
        (sequence, edition.edition_id, layout.race_id, json_text(layout.checkpoints.points),
         json_text(dict(rules.entries))),
    )
    return edition.as_dict()


def get_edition(connection, edition_id) -> Edition:
    row = connection.execute('SELECT * FROM editions WHERE edition_id = ?', (edition_id,)).fetchone()
    if row is None:
        raise ApiError(404, 'unknown_edition', f'No frozen edition {edition_id!r}')
    start, boundary, finish = json.loads(row['checkpoints_json'])
    layout = CourseLayout(row['race_id'], CheckpointSequence((start, boundary, finish)))
    rules = PenaltyRules(tuple(sorted(json.loads(row['penalties_json']).items())))
    return Edition(row['edition_id'], layout, rules)
