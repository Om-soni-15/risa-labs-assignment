"""All writes go through here: validated, persisted to SQLite, and recorded in audit_log.
The audit_log max id doubles as the data version that invalidates analytics caches."""
from __future__ import annotations

import os

import sqlite3
from datetime import date, datetime

import pandas as pd

from . import db

_LOADED_MTIME = os.path.getmtime(__file__)  # lets app.py detect a stale in-memory copy after a deploy

TASK_STATUSES = ["todo", "in_progress", "blocked", "done"]
PRIORITIES = ["high", "medium", "low"]
PLAN_STATUSES = ["active", "scale", "fix", "paused", "stopped"]
REG_STATUSES = ["interested", "confirmed", "waitlisted", "cancelled"]


class ValidationError(ValueError):
    pass


def data_version(con: sqlite3.Connection) -> int:
    return con.execute("SELECT COALESCE(MAX(log_id), 0) FROM audit_log").fetchone()[0]


def _campaign_ids(con) -> set:
    return {r[0] for r in con.execute("SELECT campaign_id FROM campaigns")}


def _check_date(s, field, allow_empty=True):
    if s in (None, "") and allow_empty:
        return None
    try:
        return pd.Timestamp(s).strftime("%Y-%m-%d")
    except Exception as e:  # noqa: BLE001
        raise ValidationError(f"{field}: '{s}' is not a valid date") from e


# ------------------------------------------------------------------ tasks
def create_task(con, title: str, description: str = "", campaign_id: str | None = None, owner_name: str | None = None,
                due_date: str | None = None, priority: str = "medium", status: str = "todo",
                source: str = "manual", actor: str = "user") -> int:
    if not title or not title.strip():
        raise ValidationError("title is required")
    if campaign_id and campaign_id not in _campaign_ids(con):
        raise ValidationError(f"unknown campaign_id {campaign_id}")
    if priority not in PRIORITIES:
        raise ValidationError(f"priority must be one of {PRIORITIES}")
    if status not in TASK_STATUSES:
        raise ValidationError(f"status must be one of {TASK_STATUSES}")
    now = db.now_ist()
    cur = con.execute(
        "INSERT INTO tasks(title, description, campaign_id, owner_name, due_date, priority, status, source, created_at, updated_at)"
        " VALUES (?,?,?,?,?,?,?,?,?,?)",
        (title.strip(), description, campaign_id or None, owner_name or None, _check_date(due_date, "due_date"),
         priority, status, source, now, now))
    db.log(con, actor, "task", cur.lastrowid, "create", title)
    con.commit()
    return cur.lastrowid


def update_task(con, task_id: int, actor: str = "user", **fields) -> None:
    allowed = {"title", "description", "campaign_id", "owner_name", "due_date", "priority", "status"}
    fields = {k: v for k, v in fields.items() if k in allowed}
    if not fields:
        return
    if "status" in fields and fields["status"] not in TASK_STATUSES:
        raise ValidationError(f"status must be one of {TASK_STATUSES}")
    if "priority" in fields and fields["priority"] not in PRIORITIES:
        raise ValidationError(f"priority must be one of {PRIORITIES}")
    if fields.get("campaign_id") and fields["campaign_id"] not in _campaign_ids(con):
        raise ValidationError(f"unknown campaign_id {fields['campaign_id']}")
    if "due_date" in fields:
        fields["due_date"] = _check_date(fields["due_date"], "due_date")
    old = con.execute("SELECT * FROM tasks WHERE task_id=?", (task_id,)).fetchone()
    if old is None:
        raise ValidationError(f"task {task_id} not found")
    changed = {k: v for k, v in fields.items() if old[k] != v}
    if not changed:
        return
    sets = ", ".join(f"{k}=?" for k in changed) + ", updated_at=?"
    con.execute(f"UPDATE tasks SET {sets} WHERE task_id=?", (*changed.values(), db.now_ist(), task_id))
    db.log(con, actor, "task", task_id, "update", "; ".join(f"{k}: {old[k]} -> {v}" for k, v in changed.items()))
    con.commit()


