"""CampusFest Growth Center — Challenge A (attendee growth).
Run: streamlit run app.py"""
from __future__ import annotations

import json
import os
from datetime import date

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import importlib

from core import actions, copilot as cp, db, metrics as m


def _reload_if_changed(mod):
    """Streamlit Cloud re-runs app.py after a git pull but keeps already-imported modules in memory.
    Reload a core module when its file on disk is newer than the copy that was loaded."""
    try:
        if getattr(mod, "_LOADED_MTIME", None) != os.path.getmtime(mod.__file__):
            mod = importlib.reload(mod)
    except Exception:  # noqa: BLE001
        pass
    return mod


# dependency order: db -> metrics -> actions -> copilot
db, m, actions, cp = (_reload_if_changed(x) for x in (db, m, actions, cp))

st.set_page_config(page_title="CampusFest Growth Center", page_icon="🎪", layout="wide")

MIN_DATE, MAX_DATE = date(2025, 1, 15), date(2025, 4, 20)
REC_COLORS = {"SCALE": "#1a7f37", "MAINTAIN": "#6e7781", "FIX": "#bf8700", "STOP / CUT": "#cf222e",
              "insufficient data": "#8c959f"}
STAGE_COLORS = ["#4361ee", "#4895ef", "#4cc9f0", "#3a0ca3", "#7209b7"]


# ============================================================== data access & caching
@st.cache_resource
def get_con():
    db.ensure_db()
    return db.connect()


def con():
    return get_con()


def version() -> int:
    return actions.data_version(con())


@st.cache_data(show_spinner=False, max_entries=4)
def load_data(v: int) -> m.Data:
    return m.load(con())


def D() -> m.Data:
    return load_data(version())


@st.cache_data(show_spinner=False, max_entries=64)
def c_overview(v, asof, assumptions_json):
    return m.overview(load_data(v), asof, json.loads(assumptions_json))


@st.cache_data(show_spinner=False, max_entries=64)
def c_campaigns(v, asof):
    t = m.campaign_table(load_data(v), asof)
    for c in t.columns:
        if c not in ("campaign_id", "campaign_name", "channel", "owner_name", "plan_status"):
            t[c] = pd.to_numeric(t[c], errors="coerce")
    return t


@st.cache_data(show_spinner=False, max_entries=64)
def c_recs(v, asof, th_json):
    return m.scale_fix_stop(load_data(v), asof, json.loads(th_json))


@st.cache_data(show_spinner=False, max_entries=32)
def c_status_over_time(v, asof):
    return m.status_over_time(load_data(v), asof)


@st.cache_data(show_spinner=False, max_entries=64)
def c_series(v, asof, cid):
    return m.daily_series(load_data(v), asof, cid)


def inr(x):
    return "–" if x is None or pd.isna(x) else f"₹{x:,.0f}"


def pct(x):
    return "–" if x is None or pd.isna(x) else f"{x:.1%}"


def clean(v):
    """Editor cells come back as NaN/None/'' when empty; normalise to None."""
    if v is None or (isinstance(v, float) and pd.isna(v)) or (isinstance(v, str) and not v.strip()):
        return None
    return v


def saved(msg):
    st.toast(msg, icon="✅")


# ============================================================== sidebar (global controls)
def sidebar():
    with st.sidebar:
        st.markdown("### 🎪 CampusFest Growth Center")
        st.caption("Challenge A · Attendee growth · Bengaluru next-edition plan, run on 2025 data")
        st.session_state.setdefault("asof", MAX_DATE)
        asof = st.date_input("As-of date (end of day IST)", min_value=MIN_DATE, max_value=MAX_DATE, key="asof",
                             help="Every number is a point-in-time snapshot: nothing after this date is used.")

        def set_date(d):
            st.session_state.asof = d
        c1, c2, c3 = st.columns(3)
        c1.button("1 Mar", use_container_width=True, on_click=set_date, args=(date(2025, 3, 1),))
        c2.button("20 Mar", use_container_width=True, on_click=set_date, args=(date(2025, 3, 20),))
        c3.button("Final", use_container_width=True, on_click=set_date, args=(MAX_DATE,))
        with st.expander("Projection assumptions"):
            st.caption("Assumptions, not facts — used only for forward projections and what-ifs.")
            show = st.slider("Show rate of confirmed registrants", 0.4, 1.0, 0.70, 0.01, key="a_show")
            walk = st.slider("Walk-ins (% of registered visitors)", 0.0, 0.2, 0.05, 0.01, key="a_walk")
            rr = st.slider("Run-rate window (days)", 7, 28, 14, 1, key="a_rr")
        st.divider()
        st.caption(f"Data version #{version()} · SQLite · edits update all analytics instantly")
    return str(asof), {"show_rate": show, "walk_in_share": walk, "run_rate_days": rr}


