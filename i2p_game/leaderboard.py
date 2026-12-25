"""Persistent scores for completed Endless runs."""

from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
import sqlite3

from .scoring import MAX_SCORE

SCORE_NAME_LIMIT = 16
LEADERBOARD_LIMIT = 10


@dataclass(frozen=True)
class Score:
    id: int
    name: str
    waves: int
    auditorium_hp: int
    score: int | None = None


class LeaderboardUnavailable(Exception):
    """The local leaderboard database could not be read or written."""


class Leaderboard:
    def __init__(self, path=None):
        self._path = Path(path) if path is not None else None

    @property
    def path(self):
        return self._path if self._path is not None else Path.home() / '.i2p_game' / 'leaderboard.sqlite3'

    @contextmanager
    def _database(self):
        try:
            path = self.path
        except (RuntimeError, OSError) as error:
            raise LeaderboardUnavailable from error
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with closing(sqlite3.connect(path)) as database, database:
                database.execute(f"""
                    CREATE TABLE IF NOT EXISTS endless_scores (
                        id INTEGER PRIMARY KEY,
                        name TEXT NOT NULL,
                        waves INTEGER NOT NULL CHECK (waves >= 0),
                        auditorium_hp INTEGER NOT NULL CHECK (auditorium_hp >= 0),
                        score INTEGER CHECK (typeof(score) = 'integer' AND score BETWEEN 0 AND {MAX_SCORE}
                                             OR score IS NULL)
                    )
                """)
                if not self._has_score_column(database):
                    database.execute('BEGIN IMMEDIATE')
                    if not self._has_score_column(database):
                        database.execute(f"""
                            ALTER TABLE endless_scores ADD COLUMN score INTEGER
                            CHECK (typeof(score) = 'integer' AND score BETWEEN 0 AND {MAX_SCORE}
                                   OR score IS NULL)
                        """)
                yield database
        except (OSError, sqlite3.Error) as error:
            raise LeaderboardUnavailable from error

    @staticmethod
    def _has_score_column(database):
        return any(column[1] == 'score' for column in database.execute('PRAGMA table_info(endless_scores)'))

    def add(self, name, waves, auditorium_hp, score=None):
        name = ''.join(character for character in name if character.isprintable())
        with self._database() as database:
            cursor = database.execute(
                'INSERT INTO endless_scores (name, waves, auditorium_hp, score) VALUES (?, ?, ?, ?)',
                (name.strip()[:SCORE_NAME_LIMIT] or 'Player', waves, auditorium_hp, score),
            )
            return cursor.lastrowid

    def top(self):
        with self._database() as database:
            rows = database.execute("""
                SELECT id, name, waves, auditorium_hp, score FROM endless_scores
                ORDER BY score DESC, waves DESC, auditorium_hp DESC, id ASC
                LIMIT ?
            """, (LEADERBOARD_LIMIT,))
            return tuple(Score(*row) for row in rows)
