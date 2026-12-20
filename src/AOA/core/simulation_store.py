"""Transactional storage for resumable Monte Carlo samples. No executable serialization."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing, contextmanager
from hashlib import sha256
from pathlib import Path


def encoded(value):
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    )


def signature(value):
    return sha256(encoded(value).encode("utf-8")).hexdigest()


@contextmanager
def database(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=10)) as db, db:
        yield db


class SeriesStore:
    """One stream per data/configuration signature. RNG and batch commit together."""

    def __init__(self, path: Path, key: str):
        self.path = path
        self.key = key
        with database(path) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS batches (stream TEXT, first_run INTEGER, rows_json TEXT, state TEXT, PRIMARY KEY(stream, first_run))"
            )

    def read(self, rng, limit):
        rows = []
        with database(self.path) as db:
            for start, raw, state in db.execute(
                "SELECT first_run, rows_json, state FROM batches WHERE stream=? ORDER BY first_run",
                (self.key,),
            ):
                batch = json.loads(raw)
                if (
                    start != len(rows)
                    or not batch
                    or any(r["run"] != start + i for i, r in enumerate(batch, 1))
                    or start + len(batch) > limit
                ):
                    raise ValueError("Niespójna numeracja prób w pliku wznowienia.")
                rows.extend(batch)
                rng.bit_generator.state = json.loads(state)
        return rows

    def append(self, start, rows, rng):
        if rows:
            with database(self.path) as db:
                db.execute(
                    "INSERT INTO batches VALUES(?,?,?,?)",
                    (
                        self.key,
                        start,
                        json.dumps(rows, allow_nan=False),
                        encoded(rng.bit_generator.state),
                    ),
                )