# ============================================================== page: overview
def page_overview(asof, assumptions):
    o = c_overview(version(), asof, json.dumps(assumptions))
    t = o["targets"]
    phase_label = {"pre_event": "Pre-event", "during_event": "Event live", "post_event": "Post-event"}[o["phase"]]
    st.title("📊 Performance overview")
    st.caption(f"Snapshot **{asof}** · {phase_label} · Active targets: **{t.get('target_version', '–')}** "
               f"(effective {t.get('effective_at', '–')[:10]})")

    att = o.get("attainment", {})
    k = st.columns(5)
    k[0].metric("Identified external people", f"{o['identified_people']:,}",
                f"{pct(att.get('identified_people'))} of {t.get('identified_people_goal', 0):,}", delta_color="off")
    k[1].metric("Registered people", f"{o['registered_people']:,}",
                f"{pct(att.get('registrations'))} of {t.get('registration_goal', 0):,}", delta_color="off")
    k[2].metric("Confirmed registrants", f"{o['confirmed_people']:,}",
                f"{pct(o['rates']['registered_to_confirmed'])} of registered", delta_color="off")
    k[3].metric("Verified visitors", f"{o['visitors']:,}",
                f"{pct(att.get('visitors'))} of {t.get('visitor_goal', 0):,}", delta_color="off")
    k[4].metric("Net marketing spend", inr(o["spend_inr"]),
                f"{pct(att.get('budget_used'))} of {inr(t.get('marketing_budget_inr'))}", delta_color="off")

    pr = o["projection"]
    with st.container(border=True):
        if o["phase"] == "post_event":
            st.markdown(f"**Final outcome (actual):** {o['visitors']:,} verified visitors "
                        f"({o['registered_visitors']:,} registered + {o['walk_in_visitors']:,} walk-ins) · "
                        f"cost per visitor **{inr(o['unit_costs']['cost_per_visitor'])}** · show rate of confirmed "
                        f"**{pct(o['rates']['confirmed_show_rate'])}**")
        else:
            gap = (t.get("visitor_goal") or 0) - pr["visitors"]
            st.markdown(f"**Projection to event day** ({pr['days_to_event']} days left, "
                        f"{pr['registration_run_rate_per_day']}/day run-rate): ~**{pr['registrations']:,}** registrations · "
                        f"~**{pr['visitors']:,}** visitors vs goal {t.get('visitor_goal', 0):,} → "
                        f"{'gap of **' + format(round(gap), ',') + '**' if gap > 0 else 'on track ✅'} · projected spend "
                        f"{inr(pr['spend_inr'])}")
            st.caption(f"Model: {pr['method']}. Assumptions: {pr['assumptions_used']}")

    left, right = st.columns([1, 1])
    with left:
        stages = ["Identified people", "Started registration", "Registered", "Confirmed", "Attended (registered)"]
        vals = [o["identified_people"], o["started_registration_people"], o["registered_people"],
                o["confirmed_people"], o["registered_visitors"]]
        fig = go.Figure(go.Funnel(y=stages, x=vals, textinfo="value+percent previous",
                                  marker={"color": STAGE_COLORS}))
        fig.update_layout(title="Identified-people funnel (external only)", height=360, margin=dict(l=10, r=10, t=40, b=10))
        st.plotly_chart(fig, use_container_width=True)
        if o["walk_in_visitors"]:
            st.caption(f"+ {o['walk_in_visitors']} walk-in visitors without a registration (not in funnel).")
    with right:
        s = c_series(version(), asof, None)
        tg = D().targets.copy()
        s["registration_goal"] = [tg[tg.effective_at <= pd.Timestamp(x) + pd.Timedelta(days=1)].registration_goal.iloc[-1]
                                  if (tg.effective_at <= pd.Timestamp(x) + pd.Timedelta(days=1)).any() else None for x in s.date]
        fig = go.Figure()
        fig.add_scatter(x=s.date, y=s.cum_people, name="Identified people", line=dict(color="#4361ee"))
        fig.add_scatter(x=s.date, y=s.cum_registrations, name="Registrations", line=dict(color="#7209b7", width=3))
        fig.add_scatter(x=s.date, y=s.registration_goal, name="Registration goal", line=dict(dash="dash", color="#cf222e"))
        fig.update_layout(title="Cumulative growth vs registration goal", height=360, legend=dict(orientation="h", y=-0.2),
                          margin=dict(l=10, r=10, t=40, b=10))
        st.plotly_chart(fig, use_container_width=True)

    left, right = st.columns(2)
    with left:
        tg = D().targets
        fig = go.Figure()
        fig.add_scatter(x=s.date, y=s.cum_spend_inr, name="Cumulative net spend", fill="tozeroy", line=dict(color="#4895ef"))
        budget = [tg[tg.effective_at <= pd.Timestamp(x) + pd.Timedelta(days=1)].marketing_budget_inr.iloc[-1]
                  if (tg.effective_at <= pd.Timestamp(x) + pd.Timedelta(days=1)).any() else None for x in s.date]
        fig.add_scatter(x=s.date, y=budget, name="Approved budget", line=dict(dash="dash", color="#cf222e"))
        fig.update_layout(title="Budget pacing (₹)", height=320, legend=dict(orientation="h", y=-0.25),
                          margin=dict(l=10, r=10, t=40, b=10))
        st.plotly_chart(fig, use_container_width=True)
    with right:
        so = c_status_over_time(version(), asof)
        fig = px.area(so, x="date", y=["confirmed", "interested", "waitlisted", "cancelled"],
                      color_discrete_sequence=["#1a7f37", "#4895ef", "#bf8700", "#cf222e"])
        fig.update_layout(title="Registration status mix (weekly snapshots)", height=320, legend_title=None,
                          legend=dict(orientation="h", y=-0.25), margin=dict(l=10, r=10, t=40, b=10))
        st.plotly_chart(fig, use_container_width=True)

    st.subheader("🚨 Alerts")
    recs = c_recs(version(), asof, json.dumps({}))
    alerts = []
    for r in recs.itertuples():
        if r.recommendation in ("STOP / CUT", "FIX"):
            alerts.append(("error" if r.recommendation == "STOP / CUT" else "warning",
                           f"**{r.campaign_name} → {r.recommendation}**: {r.reason}"))
    if o["phase"] == "pre_event" and pr["spend_inr"] > (t.get("marketing_budget_inr") or 1e18):
        alerts.append(("warning", f"Spend pacing: projected {inr(pr['spend_inr'])} exceeds budget {inr(t['marketing_budget_inr'])}"))
    tasks = pd.read_sql("SELECT * FROM tasks", con())
    overdue = tasks[(tasks.due_date < asof) & (tasks.status != "done")]
    if len(overdue):
        alerts.append(("warning", f"**{len(overdue)} overdue task(s)** as of {asof}: " + "; ".join(overdue.title.head(3))))
    for kind, msg in alerts or [("success", "No alerts.")]:
        getattr(st, kind)(msg)


