"""Persistent local scores for Endless runs and training drills."""

from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
import sqlite3

from .scoring import MAX_SCORE
from .training import movement_score

SCORE_NAME_LIMIT = 16
LEADERBOARD_LIMIT = 10


@dataclass(frozen=True)
class Score:
    id: int
    name: str
    waves: int
    auditorium_hp: int
    score: int | None = None


@dataclass(frozen=True)
class TrainingScore:
    id: int
    name: str
    difficulty: int
    score: int
    accuracy: float
    elapsed: float
    hits_taken: int


def clean_name(name):
    return ''.join(character for character in name if character.isprintable()).strip()[:SCORE_NAME_LIMIT] or 'Player'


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

    @staticmethod
    def _validate_score(score):
        if not isinstance(score, int) or not 0 <= score <= MAX_SCORE:
            raise LeaderboardUnavailable

    def add(self, name, waves, auditorium_hp, score=None):
        if score is not None:
            self._validate_score(score)
        with self._database() as database:
            cursor = database.execute(
                'INSERT INTO endless_scores (name, waves, auditorium_hp, score) VALUES (?, ?, ?, ?)',
                (clean_name(name), waves, auditorium_hp, score),
            )
            return cursor.lastrowid

    def top(self):
        with self._database() as database:
            rows = database.execute("""
                SELECT id, name, waves, auditorium_hp, min(score, ?) AS score FROM endless_scores
                ORDER BY score DESC, waves DESC, auditorium_hp DESC, id ASC
                LIMIT ?
            """, (MAX_SCORE, LEADERBOARD_LIMIT,))
            return tuple(Score(*row) for row in rows)

    @contextmanager
    def _training_database(self):
        with self._database() as database:
            if not self._has_table(database, 'training_scores_million'):
                if not database.in_transaction:
                    database.execute('BEGIN IMMEDIATE')
                if not self._has_table(database, 'training_scores_million'):
                    database.execute(f"""
                        CREATE TABLE training_scores_million (
                            id INTEGER PRIMARY KEY,
                            name TEXT NOT NULL,
                            drill TEXT NOT NULL CHECK (drill IN ('shooting', 'movement')),
                            difficulty INTEGER NOT NULL CHECK (difficulty BETWEEN 0 AND 2),
                            score INTEGER NOT NULL CHECK (typeof(score) = 'integer' AND score BETWEEN 0 AND {MAX_SCORE}),
                            accuracy REAL NOT NULL CHECK (accuracy BETWEEN 0 AND 1),
                            elapsed REAL NOT NULL CHECK (elapsed >= 0),
                            hits_taken INTEGER NOT NULL CHECK (hits_taken >= 0)
                        )
                    """)
                    if self._has_table(database, 'training_scores'):
                        database.execute("""
                            INSERT INTO training_scores_million
                                (id, name, drill, difficulty, score, accuracy, elapsed, hits_taken)
                            SELECT id, name, drill, difficulty, round(score * ? / 100.0),
                                   accuracy, elapsed, hits_taken
                            FROM training_scores
                        """, (MAX_SCORE,))
            yield database

    @staticmethod
    def _has_table(database, name):
        return database.execute(
            "SELECT 1 FROM sqlite_schema WHERE type = 'table' AND name = ?", (name,)
        ).fetchone() is not None

    def add_training(self, name, drill, difficulty, score, *, accuracy, elapsed, hits_taken):
        self._validate_score(score)
        with self._training_database() as database:
            cursor = database.execute("""
                INSERT INTO training_scores_million (name, drill, difficulty, score, accuracy, elapsed, hits_taken)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (clean_name(name), drill, difficulty, score, accuracy, elapsed, hits_taken))
            return cursor.lastrowid

    def top_training(self, drill, difficulty=None):
        with self._training_database() as database:
            database.create_function('movement_score', 3, movement_score, deterministic=True)
            rows = database.execute("""
                SELECT id, name, difficulty,
                       CASE drill WHEN 'movement' THEN movement_score(difficulty, elapsed, hits_taken)
                                  ELSE min(score, ?) END AS score,
                       accuracy, elapsed, hits_taken
                FROM training_scores_million
                WHERE drill = ? AND difficulty = coalesce(?, difficulty)
                ORDER BY score DESC, difficulty DESC, id ASC
                LIMIT ?
            """, (MAX_SCORE, drill, difficulty, LEADERBOARD_LIMIT))
            return tuple(TrainingScore(*row) for row in rows)
