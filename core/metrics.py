"""Single source of truth for every number shown in the dashboard, slides and AI copilot.

Point-in-time rule: every function takes `asof` (a date). It means END of that day in IST.
Only records timestamped at or before that cutoff are used, and for history tables the
latest version at/before the cutoff wins, so later outcomes never leak into earlier snapshots.

Definitions (aligned with the dataset Field guide):
  identified people   distinct EXTERNAL person_id with first_seen_at <= cutoff (targets: identified_external_people_goal)
  registered people   distinct EXTERNAL person_id with a registration registered_at <= cutoff (registration_goal)
  status              latest registration_history version <= cutoff (interested/confirmed/cancelled/waitlisted)
  visitors            distinct EXTERNAL person_id with an admitted + verified check-in <= cutoff (unique_external_visitors_goal)
  spend               sum of net marketing_spend_inr with activity_date <= asof (credits are negative)
  campaign attribution  person's fixed first campaign (= registration campaign = check-in campaign in this data);
                      walk-ins have no campaign and are reported as 'Unattributed (walk-in)'.
  anonymous metrics   impressions/clicks/reach/sessions/form starts are event counts, NOT people; never mixed with people counts.
"""
from __future__ import annotations

import os

import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd

_LOADED_MTIME = os.path.getmtime(__file__)  # lets app.py detect a stale in-memory copy after a deploy

UNATTRIBUTED = "UNATTRIBUTED"

# Assumptions used ONLY for forward projections (not facts from the source). Editable in the app.
DEFAULT_ASSUMPTIONS = {
    "show_rate": 0.70,          # share of confirmed registrants expected to attend (pre-event snapshots)
    "walk_in_share": 0.05,      # walk-ins as a share of registered visitors
    "run_rate_days": 14,        # window for registration / spend run-rate
}


@dataclass
class Data:
    event: pd.Series
    targets: pd.DataFrame
    campaigns: pd.DataFrame
    plan: pd.DataFrame
    daily: pd.DataFrame
    people: pd.DataFrame
    interactions: pd.DataFrame
    registrations: pd.DataFrame
    reg_history: pd.DataFrame
    checkins: pd.DataFrame
    tasks: pd.DataFrame


def load(con: sqlite3.Connection) -> Data:
    q = lambda sql: pd.read_sql(sql, con)
    ts = lambda df, *cols: df.assign(**{c: pd.to_datetime(df[c]) for c in cols})
    event = ts(q("SELECT * FROM event"), "history_start", "history_end", "event_starts_at", "event_ends_at").iloc[0]
    return Data(
        event=event,
        targets=ts(q("SELECT * FROM targets"), "effective_at").sort_values("effective_at"),
        campaigns=ts(q("SELECT * FROM campaigns"), "planned_start_at", "planned_end_at"),
        plan=q("SELECT * FROM campaign_plan"),
        daily=ts(q("SELECT * FROM daily_marketing"), "activity_date"),
        people=ts(q("SELECT * FROM people"), "first_seen_at"),
        interactions=ts(q("SELECT * FROM interactions"), "occurred_at"),
        registrations=ts(q("SELECT * FROM registrations"), "registered_at"),
        reg_history=ts(q("SELECT * FROM registration_history"), "effective_at"),
        checkins=ts(q("SELECT * FROM checkins"), "occurred_at"),
        tasks=q("SELECT * FROM tasks"),
    )


# ---------------------------------------------------------------- helpers
def to_date(asof) -> date:
    if asof is None:
        raise ValueError("asof is required")
    return pd.Timestamp(asof).date()


def cutoff(asof) -> pd.Timestamp:
    return pd.Timestamp(to_date(asof)) + pd.Timedelta(days=1) - pd.Timedelta(microseconds=1)


def _ext_ids(d: Data) -> set:
    return set(d.people.loc[d.people.person_type == "external", "person_id"])


def safe_div(a, b):
    return float(a) / float(b) if b else None


def targets_asof(d: Data, asof) -> dict:
    t = d.targets[d.targets.effective_at <= cutoff(asof)]
    if t.empty:
        return {}
    r = t.iloc[-1]
    return {
        "target_version": r.target_version,
        "effective_at": str(r.effective_at),
        "identified_people_goal": int(r.identified_external_people_goal),
        "registration_goal": int(r.registration_goal),
        "visitor_goal": int(r.unique_external_visitors_goal),
        "marketing_budget_inr": int(r.marketing_budget_inr),
    }