# ============================================================== page: campaigns
def page_campaigns(asof, assumptions):
    st.title("🔎 Campaign diagnostics")
    t = c_campaigns(version(), asof)
    post = m.phase(D(), asof) == "post_event"
    unit = "cost_per_visitor" if post else "cost_per_confirmed"
    st.caption(f"Snapshot {asof}. Primary unit cost: **{unit.replace('_', ' ')}** "
               f"({'attendance observed' if post else 'attendance not yet observable — watch brochure share as the show-up leading indicator'}).")

    view = t.copy()
    cols = ["campaign_name", "plan_status", "owner_name", "spend_inr", "planned_budget_inr", "budget_used", "identified_people",
            "registered", "confirmed", "visitors", "person_to_reg", "reg_to_confirmed", "show_rate", "brochure_rate",
            "cost_per_registration", "cost_per_confirmed", "cost_per_visitor", "spend_share", "visitor_share", "opt_out_rate"]
    pcts = ["budget_used", "person_to_reg", "reg_to_confirmed", "show_rate", "brochure_rate", "spend_share", "visitor_share", "opt_out_rate"]
    cfg = {c: st.column_config.NumberColumn(c.replace("_", " "), format="percent") for c in pcts}
    cfg.update({c: st.column_config.NumberColumn(c.replace("_", " "), format="₹%d") for c in
                ["spend_inr", "planned_budget_inr", "cost_per_registration", "cost_per_confirmed", "cost_per_visitor"]})
    st.dataframe(view[cols].astype({c: float for c in pcts + ["cost_per_registration", "cost_per_confirmed", "cost_per_visitor",
                                                               "planned_budget_inr"]}),
                 column_config=cfg, hide_index=True, use_container_width=True)

    c = t[t.campaign_id != m.UNATTRIBUTED].copy()
    c[unit] = c[unit].astype(float)
    avg = c.spend_inr.sum() / max(1, c["visitors" if post else "confirmed"].sum())
    left, right = st.columns(2)
    with left:
        c = c.sort_values(unit)
        fig = px.bar(c, x=unit, y="campaign_name", orientation="h", text=c[unit].map(lambda v: inr(v)),
                     color=c[unit] > avg, color_discrete_map={True: "#cf222e", False: "#1a7f37"})
        fig.add_vline(x=avg, line_dash="dash", annotation_text=f"portfolio {inr(avg)}")
        fig.update_layout(title=f"{unit.replace('_', ' ').title()} (₹)", showlegend=False, height=340,
                          yaxis_title=None, margin=dict(l=10, r=10, t=40, b=10))
        st.plotly_chart(fig, use_container_width=True)
    with right:
        out = "visitor_share" if post else "confirmed_share"
        c["confirmed_share"] = c.confirmed / max(1, c.confirmed.sum())
        mm = c.melt(id_vars="campaign_name", value_vars=["spend_share", out], var_name="share", value_name="value")
        fig = px.bar(mm, x="value", y="campaign_name", color="share", barmode="group", orientation="h",
                     color_discrete_sequence=["#6e7781", "#4361ee"])
        fig.update_layout(title=f"Spend share vs {out.replace('_', ' ')}", xaxis_tickformat=".0%", height=340,
                          yaxis_title=None, legend_title=None, legend=dict(orientation="h", y=-0.2),
                          margin=dict(l=10, r=10, t=40, b=10))
        st.plotly_chart(fig, use_container_width=True)

    left, right = st.columns(2)
    with left:
        stages = {"person_to_reg": "Identified→Registered", "reg_to_confirmed": "Registered→Confirmed", "show_rate": "Confirmed→Attended"}
        hm = c.set_index("campaign_name")[list(stages)].rename(columns=stages).astype(float)
        fig = px.imshow(hm, text_auto=".0%", color_continuous_scale="RdYlGn", zmin=0.5, zmax=1, aspect="auto")
        fig.update_layout(title="Funnel stage conversion — bottleneck heatmap", height=340, coloraxis_showscale=False,
                          margin=dict(l=10, r=10, t=40, b=10))
        st.plotly_chart(fig, use_container_width=True)
    with right:
        yv = "show_rate" if post else "reg_to_confirmed"
        fig = px.scatter(c.astype({"brochure_rate": float, yv: float}), x="brochure_rate", y=yv, size="spend_inr",
                         text="campaign_name", size_max=40)
        fig.update_traces(textposition="top center")
        fig.update_layout(title=f"Leading indicator: brochure share vs {yv.replace('_', ' ')}", xaxis_tickformat=".0%",
                          yaxis_tickformat=".0%", height=340, margin=dict(l=10, r=10, t=40, b=10))
        st.plotly_chart(fig, use_container_width=True)

    st.subheader("Drill-down")
    opts = dict(zip(t.campaign_name, t.campaign_id))
    name = st.selectbox("Campaign", list(opts))
    r = t.set_index("campaign_name").loc[name]
    a, b = st.columns([1, 2])
    with a:
        if r.campaign_id != m.UNATTRIBUTED:
            camp = D().campaigns.set_index("campaign_id").loc[r.campaign_id]
            st.markdown(f"**Channel:** {camp.channel} · **Owner:** {camp.owner_name}  \n**Audience:** {camp.target_audience}  \n"
                        f"**Objective:** {camp.objective}")
        st.markdown(f"Impressions **{r.impressions:,}** · Clicks **{r.clicks:,}** (CTR {pct(r.ctr)})  \n"
                    f"Sessions **{r.sessions:,}** · Anonymous form starts **{r.form_starts_anon:,}**  \n"
                    f"Opt-outs **{r.opted_out}** ({pct(r.opt_out_rate)}) · Cancelled **{r.cancelled}** · Waitlisted **{r.waitlisted}**")
        st.caption("Anonymous counts are platform events, not unique people.")
    with b:
        s = c_series(version(), asof, r.campaign_id)
        w = s.set_index("date").resample("W-SUN")[["new_people", "new_registrations", "spend_inr"]].sum().reset_index()
        fig = go.Figure()
        fig.add_bar(x=w.date, y=w.new_people, name="New people", marker_color="#4895ef")
        fig.add_bar(x=w.date, y=w.new_registrations, name="New registrations", marker_color="#7209b7")
        fig.add_scatter(x=w.date, y=w.spend_inr, name="Spend ₹", yaxis="y2", line=dict(color="#cf222e"))
        fig.update_layout(title=f"{name} — weekly", height=300, yaxis2=dict(overlaying="y", side="right", showgrid=False),
                          legend=dict(orientation="h", y=-0.25), margin=dict(l=10, r=10, t=40, b=10))
        st.plotly_chart(fig, use_container_width=True)


