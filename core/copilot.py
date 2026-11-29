"""AI Growth Copilot: an LLM agent that answers ONLY through tools over the live app database.

Design:
  * The model never sees a static data dump; every number comes from a tool call computed by core.metrics
    (or a read-only SQL query), at the as-of date the user selected. Changed data => changed answers.
  * Arithmetic goes through the `calculate` tool, not model mental math.
  * Writes (tasks, plan changes) are PROPOSED by the model and executed only after the user clicks Confirm.
  * The system prompt lists what the data does NOT contain so the model can say "the data can't answer that".
"""
from __future__ import annotations

import ast
import json
import math
import operator
import os
import sqlite3
import uuid
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from . import actions, db, metrics as m

_LOADED_MTIME = os.path.getmtime(__file__)  # lets app.py detect a stale in-memory copy after a deploy

DEFAULT_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash")
_SKIP = ("lite", "preview", "exp", "tts", "image", "live", "audio", "embedding", "thinking")
MAX_STEPS = 8            # model <-> tool round trips per question
CALL_TIMEOUT_S = 60      # one Gemini request
TURN_DEADLINE_S = 150    # a whole answer, including tool calls


# ------------------------------------------------------------------ JSON helpers
def jsonable(x):
    if isinstance(x, dict):
        return {str(k): jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [jsonable(v) for v in x]
    if isinstance(x, pd.DataFrame):
        return [jsonable(r) for r in x.to_dict(orient="records")]
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.floating, float)):
        return None if (x is None or math.isnan(x)) else round(float(x), 4)
    if isinstance(x, (pd.Timestamp,)):
        return str(x)
    if isinstance(x, (np.bool_,)):
        return bool(x)
    if x is pd.NaT:
        return None
    return x


# ------------------------------------------------------------------ safe calculator
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Pow: operator.pow, ast.Mod: operator.mod, ast.FloorDiv: operator.floordiv,
        ast.USub: operator.neg, ast.UAdd: operator.pos}
_FUNCS = {"round": round, "min": min, "max": max, "abs": abs, "sum": lambda *a: sum(a), "sqrt": math.sqrt}


def safe_eval(expr: str) -> float:
    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.operand))
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in _FUNCS:
            return _FUNCS[n.func.id](*[ev(a) for a in n.args])
        raise ValueError("only numbers, + - * / ** % //, round/min/max/abs/sum/sqrt are allowed")
    if len(expr) > 500:
        raise ValueError("expression too long")
    return ev(ast.parse(expr.replace(",", "").replace("₹", ""), mode="eval"))


# ------------------------------------------------------------------ tool implementations
@dataclass
class Proposal:
    proposal_id: str
    kind: str           # create_task | update_campaign_plan
    payload: dict
    rationale: str
    status: str = "pending"   # pending | confirmed | rejected
    result: str | None = None