def delete_task(con, task_id: int, actor: str = "user") -> None:
    con.execute("DELETE FROM tasks WHERE task_id=?", (task_id,))
    db.log(con, actor, "task", task_id, "delete")
    con.commit()


# ------------------------------------------------------------------ campaigns & plan
def update_plan(con, campaign_id: str, actor: str = "user", planned_budget_inr=None, status=None, notes=None,
                owner_name=None) -> None:
    if campaign_id not in _campaign_ids(con):
        raise ValidationError(f"unknown campaign_id {campaign_id}")
    old = dict(con.execute("SELECT * FROM campaign_plan WHERE campaign_id=?", (campaign_id,)).fetchone() or {})
    changes = []
    if planned_budget_inr is not None:
        b = int(planned_budget_inr)
        if b < 0:
            raise ValidationError("budget cannot be negative")
        if old.get("planned_budget_inr") != b:
            con.execute("UPDATE campaign_plan SET planned_budget_inr=?, budget_basis=? WHERE campaign_id=?",
                        (b, f"Set by {actor} on {db.now_ist()[:10]}", campaign_id))
            changes.append(f"budget: {old.get('planned_budget_inr')} -> {b}")
    if status is not None:
        if status not in PLAN_STATUSES:
            raise ValidationError(f"status must be one of {PLAN_STATUSES}")
        if old.get("status") != status:
            con.execute("UPDATE campaign_plan SET status=? WHERE campaign_id=?", (status, campaign_id))
            changes.append(f"status: {old.get('status')} -> {status}")
    if notes is not None and old.get("notes") != notes:
        con.execute("UPDATE campaign_plan SET notes=? WHERE campaign_id=?", (notes, campaign_id))
        changes.append("notes updated")
    if owner_name and owner_name != con.execute("SELECT owner_name FROM campaigns WHERE campaign_id=?", (campaign_id,)).fetchone()[0]:
        con.execute("UPDATE campaigns SET owner_name=? WHERE campaign_id=?", (owner_name, campaign_id))
        changes.append(f"owner -> {owner_name}")
    if changes:
        con.execute("UPDATE campaign_plan SET updated_at=? WHERE campaign_id=?", (db.now_ist(), campaign_id))
        db.log(con, actor, "campaign_plan", campaign_id, "update", "; ".join(changes))
        con.commit()


def create_campaign(con, campaign_name: str, channel: str, owner_name: str, target_audience: str = "",
                    objective: str = "", planned_start_at: str | None = None, planned_end_at: str | None = None,
                    planned_budget_inr: int = 0, actor: str = "user") -> str:
    if not campaign_name.strip():
        raise ValidationError("campaign_name is required")
    if con.execute("SELECT 1 FROM campaigns WHERE lower(campaign_name)=lower(?)", (campaign_name.strip(),)).fetchone():
        raise ValidationError("a campaign with this name already exists")
    nums = [int(c[1:]) for c in _campaign_ids(con) if c[1:].isdigit()]
    cid = f"C{max(nums, default=0) + 1:02d}"
    now = db.now_ist()
    start = (_check_date(planned_start_at, "planned_start_at") or now[:10]) + " 09:00:00"
    end = (_check_date(planned_end_at, "planned_end_at") or "2025-04-13") + " 20:00:00"
    con.execute("INSERT INTO campaigns(campaign_name, channel, target_audience, objective, owner_name, created_at, "
                "planned_start_at, planned_end_at, campaign_id, owner_id) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (campaign_name.strip(), channel, target_audience, objective, owner_name, now, start, end, cid, None))
    con.execute("INSERT INTO campaign_plan(campaign_id, planned_budget_inr, status, budget_basis, updated_at) VALUES (?,?,?,?,?)",
                (cid, int(planned_budget_inr), "active", f"Set by {actor} at creation", now))
    db.log(con, actor, "campaign", cid, "create", campaign_name)
    con.commit()
    return cid


# ------------------------------------------------------------------ source-data edits (simulate new actuals)
def add_daily_marketing(con, campaign_id: str, activity_date: str, impressions=0, clicks=0, reported_reach=0,
                        landing_page_sessions=0, registration_starts=0, marketing_spend_inr=0, actor="user") -> str:
    row = con.execute("SELECT campaign_name, owner_name, owner_id FROM campaigns WHERE campaign_id=?", (campaign_id,)).fetchone()
    if row is None:
        raise ValidationError(f"unknown campaign_id {campaign_id}")
    day = _check_date(activity_date, "activity_date", allow_empty=False)
    nums = dict(impressions=impressions, clicks=clicks, reported_reach=reported_reach,
                landing_page_sessions=landing_page_sessions, registration_starts=registration_starts)
    if any(int(v) < 0 for v in nums.values()):
        raise ValidationError("activity counts cannot be negative (spend may be negative for credits)")
    n = con.execute("SELECT COUNT(*) FROM daily_marketing WHERE activity_id LIKE 'AD-MAN-%'").fetchone()[0] + 1
    aid = f"AD-MAN-{n:04d}"
    con.execute("INSERT INTO daily_marketing(campaign_name, owner_name, activity_date, impressions, clicks, reported_reach, "
                "landing_page_sessions, registration_starts, marketing_spend_inr, platform, activity_id, campaign_id, owner_id) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (row[0], row[1], day, *(int(v) for v in nums.values()), int(marketing_spend_inr), "manual entry", aid,
                 campaign_id, row[2]))
    db.log(con, actor, "daily_marketing", aid, "create", f"{campaign_id} {day} spend {marketing_spend_inr}")
    con.commit()
    return aid