# ---------------------------------------------------------------- person-level snapshot
def person_snapshot(d: Data, asof) -> pd.DataFrame:
    """One row per EXTERNAL person known at asof, with funnel flags and their campaign."""
    c = cutoff(asof)
    p = d.people[(d.people.person_type == "external") & (d.people.first_seen_at <= c)].copy()
    p["campaign_id"] = p.first_campaign_id.fillna(UNATTRIBUTED)

    ia = d.interactions[d.interactions.occurred_at <= c]
    starts = set(ia.loc[ia.event_type == "registration_start", "person_id"])
    opted = set(ia.loc[ia.event_type == "opted_out", "person_id"])
    brochure = set(ia.loc[ia.event_type == "brochure_download", "person_id"])

    regs = d.registrations[d.registrations.registered_at <= c]
    rh = d.reg_history[d.reg_history.effective_at <= c].sort_values(["effective_at", "history_id"])
    status = rh.groupby("registration_id").tail(1).set_index("registration_id").status
    regs = regs.assign(status=regs.registration_id.map(status).fillna("interested"))
    reg_status = regs.set_index("person_id").status

    ck = d.checkins[(d.checkins.occurred_at <= c)]
    visited = set(ck.loc[(ck.result == "admitted") & (ck.verification == "verified"), "person_id"])

    p["started_registration"] = p.person_id.isin(starts)
    p["registered"] = p.person_id.isin(reg_status.index)
    p["reg_status"] = p.person_id.map(reg_status)
    p["confirmed"] = p.reg_status.eq("confirmed")
    p["attended"] = p.person_id.isin(visited)
    p["opted_out"] = p.person_id.isin(opted)
    p["brochure"] = p.person_id.isin(brochure)
    return p


# ---------------------------------------------------------------- headline KPIs
def overview(d: Data, asof, assumptions: dict | None = None) -> dict:
    a = {**DEFAULT_ASSUMPTIONS, **(assumptions or {})}
    p = person_snapshot(d, asof)
    t = targets_asof(d, asof)
    sp = spend_asof(d, asof)
    status_counts = p.reg_status.value_counts().to_dict()
    visitors = int(p.attended.sum())
    walk_ins = int((p.attended & (p.campaign_id == UNATTRIBUTED)).sum())
    registered_visitors = visitors - walk_ins
    confirmed = int(p.confirmed.sum())
    out = {
        "asof": str(to_date(asof)),
        "phase": phase(d, asof),
        "identified_people": int(len(p)),
        "started_registration_people": int(p.started_registration.sum()),
        "registered_people": int(p.registered.sum()),
        "status_counts": {k: int(v) for k, v in status_counts.items()},
        "confirmed_people": confirmed,
        "visitors": visitors,
        "registered_visitors": registered_visitors,
        "walk_in_visitors": walk_ins,
        "opted_out_people": int(p.opted_out.sum()),
        "spend_inr": sp,
        "targets": t,
        "rates": {
            "identified_to_registered": safe_div(p.registered.sum(), len(p)),
            "registered_to_confirmed": safe_div(confirmed, p.registered.sum()),
            "confirmed_show_rate": safe_div(registered_visitors, confirmed) if visitors else None,
            "identified_to_visitor": safe_div(visitors, len(p)) if visitors else None,
        },
        "unit_costs": {
            "cost_per_registration": safe_div(sp, p.registered.sum()),
            "cost_per_confirmed": safe_div(sp, confirmed),
            "cost_per_visitor": safe_div(sp, visitors) if visitors else None,
        },
    }
    if t:
        out["attainment"] = {
            "identified_people": safe_div(out["identified_people"], t["identified_people_goal"]),
            "registrations": safe_div(out["registered_people"], t["registration_goal"]),
            "visitors": safe_div(visitors, t["visitor_goal"]),
            "budget_used": safe_div(sp, t["marketing_budget_inr"]),
        }
    out["projection"] = projection(d, asof, a, p=p)
    return out


def phase(d: Data, asof) -> str:
    c = cutoff(asof)
    if c < d.event.event_starts_at:
        return "pre_event"
    if c < d.event.event_ends_at:
        return "during_event"
    return "post_event"


