"""Local SQLite historical snapshot store for CloudPilot FinOps trend tracking."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = Path(__file__).resolve().parents[2] / "dashboard" / "data" / "history.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS scan_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    generated_at TEXT NOT NULL,
    account_id TEXT NOT NULL,
    region TEXT NOT NULL,
    scanned_regions_count INTEGER NOT NULL DEFAULT 1,
    monthly_spend_usd REAL NOT NULL,
    potential_savings_usd REAL NOT NULL,
    health_score INTEGER NOT NULL,
    resource_count INTEGER NOT NULL,
    open_recommendations INTEGER NOT NULL,
    drift_items INTEGER NOT NULL,
    co2_kg_month REAL NOT NULL DEFAULT 0.0
);
CREATE INDEX IF NOT EXISTS idx_snapshots_account_time
    ON scan_snapshots(account_id, generated_at DESC);
"""


def _connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.executescript(_SCHEMA)
    return conn


def record_snapshot(report: dict[str, Any], db_path: Path = DEFAULT_DB_PATH) -> None:
    """Persist a live FinOps scan snapshot into local SQLite history."""
    service_dist = report.get("service_distribution") or {}
    resource_count = sum(int(v) for v in service_dist.values())
    scanned_regions = report.get("scanned_regions") or [report.get("region", "unknown")]
    co2 = float((report.get("greenops") or {}).get("estimated_co2_kg_month", 0.0))

    with _connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO scan_snapshots (
                generated_at, account_id, region, scanned_regions_count,
                monthly_spend_usd, potential_savings_usd, health_score,
                resource_count, open_recommendations, drift_items, co2_kg_month
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(report.get("generated_at", "")),
                str(report.get("account_id", "")),
                str(report.get("region", "")),
                len(scanned_regions),
                float(report.get("total_monthly_spend_usd", 0.0)),
                float(report.get("potential_monthly_savings_usd", 0.0)),
                int(report.get("health_score", 0)),
                resource_count,
                len(report.get("recommendations") or []),
                len(report.get("drift_items") or []),
                co2,
            ),
        )


def get_history(
    account_id: str | None = None,
    limit: int = 30,
    db_path: Path = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    """Fetch chronological scan history (oldest -> newest) for trend charts."""
    if not db_path.exists():
        return []
    with _connect(db_path) as conn:
        if account_id:
            rows = conn.execute(
                """
                SELECT * FROM scan_snapshots
                WHERE account_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (account_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT * FROM scan_snapshots
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
    return [dict(r) for r in reversed(rows)]