# ============================================================== page: decisions
def page_decisions(asof, assumptions):
    st.title("🎯 Decision support")
    st.markdown("Explicit, editable rules turn diagnostics into **scale / fix / stop** calls; the simulator sizes budget moves.")
    with st.expander("Decision thresholds", expanded=False):
        c1, c2, c3, c4 = st.columns(4)
        th = {"scale_if_cost_below_x_avg": c1.number_input("SCALE if unit cost ≤ × portfolio", 0.1, 2.0, 0.8, 0.05),
              "stop_if_cost_above_x_avg": c2.number_input("STOP if unit cost ≥ × portfolio", 1.0, 5.0, 1.5, 0.1),
              "fix_if_stage_gap_below": -c3.number_input("FIX if a stage is ≥ x% below portfolio", 0.0, 0.9, 0.15, 0.05),
              "showup_risk_if_brochure_below_x_avg": c4.number_input("Show-up risk if brochure share < × portfolio", 0.0, 1.0, 0.75, 0.05)}
    recs = c_recs(version(), asof, json.dumps(th))
    plan = D().plan.set_index("campaign_id")
    recs["current_plan_status"] = recs.campaign_id.map(plan.status)
    st.dataframe(recs[["campaign_name", "recommendation", "reason", "current_plan_status", "weakest_stage"]],
                 hide_index=True, use_container_width=True,
                 column_config={"recommendation": st.column_config.TextColumn("recommendation")})

    with st.form("apply_recs"):
        st.markdown("**Act on recommendations** — creates tracked tasks and/or updates campaign plan status.")
        pick = st.multiselect("Campaigns", recs.campaign_name.tolist(),
                              default=recs[recs.recommendation.isin(["STOP / CUT", "FIX"])].campaign_name.tolist())
        c1, c2, c3 = st.columns(3)
        mk_task = c1.checkbox("Create a task for each", True)
        set_status = c2.checkbox("Set plan status to recommendation", False)
        due = c3.date_input("Task due date", value=min(MAX_DATE, pd.Timestamp(asof).date() + pd.Timedelta(days=5)))
        if st.form_submit_button("Apply", type="primary"):
            status_map = {"SCALE": "scale", "FIX": "fix", "STOP / CUT": "stopped", "MAINTAIN": "active"}
            n = 0
            for r in recs[recs.campaign_name.isin(pick)].itertuples():
                if mk_task:
                    actions.create_task(con(), f"{r.recommendation}: {r.campaign_name}", f"Decision rule as of {asof}: {r.reason}",
                                        r.campaign_id, D().campaigns.set_index("campaign_id").owner_name.get(r.campaign_id),
                                        str(due), "high" if r.recommendation in ("STOP / CUT", "FIX") else "medium",
                                        source="decision_rules")
                    n += 1
                if set_status and r.recommendation in status_map:
                    actions.update_plan(con(), r.campaign_id, status=status_map[r.recommendation])
            saved(f"Applied to {len(pick)} campaign(s); {n} task(s) created")
            st.rerun()

    st.subheader("💸 Budget reallocation simulator")
    basis = m.cost_per_visitor_basis(D(), asof, assumptions)
    o = c_overview(version(), asof, json.dumps(assumptions))
    remaining = (o["targets"].get("marketing_budget_inr") or 0) - o["spend_inr"]
    st.caption(f"Basis: {basis.basis.iloc[0]}. Remaining approved budget: **{inr(remaining)}**. "
               "Model (assumption): marginal cost = basis × (1 + k × added / spend so far); cuts lose visitors at the basis cost.")
    k = st.slider("Diminishing returns k", 0.0, 1.5, 0.3, 0.1)
    ed = basis[["campaign_id", "campaign_name", "spend_inr", "cpv_basis"]].copy()
    ed["change_inr"] = 0
    ed = st.data_editor(ed, hide_index=True, use_container_width=True, disabled=["campaign_id", "campaign_name", "spend_inr", "cpv_basis"],
                        column_config={"cpv_basis": st.column_config.NumberColumn("cost/visitor basis", format="₹%.0f"),
                                       "spend_inr": st.column_config.NumberColumn("spend so far", format="₹%d"),
                                       "change_inr": st.column_config.NumberColumn("± change (₹)", step=1000)}, key="sim")
    changes = {r.campaign_id: r.change_inr for r in ed.itertuples() if r.change_inr}
    if changes:
        res = m.simulate_allocation(D(), asof, changes, k, assumptions)
        c1, c2, c3 = st.columns(3)
        c1.metric("Net spend change", inr(res["net_spend_change_inr"]))
        c2.metric("Estimated visitor change", f"{res['visitor_change']:+,.0f}")
        c3.metric("Within remaining budget?", "Yes" if res["net_spend_change_inr"] <= remaining else "No — over budget")
        st.dataframe(pd.DataFrame(res["by_campaign"]), hide_index=True, use_container_width=True)
        if st.button("Save as planned budgets", help="Adds each change to the campaign's planned budget (logged)."):
            for cid, x in changes.items():
                cur = plan.planned_budget_inr.get(cid) or 0
                actions.update_plan(con(), cid, planned_budget_inr=max(0, int(cur + x)))
            saved("Planned budgets updated")
            st.rerun()
    else:
        st.info("Enter ± amounts (e.g. −20000 on Paid Social, +10000 on Student Referrals) to see the estimated impact.")

    st.subheader("📐 Gap-to-goal calculator")
    goal = o["targets"].get("visitor_goal") or 0
    expected = o["visitors"] if o["phase"] == "post_event" else o["projection"]["visitors"]
    gap = goal - expected
    b = basis.dropna(subset=["cpv_basis"]).sort_values("cpv_basis")
    if gap > 0 and len(b):
        best = b.iloc[0]
        st.markdown(f"Visitor goal **{goal:,}** vs {'actual' if o['phase'] == 'post_event' else 'projected'} **{expected:,}** → "
                    f"gap **{gap:,}**. At the cheapest channel (**{best.campaign_name}**, {inr(best.cpv_basis)}/visitor, linear) "
                    f"closing it needs ≈ **{inr(gap * best.cpv_basis)}**; at the portfolio average ≈ "
                    f"**{inr(gap * (basis.spend_inr.sum() / max(1, basis.visitors.sum() if o['phase'] == 'post_event' else basis.confirmed.sum() * assumptions['show_rate'])))}**.")
    else:
        st.success(f"No gap: {expected:,} vs goal {goal:,}.")