def spend_asof(d: Data, asof, campaign_id: str | None = None) -> int:
    x = d.daily[d.daily.activity_date <= pd.Timestamp(to_date(asof))]
    if campaign_id:
        x = x[x.campaign_id == campaign_id]
    return int(x.marketing_spend_inr.sum())


# ---------------------------------------------------------------- projection (model, not fact)
def projection(d: Data, asof, assumptions: dict | None = None, p: pd.DataFrame | None = None) -> dict:
    """Projects final registrations/visitors/spend from the snapshot. Uses only data <= asof
    plus explicit assumptions. After the event, actuals replace the projection."""
    a = {**DEFAULT_ASSUMPTIONS, **(assumptions or {})}
    p = person_snapshot(d, asof) if p is None else p
    c = cutoff(asof)
    ph = phase(d, asof)
    regs_now = int(p.registered.sum())
    confirmed_now = int(p.confirmed.sum())
    if ph == "post_event":
        v = int(p.attended.sum())
        return {"method": "actual (event finished)", "registrations": regs_now, "visitors": v,
                "spend_inr": spend_asof(d, asof), "assumptions_used": {}}

    window = int(a["run_rate_days"])
    start = c - pd.Timedelta(days=window)
    regs = d.registrations[(d.registrations.registered_at > start) & (d.registrations.registered_at <= c)
                           & d.registrations.person_id.isin(_ext_ids(d))]
    reg_rate = len(regs) / window
    days_left = max(0.0, (d.event.event_starts_at - c).total_seconds() / 86400)
    proj_regs = regs_now + reg_rate * days_left
    conf_share = safe_div(confirmed_now, regs_now) or 0.0
    proj_confirmed = proj_regs * conf_share
    proj_reg_visitors = proj_confirmed * a["show_rate"]
    proj_visitors = proj_reg_visitors * (1 + a["walk_in_share"])
    daily_spend = d.daily[(d.daily.activity_date > pd.Timestamp(to_date(asof)) - pd.Timedelta(days=window))
                          & (d.daily.activity_date <= pd.Timestamp(to_date(asof)))].marketing_spend_inr.sum() / window
    return {
        "method": "run-rate x days to event x current confirm share x assumed show rate (+walk-ins)",
        "days_to_event": round(days_left, 1),
        "registration_run_rate_per_day": round(reg_rate, 1),
        "registrations": round(proj_regs),
        "confirmed": round(proj_confirmed),
        "visitors": round(proj_visitors),
        "spend_inr": round(spend_asof(d, asof) + daily_spend * days_left),
        "assumptions_used": {"show_rate": a["show_rate"], "walk_in_share": a["walk_in_share"],
                             "run_rate_days": window, "current_confirm_share": round(conf_share, 3)},
    }