@dataclass
class ToolBox:
    con: sqlite3.Connection
    db_path: Path
    asof: str
    assumptions: dict = field(default_factory=dict)
    proposals: dict = field(default_factory=dict)
    trace: list = field(default_factory=list)

    def data(self) -> m.Data:
        return m.load(self.con)

    def _d(self, as_of):
        return as_of or self.asof

    # -- read tools
    def get_overview(self, as_of: str | None = None):
        return m.overview(self.data(), self._d(as_of), self.assumptions)

    def get_campaign_metrics(self, as_of: str | None = None, campaign: str | None = None):
        t = m.campaign_table(self.data(), self._d(as_of))
        if campaign:
            mask = (t.campaign_id.str.lower() == campaign.lower()) | t.campaign_name.str.lower().str.contains(campaign.lower())
            t = t[mask]
            if t.empty:
                return {"error": f"no campaign matches '{campaign}'", "known_campaigns": m.campaign_table(self.data(), self._d(as_of)).campaign_name.tolist()}
        return {"as_of": self._d(as_of), "campaigns": t,
                "notes": "impressions/clicks/sessions/form_starts_anon are anonymous event counts, not people. "
                         "planned_budget_inr is an app plan value (initially an assumption), not source data."}

    def diagnose_performance(self, as_of: str | None = None):
        d = self.data()
        a = self._d(as_of)
        return {"as_of": a, "phase": m.phase(d, a), "recommendations": m.scale_fix_stop(d, a),
                "funnel_stage_gaps": m.diagnose(d, a),
                "rules": "post-event metric = cost per verified visitor; pre-event = cost per confirmed registrant. "
                         "SCALE if <=0.8x portfolio avg, STOP/CUT if >=1.5x, FIX if a funnel stage is >=15% below "
                         "portfolio or (pre-event) brochure share < 0.75x portfolio (show-up risk)."}

    def get_trend(self, as_of: str | None = None, campaign_id: str | None = None, granularity: str = "week"):
        s = m.daily_series(self.data(), self._d(as_of), campaign_id)
        if granularity == "week":
            s = s.set_index("date").resample("W-SUN").agg(
                {"new_people": "sum", "new_registrations": "sum", "spend_inr": "sum", "clicks": "sum",
                 "cum_people": "last", "cum_registrations": "last", "cum_spend_inr": "last"}).reset_index()
            s["date"] = s.date.dt.strftime("week ending %Y-%m-%d")
        else:
            s["date"] = s.date.dt.strftime("%Y-%m-%d")
            s = s.tail(60)
        return {"campaign_id": campaign_id or "all", "series": s}

    def compare_dates(self, date_a: str, date_b: str):
        return m.compare_snapshots(self.data(), date_a, date_b)

    def simulate_budget_change(self, changes: list, as_of: str | None = None, diminishing_returns: float = 0.3):
        ch = {c["campaign_id"]: float(c["change_inr"]) for c in changes}
        return m.simulate_allocation(self.data(), self._d(as_of), ch, diminishing_returns, self.assumptions)

    def list_tasks(self, status: str | None = None, campaign_id: str | None = None):
        t = pd.read_sql("SELECT * FROM tasks", self.con)
        if status:
            t = t[t.status == status]
        if campaign_id:
            t = t[t.campaign_id == campaign_id]
        t["overdue_vs_as_of"] = (t.due_date < self.asof) & (t.status != "done")
        return {"as_of": self.asof, "count": len(t), "tasks": t}

    def run_sql(self, query: str):
        q = query.strip().rstrip(";")
        if ";" in q or not q.lower().lstrip("(").startswith(("select", "with")):
            return {"error": "only a single read-only SELECT/WITH statement is allowed"}
        ro = sqlite3.connect(f"file:{self.db_path}?mode=ro", uri=True)
        steps = {"n": 0}

        def guard():
            steps["n"] += 1
            return 1 if steps["n"] > 20000 else 0  # abort runaway queries
        ro.set_progress_handler(guard, 1000)
        try:
            cur = ro.execute(q)
            cols = [c[0] for c in cur.description]
            rows = cur.fetchmany(201)
        except sqlite3.Error as e:
            return {"error": f"SQL error: {e}"}
        finally:
            ro.close()
        return {"columns": cols, "rows": [list(r) for r in rows[:200]], "row_count": min(len(rows), 200),
                "truncated": len(rows) > 200}

    def calculate(self, expression: str):
        try:
            return {"expression": expression, "result": safe_eval(expression)}
        except Exception as e:  # noqa: BLE001
            return {"error": str(e)}

    # -- write proposals (executed only after user confirmation in the UI)
    def propose_task(self, title: str, rationale: str, description: str = "", campaign_id: str | None = None,
                     owner_name: str | None = None, due_date: str | None = None, priority: str = "medium"):
        pid = uuid.uuid4().hex[:8]
        payload = dict(title=title, description=description, campaign_id=campaign_id, owner_name=owner_name,
                       due_date=due_date, priority=priority if priority in actions.PRIORITIES else "medium")
        if campaign_id and campaign_id not in set(pd.read_sql("SELECT campaign_id FROM campaigns", self.con).campaign_id):
            return {"error": f"unknown campaign_id {campaign_id}"}
        self.proposals[pid] = Proposal(pid, "create_task", payload, rationale)
        return {"status": "awaiting_user_confirmation", "proposal_id": pid, "proposed": payload,
                "instruction": "Tell the user the task is drafted and they must click Confirm to save it."}

    def propose_campaign_update(self, campaign_id: str, rationale: str, status: str | None = None,
                                planned_budget_inr: int | None = None, notes: str | None = None):
        if campaign_id not in set(pd.read_sql("SELECT campaign_id FROM campaigns", self.con).campaign_id):
            return {"error": f"unknown campaign_id {campaign_id}"}
        if status and status not in actions.PLAN_STATUSES:
            return {"error": f"status must be one of {actions.PLAN_STATUSES}"}
        pid = uuid.uuid4().hex[:8]
        payload = {k: v for k, v in dict(campaign_id=campaign_id, status=status, planned_budget_inr=planned_budget_inr,
                                          notes=notes).items() if v is not None}
        self.proposals[pid] = Proposal(pid, "update_campaign_plan", payload, rationale)
        return {"status": "awaiting_user_confirmation", "proposal_id": pid, "proposed": payload,
                "instruction": "Tell the user the change is drafted and they must click Confirm to apply it."}

    # -- execution (called by the UI, never by the model)
    def execute_proposal(self, pid: str, confirm: bool) -> str:
        p = self.proposals[pid]
        if p.status != "pending":
            return p.result or p.status
        if not confirm:
            p.status, p.result = "rejected", "User rejected the proposal; nothing was saved."
            return p.result
        try:
            if p.kind == "create_task":
                tid = actions.create_task(self.con, source="ai_copilot", actor="ai_copilot (user-confirmed)", **p.payload)
                p.result = f"Task #{tid} created: {p.payload['title']}"
            else:
                pl = dict(p.payload)
                cid = pl.pop("campaign_id")
                actions.update_plan(self.con, cid, actor="ai_copilot (user-confirmed)", **pl)
                p.result = f"Campaign plan {cid} updated: {pl}"
            p.status = "confirmed"
        except actions.ValidationError as e:
            p.status, p.result = "rejected", f"Could not save: {e}"
        return p.result

    def call(self, name: str, args: dict):
        fn = TOOL_FUNCS.get(name)
        if fn is None:
            return {"error": f"unknown tool {name}"}
        try:
            out = jsonable(fn(self, **(args or {})))
        except TypeError as e:
            out = {"error": f"bad arguments: {e}"}
        except Exception as e:  # noqa: BLE001
            out = {"error": f"{type(e).__name__}: {e}"}
        self.trace.append({"tool": name, "args": args, "result_preview": json.dumps(out, default=str)[:600]})
        return out


