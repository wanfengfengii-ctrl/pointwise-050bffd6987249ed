import json
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path


SCHEMA = '''
BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS editions (
    edition_id TEXT PRIMARY KEY NOT NULL,
    race_id TEXT NOT NULL,
    checkpoints_json TEXT NOT NULL,
    penalties_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS checkins (
    runner_id TEXT PRIMARY KEY NOT NULL,
    checked_in INTEGER NOT NULL CHECK (checked_in IN (0, 1))
);
CREATE TABLE IF NOT EXISTS batches (
    batch_id TEXT PRIMARY KEY NOT NULL
);
CREATE TABLE IF NOT EXISTS cards (
    run_id TEXT PRIMARY KEY NOT NULL,
    runner_id TEXT NOT NULL REFERENCES checkins(runner_id),
    edition_id TEXT NOT NULL REFERENCES editions(edition_id),
    batch_id TEXT NOT NULL REFERENCES batches(batch_id),
    issued_by TEXT NOT NULL UNIQUE,
    UNIQUE (batch_id, runner_id)
);
CREATE INDEX IF NOT EXISTS cards_by_batch ON cards (batch_id, run_id);
CREATE TABLE IF NOT EXISTS issue_receipts (
    operation_id TEXT PRIMARY KEY NOT NULL,
    edition_id TEXT NOT NULL REFERENCES editions(edition_id),
    batch_id TEXT NOT NULL REFERENCES batches(batch_id),
    runner_id TEXT NOT NULL REFERENCES checkins(runner_id),
    run_id TEXT NOT NULL REFERENCES cards(run_id),
    response_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS timed_points (
    run_id TEXT NOT NULL REFERENCES cards(run_id),
    position INTEGER NOT NULL CHECK (position BETWEEN 0 AND 2),
    operation_id TEXT NOT NULL UNIQUE,
    point_id TEXT NOT NULL,
    at_ms TEXT NOT NULL,
    PRIMARY KEY (run_id, position)
);
CREATE TABLE IF NOT EXISTS finish_receipts (
    receipt_id TEXT PRIMARY KEY NOT NULL,
    run_id TEXT NOT NULL UNIQUE REFERENCES cards(run_id),
    edition_id TEXT NOT NULL REFERENCES editions(edition_id),
    points_json TEXT NOT NULL,
    segments_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS timing_receipts (
    operation_id TEXT PRIMARY KEY NOT NULL REFERENCES timed_points(operation_id),
    run_id TEXT NOT NULL REFERENCES cards(run_id),
    point_id TEXT NOT NULL,
    at_ms TEXT NOT NULL,
    response_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS official_results (
    run_id TEXT PRIMARY KEY NOT NULL REFERENCES cards(run_id),
    receipt_id TEXT NOT NULL REFERENCES finish_receipts(receipt_id),
    result_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS boards (
    board_id TEXT PRIMARY KEY NOT NULL,
    batch_id TEXT NOT NULL REFERENCES batches(batch_id),
    rows_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sample_imports (
    sample_id TEXT PRIMARY KEY NOT NULL,
    manifest_json TEXT NOT NULL
);
COMMIT;
'''


class ApiError(Exception):
    def __init__(self, status, code, message, **details):
        super().__init__(message)
        self.status = status
        self.body = {'error': code, 'message': message, **details}


def identifier(value, field):
    if type(value) is not str or not value.strip() or '\x00' in value:
        raise ApiError(422, 'invalid_field', f'{field} must be a nonblank string')
    try:
        value.encode('utf-8')
    except UnicodeEncodeError as error:
        raise ApiError(422, 'invalid_field', f'{field} must be valid Unicode') from error
    return value


def integer(value, field):
    if type(value) is not int:
        raise ApiError(422, 'invalid_field', f'{field} must be an integer')
    return value


def json_text(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


class Database:
    def __init__(self, path):
        self.path = Path(path)
        with closing(self._connect()) as connection:
            connection.executescript(SCHEMA)

    def _connect(self):
        connection = sqlite3.connect(self.path, timeout=5.0, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute('PRAGMA foreign_keys = ON')
        return connection

    @contextmanager
    def transaction(self, *, write=False):
        with closing(self._connect()) as connection:
            connection.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            with connection:
                yield connection
