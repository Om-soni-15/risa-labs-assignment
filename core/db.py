"""SQLite storage: cleaned source data plus app-owned tables (plan, tasks, audit log).

Source cleaning rules (from the dataset's Read me / Field guide):
  * Exact repeated stable IDs are import-retry copies -> keep one.
  * All timestamps are IST; stored as naive 'YYYY-MM-DD HH:MM:SS' IST text.
  * Nothing is filtered by person_type here; metrics decide (targets count EXTERNAL people only).
"""
from __future__ import annotations

import os

import sqlite3
from datetime import datetime
from pathlib import Path

import pandas as pd

_LOADED_MTIME = os.path.getmtime(__file__)  # lets app.py detect a stale in-memory copy after a deploy

ROOT = Path(__file__).resolve().parent.parent
RAW_XLSX = ROOT / "data" / "raw" / "attendee_dataset.xlsx"
DB_PATH = ROOT / "data" / "campusfest.db"

# sheet name -> (table name, stable id column)
SOURCE_SHEETS = {
    "Event": ("event", None),
    "Targets": ("targets", "target_version"),
    "Campaigns": ("campaigns", "campaign_id"),
    "Daily Marketing": ("daily_marketing", "activity_id"),
    "People": ("people", "person_id"),
    "Interest and Engagement": ("interactions", "interaction_id"),
    "Registrations": ("registrations", "registration_id"),
    "Registration History": ("registration_history", "history_id"),
    "Check-ins": ("checkins", "event_id"),
}

APP_SCHEMA = """
CREATE TABLE IF NOT EXISTS campaign_plan (
    campaign_id TEXT PRIMARY KEY,
    planned_budget_inr INTEGER,
    status TEXT NOT NULL DEFAULT 'active',      -- active | scale | fix | paused | stopped
    budget_basis TEXT,                          -- where the planned budget came from
    notes TEXT,
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS tasks (
    task_id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    description TEXT,
    campaign_id TEXT,
    owner_name TEXT,
    due_date TEXT,
    priority TEXT NOT NULL DEFAULT 'medium',    -- high | medium | low
    status TEXT NOT NULL DEFAULT 'todo',        -- todo | in_progress | done | blocked
    source TEXT NOT NULL DEFAULT 'manual',      -- manual | ai_copilot
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_log (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    at TEXT NOT NULL,
    actor TEXT NOT NULL,
    entity TEXT NOT NULL,
    entity_id TEXT,
    action TEXT NOT NULL,
    detail TEXT
);
"""

DATE_COLS = {
    "event": ["history_start", "history_end", "event_starts_at", "event_ends_at"],
    "targets": ["effective_at"],
    "campaigns": ["created_at", "planned_start_at", "planned_end_at"],
    "daily_marketing": ["activity_date"],
    "people": ["first_seen_at"],
    "interactions": ["occurred_at"],
    "registrations": ["registered_at"],
    "registration_history": ["effective_at"],
    "checkins": ["occurred_at"],
}


def now_ist() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def connect(db_path: Path | str = DB_PATH) -> sqlite3.Connection:
    con = sqlite3.connect(str(db_path), check_same_thread=False)
    con.row_factory = sqlite3.Row
    return con


def _clean(df: pd.DataFrame, table: str, id_col: str | None) -> tuple[pd.DataFrame, int]:
    before = len(df)
    if id_col:
        # Only drop EXACT copies of a stable ID; a same-ID row with different values would be a real conflict.
        df = df.drop_duplicates()
        conflicts = df[id_col].duplicated(keep=False)
        if conflicts.any():
            raise ValueError(f"{table}: {conflicts.sum()} rows share an ID but differ in content")
    for col in DATE_COLS.get(table, []):
        fmt = "%Y-%m-%d" if col == "activity_date" or col.startswith("history_") else "%Y-%m-%d %H:%M:%S"
        df[col] = pd.to_datetime(df[col]).dt.strftime(fmt)
    df = df.astype(object).where(df.notna(), None)
    return df, before - len(df)