TOOL_FUNCS = {n: getattr(ToolBox, n) for n in [
    "get_overview", "get_campaign_metrics", "diagnose_performance", "get_trend", "compare_dates",
    "simulate_budget_change", "list_tasks", "run_sql", "calculate", "propose_task", "propose_campaign_update"]}

S, I, N, O, A = "STRING", "INTEGER", "NUMBER", "OBJECT", "ARRAY"
_ASOF = {"type": S, "description": "Snapshot date YYYY-MM-DD (end of day IST). Omit to use the user's selected as-of date."}
TOOL_SPECS = [
    ("get_overview", "Headline KPIs at a date: identified people, registrations, status mix, confirmed, verified visitors, "
     "walk-ins, spend, active target version, attainment vs targets, funnel conversion rates, unit costs, and the projection "
     "(with its assumptions).", {"as_of": _ASOF}, []),
    ("get_campaign_metrics", "Per-campaign table: anonymous activity (impressions, clicks, sessions, form starts), identified "
     "funnel (people, registered, confirmed, cancelled, waitlisted, visitors, opt-outs, brochure downloads), spend, planned budget, "
     "plan status, conversion rates, cost per person/registration/confirmed/visitor, spend share and visitor share.",
     {"as_of": _ASOF, "campaign": {"type": S, "description": "Optional campaign id (C01) or name fragment"}}, []),
    ("diagnose_performance", "Rule-based SCALE/FIX/STOP/MAINTAIN recommendation per campaign with reasons, plus each "
     "campaign's funnel stage rates vs the portfolio (weakest stage = bottleneck).", {"as_of": _ASOF}, []),
    ("get_trend", "Weekly (or daily, last 60 days) time series of new people, new registrations, spend, clicks and cumulative "
     "totals, overall or for one campaign.", {"as_of": _ASOF, "campaign_id": {"type": S},
                                               "granularity": {"type": S, "enum": ["week", "day"]}}, []),
    ("compare_dates", "Change in KPIs between two snapshot dates, overall, per day and per campaign. Use to explain trends.",
     {"date_a": {"type": S}, "date_b": {"type": S}}, ["date_a", "date_b"]),
    ("simulate_budget_change", "What-if: estimate change in visitors from adding/removing spend per campaign, using each "
     "campaign's cost-per-visitor basis with diminishing returns. Returns an ESTIMATE based on assumptions.",
     {"changes": {"type": A, "items": {"type": O, "properties": {"campaign_id": {"type": S}, "change_inr": {"type": N}},
                                       "required": ["campaign_id", "change_inr"]}},
      "as_of": _ASOF, "diminishing_returns": {"type": N, "description": "0 = linear; default 0.3"}}, ["changes"]),
    ("list_tasks", "Tasks in the execution tracker (title, campaign, owner, due date, priority, status, source) with an "
     "overdue flag relative to the as-of date.", {"status": {"type": S, "enum": actions.TASK_STATUSES},
                                                    "campaign_id": {"type": S}}, []),
    ("run_sql", "Read-only SQLite SELECT over the live database for questions the other tools don't cover. Max 200 rows. "
     "Apply point-in-time and external-only filters yourself (see schema in instructions).",
     {"query": {"type": S}}, ["query"]),
    ("calculate", "Evaluate an arithmetic expression exactly (+ - * / ** %, round/min/max/abs/sum/sqrt). Use for EVERY "
     "derived number you state that a tool did not return directly.", {"expression": {"type": S}}, ["expression"]),
    ("propose_task", "Draft a task in the execution tracker. It is NOT saved until the user clicks Confirm in the UI.",
     {"title": {"type": S}, "rationale": {"type": S, "description": "Data-backed reason"}, "description": {"type": S},
      "campaign_id": {"type": S}, "owner_name": {"type": S}, "due_date": {"type": S, "description": "YYYY-MM-DD"},
      "priority": {"type": S, "enum": actions.PRIORITIES}}, ["title", "rationale"]),
    ("propose_campaign_update", "Draft a change to a campaign's plan (status active/scale/fix/paused/stopped, planned budget, "
     "notes). NOT applied until the user clicks Confirm.",
     {"campaign_id": {"type": S}, "rationale": {"type": S}, "status": {"type": S, "enum": actions.PLAN_STATUSES},
      "planned_budget_inr": {"type": I}, "notes": {"type": S}}, ["campaign_id", "rationale"]),
]