# ============================================================== page: execution
def page_execution(asof, assumptions):
    st.title("✅ Execution management")
    tabs = st.tabs(["Tasks", "Campaigns & plan", "Log new data", "Targets", "Audit log"])
    camps = D().campaigns
    cmap = dict(zip(camps.campaign_id, camps.campaign_name))

    with tabs[0]:
        tasks = pd.read_sql("SELECT * FROM tasks ORDER BY CASE status WHEN 'done' THEN 1 ELSE 0 END, due_date", con())
        k = st.columns(5)
        for i, s_ in enumerate(actions.TASK_STATUSES):
            k[i].metric(s_.replace("_", " ").title(), int((tasks.status == s_).sum()))
        k[4].metric(f"Overdue @ {asof}", int(((tasks.due_date < asof) & (tasks.status != "done")).sum()))
        f1, f2 = st.columns(2)
        fs = f1.multiselect("Status filter", actions.TASK_STATUSES, default=["todo", "in_progress", "blocked"])
        fc = f2.multiselect("Campaign filter", list(cmap.values()))
        view = tasks[tasks.status.isin(fs)] if fs else tasks
        if fc:
            view = view[view.campaign_id.map(cmap).isin(fc)]
        view = view.assign(campaign=view.campaign_id.map(cmap), due_date=pd.to_datetime(view.due_date),
                           overdue=(view.due_date < asof) & (view.status != "done"), delete=False)
        edited = st.data_editor(
            view[["task_id", "title", "campaign", "owner_name", "due_date", "priority", "status", "overdue", "source", "delete"]],
            hide_index=True, use_container_width=True, key="task_editor",
            disabled=["task_id", "overdue", "source"],
            column_config={"campaign": st.column_config.SelectboxColumn(options=[""] + list(cmap.values())),
                           "priority": st.column_config.SelectboxColumn(options=actions.PRIORITIES, required=True),
                           "status": st.column_config.SelectboxColumn(options=actions.TASK_STATUSES, required=True),
                           "due_date": st.column_config.DateColumn(format="YYYY-MM-DD"),
                           "delete": st.column_config.CheckboxColumn("🗑")})
        if st.button("💾 Save task changes", type="primary"):
            inv = {v: k_ for k_, v in cmap.items()}
            n = 0
            try:
                for r in edited.itertuples():
                    if r.delete:
                        actions.delete_task(con(), int(r.task_id)); n += 1
                        continue
                    actions.update_task(con(), int(r.task_id), title=r.title, owner_name=clean(r.owner_name),
                                        campaign_id=inv.get(clean(r.campaign)),
                                        due_date=None if pd.isna(r.due_date) else str(pd.Timestamp(r.due_date).date()),
                                        priority=r.priority, status=r.status)
                saved("Tasks saved"); st.rerun()
            except actions.ValidationError as e:
                st.error(str(e))
        with st.form("new_task", clear_on_submit=True):
            st.markdown("**New task**")
            c1, c2, c3 = st.columns([3, 2, 2])
            title = c1.text_input("Title")
            camp = c2.selectbox("Campaign", [""] + list(cmap.values()))
            owner = c3.text_input("Owner")
            c4, c5, c6 = st.columns(3)
            due = c4.date_input("Due", value=pd.Timestamp(asof).date())
            prio = c5.selectbox("Priority", actions.PRIORITIES, index=1)
            stat = c6.selectbox("Status", actions.TASK_STATUSES)
            desc = st.text_area("Description", height=68)
            if st.form_submit_button("Add task"):
                try:
                    inv = {v: k_ for k_, v in cmap.items()}
                    actions.create_task(con(), title, desc, inv.get(camp), owner, str(due), prio, stat)
                    saved("Task added"); st.rerun()
                except actions.ValidationError as e:
                    st.error(str(e))

    with tabs[1]:
        plan = D().plan.merge(camps[["campaign_id", "campaign_name", "channel", "owner_name"]], on="campaign_id")
        sp = c_campaigns(version(), asof).set_index("campaign_id").spend_inr
        plan["spend_to_date"] = plan.campaign_id.map(sp).fillna(0)
        st.caption("Planned budgets are app plan values. Initial values are an ASSUMPTION (approved total split by spend share).")
        ed = st.data_editor(plan[["campaign_id", "campaign_name", "channel", "owner_name", "status", "planned_budget_inr",
                                  "spend_to_date", "notes", "budget_basis"]],
                            hide_index=True, use_container_width=True, key="plan_editor",
                            disabled=["campaign_id", "campaign_name", "channel", "spend_to_date", "budget_basis"],
                            column_config={"status": st.column_config.SelectboxColumn(options=actions.PLAN_STATUSES, required=True),
                                           "planned_budget_inr": st.column_config.NumberColumn("planned budget ₹", min_value=0, step=1000),
                                           "spend_to_date": st.column_config.NumberColumn(format="₹%d")})
        tot = int(ed.planned_budget_inr.fillna(0).sum())
        bud = m.targets_asof(D(), asof).get("marketing_budget_inr", 0)
        (st.warning if tot > bud else st.caption)(f"Sum of planned budgets {inr(tot)} vs approved {inr(bud)}")
        if st.button("💾 Save plan changes", type="primary"):
            try:
                for r in ed.itertuples():
                    actions.update_plan(con(), r.campaign_id, planned_budget_inr=int(r.planned_budget_inr or 0), status=r.status,
                                        notes=clean(r.notes), owner_name=clean(r.owner_name))
                saved("Plan saved"); st.rerun()
            except actions.ValidationError as e:
                st.error(str(e))
        with st.form("new_campaign", clear_on_submit=True):
            st.markdown("**Launch a new campaign** (e.g. a Bengaluru fest-circuit test)")
            c1, c2, c3, c4 = st.columns(4)
            nm = c1.text_input("Name")
            ch = c2.text_input("Channel", "college_fest_circuit")
            ow = c3.text_input("Owner")
            bu = c4.number_input("Planned budget ₹", 0, 1_000_000, 10000, 1000)
            au = st.text_input("Target audience")
            ob = st.text_input("Objective")
            if st.form_submit_button("Create campaign"):
                try:
                    cid = actions.create_campaign(con(), nm, ch, ow, au, ob, asof, "2025-04-13", bu)
                    saved(f"Campaign {cid} created"); st.rerun()
                except actions.ValidationError as e:
                    st.error(str(e))

    with tabs[2]:
        st.caption("Simulate new actuals arriving. Every entry is logged and immediately changes the funnel, costs, "
                   "recommendations and copilot answers.")
        with st.form("daily", clear_on_submit=True):
            st.markdown("**Daily marketing activity / spend**")
            c1, c2 = st.columns(2)
            cn = c1.selectbox("Campaign", list(cmap.values()))
            dd = c2.date_input("Activity date", value=pd.Timestamp(asof).date(), min_value=MIN_DATE, max_value=MAX_DATE)
            c = st.columns(6)
            vals = [c[i].number_input(lbl, value=0, step=1) for i, lbl in enumerate(
                ["Impressions", "Clicks", "Reach", "Sessions", "Form starts", "Spend ₹ (neg = credit)"])]
            if st.form_submit_button("Add row"):
                try:
                    inv = {v: k_ for k_, v in cmap.items()}
                    aid = actions.add_daily_marketing(con(), inv[cn], str(dd), *vals)
                    saved(f"Added {aid}"); st.rerun()
                except actions.ValidationError as e:
                    st.error(str(e))
        with st.form("regstatus", clear_on_submit=True):
            st.markdown("**Registration status change** (adds a new history version; earlier snapshots unaffected)")
            c1, c2, c3 = st.columns(3)
            rid = c1.text_input("Registration ID (e.g. R0001)")
            ns = c2.selectbox("New status", actions.REG_STATUSES, index=1)
            ea = c3.date_input("Effective date", value=pd.Timestamp(asof).date(), min_value=MIN_DATE, max_value=MAX_DATE)
            if st.form_submit_button("Apply status"):
                try:
                    actions.set_registration_status(con(), rid.strip(), ns, f"{ea} 12:00:00")
                    saved("Status recorded"); st.rerun()
                except actions.ValidationError as e:
                    st.error(str(e))
        q = st.text_input("Look up registrations by person name or ID")
        if q:
            st.dataframe(pd.read_sql("SELECT r.registration_id, r.person_id, r.person_name, r.campaign_name, r.registered_at, "
                                     "(SELECT status FROM registration_history h WHERE h.registration_id=r.registration_id "
                                     "ORDER BY effective_at DESC LIMIT 1) latest_status FROM registrations r "
                                     "WHERE r.person_name LIKE ? OR r.registration_id = ? OR r.person_id = ? LIMIT 50",
                                     con(), params=(f"%{q}%", q, q)), hide_index=True, use_container_width=True)

    with tabs[3]:
        st.dataframe(D().targets.sort_values("effective_at"), hide_index=True, use_container_width=True)
        with st.form("targets"):
            st.markdown("**New target version** (constraint change: takes effect from its date onward)")
            cur = m.targets_asof(D(), asof)
            c = st.columns(5)
            eff = c[0].date_input("Effective date", value=pd.Timestamp(asof).date(), min_value=MIN_DATE, max_value=MAX_DATE)
            g1 = c[1].number_input("People goal", 0, 100000, cur.get("identified_people_goal", 0))
            g2 = c[2].number_input("Registration goal", 0, 100000, cur.get("registration_goal", 0))
            g3 = c[3].number_input("Visitor goal", 0, 100000, cur.get("visitor_goal", 0))
            g4 = c[4].number_input("Budget ₹", 0, 10_000_000, cur.get("marketing_budget_inr", 0), 5000)
            lbl = st.text_input("Label", "Mid-campaign revision")
            if st.form_submit_button("Add target version"):
                actions.add_target_version(con(), f"{eff} 09:00:00", g1, g2, g3, g4, lbl)
                saved("Targets updated"); st.rerun()

    with tabs[4]:
        st.dataframe(pd.read_sql("SELECT * FROM audit_log ORDER BY log_id DESC LIMIT 300", con()),
                     hide_index=True, use_container_width=True)


