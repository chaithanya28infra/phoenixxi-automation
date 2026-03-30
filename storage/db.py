"""
SQLite persistence for season runs (fixtures URL, team, report snapshot).
"""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

DEFAULT_DB_PATH = Path("data/season_history.db")


def _connect(path: Path | None = None) -> sqlite3.Connection:
    db_path = path or DEFAULT_DB_PATH
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def init_db(path: Path | None = None) -> None:
    conn = _connect(path)
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS season_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at REAL NOT NULL,
                season_label TEXT NOT NULL,
                fixtures_url TEXT NOT NULL,
                team_name TEXT NOT NULL,
                min_games INTEGER NOT NULL,
                match_count INTEGER NOT NULL,
                report_json TEXT NOT NULL
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def save_season_run(
    *,
    season_label: str,
    fixtures_url: str,
    team_name: str,
    min_games: int,
    match_count: int,
    report_records: list[dict],
    path: Path | None = None,
) -> int:
    init_db(path)
    conn = _connect(path)
    try:
        cur = conn.execute(
            """
            INSERT INTO season_runs (
                created_at, season_label, fixtures_url, team_name,
                min_games, match_count, report_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                time.time(),
                season_label.strip() or "(unnamed)",
                fixtures_url.strip(),
                team_name.strip(),
                int(min_games),
                int(match_count),
                json.dumps(report_records, ensure_ascii=False),
            ),
        )
        conn.commit()
        return int(cur.lastrowid)
    finally:
        conn.close()


def list_recent_runs(limit: int = 20, path: Path | None = None) -> list[dict]:
    init_db(path)
    conn = _connect(path)
    try:
        rows = conn.execute(
            """
            SELECT id, created_at, season_label, fixtures_url, team_name,
                   min_games, match_count
            FROM season_runs
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_run_report(run_id: int, path: Path | None = None) -> dict | None:
    init_db(path)
    conn = _connect(path)
    try:
        row = conn.execute(
            "SELECT * FROM season_runs WHERE id = ?",
            (run_id,),
        ).fetchone()
        if row is None:
            return None
        d = dict(row)
        d["report"] = json.loads(d["report_json"])
        del d["report_json"]
        return d
    finally:
        conn.close()
