"""Commit SQLite decisions before acknowledgment and replay them in sequence on startup."""

import json
import sqlite3
from pathlib import Path


class Journal:
    def __init__(self, path):
        if path != ':memory:':
            target = Path(path).expanduser()
            target.parent.mkdir(parents=True, exist_ok=True)
            path = str(target)
        self.db = sqlite3.connect(path)
        self.failed = False
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.execute('PRAGMA synchronous=FULL')
        self.db.execute('''
            CREATE TABLE IF NOT EXISTS decisions (
                session TEXT NOT NULL,
                seq INTEGER NOT NULL,
                digest BLOB NOT NULL,
                event TEXT NOT NULL,
                response TEXT NOT NULL,
                rules TEXT,
                PRIMARY KEY (session, seq)
            ) WITHOUT ROWID
        ''')
        self.db.commit()

    def load(self):
        rows = self.db.execute(
            'SELECT digest, event, response, rules FROM decisions ORDER BY session, seq'
        )
        for digest, event, response, rules in rows:
            yield digest, json.loads(event), tuple(json.loads(response)), json.loads(rules) if rules else None

    def append(self, event, digest, response, rules):
        with self.db:
            self.db.execute(
                'INSERT INTO decisions VALUES (?, ?, ?, ?, ?, ?)',
                (event['session_id'], event['seq'], digest, json.dumps(event), json.dumps(response),
                 json.dumps(rules) if rules is not None else None),
            )

    def close(self):
        self.db.close()
