"""Історія запусків у SQLite: журнал для метрик і зворотного зв'язку."""

import json
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id          TEXT PRIMARY KEY,
    kind        TEXT NOT NULL CHECK (kind IN ('ask', 'team')),
    created     TEXT NOT NULL,
    input       TEXT NOT NULL,
    output      TEXT,
    llm_calls   INTEGER,
    tokens      INTEGER,
    seconds     REAL,
    stop_reason TEXT,
    rating      INTEGER CHECK (rating IN (0, 1)),
    saved_path  TEXT,
    details     TEXT
)
"""


class HistoryStore:
    """Зберігає історію запусків, оцінки та метрики системи."""

    def __init__(self, path: Path | str):
        self.path = str(path)

        with self._connect() as db:
            db.execute(SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        return db

    def add(
        self,
        kind: str,
        input_text: str,
        output: str,
        llm_calls: int,
        tokens: int,
        seconds: float,
        stop_reason: str = "",
        details: dict | None = None,
    ) -> str:
        """Додає новий запуск до історії."""

        # Узгодження типів із наявною схемою SQLite
        kind_mapping = {
            "knowledge_question": "ask",
            "code_review": "team",
        }
        kind = kind_mapping.get(kind, kind)

        run_id = uuid.uuid4().hex[:12]

        with self._connect() as db:
            db.execute(
                """
                INSERT INTO runs (
                    id, kind, created, input, output,
                    llm_calls, tokens, seconds,
                    stop_reason, details
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    kind,
                    datetime.now().isoformat(timespec="seconds"),
                    input_text,
                    output,
                    llm_calls,
                    tokens,
                    seconds,
                    stop_reason,
                    json.dumps(details or {}, ensure_ascii=False),
                ),
            )

        return run_id

    def rate(self, run_id: str, rating: int) -> None:
        """Зберігає оцінку результату: 0 або 1."""

        if rating not in (0, 1):
            raise ValueError("Оцінка має бути 0 або 1.")

        with self._connect() as db:
            db.execute(
                "UPDATE runs SET rating = ? WHERE id = ?",
                (rating, run_id),
            )

    def mark_saved(self, run_id: str, path: str) -> None:
        """Позначає звіт як збережений у сховищі."""

        with self._connect() as db:
            db.execute(
                "UPDATE runs SET saved_path = ? WHERE id = ?",
                (path, run_id),
            )

    def get(self, run_id: str) -> dict | None:
        """Отримує один запис історії за ідентифікатором."""

        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM runs WHERE id = ?",
                (run_id,),
            ).fetchone()

        return dict(row) if row else None

    def summary(self) -> dict:
        """Обчислює загальні метрики всіх запусків."""

        with self._connect() as db:
            row = db.execute(
                """
                SELECT
                    COUNT(*) AS runs,
                    AVG(llm_calls) AS avg_calls,
                    AVG(seconds) AS avg_seconds,
                    SUM(tokens) AS tokens,
                    AVG(rating) AS positive_share,
                    SUM(saved_path IS NOT NULL) AS saved
                FROM runs
                """
            ).fetchone()

        return dict(row)

    def list_runs(self, limit: int = 100) -> list[dict]:
        """Повертає останні запуски."""

        if limit < 1:
            raise ValueError("limit має бути додатним числом.")

        with self._connect() as db:
            rows = db.execute(
                """
                SELECT
                    id, kind, created, input, output,
                    llm_calls, tokens, seconds,
                    stop_reason, rating, saved_path, details
                FROM runs
                ORDER BY created DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()

        return [dict(row) for row in rows]

    def get_metrics(self) -> dict:
        """Повертає агреговані метрики для інтерфейсу."""

        data = self.summary()

        return {
            "total_runs": data["runs"] or 0,
            "avg_calls": round(data["avg_calls"] or 0, 2),
            "avg_seconds": round(data["avg_seconds"] or 0, 3),
            "total_tokens": data["tokens"] or 0,
            "positive_share": round(
                (data["positive_share"] or 0) * 100,
                1,
            ),
            "saved_reports": data["saved"] or 0,
        }