# ---------------------------------------------------------------- campaign table
def campaign_table(d: Data, asof) -> pd.DataFrame:
    """One row per campaign (+ unattributed walk-ins) with anonymous activity, identified funnel,
    spend, budget and unit economics. Rates are None when the denominator is 0."""
    p = person_snapshot(d, asof)
    dly = d.daily[d.daily.activity_date <= pd.Timestamp(to_date(asof))]
    anon = dly.groupby("campaign_id")[["impressions", "clicks", "landing_page_sessions",
                                       "registration_starts", "marketing_spend_inr"]].sum()
    funnel = p.groupby("campaign_id").agg(
        identified_people=("person_id", "size"),
        started_registration=("started_registration", "sum"),
        registered=("registered", "sum"),
        confirmed=("confirmed", "sum"),
        cancelled=("reg_status", lambda s: (s == "cancelled").sum()),
        waitlisted=("reg_status", lambda s: (s == "waitlisted").sum()),
        visitors=("attended", "sum"),
        opted_out=("opted_out", "sum"),
        brochure_downloads=("brochure", "sum"),
    )
    base = d.campaigns[["campaign_id", "campaign_name", "channel", "owner_name"]].set_index("campaign_id")
    base.loc[UNATTRIBUTED, ["campaign_name", "channel", "owner_name"]] = ["Unattributed (walk-in)", "walk_in", "-"]
    plan = d.plan.set_index("campaign_id")[["planned_budget_inr", "status"]]
    t = base.join(anon, how="left").join(funnel, how="left").join(plan, how="left").fillna(
        {c: 0 for c in list(anon.columns) + list(funnel.columns)})
    t = t.rename(columns={"marketing_spend_inr": "spend_inr", "landing_page_sessions": "sessions",
                          "registration_starts": "form_starts_anon", "status": "plan_status"})
    int_cols = ["impressions", "clicks", "sessions", "form_starts_anon", "spend_inr", "identified_people",
                "started_registration", "registered", "confirmed", "cancelled", "waitlisted", "visitors", "opted_out",
                "brochure_downloads"]
    t[int_cols] = t[int_cols].astype(int)
    div = lambda a, b: np.where(t[b] > 0, t[a] / t[b].where(t[b] > 0), np.nan)
    t["ctr"] = div("clicks", "impressions")
    t["person_to_reg"] = div("registered", "identified_people")
    t["reg_to_confirmed"] = div("confirmed", "registered")
    t["cancel_rate"] = div("cancelled", "registered")
    t["show_rate"] = div("visitors", "confirmed")
    t["person_to_visitor"] = div("visitors", "identified_people")
    t["opt_out_rate"] = div("opted_out", "identified_people")
    t["brochure_rate"] = div("brochure_downloads", "identified_people")  # leading indicator of show-up
    t["cost_per_person"] = div("spend_inr", "identified_people")
    t["cost_per_registration"] = div("spend_inr", "registered")
    t["cost_per_confirmed"] = div("spend_inr", "confirmed")
    t["cost_per_visitor"] = div("spend_inr", "visitors")
    t["budget_used"] = np.where(t.planned_budget_inr > 0, t.spend_inr / t.planned_budget_inr, np.nan)
    tot_v = t.visitors.sum()
    t["visitor_share"] = t.visitors / tot_v if tot_v else np.nan
    t["spend_share"] = t.spend_inr / t.spend_inr.sum() if t.spend_inr.sum() else np.nan
    # Walk-ins have no campaign, spend or funnel: rates/costs are undefined, not zero.
    undefined = ["ctr", "brochure_rate", "person_to_reg", "reg_to_confirmed", "cancel_rate", "show_rate", "person_to_visitor", "opt_out_rate",
                 "cost_per_person", "cost_per_registration", "cost_per_confirmed", "cost_per_visitor", "spend_share"]
    if UNATTRIBUTED in t.index:
        t.loc[UNATTRIBUTED, undefined] = np.nan
    t = t.reset_index().rename(columns={"index": "campaign_id"})
    return t.astype(object).where(t.notna(), None)


# ---------------------------------------------------------------- time series
def daily_series(d: Data, asof, campaign_id: str | None = None) -> pd.DataFrame:
    """Daily new identified people, registrations, cumulative totals and spend up to asof."""
    c = cutoff(asof)
    ext = d.people[(d.people.person_type == "external") & (d.people.first_seen_at <= c)]
    if campaign_id:
        ext = ext[ext.first_campaign_id.fillna(UNATTRIBUTED) == campaign_id]
    ids = set(ext.person_id)
    regs = d.registrations[(d.registrations.registered_at <= c) & d.registrations.person_id.isin(ids)]
    dly = d.daily[d.daily.activity_date <= pd.Timestamp(to_date(asof))]
    if campaign_id:
        dly = dly[dly.campaign_id == campaign_id]
    days = pd.date_range(d.event.history_start, to_date(asof), freq="D")
    s = pd.DataFrame(index=days)
    s["new_people"] = ext.groupby(ext.first_seen_at.dt.normalize()).size()
    s["new_registrations"] = regs.groupby(regs.registered_at.dt.normalize()).size()
    s["spend_inr"] = dly.groupby("activity_date").marketing_spend_inr.sum()
    s["clicks"] = dly.groupby("activity_date").clicks.sum()
    s = s.fillna(0).astype(int)
    s["cum_people"] = s.new_people.cumsum()
    s["cum_registrations"] = s.new_registrations.cumsum()
    s["cum_spend_inr"] = s.spend_inr.cumsum()
    return s.rename_axis("date").reset_index()


def status_over_time(d: Data, asof, step_days: int = 7) -> pd.DataFrame:
    """Registration status mix at weekly snapshots (point-in-time, no leakage)."""
    days = pd.date_range(d.event.history_start, to_date(asof), freq=f"{step_days}D").union([pd.Timestamp(to_date(asof))])
    rows = []
    for day in days:
        p = person_snapshot(d, day)
        vc = p.reg_status.value_counts()
        rows.append({"date": day, **{s: int(vc.get(s, 0)) for s in ["interested", "confirmed", "waitlisted", "cancelled"]}})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- diagnosis