SCHEMA_DOC = """
SQLite tables (timestamps are IST text 'YYYY-MM-DD HH:MM:SS'; a snapshot date D means <= 'D 23:59:59'):
- event(event_name, event_starts_at, event_ends_at, history_start, history_end, currency)
- targets(effective_at, identified_external_people_goal, registration_goal, unique_external_visitors_goal, marketing_budget_inr, target_version) -- latest effective_at <= D applies
- campaigns(campaign_id, campaign_name, channel, target_audience, objective, owner_name, planned_start_at, planned_end_at)
- campaign_plan(campaign_id, planned_budget_inr, status, budget_basis, notes)  -- app-managed plan, not source facts
- daily_marketing(activity_id, campaign_id, activity_date 'YYYY-MM-DD', impressions, clicks, reported_reach, landing_page_sessions, registration_starts, marketing_spend_inr, platform) -- anonymous event counts; spend is net (credits negative)
- people(person_id, person_name, person_type [external|internal|staff|test], first_seen_at, first_touch_source [campaign|walk_in|internal_registration|event_access], first_campaign_id)
- interactions(interaction_id, person_id, campaign_id, occurred_at, event_type [page_visit|brochure_download|registration_start|event_question_submitted|nurture_email_sent|nurture_email_opened|nurture_email_clicked|opted_out], detail)
- registrations(registration_id, person_id, campaign_id, registered_at)
- registration_history(history_id, registration_id, person_id, campaign_id, effective_at, status [interested|confirmed|waitlisted|cancelled]) -- full-state versions; use latest effective_at <= D per registration
- checkins(event_id, person_id, registration_id, campaign_id, occurred_at, result [admitted|denied|pending], verification [verified|unverified], source [scanner|manual]) -- attendance = admitted AND verified; count DISTINCT person_id; empty campaign_id = walk-in
- tasks(task_id, title, description, campaign_id, owner_name, due_date, priority, status, source)
- audit_log(at, actor, entity, entity_id, action, detail)
Rules: targets count EXTERNAL people only (join people.person_type='external'). Names are not unique; use ids.
"""

