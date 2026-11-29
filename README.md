# CampusFest Growth Center — Challenge A (Attendee Growth)

A command center to run, monitor and optimise attendee acquisition for a college festival
(**Bengaluru next-edition** plan, built on the CampusFest 2025 attendee dataset). Python · Streamlit · SQLite · Gemini.

| Module | What it does |
|---|---|
| 📊 **Overview** (Measure) | Point-in-time KPIs vs the active target version, identified-people funnel, cumulative growth vs goal, budget pacing, status mix, projection, alerts |
| 🔎 **Campaigns** (Diagnose) | Per-campaign economics (cost per registration / confirmed / visitor), spend share vs outcome share, bottleneck heatmap, brochure-share leading indicator, drill-down |
| 🎯 **Decisions** (Support) | Editable scale / fix / stop rules, one-click tasks or plan-status changes from recommendations, budget reallocation simulator, gap-to-goal calculator |
| ✅ **Execution** (Manage) | Task tracker (owners, deadlines, priority, status, overdue), campaign plan editor, launch new campaigns, log new spend/activity, change registration status, add target versions, audit log |
| 🤖 **AI Copilot** | Gemini agent that answers only through tools over the live DB (metrics, diagnosis, trends, what-ifs, read-only SQL, exact calculator), drafts tasks/plan changes that save only on **Confirm**, and says when the data can't answer |
| 📚 **Data & method** | Definitions, cleaning rules, facts vs assumptions, reset to original data, load a modified workbook |

Every number in every module comes from one engine, `core/metrics.py`. Edits are written to SQLite through
`core/actions.py`, logged in `audit_log`, and immediately change the dashboard **and** the copilot's answers.

## Run locally

```bash
pip install -r requirements.txt
```

```bash
export GEMINI_API_KEY=your-key   # free key from https://aistudio.google.com/apikey (optional: GEMINI_MODEL, default gemini-3.8-flash; if a model is retired the copilot auto-switches to the newest available Flash model)
```

```bash
streamlit run app.py
```

The database (`data/campusfest.db`) is built automatically from `data/raw/attendee_dataset.xlsx` on first run.
Rebuild it any time with `python -m core.db` or the **Reset to original data** button.

## Deploy (Streamlit Community Cloud, free)

1. Push this folder to a GitHub repo.
2. On share.streamlit.io → *New app* → pick the repo, main file `app.py`.
3. *Advanced settings → Secrets*: `GEMINI_API_KEY = "..."` (optionally `GEMINI_MODEL = "gemini-3.8-flash"`).

Reviewers can also paste their own key in **AI Copilot → Model settings** (kept in the browser session only).

## Tests

```bash
python -m pytest -q tests
```

- `test_metrics.py` reconciles headline numbers with independent pandas calculations on the raw workbook, checks
  point-in-time behaviour (target switch on 15 Mar, no visitors before the event, past status unaffected by later
  versions) and that a data edit flows through.
- `test_copilot_ui.py` runs the copilot loop with a scripted stand-in model: tool calls → drafted task → confirm →
  saved → follow-up question sees the new task.
- `tests/fake_llm_server.py` starts the real app with that stand-in model for browser testing without an API key.

## Phase 1 baselines

`python scripts/baselines.py` regenerates `docs/phase1_baselines.md` (cleaning report, final outcome vs targets,
campaign economics, leading indicators, projection backtest, scale/fix/stop at two dates, capacity facts).

## Known limitations (so far)

- SQLite on Streamlit Community Cloud persists while the app is running but resets on a reboot/redeploy
  (the app rebuilds from the original workbook). A hosted Postgres (e.g. Supabase) would make edits durable.
- Per-campaign planned budgets are not in the source; they start as an assumption (approved total split by spend share).
- Projections and the reallocation simulator are simple, transparent models with editable assumptions; unit costs
  are correlational (no holdout tests), not proven incrementality.
- Seeded tasks are simulated examples, labelled `seed (simulated)`.