# ============================================================== page: copilot
SUGGESTED = [
    "Which campaigns are underperforming and why?",
    "Where is the biggest bottleneck in our funnel?",
    "If we move ₹20,000 from Paid Social to Student Referrals, what happens?",
    "As of 20 March, were we on track to hit the visitor goal?",
    "Which age group attended the most?",
    "Create a task to fix the weakest campaign.",
]


def _clean_key(k):
    """Strip whitespace and stray quotes that often sneak in when pasting into Secrets."""
    if not k:
        return None
    k = str(k).strip().strip('"').strip("'").strip()
    return k or None


def gemini_key_with_source():
    """Return (key, source). Session-pasted key wins, then Streamlit secrets, then environment."""
    k = _clean_key(st.session_state.get("user_gemini_key"))
    if k:
        return k, "key pasted in this browser session"
    try:
        k = _clean_key(st.secrets.get("GEMINI_API_KEY"))
    except Exception:  # noqa: BLE001
        k = None
    if k:
        return k, "Streamlit secret GEMINI_API_KEY"
    for var in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        k = _clean_key(os.environ.get(var))
        if k:
            return k, f"environment variable {var}"
    return None, None


def gemini_key():
    return gemini_key_with_source()[0]


def mask_key(k):
    return f"{k[:4]}…{k[-4:]} ({len(k)} chars)" if k and len(k) > 8 else "(too short)"