def build_db(xlsx: Path | str = RAW_XLSX, db_path: Path | str = DB_PATH, seed_app: bool = True) -> dict:
    """(Re)build the database from the original workbook. Returns a cleaning report."""
    db_path = Path(db_path)
    if db_path.exists():
        db_path.unlink()
    con = connect(db_path)
    report = {}
    book = pd.ExcelFile(xlsx)
    for sheet, (table, id_col) in SOURCE_SHEETS.items():
        df, dropped = _clean(book.parse(sheet), table, id_col)
        df.to_sql(table, con, index=False)
        if id_col and table not in ("targets",):
            con.execute(f"CREATE UNIQUE INDEX ux_{table} ON {table}({id_col})")
        report[table] = {"rows_in_source": len(df) + dropped, "duplicates_removed": dropped, "rows_kept": len(df)}
    con.executescript(APP_SCHEMA)
    if seed_app:
        _seed_app(con)
    con.commit()
    con.close()
    return report


def _seed_app(con: sqlite3.Connection) -> None:
    """Seed the campaign plan. Per-campaign budgets are NOT in the source; we split the
    latest approved total budget in proportion to each campaign's actual net spend (an assumption)."""
    total_budget = con.execute(
        "SELECT marketing_budget_inr FROM targets ORDER BY effective_at DESC LIMIT 1").fetchone()[0]
    spend = pd.read_sql("SELECT campaign_id, SUM(marketing_spend_inr) s FROM daily_marketing GROUP BY campaign_id", con)
    spend["alloc"] = (spend.s / spend.s.sum() * total_budget / 1000).round() * 1000
    for r in spend.itertuples():
        con.execute(
            "INSERT INTO campaign_plan(campaign_id, planned_budget_inr, status, budget_basis, updated_at) VALUES (?,?,?,?,?)",
            (r.campaign_id, int(r.alloc), "active", "ASSUMPTION: total approved budget split by actual spend share", now_ist()))
    # Simulated execution backlog (NOT in source data) so the task manager starts realistic.
    seed_tasks = [
        ("Ambassador leaderboard + weekly payouts", "C01", "Meera Iyer", "2025-03-20", "medium", "done"),
        ("Launch referral reward tier (bring 3 friends)", "C05", "Dev Malhotra", "2025-03-18", "high", "done"),
        ("Cut Paid Social prospecting; review audience targeting", "C02", "Arjun Verma", "2025-03-22", "high", "todo"),
        ("Brief creators: add brochure CTA and event-day reminder", "C03", "Nisha Rao", "2025-03-25", "medium", "in_progress"),
        ("Onboard 5 more college clubs with group passes", "C04", "Meera Iyer", "2025-03-28", "high", "in_progress"),
        ("Publish line-up + venue FAQ page for search", "C06", "Arjun Verma", "2025-03-30", "medium", "todo"),
        ("Resolve waitlist: confirm or release waitlisted registrants", None, "Meera Iyer", "2025-04-08", "medium", "blocked"),
        ("WhatsApp reminder to confirmed registrants 48h before event", None, "Nisha Rao", "2025-04-10", "high", "todo"),
    ]
    for title, cid, owner, due, prio, status in seed_tasks:
        con.execute("INSERT INTO tasks(title, description, campaign_id, owner_name, due_date, priority, status, source, "
                    "created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (title, "Seeded example task (simulated, not from source data)", cid, owner, due, prio, status,
                     "seed (simulated)", now_ist(), now_ist()))
    con.execute("INSERT INTO audit_log(at, actor, entity, action, detail) VALUES (?,?,?,?,?)",
                (now_ist(), "system", "database", "seed", "Built from attendee_dataset.xlsx"))


def ensure_db(db_path: Path | str = DB_PATH) -> None:
    if not Path(db_path).exists():
        build_db(db_path=db_path)


def log(con: sqlite3.Connection, actor: str, entity: str, entity_id, action: str, detail: str = "") -> None:
    con.execute("INSERT INTO audit_log(at, actor, entity, entity_id, action, detail) VALUES (?,?,?,?,?,?)",
                (now_ist(), actor, entity, None if entity_id is None else str(entity_id), action, detail))


if __name__ == "__main__":
    import json
    print(json.dumps(build_db(), indent=2))
