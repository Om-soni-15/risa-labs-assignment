# CampusFest Growth Center — Challenge A: Attendee Growth

**Author:** Soni Om Bhaveshkumar (IIT BHU) · RISA Labs Growth APM assignment
**City:** Bengaluru · **Goal:** maximise the number of people who *actually attend* the next CampusFest edition.

| Deliverable | Where |
|---|---|
| 3-slide strategy (PDF) | [`docs/Growth_Strategy.pdf`](docs/Growth_Strategy.pdf) |
| Working product (dashboard + campaign/task manager + AI copilot) | Live: **https://risa-labs-assignment.streamlit.app/** · code: `app.py`, `core/` |
| README (research, assumptions, calculations, framework, setup, tools, limitations) | this file |

---

## Contents
1. [TL;DR](#1-tldr)
2. [Why Bengaluru (research)](#2-why-bengaluru)
3. [Data: what was provided, how it was cleaned, how it is measured](#3-data)
4. [What 2025 tells us (baselines)](#4-what-2025-tells-us)
5. [Slide 1 — target model and detailed calculations](#5-slide-1--how-high-can-we-aim-the-model)
6. [Slide 2 — prioritisation framework and the five bets](#6-slide-2--where-we-place-our-bets)
7. [Slide 3 — leading indicators, thresholds, adaptation](#7-slide-3--how-we-will-know-whats-working)
8. [The product: Growth Center](#8-the-product-growth-center)
9. [The AI Growth Analyst & Copilot](#9-the-ai-growth-analyst--copilot)
10. [Setup, deployment and tests](#10-setup-deployment-and-tests)
11. [Tools used, and what was reused / modified / verified](#11-tools-used)
12. [Known limitations](#12-known-limitations)
13. [Repository map](#13-repository-map)

---

## 1. TL;DR

- **2025 baseline (from the provided data):** 2,050 unique verified external attendees on ₹2.74L net spend
  (₹134 per attendee), 93% of the revised visitor goal of 2,200.
- **The insight that drives everything:** two channels — Paid Social and Creator Partners — took **55% of spend
  but produced 25% of attendees**, because only ~60% of their confirmed registrants showed up (vs 81–92% for
  clubs, referrals, ambassadors, community groups and organic search). On cost per *confirmed registrant* they
  looked normal mid-campaign; on cost per *attendee* they were 2–2.5× the portfolio.
- **Target:** **base 2,361 attendees (+15%) on the same ₹3.0L budget**, purely by reallocating; **stretch 3,279
  (+60%) on ₹4.2L** (₹1.2L sponsor co-funded). Every rate in the model is observed in 2025 data; the model
  reproduces 2025 exactly (2,050) when fed the 2025 budget mix.
- **Bets (ICE-ranked):** ① club & community partnerships, ② "bring your squad" referral loop (double down);
  ③ ambassadors paid per *verified attendee*, ④ show-up engine with a holdout, ⑤ ₹15k-gated Bengaluru
  fest-circuit pilot (test → scale). Cut paid-social prospecting and paid creator fees; reject email drips.
- **Leading indicator:** a campaign's *brochure-download share* flagged Paid Social on **1 March 2025** — six
  weeks before it finished at ₹274/attendee — while its cost per confirmed still looked fine.
- **Product:** a Streamlit Growth Center on SQLite with point-in-time analytics, decision rules, a budget
  simulator, a task/campaign manager whose edits instantly update analytics, and a Gemini copilot that answers
  only through tool calls on the live database, drafts tasks that save only on user confirmation, and says when
  the data cannot answer.

---

## 2. Why Bengaluru

| Fact | Value | Source |
|---|---|---|
| Colleges in Bengaluru Urban district | **1,106 — #1 district in India** | AISHE 2021-22, reported by PTI / [Deccan Herald](https://deccanherald.com/india/bangalore-urban-district-tops-list-with-highest-number-of-colleges-1186213.html) |
| Colleges in Karnataka | 4,430 (3rd-highest state) | AISHE 2021-22 via PTI / [The South First](https://thesouthfirst.com/pti/karnataka-has-3rd-highest-number-of-colleges-in-india-aishe-report/) |
| Higher-education enrolment, Karnataka | 24,36,540 | AISHE portal data, [Careers360](https://news.careers360.com/aishe-2021-22-report-11-state-ut-higher-education-enrollment-drop-rise-phd-ug-pg-uttarakhand-west-bengal-bihar-education-ministry/amp) |
| Footfall at a single Bengaluru college fest (Mount Carmel, *Cul-Ah*) | ~10,000 | [Deccan Herald via inkl](https://www.inkl.com/news/bengaluru-campuses-abuzz-as-college-festivals-return-in-offline-mode-after-2-years) |
| Median no-show rate, free events (1,070+ events) | ~28% | [PheedLoop Event Data Lab #05](https://pheedloop.com/blog/event-data-lab-report-5) |

**Reasoning.** Our cheapest, highest-show-up 2025 channels (clubs, referrals, ambassadors, community groups) all
spread *peer-to-peer between campuses*. They work best where colleges are densest, and no Indian district has more
colleges than Bengaluru Urban. Demand for fests is proven locally (~10k footfall at a single college fest), and the
city's density of consumer/tech brands makes sponsor co-funded activations (needed for the stretch case) realistic.

**Derived estimate (assumption, not a sourced fact):** Bengaluru students ≈ 1,106 colleges × (24,36,540 / 4,430 ≈
550 students per college) ≈ **6.1 lakh**. The Karnataka average includes universities and standalone institutions,
and Bengaluru colleges are likely larger than average, so this is a rough figure. **Addressable ≈ 35% ≈ 2.1 lakh**
(students within ~60 minutes of the venue who are fest-going age) — an explicit assumption.

---

## 3. Data

### 3.1 Provided dataset
`data/raw/attendee_dataset.xlsx` — CampusFest 2025 (fictional, synthetic), two-day event 12–13 Apr 2025, records
15 Jan–20 Apr 2025. Sheets: Event, Targets (2 versions: launch plan 15 Jan, revised plan 15 Mar), Campaigns (7),
Daily Marketing (483 rows), People (3,685), Interest & Engagement (11,650), Registrations (2,840), Registration
History (5,911), Check-ins (3,390).

### 3.2 Cleaning rules (all in `core/db.py` + `core/metrics.py`)
| Rule | Effect |
|---|---|
| Exact repeated stable IDs are import-retry copies → keep one (and fail loudly if a duplicated ID has different content) | −2 marketing rows, −4 status versions, −20 check-ins |
| Targets count **external** people only | 40 internal, 10 staff, 10 test people excluded |
| Attendance = `admitted` **and** `verified` check-in, distinct person | 50 denied and 30 pending/unverified ignored; 725 people who entered both days counted once |
| Histories are full-state versions → latest version **at or before** the snapshot | status as of any date; no later outcome leaks into earlier snapshots |
| A selected date means **end of that day IST** | target revision effective 15 Mar 09:00 applies to the 15 Mar snapshot |
| Spend is net ledger INR | 4 negative rows (vendor credits) net against spend |
| Anonymous platform counts (impressions, clicks, reach, sessions, form starts) are events, not people | never mixed with person counts; summed reach is not unique reach |
| Attribution = person's fixed first campaign | verified identical to registration campaign and check-in campaign for every record; walk-ins are "unattributed" |

### 3.3 Metric definitions
- **Identified people** — distinct external `person_id` with `first_seen_at` ≤ snapshot.
- **Registered** — distinct external people with a registration ≤ snapshot.
- **Confirmed** — latest registration status = `confirmed`.
- **Attendee / visitor** — distinct external person with an admitted + verified check-in.
- **Show rate** — registered attendees ÷ confirmed registrants.
- **Cost per attendee (CPV)** — net spend ÷ verified attendees (north-star unit cost).
- **Brochure share** — share of a campaign's identified people who downloaded the brochure (leading indicator).

### 3.4 Facts vs assumptions
Everything computed from the dataset is a **fact** (observed). Everything below is an **assumption** and is labelled
as such in the slides, the UI and the copilot's instructions:
per-campaign planned budgets (not in the source; seeded as the approved total split by spend share), the projection
show rate (70%) and walk-in share (5%), diminishing-returns factor k, the Bengaluru student estimate and addressable
share, the stretch show-up uplift (+5 pp), the new channel's yield, and the seeded example tasks (labelled
`seed (simulated)`).

---

## 4. What 2025 tells us

Full auto-generated report: [`docs/phase1_baselines.md`](docs/phase1_baselines.md) (`python scripts/baselines.py`).

### 4.1 Outcome vs revised target (20 Apr 2025)
| Metric | Actual | Target | Attainment |
|---|---|---|---|
| Identified external people | 3,625 | 3,600 | 100.7% |
| Registered external people | 2,800 | 3,200 | 87.5% |
| Unique verified external attendees | 2,050 | 2,200 | 93.2% |
| Net marketing spend | ₹274,000 | ₹300,000 | 91.3% |

Funnel: identified → registered 77.2% · registered → confirmed 89.3% · confirmed → attended 77.0% ·
walk-ins 125 (6.1% of attendees).

### 4.2 Campaign economics
| Campaign | Spend | People | Registered | Confirmed | Attendees | Show rate | ₹/registration | ₹/attendee | Spend share | Attendee share |
|---|---|---|---|---|---|---|---|---|---|---|
| Campus Ambassadors | ₹42,000 | 600 | 520 | 480 | 390 | 81.2% | ₹81 | ₹108 | 15.3% | 19.0% |
| Paid Social | ₹93,000 | 960 | 680 | 580 | 340 | **58.6%** | ₹137 | **₹274** | 33.9% | 16.6% |
| Creator Partners | ₹59,000 | 490 | 350 | 290 | 175 | **60.3%** | ₹169 | **₹337** | 21.5% | 8.5% |
| College Partnerships | ₹31,000 | 500 | 450 | 420 | 385 | 91.7% | ₹69 | ₹81 | 11.3% | 18.8% |
| Student Referrals | ₹19,000 | 410 | 350 | 320 | 275 | 85.9% | ₹54 | **₹69** | 6.9% | 13.4% |
| Organic Search | ₹14,000 | 290 | 250 | 225 | 195 | 86.7% | ₹56 | ₹72 | 5.1% | 9.5% |
| Community Groups | ₹16,000 | 250 | 200 | 185 | 165 | 89.2% | ₹80 | ₹97 | 5.8% | 8.0% |
| Walk-ins (unattributed) | – | 125 | – | – | 125 | – | – | – | – | 6.1% |

### 4.3 Leading indicators of attendance (confirmed registrants, behaviour before the event)
| Behaviour | Show rate if yes | Show rate if no | Raw lift | Avg lift *within* a campaign |
|---|---|---|---|---|
| Brochure download | 82.4% | 70.6% | +11.7 pp | +2.2 pp |
| Event question submitted | 85.7% | 76.3% | +9.4 pp | −0.5 pp |
| Nurture email opened | 77.2% | 77.0% | +0.2 pp | +0.3 pp |
| Nurture email clicked | 77.0% | 77.0% | +0.0 pp | +0.1 pp |

**Interpretation.** *Which campaign a person came from* is the dominant predictor of show-up. Brochure share works
as a **campaign-level** quality signal (campaigns whose leads download the brochure show up), not a strong
individual predictor. Email nurture shows no measurable effect — which is why we reject email drips and insist on a
holdout for the show-up engine. All of this is correlational.

### 4.4 The back-test that shaped Slide 3
| Snapshot | Paid Social cost/confirmed | Portfolio | Paid Social brochure share | Portfolio | Rule output |
|---|---|---|---|---|---|
| 1 Mar 2025 | ₹141 | ₹145 | 24% | 45% | **FIX — show-up risk** |
| 20 Apr 2025 (final) | — | — | — | — | 58.6% show, ₹274/attendee (1.9× portfolio) |

Paid Social and Creators (flagged STOP on 1 Mar) spent a further ₹40,200 + ₹34,600 = **₹74,800 after 1 March**.
The same rules also flagged Referrals and Community Groups as FIX on an early funnel-stage gap that later
closed — so the rules feed a human review, they do not auto-cut.

### 4.5 Capacity facts
Peak hour: **400** verified admissions · busiest day: **1,430** unique external attendees · peak-hour share of
total attendees 19.5% · busiest-day share 69.8%.

---

## 5. Slide 1 — How high can we aim? (the model)

Code: [`scripts/plan_model.py`](scripts/plan_model.py) → [`docs/plan_model.md`](docs/plan_model.md) / `.json`.

### 5.1 Method (per channel *c*)
```
f            = spend_next / spend_2025                         (scale factor)
people       = people_2025 × f / (1 + k·(f − 1))   if f ≥ 1     (diminishing returns; k = 0.3, assumption)
             = people_2025 × f                      if f < 1     (cuts: proportional, conservative)
registered   = people × (registered/people)_2025
confirmed    = registered × (confirmed/registered)_2025
attended     = confirmed × min(0.95, show_rate_2025 + uplift)   (uplift = 0 base, +0.05 stretch)
walk-ins     = attended_total × (125 / 1,925)                    (2025 ratio)
reach proxy  = people × (24,645 sessions / 3,500 people)         (anonymous sessions; upper-bound proxy)
new channel  = spend / ₹134 (2025 portfolio cost per attendee)   (stretch only; base assumes zero yield)
```
**Validation:** feeding the 2025 spend mix returns exactly **2,050** attendees.

### 5.2 Worked example — College Partnerships, stretch
2025: spend ₹31,000 · 500 people · 90.0% registered · 93.3% confirmed · 91.7% show.
Stretch spend ₹105,000 → f = 3.387 → people = 500 × 3.387 / (1 + 0.3 × 2.387) = 1,693.5 / 1.716 = **987** →
registered 987 × 0.900 = **888** → confirmed 888 × 0.933 = **829** → show min(0.95, 0.917 + 0.05) = 0.95 →
attended **787** → ₹105,000 / 787 = **₹133 per attendee** (vs ₹81 in 2025: scaling 3.4× costs more per head).

### 5.3 Base — ₹3.0L (same approved budget as 2025), reallocated
| Line item | 2025 spend | Next spend | Scale | People | Registered | Confirmed | Show | Attended | ₹/attendee |
|---|---|---|---|---|---|---|---|---|---|
| Campus Ambassadors | 42,000 | 55,000 | 1.31 | 719 | 623 | 575 | 81.2% | 467 | 118 |
| Paid Social (retargeting only) | 93,000 | 30,000 | 0.32 | 310 | 219 | 187 | 58.6% | 110 | 274 |
| Creator Partners (sponsor-funded only) | 59,000 | 20,000 | 0.34 | 166 | 119 | 98 | 60.3% | 59 | 337 |
| College Partnerships | 31,000 | 80,000 | 2.58 | 875 | 788 | 735 | 91.7% | 674 | 119 |
| Student Referrals | 19,000 | 50,000 | 2.63 | 724 | 618 | 565 | 85.9% | 486 | 103 |
| Organic Search | 14,000 | 14,000 | 1.00 | 290 | 250 | 225 | 86.7% | 195 | 72 |
| Community Groups | 16,000 | 26,000 | 1.62 | 342 | 274 | 253 | 89.2% | 226 | 115 |
| Show-up engine | – | 10,000 | – | – | – | – | – | 0 (no lift assumed) | – |
| Fest-circuit pilot | – | 15,000 | – | – | – | – | – | 0 (no yield assumed) | – |
| **Total** | **274,000** | **300,000** | | **3,426** | **2,891** | **2,638** | | **2,217 + 144 walk-ins = 2,361** | **127** |

### 5.4 Stretch — ₹3.0L + ₹1.2L sponsor co-funded activation budget
| Line item | Next spend | People | Registered | Confirmed | Show | Attended | ₹/attendee |
|---|---|---|---|---|---|---|---|
| Campus Ambassadors | 70,000 | 833 | 722 | 667 | 86.3% | 575 | 122 |
| Paid Social (retargeting) | 30,000 | 310 | 219 | 187 | 63.6% | 119 | 252 |
| Creator Partners (sponsor-funded) | 20,000 | 166 | 119 | 98 | 65.3% | 64 | 311 |
| College Partnerships | 105,000 | 987 | 888 | 829 | 95.0% | 787 | 133 |
| Student Referrals | 70,000 | 837 | 714 | 653 | 90.9% | 594 | 118 |
| Organic Search | 14,000 | 290 | 250 | 225 | 91.7% | 206 | 68 |
| Community Groups | 36,000 | 409 | 327 | 303 | 94.2% | 285 | 126 |
| Show-up engine | 15,000 | – | – | – | +5 pp everywhere | (in rows above) | – |
| Fest-circuit (scaled after pilot) | 60,000 | 793 | 612 | 583 | – | 449 | 134 |
| **Total** | **420,000** | **4,625** | **3,851** | **3,545** | | **3,079 + 200 walk-ins = 3,279** | **128** |

### 5.5 Funnel summary
| Stage | 2025 actual | Base | Stretch |
|---|---|---|---|
| Addressable students (assumption) | – | ~2.1 L | ~2.1 L |
| Reach proxy (landing sessions) | 24,645 | 24,124 | 32,567 |
| Identified people (campaign-sourced) | 3,500 | 3,426 | 4,625 |
| Registered | 2,800 (80%) | 2,891 (84%) | 3,851 (83%) |
| Confirmed | 2,500 (89%) | 2,638 (91%) | 3,545 (92%) |
| Attended, registered | 1,925 (77%) | 2,217 (84%) | 3,079 (87%) |
| + Walk-ins | 125 | 144 | 200 |
| **Verified attendees** | **2,050** | **2,361** | **3,279** |
| Spend · ₹/attendee | ₹2.74L · ₹134 | ₹3.0L · ₹127 | ₹4.2L · ₹128 |

Conversion improves in the plan without assuming any channel converts better than it did in 2025 (except the
stretch +5 pp show-up lift): the mix shifts toward channels whose people register, confirm and show up.

### 5.6 Sensitivity
| Case | Attendees |
|---|---|
| Base | 2,361 |
| Base, diminishing returns k = 0.6 (instead of 0.3) | 1,986 |
| Base, show rate −5 pp everywhere | 2,220 |
| Stretch | 3,279 |
| Stretch, k = 0.6 | 2,685 |
| Stretch, no show-up uplift | 3,137 |
| Stretch, new channel yields nothing | 2,802 |
| 2025 spend mix (validation) | 2,050 |

The biggest risk to the number is k (how fast a channel gets expensive as we scale it). That is why Slide 3
watches *marginal* cost per confirmed weekly per channel.

### 5.7 Constraints
- **Budget:** ₹3.0L approved (2025 revised plan) + ₹1.2L sponsor co-funding for stretch, to be secured by T-8 weeks
  (go/no-go; otherwise run base).
- **Capacity:** stretch → ~640 admissions in the peak hour (1.6× the 2025 peak of 400) and ~2,290 on the busiest
  day → 2 extra scanner lanes, timed entry slots, venue ≥ 2,500.
- **Show-up:** capped at 95%; 2025's 77% is already above the ~72% free-event median.
- **Time:** 14-week runway (2025 ran ~12 weeks, 20 Jan–12 Apr).

---

## 6. Slide 2 — Where we place our bets

### 6.1 Framework: ICE
**Impact** (incremental attendees from the model) × **Confidence** (strength of 2025 evidence) × **Ease** (cost,
time, dependencies), each 1–10. ICE was chosen over RICE because "reach" is already inside the impact estimate,
and over pure ROI because confidence in unproven ideas must explicitly discount them.

| # | Idea | Incremental attendees (stretch / base) | Spend (stretch / base) | I | C | E | ICE | Call |
|---|---|---|---|---|---|---|---|---|
| 1 | Club & community partnerships (C04 + C07) | +480 / +350 | ₹1.41L / ₹1.06L | 9 | 8 | 7 | **504** | Double down |
| 2 | "Bring your squad" referral loop (C05) | +286 / +211 | ₹0.70L / ₹0.50L | 7 | 8 | 8 | **448** | Double down |
| 3 | Ambassadors paid per verified attendee (C01) | +152 / +77 | ₹0.70L / ₹0.55L | 5 | 7 | 7 | **245** | Test → scale |
| 4 | Show-up engine (reconfirm, squad QR, holdout) | +133 / 0 | ₹0.15L / ₹0.10L | 5 | 5 | 9 | **225** | Test → scale |
| 5 | Bengaluru fest-circuit & WhatsApp communities | +449 / 0 | ₹0.60L / ₹0.15L pilot | 8 | 3 | 5 | **120** | Gated pilot |

Confidence scores follow the evidence: #1 and #2 have the best observed unit economics and show rates; #3 is proven
as a channel but the pay-per-attendee incentive is new; #4 resembles 2025 email nurture, which had zero measurable
effect; #5 has no history at all.

### 6.2 Bridge (stretch)
2,050 (2025) − 230 (Paid Social cut) − 116 (Creators cut) + 480 (#1) + 286 (#2) + 152 (#3) + 133 (#4) + 449 (#5)
+ 75 (walk-ins) = **3,279**.
Channel contributions are computed at 2025 show rates; the +5 pp uplift across all channels is booked to #4.

### 6.3 Deprioritised / rejected
| Option | Why |
|---|---|
| Paid-social prospecting | ₹274/attendee, 58.6% show. Keep ₹30k retargeting of brochure-downloaders only |
| Paid creator fees | ₹337/attendee, worst channel. Creators only when a sponsor pays |
| Email nurture drips | +0.2 pp attendance difference opened vs not — no measurable effect |
| Celebrity headliner | lumpy cost outside the marketing budget; multiplies gate/capacity risk; a sponsorship decision |
| Refundable deposit / ticket | fewer no-shows but fewer sign-ups; revisit only if capacity binds |

### 6.4 Dependencies and overlap
- #1 and #3 operate on the same campuses → each person counted once (person ID, first touch); no ambassador
  payout on club squad passes.
- Stretch depends on the sponsor team's ₹1.2L by T-8 weeks and on ops adding 2 gate lanes.
- #5's scale-up depends on its pilot passing thresholds; freed money goes to #1/#2.

---

## 7. Slide 3 — How we will know what's working

| Idea | Critical variable · risk | Early signal (when) | Scale if | Change if | Stop if |
|---|---|---|---|---|---|
| 1 Clubs | regs per signed club · clubs sign but don't mobilise | T-10w: ≥25 clubs, ≥10 regs/club in 14 days, brochure share ≥70% | ₹/confirmed ≤ ₹100 and ≥15 regs/club | <8 regs/club → squad perks at 10 confirmed, live leaderboard | club at 0 regs after 3 wks; programme ₹/confirmed > ₹165 |
| 2 Referral | invites accepted per registrant (k) · reward gaming | 2 wks post-launch: k ≥ 0.25; referred → registered ≥ 80% | k ≥ 0.3 and ₹/confirmed ≤ ₹80 | k < 0.15 → swap reward (A/B winner) | duplicates/fakes > 5% or ₹/confirmed > ₹150 |
| 3 Ambassadors | verified attendees per ambassador · padding | weekly: ≥5 regs/ambassador, confirm ≥90%, brochure ≥55% | top quartile → more passes/budget | bottom 20% at T-6w → replace | confirm rate < 75% |
| 4 Show-up engine | lift vs 10% random holdout · zero effect (like 2025 email) | T-7d: reconfirm ≥75%, read ≥80%, reconfirm gap ≥ +5 pp | gap ≥ +5 pp → roll out to holdout at T-2d | +1 to +5 pp → change timing/content | < +1 pp → stop, move ₹ to #1 |
| 5 Fest circuit | ₹/confirmed and intent · paid-social trap | after ₹15k pilot (T-10w) | ₹/confirmed ≤ ₹150 **and** brochure ≥ 50% → ₹60k | one of two met → change format, rerun ₹10k | ₹/confirmed > ₹215 or brochure < 35% |
| Guardrail: paid retargeting | lead quality | weekly brochure share, ₹/confirmed | – | brochure < 0.75× portfolio → narrow audience | ₹/confirmed ≥ 1.5× portfolio |

Thresholds anchor on 2025 cost per confirmed (₹110 final portfolio, ₹144 mid-campaign) and observed confirm and
brochure rates. Every stop frees budget for #1/#2; every change becomes a tracked task with an owner and deadline.
**Operating rhythm:** Monday review (alerts → copilot diagnosis → simulate → tasks) · Thursday experiment read-outs ·
T-8w go/no-go on the stretch budget.

---

## 8. The product: Growth Center

`streamlit run app.py` — six pages share one global **as-of date** (end of day IST) and editable projection
assumptions in the sidebar.

| Page | Requirement covered | What it does |
|---|---|---|
| 📊 Overview | Measure | KPIs vs the target version active on that date, funnel, growth vs registration goal, budget pacing, status mix over time, projection to event day (pre-event) or actual outcome, alerts (STOP/FIX campaigns, overdue tasks, overspend) |
| 🔎 Campaigns | Diagnose | Campaign table (spend, budget used, funnel, rates, cost per registration/confirmed/attendee, shares), unit-cost vs portfolio chart, spend share vs outcome share, bottleneck heatmap, brochure-share leading-indicator scatter, campaign drill-down with weekly trend and anonymous activity |
| 🎯 Decisions | Support decisions | Scale/fix/stop rules with editable thresholds; one click creates tasks and/or sets plan status; budget reallocation simulator; gap-to-goal calculator |
| ✅ Execution | Manage execution | Task tracker (title, campaign, owner, due date, priority, status, overdue flag, delete), campaign plan editor (status, planned budget, owner, notes), launch a new campaign, log new daily spend/activity, change a registration's status (new history version), add a target version, audit log |
| 🤖 AI Copilot | Brownie points | See §9 |
| 📚 Data & method | Ownership | Definitions, cleaning rules, facts vs assumptions, reset to original data, load a modified workbook, export tasks |

**How changes update analytics.** All writes go through `core/actions.py` (validated, persisted to SQLite, logged in
`audit_log`). The latest `audit_log` id is the *data version*; every cached analytic is keyed on it, so any edit —
in the UI or via a confirmed copilot action — immediately changes every chart, rule and copilot answer.
Verified in a browser test: logging ₹10,000 of spend moved the Overview from ₹274,000 to ₹284,000.

**Point-in-time correctness.** `core/metrics.py` filters every table to the snapshot cutoff and takes the latest
history version at or before it. Tests assert that the target version switches on 15 Mar, that no attendance exists
before 12 Apr, and that a past snapshot is unaffected by later status changes.

**Projection (pre-event).** registrations = current + 14-day registration run-rate × days to event; confirmed =
× current confirm share; attendees = × assumed show rate (70%) × (1 + 5% walk-ins). Assumptions are sliders.
Back-test: it under-forecast 2025 (registrations accelerated in the final two weeks), which is shown in
`docs/phase1_baselines.md` rather than hidden.

**Budget simulator.** marginal cost per attendee = basis × (1 + k × added / spend so far); basis = actual cost per
attendee post-event, or cost per confirmed ÷ assumed show rate pre-event; cuts lose attendees at the basis cost.

---

## 9. The AI Growth Analyst & Copilot

`core/copilot.py` · Gemini (default `gemini-3.5-flash`, configurable; falls back to the newest available Flash model) via the `google-genai` SDK, manual function-calling loop.

### 9.1 Design principles
1. **No data in the prompt, only tools.** The model gets the schema, definitions and known data gaps — never a data
   dump. Every number comes from a tool call on the live database at the selected as-of date, so changed data
   produces changed answers.
2. **Exact arithmetic.** A `calculate` tool (safe AST evaluator) is mandatory for every derived number.
3. **Evidence vs assumption vs hypothesis** are labelled in answers; samples under 30 are flagged.
4. **Writes need a human.** The model can only *draft* tasks or plan changes; they are saved only when the user
   clicks **Confirm**. The confirmation is written back into the conversation so follow-ups know about it.
5. **Honest uncertainty.** The prompt lists what the data does not contain (demographics, college, location,
   revenue, satisfaction, causal incrementality, anything about the next edition), so the model says
   "the data can't answer that" and names the data that would.
6. **Transparency.** Each answer has an expandable "tool calls behind this answer" panel.

### 9.2 Tools
| Tool | Purpose |
|---|---|
| `get_overview` | headline KPIs, targets, attainment, rates, unit costs, projection |
| `get_campaign_metrics` | per-campaign table (optionally one campaign) |
| `diagnose_performance` | scale/fix/stop recommendations + funnel-stage gaps vs portfolio |
| `get_trend` | weekly/daily series, overall or per campaign |
| `compare_dates` | change between two snapshots, overall, per day, per campaign |
| `simulate_budget_change` | what-if for moving money between campaigns |
| `list_tasks` | tracker contents with overdue flags |
| `run_sql` | read-only SQLite `SELECT` for unfamiliar questions (read-only connection, single statement, row cap, runaway-query guard) |
| `calculate` | exact arithmetic |
| `propose_task` | draft a task (awaits user confirmation) |
| `propose_campaign_update` | draft a plan/status/budget change (awaits user confirmation) |

### 9.3 Demonstrated workflow
1. *"Which campaigns are underperforming and why?"* → `diagnose_performance` + `get_campaign_metrics` → Paid Social
   and Creators at ₹274/₹337 per attendee, bottleneck at confirmed → attended.
2. *"Create a task to fix the weakest one."* → `propose_task` → draft card → user clicks **Confirm** → task saved,
   visible on the Execution page.
3. *"What tasks are open?"* (follow-up) → `list_tasks` → includes the new task.
4. *"If we move ₹20,000 from Paid Social to Student Referrals?"* → `simulate_budget_change` (labelled estimate).
5. *"Which age group attended most?"* → "The data has no age or demographic fields…".

### 9.4 Robustness
- If the configured model is retired (Google retired `gemini-2.5-flash` for new keys during this build), the copilot
  lists the models the key can use and switches to the newest stable Flash model, noting the switch in the answer.
- Every Gemini request has a 60 s timeout and each answer a 150 s deadline; Gemini 3+ models run with low thinking
  effort (numbers come from tools, not reasoning), and a live status panel shows each model call and tool call.
- Key diagnostics in ⚙️ Model settings: key source and masked preview, **Test key** button, plain-language errors
  for invalid keys, disabled API, quota and missing models.

---

## 10. Setup, deployment and tests

### Local
```bash
pip install -r requirements.txt
```
```bash
export GEMINI_API_KEY=your-key   # free key: https://aistudio.google.com/apikey  (optional: GEMINI_MODEL)
```
```bash
streamlit run app.py
```
The SQLite database `data/campusfest.db` is built automatically from the original workbook on first run. Rebuild
with `python -m core.db` or the **Reset to original data** button. A modified workbook with the same sheets can be
loaded on the Data & method page.

### Deploy (Streamlit Community Cloud, free)
1. share.streamlit.io → *Create app* → repo `Om-soni-15/risa-labs-assignment`, branch `main`, file `app.py`.
2. *Advanced settings → Secrets*: `GEMINI_API_KEY = "<your key>"` (optional `GEMINI_MODEL = "gemini-3.5-flash"`).
3. Reviewers can also paste their own key in **AI Copilot → ⚙️ Model settings** (kept for the browser session only).

### Reproduce analysis and deck
```bash
python scripts/baselines.py      # docs/phase1_baselines.md
```
```bash
python scripts/plan_model.py     # docs/plan_model.md + .json
```
```bash
python scripts/build_slides.py && node scripts/render_slides.js   # docs/Growth_Strategy_generated.pdf (needs Playwright)
```
```bash
python scripts/deck_data.py && node scripts/build_pptx.js         # editable PowerPoint draft (needs pptxgenjs)
```
The submitted `docs/Growth_Strategy.pdf` was generated by these scripts and then restyled by hand in PowerPoint; all numbers
are unchanged from the model.

### Tests
```bash
python -m pytest -q tests
```
| Test | Verifies |
|---|---|
| `test_final_headline_matches_raw` | identified 3,625 / registered 2,800 / attendees 2,050 / spend 274,000 against independent pandas on the raw workbook |
| `test_campaign_rows_sum_to_overview` | campaign rows reconcile to headline totals |
| `test_point_in_time_no_leakage` | target switch on 15 Mar, zero attendance before the event, past status unaffected by later versions |
| `test_edit_flows_through` | a new spend row changes spend only from its date onward |
| `test_copilot_turn_and_confirm_direct` | tool loop → drafted task → confirm → saved → follow-up sees it (scripted stand-in model) |
| `test_retired_model_falls_back` | retired model 404 → switches to newest stable Flash model and completes the workflow |
| `test_model_name_normalisation`, `test_bad_model_name_format_falls_back` | display names like "Gemini 3.5 Flash" become model ids; a badly formatted id falls back to an available model |
| `test_deadline_stops_and_rolls_back`, `test_error_rolls_back_history` | a slow or failed answer stops cleanly and leaves the conversation consistent for the next question |
| `test_progress_and_low_thinking` | live progress messages are emitted; Gemini 3+ models run with low thinking effort |

Manual/browser checks (Playwright): every page renders without exceptions; saving tasks with no changes writes
nothing; edits and recommendation-to-task flow update analytics; the copilot confirm workflow works in the real UI
(`tests/fake_llm_server.py` runs the app with the stand-in model, no key needed).

---

## 11. Tools used

| Tool | Plan | Used for |
|---|---|---|
| Python 3, pandas, NumPy | open source | data cleaning, metrics, model |
| SQLite | built-in | persistent app data, audit log |
| Streamlit, Plotly | open source; Streamlit Community Cloud (free) | UI and hosting |
| Google Gemini (`gemini-3.5-flash` by default) via Google AI Studio, `google-genai` SDK | free-tier API key | embedded copilot |
| Playwright + Chromium | open source | browser tests, HTML → PDF deck |
| pytest | open source | tests |
| Claude Code (Anthropic) | AI coding assistant in a cloud session | pair-building the code, analysis and deck under my direction |
| Web sources | public | Bengaluru and event benchmarks (§2) |

**Reused / modified / verified.** No templates or third-party app code were reused; all code in this repo was
written for this assignment with AI assistance. Every headline number was verified against independent
calculations on the raw workbook (tests), the plan model was validated by reproducing 2025 exactly, the leading
indicator was back-tested on 2025 snapshots, and one figure in an earlier deck draft (₹50k redirectable spend) was
caught and corrected to the computed ₹74,800 before submission.

---

## 12. Known limitations

- **Synthetic baseline.** CampusFest 2025 is fictional; its city is unspecified. Applying its unit economics to
  Bengaluru is an assumption.
- **Correlation, not causation.** Attribution is a recorded first-touch relationship; there were no holdouts. Unit
  costs and the brochure-share signal may not be incremental. The plan adds holdouts (#2 A/B, #4 holdout) to fix
  this going forward.
- **Diminishing returns are assumed** (k = 0.3); the base case falls below 2025 at k = 0.6. Weekly marginal-cost
  tracking is the mitigation.
- **Market sizing is rough.** No official Bengaluru student count was found; the 6.1 lakh estimate uses a state
  average, and the 2023-24 AISHE figure (1,148 colleges) seen in secondary sources was not verified.
- **Per-campaign budgets are not in the source**; planned budgets start as an assumption.
- **Persistence.** SQLite on Streamlit Community Cloud survives while the app runs but resets on reboot/redeploy
  (the app rebuilds from the original workbook). A hosted Postgres (e.g. Supabase) would make edits durable.
- **Single user, no auth.** Fine for a demo; a team deployment needs login and per-user audit.
- **LLM variability.** Answers depend on Gemini model behaviour and free-tier quotas; numeric correctness is
  protected by tools and the calculator, but phrasing and tool choice can vary.
- **Projection model is deliberately simple** (run-rate × confirm share × assumed show rate) and under-forecast 2025.

---

## 13. Repository map
```
app.py                     Streamlit app (6 pages)
core/db.py                 workbook → SQLite, cleaning, app tables, seed
core/metrics.py            single source of truth for every number (point-in-time)
core/actions.py            validated, audited writes
core/copilot.py            Gemini agent: tools, system prompt, loop, model fallback
scripts/baselines.py       2025 baseline report
scripts/plan_model.py      next-edition base/stretch model + sensitivity
scripts/build_slides.py    deck HTML from the model; scripts/render_slides.js → PDF
scripts/build_pptx.js      editable PowerPoint version of the deck (from docs/deck_data.json)
tests/                     metric reconciliation, point-in-time, copilot workflow, model fallback
docs/                      deck PDF, baselines, model output, slide previews
data/raw/                  original dataset (kept for chatbot testing)
```