KNOWN_GAPS = """
The data does NOT contain (say so plainly if asked; do not guess): demographics (age, gender, college, year, course),
location/city of people or the venue, ticket prices or revenue, satisfaction/NPS/feedback, sponsor data, competitor events,
per-campaign approved budgets (planned_budget_inr is an app assumption), deduplicated cross-day reach, creative/ad-level data,
hourly web analytics, causal incrementality (no holdout tests: attribution is a recorded source relationship, correlations are
not causation), and anything about the next edition or Bengaluru specifically (the 2025 data is a fictional event used as the baseline).
"""


def system_prompt(asof: str, assumptions: dict) -> str:
    a = {**m.DEFAULT_ASSUMPTIONS, **(assumptions or {})}
    return f"""You are the AI Growth Analyst & Copilot inside the CampusFest Growth Center (Challenge A: maximise actual
attendees). The team is planning the next Bengaluru edition using CampusFest 2025 data (synthetic, 12-13 Apr 2025).

The user's selected as-of date is {asof} (end of day IST). Default every tool call to it unless the user asks about
another date. Projection assumptions in force: {json.dumps(a)}.

HOW TO WORK
1. Ground everything in tool results from the live database. Never use outside knowledge for numbers about this festival.
   Call tools before answering any data question, even if you think you remember the number - data may have changed.
2. Use `calculate` for every derived number (differences, ratios, shares, sums) you state that no tool returned directly.
3. Diagnose with funnel logic: activity (anonymous) -> identified people -> registered -> confirmed -> verified visitor.
   Name the bottleneck stage and quantify it vs the portfolio. Cost per verified visitor is the north-star unit cost.
4. Separate EVIDENCE (observed in data) from ASSUMPTIONS (projections, simulations, planned budgets) and from
   HYPOTHESES (your interpretation of why). Label them. Correlation is not causation.
5. Recommendations: say what to scale / fix / stop, why (cite numbers), expected impact (simulate_budget_change when
   money moves), and a KPI + threshold to check. Offer to turn it into a task.
6. Execution: when the user wants an action tracked, call propose_task / propose_campaign_update. These only DRAFT;
   tell the user to click Confirm. Never claim something was saved unless a later message confirms it.
7. Uncertainty: if the data can't answer, say exactly what is missing and what data would answer it. If a sample is
   small (<30), say the result is unreliable. If a tool errors, say so - do not invent a value.
8. Be concise: lead with the answer, then 2-5 bullets of evidence with numbers (INR as ₹, rates as %), then next step.
   Mention which tools/tables you used in one short 'Sources:' line.

DEFINITIONS: people/registrations/visitors are distinct EXTERNAL people; visitor = admitted+verified check-in;
walk-ins have no campaign; spend is net INR; event starts 2025-04-12 10:00 so before that, visitors = 0 and
attendance must be projected.
{SCHEMA_DOC}
{KNOWN_GAPS}"""


# ------------------------------------------------------------------ Gemini agent loop
def _gemini_tools():
    from google.genai import types

    def schema(props, required):
        def conv(p):
            p = dict(p)
            if "items" in p:
                p["items"] = conv(p["items"])
            if "properties" in p:
                p["properties"] = {k: conv(v) for k, v in p["properties"].items()}
            return types.Schema(**p)
        return types.Schema(type=O, properties={k: conv(v) for k, v in props.items()}, required=required or None)
    return [types.Tool(function_declarations=[
        types.FunctionDeclaration(name=n, description=d, parameters=schema(p, r)) for n, d, p, r in TOOL_SPECS])]