STAGES = [("identified_people", "registered", "person_to_reg", "Identified -> Registered"),
          ("registered", "confirmed", "reg_to_confirmed", "Registered -> Confirmed"),
          ("confirmed", "visitors", "show_rate", "Confirmed -> Attended")]


def diagnose(d: Data, asof, min_volume: int = 30) -> list[dict]:
    """For each attributed campaign, find its weakest funnel stage relative to the portfolio rate,
    and flag unit-cost outliers. Small samples are flagged rather than judged."""
    t = campaign_table(d, asof)
    t = t[t.campaign_id != UNATTRIBUTED]
    findings = []
    for _, r in t.iterrows():
        gaps = []
        for num_from, num_to, rate_col, label in STAGES:
            n = r[num_from]
            if not n or r[rate_col] is None:
                continue
            portfolio = safe_div(t[num_to].sum(), t[num_from].sum())
            if portfolio:
                gaps.append({"stage": label, "rate": r[rate_col], "portfolio_rate": portfolio,
                             "relative_gap": r[rate_col] / portfolio - 1, "n": int(n),
                             "low_sample": int(n) < min_volume})
        weakest = min(gaps, key=lambda g: g["relative_gap"]) if gaps else None
        findings.append({"campaign_id": r.campaign_id, "campaign_name": r.campaign_name,
                         "weakest_stage": weakest, "stages": gaps,
                         "cost_per_visitor": r.cost_per_visitor, "cost_per_registration": r.cost_per_registration})
    return findings


def scale_fix_stop(d: Data, asof, thresholds: dict | None = None) -> pd.DataFrame:
    """Rule-based recommendation per campaign. Thresholds are explicit and editable.
    Primary metric: cost per visitor after the event, cost per confirmed registrant before it."""
    th = {"scale_if_cost_below_x_avg": 0.8, "stop_if_cost_above_x_avg": 1.5, "fix_if_stage_gap_below": -0.15,
          "showup_risk_if_brochure_below_x_avg": 0.75, **(thresholds or {})}
    t = campaign_table(d, asof)
    t = t[(t.campaign_id != UNATTRIBUTED)].copy()
    post = phase(d, asof) == "post_event"
    metric = "cost_per_visitor" if post else "cost_per_confirmed"
    outcome = "visitors" if post else "confirmed"
    avg = safe_div(t.spend_inr.sum(), t[outcome].sum())
    diag = {f["campaign_id"]: f for f in diagnose(d, asof)}
    port_brochure = safe_div(t.brochure_downloads.sum(), t.identified_people.sum())
    recs = []
    for _, r in t.iterrows():
        cost = r[metric]
        w = diag[r.campaign_id]["weakest_stage"]
        if cost is None or avg is None:
            rec, why = "insufficient data", f"no {outcome} yet"
        elif cost <= th["scale_if_cost_below_x_avg"] * avg:
            rec, why = "SCALE", f"{metric} INR {cost:,.0f} vs portfolio INR {avg:,.0f}"
        elif cost >= th["stop_if_cost_above_x_avg"] * avg:
            rec, why = "STOP / CUT", f"{metric} INR {cost:,.0f} is {cost / avg:.1f}x portfolio INR {avg:,.0f}"
        elif w and w["relative_gap"] <= th["fix_if_stage_gap_below"]:
            rec, why = "FIX", f"weakest stage {w['stage']} {w['rate']:.0%} vs portfolio {w['portfolio_rate']:.0%}"
        else:
            rec, why = "MAINTAIN", f"{metric} INR {cost:,.0f} near portfolio INR {avg:,.0f}"
        # Leading indicator: before attendance is observable, a low brochure-download share signals no-show risk
        risk = (not post and port_brochure and r.brochure_rate is not None
                and r.brochure_rate < th["showup_risk_if_brochure_below_x_avg"] * port_brochure)
        if risk:
            note = f"show-up risk: brochure share {r.brochure_rate:.0%} vs portfolio {port_brochure:.0%}"
            if rec in ("SCALE", "MAINTAIN"):
                rec, why = "FIX", f"{why}; {note}"
            else:
                why = f"{why}; {note}"
        recs.append({"campaign_id": r.campaign_id, "campaign_name": r.campaign_name, "recommendation": rec,
                     "reason": why, "metric": metric, "value": cost, "portfolio_avg": avg,
                     "weakest_stage": w["stage"] if w else None, "brochure_rate": r.brochure_rate,
                     "showup_risk": bool(risk)})
    return pd.DataFrame(recs)


