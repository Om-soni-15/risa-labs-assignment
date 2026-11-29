"""Build the 3-slide strategy deck (HTML -> PDF) from docs/plan_model.json and the 2025 metrics.
Usage: python scripts/build_slides.py   -> docs/slides.html, then render with scripts/render_slides.js"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core import db, metrics as m  # noqa: E402

AUTHOR = "Your Name"   # <-- set your name here (required on slide 1)
AFFIL = "IIT BHU"

ROOT = db.ROOT
P = json.loads((ROOT / "docs" / "plan_model.json").read_text())
B, S = P["scenarios"]["base"], P["scenarios"]["stretch"]
BT, ST = B["totals"], S["totals"]
SEN = P["sensitivity"]
BL = P["baseline_2025"]
MK = P["market"]

d = m.load(db.connect())
T25 = m.campaign_table(d, "2025-04-20").set_index("campaign_id")
REC_0301 = m.scale_fix_stop(d, "2025-03-01").set_index("campaign_id")
CT_0301 = m.campaign_table(d, "2025-03-01").set_index("campaign_id")
PS_AFTER = m.spend_asof(d, "2025-04-20", "C02") - m.spend_asof(d, "2025-03-01", "C02")
CR_AFTER = m.spend_asof(d, "2025-04-20", "C03") - m.spend_asof(d, "2025-03-01", "C03")
port_brochure_0301 = CT_0301.loc[CT_0301.index != m.UNATTRIBUTED, "brochure_downloads"].sum() / \
    CT_0301.loc[CT_0301.index != m.UNATTRIBUTED, "identified_people"].sum()


def n(x):
    return f"{x:,.0f}"


def inr(x):
    return f"₹{x:,.0f}"


def lakh(x):
    return f"₹{x / 1e5:.1f}L"


def ch(cid, key):
    rows = {r["campaign_id"]: r for r in S["channels"]}
    return rows[cid][key]


def bridge_svg(sc, w=760, h=250):
    br = sc["bridge"]
    steps = [("2025", br["start_2025"], "total")]
    short = {"Paid Social": "Paid social", "Creator Partners": "Creators", "Organic Search": "Organic"}
    steps += [(short.get(c["item"], c["item"]), c["incremental_attended"], "neg")
              for c in br["cuts_and_holds"] if c["incremental_attended"]]
    labels = {"1": "#1 Clubs", "2": "#2 Squad", "3": "#3 Ambass.", "4": "#4 Show-up", "5": "#5 Fest"}
    steps += [(labels[i["idea"][0]], i["incremental_attended"], "pos") for i in br["ideas"]]
    steps += [("Walk-ins", br["walk_in_change"], "pos"), ("Stretch", br["end"], "total")]
    top = max(br["end"], br["start_2025"]) * 1.12
    bw = (w - 40) / len(steps)
    y = lambda v: h - 34 - (v / top) * (h - 60)
    out, run = [], 0
    for k, (lab, v, kind) in enumerate(steps):
        x = 20 + k * bw + 6
        if kind == "total":
            y0, y1, col, run = y(v), y(0), "#1f2a44", v
        else:
            a, b_ = run, run + v
            y0, y1 = y(max(a, b_)), y(min(a, b_))
            col = "#1a7f37" if v >= 0 else "#cf222e"
            run = b_
        out.append(f'<rect x="{x:.1f}" y="{y0:.1f}" width="{bw - 12:.1f}" height="{max(1.5, y1 - y0):.1f}" rx="3" fill="{col}"/>')
        txt = n(v) if kind == "total" else f"{v:+,}"
        out.append(f'<text x="{x + (bw - 12) / 2:.1f}" y="{y0 - 5:.1f}" class="wv">{txt}</text>')
        out.append(f'<text x="{x + (bw - 12) / 2:.1f}" y="{h - 16}" class="wl">{lab}</text>')
    return f'<svg viewBox="0 0 {w} {h}" width="100%" height="{h}">{"".join(out)}</svg>'


CSS = """
@page { size: 1600px 900px; margin: 0 }
* { box-sizing: border-box; margin: 0; padding: 0 }
body { font-family: Inter, sans-serif; color: #1f2a44; -webkit-print-color-adjust: exact; print-color-adjust: exact }
.slide { width: 1600px; height: 900px; padding: 26px 34px 20px; position: relative; overflow: hidden; page-break-after: always;
         background: #fff; display: flex; flex-direction: column; gap: 12px }
.top { display: flex; justify-content: space-between; align-items: flex-end; border-bottom: 3px solid #4361ee; padding-bottom: 8px }
.kicker { font-size: 14px; font-weight: 700; letter-spacing: .08em; color: #4361ee; text-transform: uppercase }
h1 { font-size: 34px; font-weight: 800; letter-spacing: -.01em; line-height: 1.1 }
.who { text-align: right; font-size: 13px; color: #57606a; line-height: 1.35 }
.who b { color: #1f2a44; font-size: 16px }
.answer { background: #1f2a44; color: #fff; border-radius: 10px; padding: 11px 18px; font-size: 19px; font-weight: 600; line-height: 1.3 }
.answer em { font-style: normal; color: #9fb4ff }
.grid { display: grid; gap: 12px; flex: 1; min-height: 0 }
.card { border: 1px solid #d0d7de; border-radius: 10px; padding: 10px 13px; background: #fff; min-height: 0 }
.card h3 { font-size: 13px; font-weight: 800; text-transform: uppercase; letter-spacing: .06em; color: #4361ee; margin-bottom: 6px }
.card p, .card li { font-size: 13.5px; line-height: 1.38 }
.card ul { padding-left: 16px } .card li { margin-bottom: 3px }
table { border-collapse: collapse; width: 100% }
th { font-size: 11.5px; text-transform: uppercase; letter-spacing: .04em; color: #57606a; text-align: left; padding: 4px 6px;
     border-bottom: 2px solid #d0d7de; font-weight: 700 }
td { font-size: 13px; padding: 4.5px 6px; border-bottom: 1px solid #eaeef2; vertical-align: top; line-height: 1.3 }
td.r, th.r { text-align: right; font-variant-numeric: tabular-nums }
tr.tot td { font-weight: 800; border-top: 2px solid #1f2a44; background: #f3f5ff }
.tag { display: inline-block; font-size: 10.5px; font-weight: 700; padding: 1px 6px; border-radius: 9px; margin-left: 4px; vertical-align: 1px }
.F { background: #dafbe1; color: #116329 } .A { background: #fff1c2; color: #7d4e00 } .X { background: #ffe0e0; color: #a40e26 }
.big { font-size: 30px; font-weight: 800; line-height: 1 } .sub { font-size: 12px; color: #57606a }
.kpis { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin-bottom: 8px }
.kpi { border-radius: 8px; padding: 8px 10px; background: #f6f8fa }
.kpi.s { background: #eef1ff } .kpi.b { background: #f0fff4 }
.foot { font-size: 10.5px; color: #6e7781; line-height: 1.35 }
.legend { font-size: 11.5px; color: #57606a }
.wv { font-size: 12px; font-weight: 700; text-anchor: middle; fill: #1f2a44 } .wl { font-size: 11px; text-anchor: middle; fill: #57606a }
.rank { font-weight: 800; color: #fff; background: #4361ee; border-radius: 50%; width: 24px; height: 24px; display: inline-flex;
        align-items: center; justify-content: center; font-size: 13px; margin-right: 6px }
.dd { color: #116329; font-weight: 800 } .tb { color: #7d4e00; font-weight: 800 }
.ice { font-weight: 800; font-size: 15px }
td.th-scale { background: #f0fff4 } td.th-change { background: #fffbea } td.th-stop { background: #fff5f5 }
"""

FA = '<span class="tag F">FACT</span>'
AS = '<span class="tag A">ASSUMPTION</span>'


def header(num, title, answer):
    return f"""<div class="top"><div><div class="kicker">Challenge A · Attendee growth · Slide {num} of 3</div><h1>{title}</h1></div>
<div class="who"><b>{AUTHOR}</b><br>{AFFIL} · RISA Labs Growth APM assignment<br>CampusFest Bengaluru — next edition</div></div>
<div class="answer">{answer}</div>"""


# ------------------------------------------------------------------ slide 1
def slide1():
    c04, c05, c01, c07, c02, c03 = (T25.loc[c] for c in ["C04", "C05", "C01", "C07", "C02", "C03"])
    funnel_rows = [
        ("Addressable students (≤60 min of venue)", "–", f"~{MK['addressable_students_est'] / 1e5:.1f}L", f"~{MK['addressable_students_est'] / 1e5:.1f}L", "A"),
        ("Reach proxy: landing-page sessions", n(24645), n(BT["reach_proxy_sessions"]), n(ST["reach_proxy_sessions"]), "F"),
        ("Identified people (campaign-sourced)", n(3500), n(BT["people"]), n(ST["people"]), "F"),
        ("Registered", f"{n(2800)} <span class=sub>80%</span>", f"{n(BT['registered'])} <span class=sub>{BT['registered'] / BT['people']:.0%}</span>",
         f"{n(ST['registered'])} <span class=sub>{ST['registered'] / ST['people']:.0%}</span>", "F"),
        ("Confirmed", f"{n(2500)} <span class=sub>89%</span>", f"{n(BT['confirmed'])} <span class=sub>{BT['confirmed'] / BT['registered']:.0%}</span>",
         f"{n(ST['confirmed'])} <span class=sub>{ST['confirmed'] / ST['registered']:.0%}</span>", "F"),
        ("Attended (registered)", f"{n(1925)} <span class=sub>77%</span>", f"{n(BT['attended'])} <span class=sub>{BT['attended'] / BT['confirmed']:.0%}</span>",
         f"{n(ST['attended'])} <span class=sub>{ST['attended'] / ST['confirmed']:.0%}</span>", "F"),
        ("+ Walk-ins (6.5% of registered attendees)", "125", n(BT["walk_ins"]), n(ST["walk_ins"]), "F"),
    ]
    fr = "".join(f"<tr><td>{a}</td><td class=r>{b}</td><td class=r>{c}</td><td class=r>{d_}</td></tr>" for a, b, c, d_, _ in funnel_rows)
    fr += (f"<tr class=tot><td>Verified attendees</td><td class=r>{n(BL['visitors'])}</td><td class=r>{n(BT['visitors'])}</td>"
           f"<td class=r>{n(ST['visitors'])}</td></tr>"
           f"<tr><td>Marketing spend</td><td class=r>{lakh(BL['spend'])}</td><td class=r>{lakh(BT['spend'])}</td><td class=r>{lakh(ST['spend'])}</td></tr>"
           f"<tr><td>Cost per verified attendee</td><td class=r>{inr(BL['spend'] / BL['visitors'])}</td><td class=r>{inr(BT['cpv'])}</td>"
           f"<td class=r>{inr(ST['cpv'])}</td></tr>")
    aud = [
        ("Club & society members at ~40 partner colleges", "~40k reachable", f"Groups convert and show: {c04.person_to_reg:.0%} reg, {c04.show_rate:.0%} show, {inr(c04.cost_per_visitor)}/attendee"),
        ("Friends of registrants (referral loop)", "3–4 friends each", f"Cheapest channel: {inr(c05.cost_per_visitor)}/attendee, {c05.show_rate:.0%} show"),
        ("Peers of ~60 campus ambassadors", "~300 peers each", f"{inr(c01.cost_per_visitor)}/attendee, {c01.show_rate:.0%} show"),
        ("Interest communities (music, dance, gaming, tech)", "WhatsApp/Discord groups", f"{c07.show_rate:.0%} show, {inr(c07.cost_per_visitor)}/attendee"),
        ("Broad paid-social & creator audiences", "Large, low intent", f"<b>Deprioritised</b>: {inr(c02.cost_per_visitor)}–{inr(c03.cost_per_visitor)}/attendee, {c02.show_rate:.0%}–{c03.show_rate:.0%} show"),
    ]
    ar = "".join(f"<tr><td><b>{a}</b></td><td>{b}</td><td>{c}</td></tr>" for a, b, c in aud)
    return f"""<section class="slide">
{header(1, "How high can we aim?",
        f"Stretch target: <em>{n(round(ST['visitors'], -2))} verified attendees</em> (+{ST['vs_2025']:.0%} vs 2025's {n(BL['visitors'])}). Committed base: "
        f"<em>{n(round(BT['visitors'], -1))}</em> (+{BT['vs_2025']:.0%}) on the same ₹3L budget, just by moving money to channels whose registrants show up.")}
<div class="grid" style="grid-template-columns: 1.08fr 1fr 0.92fr">
 <div style="display:flex;flex-direction:column;gap:12px;min-height:0">
  <div class="card"><h3>Why Bengaluru</h3><ul>
   <li><b>India's #1 district by colleges: 1,106 in Bengaluru Urban</b> (AISHE 2021-22) {FA} → ≈{MK['bengaluru_students_est'] / 1e5:.1f} lakh students
       (1,106 × Karnataka avg {MK['karnataka_enrolment'] / MK['karnataka_colleges']:.0f}/college) {AS}</li>
   <li><b>Density favours the channels that won in 2025</b>: clubs, referrals and ambassadors spread campus-to-campus inside one metro.</li>
   <li><b>Proven demand</b>: a single Bengaluru college fest (Mount Carmel's Cul-Ah) reports ~10,000 footfall {FA}. Dense consumer/tech brand HQs make sponsor co-funded activations realistic.</li>
  </ul></div>
  <div class="card" style="flex:1"><h3>Target audiences (ranked)</h3>
   <table><tr><th>Segment</th><th>Size</th><th>Why prioritise (2025 evidence)</th></tr>{ar}</table>
   <p class="foot" style="margin-top:6px">Addressable ≈ {MK['addressable_students_est'] / 1e5:.1f} lakh = 35% of est. students within ~60 min of venue {AS}. Stretch needs ~{ST['reach_proxy_sessions'] / MK['addressable_students_est']:.0%} of them to visit the landing page.</p>
  </div>
 </div>
 <div class="card" style="display:flex;flex-direction:column">
  <h3>Funnel model: reach → registrations → attendees</h3>
  <div class="kpis"><div class="kpi"><div class="sub">2025 actual</div><div class="big">{n(BL['visitors'])}</div><div class="sub">{inr(BL['spend'] / BL['visitors'])}/attendee</div></div>
   <div class="kpi b"><div class="sub">Base (₹3.0L)</div><div class="big">{n(BT['visitors'])}</div><div class="sub">+{BT['vs_2025']:.0%} · {inr(BT['cpv'])}/attendee</div></div>
   <div class="kpi s"><div class="sub">Stretch (₹4.2L)</div><div class="big">{n(ST['visitors'])}</div><div class="sub">+{ST['vs_2025']:.0%} · {inr(ST['cpv'])}/attendee</div></div></div>
  <table><tr><th>Stage <span class=sub>(conv. from previous)</span></th><th class=r>2025</th><th class=r>Base</th><th class=r>Stretch</th></tr>{fr}</table>
  <p class="foot" style="margin-top:8px">Built bottom-up per channel: 2025 observed people-per-₹, reg, confirm and show rates × planned spend, with diminishing returns
  (cost rises as a channel scales: k = 0.3) {AS}. Fed the 2025 budget mix, the model returns exactly <b>{n(SEN['same_budget_2025_mix'])}</b> attendees.
  Reach uses landing sessions (anonymous, repeats). It is a proxy, not unique people.</p>
 </div>
 <div style="display:flex;flex-direction:column;gap:12px;min-height:0">
  <div class="card"><h3>Why believe the number</h3><ul>
   <li><b>Base needs no new magic</b>: cut Paid Social + Creators by ₹1.02L (they cost {inr(c02.cost_per_visitor)} and {inr(c03.cost_per_visitor)} per attendee) and move it to channels at {inr(c05.cost_per_visitor)}–{inr(c01.cost_per_visitor)}.</li>
   <li><b>Every rate is observed in 2025 data</b> {FA}. Only 3 assumptions, stress-tested:
     <br>· Diminishing returns k=0.6 (not 0.3) → base {n(SEN['base_k_0.6'])}, stretch {n(SEN['stretch_k_0.6'])}
     <br>· No +5pp show-up lift → stretch {n(SEN['stretch_no_show_uplift'])}
     <br>· New Bengaluru channel yields 0 → stretch {n(SEN['stretch_no_new_channel'])}</li>
   <li><b>Stretch dependency</b>: ₹1.2L sponsor co-funded activation budget secured by T-8 weeks, otherwise run the base plan.</li>
  </ul></div>
  <div class="card" style="flex:1"><h3>Constraints</h3><ul>
   <li><b>Budget</b>: ₹3.0L approved (2025 revised) + ₹1.2L sponsor co-funding (stretch only).</li>
   <li><b>Capacity</b>: 2025 peaked at {BL['peak_hour_admissions']} admissions/hour and {n(BL['peak_day_unique'])} unique/day {FA}. Stretch → ~{ST['peak_hour_admissions']}/hour ({ST['gate_capacity_multiple_vs_2025']}×) and ~{n(ST['peak_day_unique'])}/day: add 2 scanner lanes + timed entry slots, venue ≥2,500.</li>
   <li><b>Show-up</b>: free events have a median 28% no-show (PheedLoop, 1,070 events) {FA}. Ours was 23% (no ticket price in data). Show rates are capped at 95%.</li>
   <li><b>Time</b>: 14-week runway (2025 ran ~12 weeks).</li>
  </ul></div>
 </div>
</div>
<div class="foot">Sources: CampusFest 2025 attendee dataset (synthetic; cleaned: 26 duplicate rows, 60 internal/test people excluded, verified admissions only) · AISHE 2021-22 via PTI/Deccan Herald (1,106 colleges) and Careers360 (Karnataka: 4,430 colleges, 24.4 lakh enrolled) ·
PheedLoop Event Data Lab #05 · Deccan Herald/inkl (Cul-Ah footfall). Model: scripts/plan_model.py. {FA} = sourced/observed · {AS} = our assumption.</div>
</section>"""


# ------------------------------------------------------------------ slide 2
def slide2():
    bi = {i["idea"][0]: i for i in S["bridge"]["ideas"]}
    bb = {i["idea"][0]: i for i in B["bridge"]["ideas"]}
    c04, c05, c01, c07 = (T25.loc[c] for c in ["C04", "C05", "C01", "C07"])
    ideas = [
        ("1", "Club & community partnerships", "dd",
         f"Sign ~40 college clubs + interest communities: squad passes (group entry lane + reserved zone), club leaderboard, stage slot. Groups commit together. 2025: <b>{c04.show_rate:.0%} show, {inr(c04.cost_per_visitor)}/attendee</b>.",
         "C04", "C07", "2 partnership managers · 40 MoUs · T-14w sign → T-10w first group regs",
         "10-club pilot in 2 wks. KPIs: regs/club, confirm %, brochure share, ₹/confirmed", (9, 8, 7)),
        ("2", "'Bring your squad' referral loop", "dd",
         f"Every confirmed registrant gets a link: 3 friends confirmed = priority entry + merch, 10 = VIP. 2025's cheapest channel: <b>{inr(c05.cost_per_visitor)}/attendee, {c05.show_rate:.0%} show</b>.",
         "C05", None, "1 PM + 1 dev (codes in form) · build T-13w → launch T-12w",
         "50/50 A/B of reward type. KPIs: invites accepted per registrant (k), referred confirm %", (7, 8, 8)),
        ("3", "Ambassadors paid per verified attendee", "tb",
         f"~60 ambassadors paid ~₹120 per <b>verified check-in</b>, not per sign-up, so incentives match the goal. 2025: <b>{inr(c01.cost_per_visitor)}/attendee, {c01.show_rate:.0%} show</b>.",
         "C01", None, "1 coordinator · payout pool · recruit T-12w, weekly leaderboard",
         "Weekly cohorts; replace bottom 20% at T-6w. KPIs: regs/ambassador/wk, confirm %", (5, 7, 7)),
        ("4", "Show-up engine", "tb",
         "WhatsApp reconfirm at T-7d/T-2d (\"tap for your QR\"), line-up drops, squad QR, waitlist release. 23% of confirmed no-showed. 2025 email nurture had <b>0 pp</b> effect, so this must be tested.",
         "SHOW", None, "WhatsApp Business API · ops owner · build T-6w",
         "10% random holdout. KPIs: reconfirm gap vs holdout → show-rate lift", (5, 5, 9)),
        ("5", "Bengaluru fest-circuit & WhatsApp test", "tb",
         "Booths at other Bengaluru fests + student WhatsApp/Discord seeding: a new reach pool. Unproven, so <b>₹15k gated pilot</b> and scale only past thresholds.",
         "NEW", None, "2 volunteers/booth · QR kit · pilot T-12w → gate T-10w",
         "Pilot vs threshold. KPIs: ₹/confirmed, brochure share (show-up proxy)", (8, 3, 5)),
    ]
    rows = ""
    for num, name, cls, concept, c1_, c2_, res, test, (I, C, E) in ideas:
        tot_s = sum(r["spend"] for r in S["channels"] if r["campaign_id"] in (c1_, c2_))
        tot_b = sum(r["spend"] for r in B["channels"] if r["campaign_id"] in (c1_, c2_))
        label = "DOUBLE DOWN" if cls == "dd" else "TEST → SCALE"
        rows += f"""<tr><td style="width:40%"><span class="rank">{num}</span><b>{name}</b> <span class="{cls}" style="font-size:10.5px">· {label}</span><br>{concept}</td>
<td class=r style="width:9%"><b style="font-size:16px">{bi[num]['incremental_attended']:+,}</b> <span class=sub>stretch</span><br>{bb[num]['incremental_attended']:+,} <span class=sub>base</span></td>
<td style="width:20%"><b>{lakh(tot_s)}</b> / {lakh(tot_b)} base <span class=sub>({bi[num]['incremental_spend'] / 1000:+,.0f}k vs 2025)</span><br>{res}</td>
<td style="width:23%">{test}</td>
<td class=r style="width:8%"><span class="ice">{I * C * E}</span><br><span class=sub>I{I}·C{C}·E{E}</span></td></tr>"""
    br = S["bridge"]
    cuts = {c["item"]: c for c in br["cuts_and_holds"]}
    return f"""<section class="slide">
{header(2, "Where will we place our bets?",
        "Double down on <em>groups and referrals</em> (proven cheapest, best show-up). Test-then-scale ambassadors-on-attendance, a show-up engine and one new "
        "Bengaluru channel. <em>Cut paid reach whose registrants don't show up.</em>")}
<div class="grid" style="grid-template-rows: auto 1fr">
 <div class="card" style="padding-bottom:4px"><table>
  <tr><th>Idea · concept · why it works (2025 evidence)</th><th class=r>+ Attendees</th><th>Budget (stretch / base) · team · timeline</th><th>How we test · KPIs</th><th class=r>ICE</th></tr>
  {rows}</table>
  <p class="foot" style="margin-top:4px">ICE = Impact (incremental attendees) × Confidence (2025 evidence) × Ease (cost, time, dependencies), each 1–10. Contributions come from the Slide 1 channel model. #4's lift is counted in stretch only.</p></div>
 <div class="grid" style="grid-template-columns: 1.25fr 1fr; gap:12px">
  <div class="card"><h3>Bridge: 2025 → stretch target (verified attendees)</h3>{bridge_svg(S, h=182)}
   <p class="legend">Red = deliberate cuts: Paid Social {lakh(-cuts['Paid Social']['incremental_spend'])} → retargeting only ({cuts['Paid Social']['incremental_attended']:+,}), Creators {lakh(-cuts['Creator Partners']['incremental_spend'])} → sponsor-funded only ({cuts['Creator Partners']['incremental_attended']:+,}).</p></div>
  <div class="card" style="font-size:13px"><h3>What we deprioritise or reject, and why</h3><ul style="margin:0">
   <li><b>Paid-social prospecting</b>: {inr(T25.loc['C02'].cost_per_visitor)}/attendee, {T25.loc['C02'].show_rate:.0%} show. Keep ₹30k retargeting of brochure-downloaders.</li>
   <li><b>Paid creator fees</b>: {inr(T25.loc['C03'].cost_per_visitor)}/attendee, the worst channel. Only when a sponsor pays.</li>
   <li><b>Email nurture drips</b>: opened vs not +0.2 pp attendance, i.e. no effect.</li>
   <li><b>Celebrity headliner</b>: lumpy cost outside the budget, and it multiplies capacity risk.</li>
   <li><b>Refundable deposit</b>: fewer no-shows but fewer sign-ups. Revisit if capacity binds.</li>
  </ul><h3 style="margin-top:6px">Dependencies & overlap</h3><ul>
   <li>#1 and #3 share campuses: count each person once (person ID); no ambassador payout on club squad passes.</li>
   <li>Stretch needs ₹1.2L sponsor money by T-8w + 2 extra gate lanes. Watch marginal ₹/confirmed as channels scale 2–3×.</li>
  </ul></div>
 </div>
</div>
</section>"""


# ------------------------------------------------------------------ slide 3
def slide3():
    pb = port_brochure_0301
    r02 = REC_0301.loc["C02"]
    ct02 = CT_0301.loc["C02"]
    rows = [
        ("1 · Clubs & communities", "Registrations per signed club; club members actually confirming. <b>Risk:</b> clubs sign MoUs but don't mobilise.",
         "T-10w: ≥25 clubs signed, ≥10 regs/club within 14 days of signing, brochure share ≥70%",
         "Cost/confirmed ≤ ₹100 and ≥15 regs/club → add clubs, raise group-pass tier",
         "<8 regs/club → add squad perks (entry lane, merch) at 10 confirmed; give club leads the live leaderboard",
         "Club at 0 regs after 3 wks → drop it. Programme cost/confirmed > ₹165 → freeze new spend"),
        ("2 · Referral loop", "Invites accepted per registrant (k). <b>Risk:</b> reward gaming and fake sign-ups.",
         "2 wks after launch: k ≥ 0.25; referred people → registered ≥80% (2025: 85%)",
         "k ≥ 0.3 and cost/confirmed ≤ ₹80 → add VIP tier, push in reminder messages",
         "k < 0.15 → swap reward (priority entry vs merch, the A/B winner)",
         "Duplicate/fake share > 5% or cost/confirmed > ₹150 → stop rewards, keep links"),
        ("3 · Ambassadors on attendance", "Verified attendees per ambassador. <b>Risk:</b> padding with low-intent sign-ups.",
         "Weekly: ≥5 regs/ambassador, confirm rate ≥90%, brochure share ≥55%",
         "Top quartile → more passes and budget, recruit lookalikes from their colleges",
         "Bottom 20% at T-6w → replace; coach on the line-up-first pitch",
         "Confirm rate < 75% (padding signal) → remove ambassador"),
        ("4 · Show-up engine", "Show-rate lift vs 10% holdout. <b>Risk:</b> zero effect, like 2025 email nurture.",
         "T-7d: reconfirm rate ≥75%, WhatsApp read ≥80%; treated vs holdout reconfirm gap ≥ +5pp",
         "Gap ≥ +5pp → roll out to the holdout too at T-2d (event-day show lift measured after)",
         "Gap +1 to +5pp → change timing/content (line-up drop, squad QR)",
         "Gap < +1pp → stop, move remaining ₹ to #1"),
        ("5 · Fest-circuit pilot", "Cost per confirmed and intent. <b>Risk:</b> high reach, low show-up (the paid-social trap).",
         "After the ₹15k pilot (T-10w): cost/confirmed and brochure share of new leads",
         "Cost/confirmed ≤ ₹150 <b>and</b> brochure share ≥50% → scale to ₹60k",
         "Only one of the two met → change format (booth vs WhatsApp seeding), rerun ₹10k",
         "Cost/confirmed > ₹215 (1.5× portfolio) or brochure < 35% → stop, reallocate to #1/#2"),
        ("Guardrail · paid retargeting", "Quality of paid leads. <b>Risk:</b> cheap sign-ups that never attend.",
         "Weekly brochure share vs portfolio; cost/confirmed",
         "–", "Brochure share < 0.75× portfolio → FIX: narrow audience to brochure-downloaders",
         "Cost/confirmed ≥ 1.5× portfolio → STOP"),
    ]
    tr = "".join(f"<tr><td><b>{a}</b></td><td>{b}</td><td>{c}</td><td class=th-scale>{d_}</td><td class=th-change>{e}</td><td class=th-stop>{f}</td></tr>"
                 for a, b, c, d_, e, f in rows)
    return f"""<section class="slide">
{header(3, "How will we know what's working?",
        "Judge every idea on <em>leading indicators 4–10 weeks before event day</em> (brochure share, confirm rate, reconfirm gap) against pre-agreed "
        "<em>scale / change / stop</em> thresholds, reviewed weekly in the Growth Center, not on event-day attendance when it's too late.")}
<div class="grid" style="grid-template-rows: auto 1fr">
 <div class="card"><table>
  <tr><th style="width:12%">Idea</th><th style="width:17%">Critical variable · biggest risk</th><th style="width:19%">Early signal (by when)</th>
      <th style="width:17%">Scale if</th><th style="width:17%">Change if</th><th style="width:18%">Stop if</th></tr>{tr}</table>
  <p class="foot" style="margin-top:4px">Thresholds anchor on 2025 cost per confirmed (portfolio ₹110 final, ₹144 mid-campaign) and observed confirm and brochure rates. Every stop frees budget for #1/#2. Every change is tracked as a task with an owner and deadline.</p></div>
 <div class="grid" style="grid-template-columns: 1fr 1fr 1fr; gap:12px">
  <div class="card"><h3>Proof the leading indicator works (2025 back-test)</h3>
   <p>On <b>1 Mar 2025</b>, six weeks out, Paid Social looked fine on cost per confirmed: <b>{inr(ct02.cost_per_confirmed)}</b> vs portfolio {inr(r02.portfolio_avg)}.</p>
   <p style="margin-top:6px">But only <b>{ct02.brochure_rate:.0%}</b> of its leads had downloaded the brochure vs <b>{pb:.0%}</b> portfolio. Our rule flags this as <b>FIX: show-up risk</b>.</p>
   <p style="margin-top:6px">Outcome: {T25.loc['C02'].show_rate:.0%} show rate and <b>{inr(T25.loc['C02'].cost_per_visitor)}/attendee</b>, 2× portfolio. Creators were flagged STOP the same day. Acting then frees <b>{lakh(PS_AFTER + CR_AFTER)}</b> (spent after 1 Mar) for channels at ≤{inr(T25.loc['C01'].cost_per_visitor)}/attendee.</p>
   <p class="foot" style="margin-top:6px">Caveats: brochure share is a campaign-level signal (correlation, not causation). The rules also flagged Referrals and Community as FIX that day, so flags go to human review, not auto-cuts.</p></div>
  <div class="card"><h3>How the Growth Center drives decisions</h3><ul>
   <li><b>As-of snapshots</b>: every KPI is point-in-time, against the target version active that day. No hindsight leakage.</li>
   <li><b>Decisions page</b>: these thresholds as editable rules. Flags become tasks with owners and deadlines in one click.</li>
   <li><b>Simulator</b>: sizes a budget move (e.g. −₹20k Paid Social → +₹20k Referrals) before we commit.</li>
   <li><b>Execution tracker</b>: every scale/change/stop is a task with an owner and due date. Edits and new data update all analytics instantly.</li>
  </ul></div>
  <div class="card"><h3>How the AI copilot helps</h3><ul>
   <li>Answers from <b>live tool calls</b> (metrics, SQL, exact calculator), not memory: “what changed since last Monday and why?”</li>
   <li>Diagnoses bottlenecks per funnel stage, separates evidence from assumptions, and flags samples under 30.</li>
   <li>Turns a recommendation into a <b>drafted task or budget change</b> that saves only when a human confirms.</li>
   <li>Says “the data can't answer that” (e.g. age, college, causal lift) and names the data needed.</li>
  </ul><p class="foot" style="margin-top:6px">Weekly rhythm: Mon review (alerts → copilot diagnosis → simulate → tasks) · Thu experiment read-outs · T-8w go/no-go for the stretch budget.</p></div>
 </div>
</div>
</section>"""


def main():
    html = f"""<!doctype html><html><head><meta charset="utf-8"><title>CampusFest Bengaluru — Growth Strategy</title>
<style>{CSS}</style></head><body>{slide1()}{slide2()}{slide3()}</body></html>"""
    out = ROOT / "docs" / "slides.html"
    out.write_text(html)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