def make_client(api_key: str | None, timeout_s: int = CALL_TIMEOUT_S):
    """Gemini client with a per-request timeout and at most one quick retry on overload, so a stalled request
    can never hang the UI."""
    from google import genai
    from google.genai import types
    try:
        opts = types.HttpOptions(timeout=int(timeout_s * 1000), retry_options=types.HttpRetryOptions(
            attempts=2, initial_delay=2, max_delay=6, http_status_codes=[500, 502, 503, 504]))
        return genai.Client(api_key=api_key, http_options=opts)
    except Exception:  # noqa: BLE001  (older SDKs without these options)
        return genai.Client(api_key=api_key)


def _thinking(types, model: str):
    """Keep reasoning short: Gemini 3+ defaults to long 'thinking' per call, which makes a multi-step tool loop
    take minutes. Low effort is plenty because the numbers come from tools."""
    try:
        if _version(model) >= (3, 0):
            return types.ThinkingConfig(thinking_level=types.ThinkingLevel.LOW)
        if _version(model) >= (2, 5):
            return types.ThinkingConfig(thinking_budget=512)
    except Exception:  # noqa: BLE001
        pass
    return None


def _version(name: str) -> tuple:
    import re
    m_ = re.search(r"gemini-(\d+)(?:\.(\d+))?", name)
    return (int(m_.group(1)), int(m_.group(2) or 0)) if m_ else (0, 0)


def pick_available_model(client, preferred: str | None = None) -> str | None:
    """Ask the API which models this key can call and pick the newest stable 'flash' model that supports
    generateContent (preferring `preferred` if it is listed). Returns None if listing fails."""
    try:
        names = []
        for mdl in client.models.list():
            actions = getattr(mdl, "supported_actions", None) or []
            if actions and "generateContent" not in actions:
                continue
            names.append(mdl.name.removeprefix("models/"))
    except Exception:  # noqa: BLE001
        return None
    if preferred and preferred in names:
        return preferred
    flash = [n for n in names if "flash" in n]
    stable = [n for n in flash if not any(x in n for x in _SKIP)]
    pool = stable or flash or [n for n in names if n.startswith("gemini")]
    return max(pool, key=_version) if pool else None


def normalize_model_name(name: str | None) -> str:
    """Turn what people type or paste (e.g. 'Gemini 3.5 Flash', 'models/gemini-3.5-flash ') into an API model id
    ('gemini-3.5-flash'). The API rejects display names with 'unexpected model name format'."""
    import re
    s = (name or "").strip().strip('"').strip("'").strip()
    s = s.removeprefix("models/").lower()
    s = re.sub(r"[\s_]+", "-", s)
    s = re.sub(r"-{2,}", "-", s).strip("-")
    return s or DEFAULT_MODEL


def list_generate_models(client) -> list[str]:
    """Model ids this key can call with generateContent, newest first (empty list if listing fails)."""
    try:
        names = [m_.name.removeprefix("models/") for m_ in client.models.list()
                 if not (getattr(m_, "supported_actions", None) or []) or "generateContent" in m_.supported_actions]
    except Exception:  # noqa: BLE001
        return []
    return sorted(set(names), key=lambda n: (_version(n), "flash" in n, not any(x in n for x in _SKIP)), reverse=True)


def _is_model_not_found(e: Exception) -> bool:
    """True when the error is about the model itself (retired, unknown or badly formatted name), so a fallback
    to an available model makes sense."""
    s = str(e)
    low = s.lower()
    if ("NOT_FOUND" in s or "404" in s) and "model" in low:
        return True
    return "INVALID_ARGUMENT" in s and ("model name" in low or ".model" in low)