# ---------------------------------------------------------------- what-if & comparisons
def cost_per_visitor_basis(d: Data, asof, assumptions: dict | None = None) -> pd.DataFrame:
    """Per-campaign cost per visitor used for what-ifs. Post-event: actual. Pre-event: cost per confirmed
    divided by the assumed show rate (attendance is not yet observable)."""
    a = {**DEFAULT_ASSUMPTIONS, **(assumptions or {})}
    t = campaign_table(d, asof)
    t = t[t.campaign_id != UNATTRIBUTED].copy()
    if phase(d, asof) == "post_event":
        t["cpv_basis"] = t.cost_per_visitor
        t["basis"] = "actual cost per verified visitor"
    else:
        t["cpv_basis"] = [c / a["show_rate"] if c else None for c in t.cost_per_confirmed]
        t["basis"] = f"cost per confirmed / assumed show rate {a['show_rate']:.0%}"
    return t[["campaign_id", "campaign_name", "spend_inr", "visitors", "confirmed", "cpv_basis", "basis"]]


def simulate_allocation(d: Data, asof, changes_inr: dict, diminishing_returns: float = 0.5,
                        assumptions: dict | None = None) -> dict:
    """Estimate visitor impact of moving/adding spend. changes_inr: {campaign_id: +/- INR}.
    Model (ASSUMPTION): added spend buys visitors at the campaign's cost-per-visitor basis, made more expensive
    by diminishing returns: cost x (1 + k * added / spend_so_far). Cuts remove visitors at the average basis."""
    base = cost_per_visitor_basis(d, asof, assumptions).set_index("campaign_id")
    rows, total = [], 0.0
    for cid, x in changes_inr.items():
        x = float(x)
        if cid not in base.index:
            rows.append({"campaign_id": cid, "change_inr": x, "error": "unknown campaign"})
            continue
        b = base.loc[cid]
        if not b.cpv_basis or not b.spend_inr:
            rows.append({"campaign_id": cid, "campaign_name": b.campaign_name, "change_inr": x,
                         "error": "no cost-per-visitor history; cannot estimate"})
            continue
        cpv = b.cpv_basis * (1 + diminishing_returns * max(x, 0) / b.spend_inr)
        dv = x / cpv
        total += dv
        rows.append({"campaign_id": cid, "campaign_name": b.campaign_name, "change_inr": x,
                     "base_cost_per_visitor": round(b.cpv_basis, 1), "marginal_cost_per_visitor": round(cpv, 1),
                     "visitor_change": round(dv, 1)})
    return {"net_spend_change_inr": sum(float(v) for v in changes_inr.values()), "visitor_change": round(total, 1),
            "by_campaign": rows, "basis": base.basis.iloc[0] if len(base) else None,
            "assumption": f"diminishing returns k={diminishing_returns}; correlational unit costs, not proven incrementality"}


def compare_snapshots(d: Data, date_a, date_b) -> dict:
    """Changes between two snapshots, overall and per campaign (explains trends)."""
    oa, ob = overview(d, date_a), overview(d, date_b)
    keys = ["identified_people", "registered_people", "confirmed_people", "visitors", "spend_inr"]
    ta, tb = campaign_table(d, date_a).set_index("campaign_id"), campaign_table(d, date_b).set_index("campaign_id")
    per = []
    for cid in tb.index:
        row = {"campaign_id": cid, "campaign_name": tb.loc[cid, "campaign_name"]}
        for k in ["identified_people", "registered", "confirmed", "visitors", "spend_inr"]:
            a = ta.loc[cid, k] if cid in ta.index else 0
            row[f"{k}_change"] = int(tb.loc[cid, k] - (a or 0))
        per.append(row)
    days = max(1, (pd.Timestamp(date_b) - pd.Timestamp(date_a)).days)
    return {"from": str(to_date(date_a)), "to": str(to_date(date_b)), "days": days,
            "overall_change": {k: ob[k] - oa[k] for k in keys},
            "per_day": {k: round((ob[k] - oa[k]) / days, 1) for k in keys},
            "targets_from": oa["targets"].get("target_version"), "targets_to": ob["targets"].get("target_version"),
            "by_campaign": per}