def set_registration_status(con, registration_id: str, status: str, effective_at: str, actor="user") -> str:
    if status not in REG_STATUSES:
        raise ValidationError(f"status must be one of {REG_STATUSES}")
    reg = con.execute("SELECT * FROM registrations WHERE registration_id=?", (registration_id,)).fetchone()
    if reg is None:
        raise ValidationError(f"registration {registration_id} not found")
    ts = pd.Timestamp(effective_at).strftime("%Y-%m-%d %H:%M:%S")
    if ts < reg["registered_at"]:
        raise ValidationError("status cannot take effect before the registration was created")
    n = con.execute("SELECT COUNT(*) FROM registration_history WHERE history_id LIKE 'RH-MAN-%'").fetchone()[0] + 1
    hid = f"RH-MAN-{n:05d}"
    con.execute("INSERT INTO registration_history(person_name, campaign_name, owner_name, effective_at, status, history_id, "
                "registration_id, person_id, campaign_id, owner_id) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (reg["person_name"], reg["campaign_name"], reg["owner_name"], ts, status, hid, registration_id,
                 reg["person_id"], reg["campaign_id"], reg["owner_id"]))
    db.log(con, actor, "registration", registration_id, "status", f"{status} @ {ts}")
    con.commit()
    return hid


def add_target_version(con, effective_at: str, identified_people_goal: int, registration_goal: int, visitor_goal: int,
                       marketing_budget_inr: int, label: str, actor="user") -> None:
    vals = [identified_people_goal, registration_goal, visitor_goal, marketing_budget_inr]
    if any(int(v) < 0 for v in vals):
        raise ValidationError("targets cannot be negative")
    ts = pd.Timestamp(effective_at).strftime("%Y-%m-%d %H:%M:%S")
    con.execute("INSERT INTO targets(effective_at, identified_external_people_goal, registration_goal, "
                "unique_external_visitors_goal, marketing_budget_inr, target_version) VALUES (?,?,?,?,?,?)",
                (ts, *(int(v) for v in vals), label or f"Revision {ts[:10]}"))
    db.log(con, actor, "targets", label, "create", f"from {ts}: people {vals[0]}, regs {vals[1]}, visitors {vals[2]}, budget {vals[3]}")
    con.commit()


def reset_database(con_path=db.DB_PATH, xlsx=db.RAW_XLSX) -> dict:
    return db.build_db(xlsx=xlsx, db_path=con_path)