def run_turn(client, model: str, history: list, user_text: str, tb: ToolBox, on_progress=None,
             deadline_s: float = TURN_DEADLINE_S) -> tuple[str, list]:
    """Append user_text to history, run the tool loop, return (answer_text, tool_trace_for_this_turn).

    - Every request has a timeout (see make_client) and the whole answer has a deadline.
    - If the requested model is retired/unknown/badly named, switches once to the newest available Flash model
      (recorded in tb.model_used).
    - on_progress(str) is called before each model call and each tool call so the UI can show what is happening.
    - If the turn fails or times out, history is rolled back so the next question starts from a clean state.
    """
    import time
    from google.genai import types
    say = on_progress or (lambda _msg: None)
    t0 = time.monotonic()
    h0 = len(history)
    start = len(tb.trace)

    def build_config(mdl, thinking=True):
        cfg = dict(system_instruction=system_prompt(tb.asof, tb.assumptions), tools=_gemini_tools(),
                   automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True))
        if _version(mdl) < (3, 0):
            cfg["temperature"] = 0.2  # Gemini 3+ models are tuned for their default temperature
        th = _thinking(types, mdl) if thinking else None
        if th is not None:
            cfg["thinking_config"] = th
        return types.GenerateContentConfig(**cfg)

    tb.model_used = normalize_model_name(model)
    use_thinking = True
    config = build_config(tb.model_used)
    history.append(types.Content(role="user", parts=[types.Part.from_text(text=user_text)]))

    def call(step):
        nonlocal config, use_thinking
        say(f"Step {step}: asking {tb.model_used}…")
        try:
            return client.models.generate_content(model=tb.model_used, contents=history, config=config)
        except Exception as e:  # noqa: BLE001
            msg = str(e).lower()
            if use_thinking and "thinking" in msg and "invalid_argument" in msg:
                use_thinking, config = False, build_config(tb.model_used, thinking=False)  # model rejects the setting
                return client.models.generate_content(model=tb.model_used, contents=history, config=config)
            if not _is_model_not_found(e):
                raise
            say(f"Model {tb.model_used} unavailable; finding one this key can use…")
            alt = pick_available_model(client)
            if not alt or alt == tb.model_used:
                raise
            tb.model_used = alt
            config = build_config(alt, thinking=use_thinking)
            say(f"Step {step}: asking {alt}…")
            return client.models.generate_content(model=alt, contents=history, config=config)

    try:
        for step in range(1, MAX_STEPS + 1):
            if time.monotonic() - t0 > deadline_s:
                del history[h0:]
                return (f"⏱️ This question took longer than {int(deadline_s)} s, so I stopped. Try a narrower question "
                        "(one campaign or one date), or ask again in a minute if Gemini is busy."), tb.trace[start:]
            resp = call(step)
            cand = resp.candidates[0] if resp.candidates else None
            if cand is None or cand.content is None:
                del history[h0:]
                reason = getattr(cand, "finish_reason", None) if cand else getattr(resp, "prompt_feedback", None)
                return f"The model returned no answer ({reason or 'empty response'}). Please rephrase.", tb.trace[start:]
            history.append(cand.content)
            calls = resp.function_calls or []
            if not calls:
                text = (resp.text or "").strip()
                if not text:
                    del history[h0:]
                    return "The model finished without writing an answer. Please ask again.", tb.trace[start:]
                say(f"Done in {time.monotonic() - t0:.0f} s.")
                return text, tb.trace[start:]
            parts = []
            for c in calls:
                say(f"Running {c.name}…")
                parts.append(types.Part.from_function_response(name=c.name, response={"result": tb.call(c.name, dict(c.args or {}))}))
            history.append(types.Content(role="user", parts=parts))
        del history[h0:]
        return "I hit the tool-call limit for one question. Try narrowing the question.", tb.trace[start:]
    except Exception:
        del history[h0:]   # keep the conversation consistent for the next question
        raise


def note_to_history(history: list, text: str) -> None:
    """Record a UI event (e.g. user confirmed a proposal) so follow-up questions know about it."""
    from google.genai import types
    history.append(types.Content(role="user", parts=[types.Part.from_text(text=f"[App event, not typed by user] {text}")]))
    history.append(types.Content(role="model", parts=[types.Part.from_text(text="Noted.")]))