def explain_model_error(e: Exception) -> str:
    msg = str(e)
    if "API_KEY_INVALID" in msg or "API key not valid" in msg:
        return ("⚠️ **Google rejected the API key** (API_KEY_INVALID). Check under ⚙️ Model settings which key source is "
                "in use. Then: (1) copy the full key from aistudio.google.com/apikey; (2) in Streamlit Secrets use exactly "
                "`GEMINI_API_KEY = \"<your key>\"` with no extra spaces; "
                "(3) clear the session-key field if you typed something there; (4) reboot the app after editing Secrets.")
    if "PERMISSION_DENIED" in msg or "SERVICE_DISABLED" in msg:
        return ("⚠️ **The key is valid but not allowed to use the Gemini API.** Enable the Generative Language API for "
                "the key's Google Cloud project, or create a fresh key in Google AI Studio.")
    low = msg.lower()
    if "timed out" in low or "timeout" in low or "deadline_exceeded" in low:
        return ("⏱️ **Gemini didn't respond in time** (60 s per request). It is usually busy on the free tier; "
                "ask again in a minute, or switch to another model under ⚙️ Model settings (🔌 Test key lists them).")
    if "RESOURCE_EXHAUSTED" in msg or "429" in msg:
        return "⚠️ **Gemini rate limit / free-tier quota reached.** Wait a minute and retry, or switch to another model."
    if "model name format" in msg.lower():
        return (f"⚠️ **`{gemini_model()}` is not a valid model id.** Use the id form, e.g. `gemini-3.5-flash`, not the "
                "display name. Click 🔌 Test key to pick an available model automatically.")
    if "NOT_FOUND" in msg and "model" in msg.lower():
        return (f"⚠️ **Model `{gemini_model()}` was not found.** Change the model name under ⚙️ Model settings "
                "(e.g. `gemini-3.5-flash`), or click 🔌 Test key to auto-pick an available model.")
    return f"⚠️ Model call failed: `{type(e).__name__}: {msg[:400]}`"


def gemini_model():
    try:
        mdl = st.secrets.get("GEMINI_MODEL")
    except Exception:  # noqa: BLE001
        mdl = None
    return cp.normalize_model_name(st.session_state.get("gemini_model") or mdl or cp.DEFAULT_MODEL)


def page_copilot(asof, assumptions):
    st.title("🤖 AI Growth Analyst & Copilot")
    st.caption(f"Answers come from live tool calls on the app database at as-of **{asof}** — change data or the date and "
               "answers change. Drafted actions need your confirmation.")
    ss = st.session_state
    ss.setdefault("chat", [])          # display messages
    ss.setdefault("gem_history", [])   # model-side history
    if "toolbox" not in ss:
        ss.toolbox = cp.ToolBox(con(), db.DB_PATH, asof, assumptions)
    tb: cp.ToolBox = ss.toolbox
    tb.con, tb.asof, tb.assumptions = con(), asof, assumptions

    key, source = gemini_key_with_source()
    with st.expander("⚙️ Model settings", expanded=not key or ss.get("key_error", False)):
        typed = st.text_input("Gemini model id", gemini_model(),
                              help="Use the model id, e.g. gemini-3.5-flash (display names are converted automatically).")
        ss.gemini_model = cp.normalize_model_name(typed)
        if typed.strip() != ss.gemini_model:
            st.caption(f"Will call model id `{ss.gemini_model}`")
        if ss.get("available_models"):
            st.caption("Models this key can use: " + ", ".join(f"`{m_}`" for m_ in ss.available_models[:10]))
        if key:
            st.caption(f"Using key from **{source}**: `{mask_key(key)}`")
        else:
            st.warning("No Gemini API key configured. Add `GEMINI_API_KEY` to Streamlit secrets / environment, "
                       "or paste a key for this browser session (not stored).")
        ss.user_gemini_key = st.text_input("Gemini API key (session only, overrides Secrets)", type="password",
                                           value=ss.get("user_gemini_key", ""))
        if key and st.button("🔌 Test key"):
            client = cp.make_client(key)
            mdl = gemini_model()
            try:
                try:
                    r = client.models.generate_content(model=mdl, contents="Reply with the word OK.")
                except Exception as e:  # noqa: BLE001
                    alt = cp.pick_available_model(client) if cp._is_model_not_found(e) else None
                    if not alt:
                        raise
                    mdl, ss.gemini_model = alt, alt
                    r = client.models.generate_content(model=mdl, contents="Reply with the word OK.")
                st.success(f"Key works with `{mdl}`: {(r.text or '').strip()[:40]}")
                ss.key_error = False
                ss.available_models = cp.list_generate_models(client)
            except Exception as e:  # noqa: BLE001
                st.error(explain_model_error(e))
        if st.button("🧹 New conversation"):
            ss.chat, ss.gem_history, ss.toolbox = [], [], cp.ToolBox(con(), db.DB_PATH, asof, assumptions)
            st.rerun()

    for i, msg in enumerate(ss.chat):
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg.get("trace"):
                with st.expander(f"🔍 {len(msg['trace'])} tool call(s) behind this answer"):
                    for t in msg["trace"]:
                        st.markdown(f"**{t['tool']}** `{json.dumps(t['args'], default=str)[:300]}`")
                        st.code(t["result_preview"], language="json")

    pending = [p for p in tb.proposals.values() if p.status == "pending"]
    for p in pending:
        with st.container(border=True):
            st.markdown(f"**📝 Drafted action — {p.kind.replace('_', ' ')}** (not saved yet)")
            st.json(p.payload)
            st.caption(f"Why: {p.rationale}")
            c1, c2 = st.columns(2)
            if c1.button("✅ Confirm & save", key=f"ok_{p.proposal_id}", type="primary"):
                res = tb.execute_proposal(p.proposal_id, True)
                cp.note_to_history(ss.gem_history, f"User CONFIRMED proposal {p.proposal_id}. Result: {res}")
                ss.chat.append({"role": "assistant", "content": f"✅ {res}"})
                st.rerun()
            if c2.button("✖ Reject", key=f"no_{p.proposal_id}"):
                res = tb.execute_proposal(p.proposal_id, False)
                cp.note_to_history(ss.gem_history, f"User REJECTED proposal {p.proposal_id}. Nothing saved.")
                ss.chat.append({"role": "assistant", "content": "✖ Draft discarded — nothing was saved."})
                st.rerun()

    prompt = st.chat_input("Ask about performance, bottlenecks, what-ifs, or ask me to create a task…")
    if not ss.chat:
        st.markdown("**Try:**")
        cols = st.columns(3)
        for i, q in enumerate(SUGGESTED):
            if cols[i % 3].button(q, key=f"sug{i}", use_container_width=True):
                prompt = q
    if prompt:
        if not key:
            st.error("Configure a Gemini API key first (Model settings above).")
            return
        ss.chat.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)
        with st.chat_message("assistant"):
            status = st.status("Analysing live data…", expanded=True)

            def progress(msg):
                status.update(label=msg)
                status.write(msg)
            try:
                client = cp.make_client(key)
                answer, trace = cp.run_turn(client, gemini_model(), ss.gem_history, prompt, tb, on_progress=progress)
                if getattr(tb, "model_used", None) and tb.model_used != gemini_model():
                    answer += f"\n\n_(Model `{gemini_model()}` is unavailable for this key; switched to `{tb.model_used}`.)_"
                    ss.gemini_model = tb.model_used
                status.update(label="Done", state="complete", expanded=False)
            except Exception as e:  # noqa: BLE001
                answer, trace = explain_model_error(e), []
                ss.key_error = "API_KEY" in str(e) or "PERMISSION_DENIED" in str(e)
                status.update(label="Failed", state="error", expanded=False)
        ss.chat.append({"role": "assistant", "content": answer, "trace": trace})
        st.rerun()


# ============================================================== page: data & method
def page_data(asof, assumptions):
    st.title("📚 Data, definitions & method")
    st.markdown("""
**Source:** CampusFest 2025 attendee dataset (synthetic, 12–13 Apr 2025, records 15 Jan–20 Apr). Used as the
historical baseline for planning the **next Bengaluru** edition.

**Metric definitions** (all external people only; end-of-day IST snapshots; latest history version at the date):
- *Identified people* — distinct external person IDs first seen ≤ date.  *Registered* — with a registration ≤ date.
- *Confirmed* — latest registration status = confirmed.  *Visitor* — admitted **and** verified check-in (distinct person).
- *Spend* — net ledger INR (credits negative).  *Attribution* — person's fixed first campaign (= registration campaign).
- Impressions, clicks, reach, sessions and anonymous form starts are platform **event counts**, never mixed with people counts.

**Cleaning:** exact duplicate IDs removed (2 marketing rows, 4 status versions, 20 check-ins); 60 internal/staff/test
people excluded from targets; denied/pending/unverified check-ins ignored; repeat admissions counted once.

**Facts vs assumptions:** per-campaign planned budgets, projection show rate / walk-ins, diminishing returns in the
simulator and seeded tasks are **assumptions or simulated** and labelled as such in the UI.
""")
    st.subheader("Live table sizes")
    rows = {t: con().execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in
            ["campaigns", "daily_marketing", "people", "interactions", "registrations", "registration_history", "checkins",
             "targets", "tasks", "audit_log"]}
    st.dataframe(pd.DataFrame(rows.items(), columns=["table", "rows"]), hide_index=True)

    st.subheader("Reset or load data")
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("Restore the **original dataset** (drops all edits, tasks and plan changes).")
        if st.button("↩️ Reset to original data"):
            actions.reset_database()
            st.cache_data.clear(); st.cache_resource.clear()
            st.session_state.pop("toolbox", None)
            saved("Database rebuilt from the original workbook"); st.rerun()
    with c2:
        up = st.file_uploader("Load a modified workbook (same sheet structure)", type=["xlsx"])
        if up is not None and st.button("Rebuild from uploaded workbook"):
            tmp = db.ROOT / "data" / "uploaded.xlsx"
            tmp.write_bytes(up.getvalue())
            try:
                rep = actions.reset_database(xlsx=tmp)
                st.cache_data.clear(); st.cache_resource.clear()
                st.session_state.pop("toolbox", None)
                st.success("Rebuilt."); st.json(rep)
            except Exception as e:  # noqa: BLE001
                st.error(f"Could not load workbook: {e}")
    st.download_button("⬇️ Download tasks (CSV)", pd.read_sql("SELECT * FROM tasks", con()).to_csv(index=False),
                       "tasks.csv", "text/csv")


# ============================================================== router
asof, assumptions = sidebar()
pages = {
    "📊 Overview": page_overview, "🔎 Campaigns": page_campaigns, "🎯 Decisions": page_decisions,
    "✅ Execution": page_execution, "🤖 AI Copilot": page_copilot, "📚 Data & method": page_data,
}
nav = st.navigation([st.Page(lambda f=f: f(asof, assumptions), title=t, default=(i == 0),
                             url_path=t.split(" ", 1)[1].replace(" & ", "-").lower().replace(" ", "-"))
                     for i, (t, f) in enumerate(pages.items())])
nav.run()
