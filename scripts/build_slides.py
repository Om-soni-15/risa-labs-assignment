"""Build the 3-slide strategy deck (HTML -> PDF) from docs/plan_model.json and the 2025 metrics.
Usage: python scripts/build_slides.py && node scripts/render_slides.js

Design: an editorial memo. One serif (Charter), black ink on white, hairline rules, a single highlighter
mark for the numbers that matter, red pencil only for cuts, and a dagger (†) for our assumptions."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core import db, metrics as m  # noqa: E402

AUTHOR = "Soni Om Bhaveshkumar"
AFFIL = "IIT BHU"

ROOT = db.ROOT
P = json.loads((ROOT / "docs" / "plan_model.json").read_text())
B, S = P["scenarios"]["base"], P["scenarios"]["stretch"]
BT, ST = B["totals"], S["totals"]
SEN, BL, MK = P["sensitivity"], P["baseline_2025"], P["market"]

d = m.load(db.connect())
T25 = m.campaign_table(d, "2025-04-20").set_index("campaign_id")
CT_0301 = m.campaign_table(d, "2025-03-01").set_index("campaign_id")
REC_0301 = m.scale_fix_stop(d, "2025-03-01").set_index("campaign_id")
_att = CT_0301.index != m.UNATTRIBUTED
PORT_BROCHURE_0301 = CT_0301.loc[_att, "brochure_downloads"].sum() / CT_0301.loc[_att, "identified_people"].sum()
PS_AFTER = m.spend_asof(d, "2025-04-20", "C02") - m.spend_asof(d, "2025-03-01", "C02")
CR_AFTER = m.spend_asof(d, "2025-04-20", "C03") - m.spend_asof(d, "2025-03-01", "C03")

INK, GREY, PENCIL, MARK = "#1d1d1b", "#8a8780", "#b23a2b", "#ffe46b"
A = "<sup class=dag>†</sup>"  # our assumption


def n(x):
    return f"{x:,.0f}"


def inr(x):
    return f"₹{x:,.0f}"


def lakh(x):
    return f"₹{x / 1e5:.1f}L"


def hl(s):
    return f"<span class=hl>{s}</span>"


# ------------------------------------------------------------------ bridge chart (ink + pencil)
def bridge_svg(sc, w=700, h=230):
    br = sc["bridge"]
    short = {"Paid Social": "Paid social", "Creator Partners": "Creators"}
    labels = {"1": "Clubs", "2": "Squads", "3": "Ambassadors", "4": "Show-up", "5": "Fest circuit"}
    steps = [("2025", br["start_2025"], "total")]
    steps += [(short.get(c["item"], c["item"]), c["incremental_attended"], "cut")
              for c in br["cuts_and_holds"] if c["incremental_attended"]]
    steps += [(labels[i["idea"][0]], i["incremental_attended"], "add") for i in br["ideas"]]
    steps += [("Walk-ins", br["walk_in_change"], "add"), ("Target", br["end"], "end")]
    top = br["end"] * 1.1
    bw = (w - 20) / len(steps)
    y = lambda v: h - 40 - v / top * (h - 64)
    out, run = [f'<line x1="10" x2="{w - 10}" y1="{y(0):.1f}" y2="{y(0):.1f}" stroke="{INK}" stroke-width="1"/>'], 0
    for k, (lab, v, kind) in enumerate(steps):
        x = 10 + k * bw + 9
        bwid = bw - 18
        if kind in ("total", "end"):
            y0, y1, run = y(v), y(0), v
            fill = MARK if kind == "end" else "#d9d6cf"
            out.append(f'<rect x="{x:.1f}" y="{y0:.1f}" width="{bwid:.1f}" height="{y1 - y0:.1f}" fill="{fill}" stroke="{INK}" stroke-width="1"/>')
            txt = n(v)
        else:
            a, b_ = run, run + v
            y0, y1 = y(max(a, b_)), y(min(a, b_))
            col = PENCIL if v < 0 else INK
            out.append(f'<rect x="{x:.1f}" y="{y0:.1f}" width="{bwid:.1f}" height="{max(2, y1 - y0):.1f}" fill="{col}"/>')
            run = b_
            txt = f"{v:+,}".replace("-", "−")
        col = PENCIL if kind == "cut" else INK
        out.append(f'<text x="{x + bwid / 2:.1f}" y="{y0 - 6:.1f}" class="bv" fill="{col}">{txt}</text>')
        out.append(f'<text x="{x + bwid / 2:.1f}" y="{h - 20}" class="bl">{lab}</text>')
    return f'<svg viewBox="0 0 {w} {h}" width="100%" height="{h}">{"".join(out)}</svg>'


CSS = f"""
@page {{ size: 1600px 900px; margin: 0 }}
* {{ box-sizing: border-box; margin: 0; padding: 0 }}
body {{ font-family: 'Bitstream Charter', Charter, Georgia, serif; color: {INK}; background: #fff;
        -webkit-print-color-adjust: exact; print-color-adjust: exact }}
.slide {{ width: 1600px; height: 900px; padding: 46px 64px 34px; position: relative; overflow: hidden;
          page-break-after: always; display: flex; flex-direction: column }}
.run {{ display: flex; justify-content: space-between; font-size: 15px; color: {GREY}; font-style: italic;
        padding-bottom: 14px }}
.run b {{ font-style: normal; color: {INK}; font-weight: 700 }}
h1 {{ font-size: 39px; line-height: 1.18; font-weight: 700; letter-spacing: -.005em; max-width: 1380px }}
.lede {{ font-size: 19px; line-height: 1.45; color: #3b3a36; margin-top: 10px; max-width: 1300px }}
.rule {{ border-top: 1.5px solid {INK}; margin: 20px 0 16px }}
.cols {{ display: grid; gap: 44px; flex: 1; min-height: 0 }}
h2 {{ font-size: 15px; font-weight: 700; font-style: italic; color: {INK}; margin-bottom: 8px;
      padding-bottom: 5px; border-bottom: 1px solid #cfcbc2 }}
p, li {{ font-size: 15.5px; line-height: 1.45 }}
ul {{ list-style: none }} li {{ padding-left: 14px; text-indent: -14px; margin-bottom: 6px }}
li::before {{ content: "–  " ; color: {GREY} }}
ol {{ padding-left: 0; list-style: none; counter-reset: k }}
ol li::before {{ counter-increment: k; content: counter(k) ".  "; color: {GREY}; font-weight: 700 }}
.hl {{ background: linear-gradient(transparent 52%, {MARK} 52%, {MARK} 92%, transparent 92%); padding: 0 2px }}
.cut {{ color: {PENCIL} }}
.dag {{ color: {GREY}; font-size: 11px; margin-left: 1px }}
.muted {{ color: {GREY} }}
table {{ border-collapse: collapse; width: 100% }}
th {{ font-size: 13px; font-weight: 400; font-style: italic; color: {GREY}; text-align: left; padding: 0 8px 6px 0;
      border-bottom: 1px solid {INK} }}
td {{ font-size: 15px; padding: 7px 8px 7px 0; border-bottom: 1px solid #e6e3dc; vertical-align: top; line-height: 1.35 }}
td.r, th.r {{ text-align: right; font-variant-numeric: tabular-nums lining-nums }}
tr.sum td {{ border-top: 1px solid {INK}; border-bottom: none; font-weight: 700 }}
.nums {{ display: flex; gap: 40px; align-items: flex-end; margin-bottom: 14px }}
.num .v {{ font-size: 58px; font-weight: 700; line-height: 1; font-variant-numeric: lining-nums }}
.num .k {{ font-size: 14px; color: {GREY}; font-style: italic; margin-top: 6px }}
.arrow {{ font-size: 30px; color: {GREY}; padding-bottom: 26px }}
.foot {{ font-size: 12px; color: {GREY}; line-height: 1.4; margin-top: 10px }}
.bv {{ font: 700 14px 'Bitstream Charter', Georgia, serif; text-anchor: middle }}
.bl {{ font: italic 13px 'Bitstream Charter', Georgia, serif; text-anchor: middle; fill: {GREY} }}
.idx {{ font-weight: 700; color: {GREY}; width: 22px }}
.score {{ font-weight: 700; font-size: 17px }}
.call {{ font-size: 13px; font-style: italic; color: {GREY} }}
.sig {{ font-size: 13px; font-style: italic; color: {GREY}; display: block; margin-bottom: 2px }}
"""


def running(num, label):
    return (f'<div class="run"><span>{num} of 3 · {label}</span>'
            f'<span><b>{AUTHOR}</b>, {AFFIL} · CampusFest Bengaluru, attendee growth (Challenge A)</span></div>')


# ------------------------------------------------------------------ slide 1
def slide1():
    c04, c05, c01, c02, c03 = (T25.loc[c] for c in ["C04", "C05", "C01", "C02", "C03"])
    rows = [
        ("Reach (landing-page visits)", n(24645), n(BT["reach_proxy_sessions"]), n(ST["reach_proxy_sessions"])),
        ("People who left their details", n(3500), n(BT["people"]), n(ST["people"])),
        ("Registered", n(2800), n(BT["registered"]), n(ST["registered"])),
        ("Confirmed", n(2500), n(BT["confirmed"]), n(ST["confirmed"])),
        ("Came, with a registration", n(1925), n(BT["attended"]), n(ST["attended"])),
        ("Walked in without one", "125", n(BT["walk_ins"]), n(ST["walk_ins"])),
    ]
    tr = "".join(f"<tr><td>{a}</td><td class=r>{b}</td><td class=r>{c}</td><td class=r>{d_}</td></tr>" for a, b, c, d_ in rows)
    tr += (f"<tr class=sum><td>Verified attendees</td><td class=r>{n(BL['visitors'])}</td><td class=r>{n(BT['visitors'])}</td>"
           f"<td class=r>{hl(n(ST['visitors']))}</td></tr>"
           f"<tr><td class=muted>Spend · per attendee</td><td class='r muted'>{lakh(BL['spend'])} · {inr(BL['spend'] / BL['visitors'])}</td>"
           f"<td class='r muted'>{lakh(BT['spend'])} · {inr(BT['cpv'])}</td><td class='r muted'>{lakh(ST['spend'])} · {inr(ST['cpv'])}</td></tr>")
    return f"""<section class="slide">
{running(1, "How high can we aim?")}
<h1>We can get {hl(f"about {n(round(ST['visitors'], -2))} people")} through the gates, {ST['vs_2025']:.0%} more than last year.
Even if nothing new works, moving money to the channels whose people actually turn up gets us to {n(round(BT['visitors'], -1))}.</h1>
<div class="rule"></div>
<div class="cols" style="grid-template-columns: 1.15fr 1fr">
 <div>
  <div class="nums">
   <div class="num"><div class="v">{n(BL['visitors'])}</div><div class="k">came in 2025</div></div><div class="arrow">→</div>
   <div class="num"><div class="v">{n(BT['visitors'])}</div><div class="k">base: same ₹3L, reallocated</div></div><div class="arrow">→</div>
   <div class="num"><div class="v">{hl(n(ST['visitors']))}</div><div class="k">stretch: ₹4.2L with sponsor money{A}</div></div>
  </div>
  <table><tr><th>The funnel</th><th class=r>2025</th><th class=r>Base</th><th class=r>Stretch</th></tr>{tr}</table>
  <p class="foot">Built channel by channel: last year's observed sign-ups per rupee, registration, confirmation and show rates × the new budget,
  with each channel getting pricier as it scales (k = 0.3{A}). Fed last year's budget, the model returns exactly {n(SEN['same_budget_2025_mix'])}.
  Visits are anonymous and repeat, so treat reach as a proxy.</p>
 </div>
 <div style="display:flex;flex-direction:column;gap:16px">
  <div><h2>Why Bengaluru</h2>
   <p>Bengaluru Urban has more colleges than any other district in India: 1,106 (AISHE 2021-22), roughly {MK['bengaluru_students_est'] / 1e5:.1f} lakh students{A},
   about 2.1 lakh within an hour of the venue{A}. Our best channels travel campus to campus, and nowhere are campuses closer together.</p></div>
  <div><h2>Who we go after, in order</h2><ol>
   <li>Club and society members at ~40 colleges. Groups turn up together: {c04.show_rate:.0%} came, {inr(c04.cost_per_visitor)} each.</li>
   <li>Friends of people already registered: {inr(c05.cost_per_visitor)} each, the cheapest we had.</li>
   <li>Peers of ~60 campus ambassadors: {inr(c01.cost_per_visitor)} each.</li>
   <li class="muted">Broad paid-social and creator audiences, last: only ~{(c02.show_rate + c03.show_rate) / 2:.0%} came, at {inr(c02.cost_per_visitor)}–{inr(c03.cost_per_visitor)} each.</li></ol></div>
  <div><h2>Why the number holds, and what would break it</h2><ul>
   <li>The base needs no new idea to work: it moves {lakh(102000)} out of paid social and creators into channels that cost {inr(c05.cost_per_visitor)}–{inr(c01.cost_per_visitor)} per attendee.</li>
   <li>If channels get expensive twice as fast (k = 0.6), base falls to {n(SEN['base_k_0.6'])} and stretch to {n(SEN['stretch_k_0.6'])}. That is the number we watch weekly.</li>
   <li>Stretch needs ₹1.2L from sponsors by T−8 weeks, and the gates must handle ~{ST['peak_hour_admissions']} an hour (2025 peak: {BL['peak_hour_admissions']}), so two more scanner lanes and timed entry.</li></ul></div>
 </div>
</div>
<p class="foot">† our assumption; everything else is observed in the 2025 dataset (cleaned: duplicates removed, staff and test people excluded, verified entries only) or cited:
AISHE 2021-22 via PTI/Deccan Herald and Careers360 (Karnataka 4,430 colleges, 24.4 lakh students). Full workings in the README and scripts/plan_model.py.</p>
</section>"""


# ------------------------------------------------------------------ slide 2
def slide2():
    bi = {i["idea"][0]: i for i in S["bridge"]["ideas"]}
    bb = {i["idea"][0]: i for i in B["bridge"]["ideas"]}
    sp = lambda sc, ids: sum(r["spend"] for r in sc["channels"] if r["campaign_id"] in ids)
    c04, c05, c01 = (T25.loc[c] for c in ["C04", "C05", "C01"])
    bets = [
        ("1", "Partner with clubs and communities",
         f"Squad entry lane, a club leaderboard and a stage slot for ~40 college clubs. Last year {c04.show_rate:.0%} of club sign-ups came.",
         ["C04", "C07"], "T−14 to T−1 wk", "10-club pilot · sign-ups per club, ₹ per confirmed", (9, 8, 7), "double down"),
        ("2", "Bring your squad",
         f"Every confirmed registrant gets a link; three friends confirmed earns priority entry. Referrals were our cheapest channel ({inr(c05.cost_per_visitor)}).",
         ["C05"], "T−13 to T−1 wk", "A/B the reward · friends who join per registrant", (7, 8, 8), "double down"),
        ("3", "Pay ambassadors for people who show up",
         "~₹120 per verified check-in instead of per sign-up, so their incentive is ours.",
         ["C01"], "T−12 wk on", "weekly cohorts · sign-ups per ambassador, confirm rate", (5, 7, 7), "test, then scale"),
        ("4", "A show-up engine",
         "WhatsApp \"still coming?\" at T−7 and T−2 days, squad QR, release waitlist seats. 23% of confirmed people didn't come.",
         ["SHOW"], "T−6 wk to event", "10% random holdout · lift in reconfirmations", (5, 5, 9), "test, then scale"),
        ("5", "Bengaluru fest circuit",
         "Booths at other college fests and student WhatsApp groups: people we've never reached. Unproven, so a ₹15k pilot first.",
         ["NEW"], "pilot T−12 wk, decide T−10", "pass/fail on ₹ per confirmed and brochure share", (8, 3, 5), "small pilot"),
    ]
    tr = ""
    for k, name, what, ids, when, test, (I, C, E), call in bets:
        tr += (f"<tr><td class=idx>{k}</td><td style='width:39%'><b>{name}</b>. {what} <span class=call>({call})</span></td>"
               f"<td class=r style='width:9%'><b>{bi[k]['incremental_attended']:+,}</b><br><span class=muted>{f"{bb[k]['incremental_attended']:+,} base" if bb[k]['incremental_attended'] else "not in base"}</span></td>"
               f"<td class=r style='width:10%'>{lakh(sp(S, ids))}<br><span class=muted>{lakh(sp(B, ids))} base</span></td>"
               f"<td style='width:12%'>{when}</td><td style='width:21%'>{test}</td>"
               f"<td class=r style='width:6%'><span class=score>{I * C * E}</span><br><span class=muted style='font-size:12px'>{I}·{C}·{E}</span></td></tr>")
    return f"""<section class="slide">
{running(2, "Where will we place our bets?")}
<h1>Put the money where people actually turn up: clubs and referrals first, test three more ideas cheaply,
and <span class="cut">cut paid reach whose sign-ups never came</span>.</h1>
<div class="rule"></div>
<table><tr><th></th><th>The bet</th><th class=r>Extra attendees</th><th class=r>Budget</th><th>When</th><th>How we test it</th><th class=r>ICE</th></tr>{tr}</table>
<p class="foot">Ranked by ICE = impact (extra attendees, from the Slide 1 model) × confidence (how much 2025 evidence backs it) × ease, each out of 10.
Bet 4's lift is counted only in the stretch case.</p>
<div class="cols" style="grid-template-columns: 1.2fr 1fr; margin-top:18px">
 <div><h2>From last year's {n(BL['visitors'])} to {n(ST['visitors'])}</h2>{bridge_svg(S)}</div>
 <div><h2>What we're not doing</h2><ul>
  <li><span class=cut>Paid-social prospecting</span>: {inr(T25.loc['C02'].cost_per_visitor)} an attendee and only {T25.loc['C02'].show_rate:.0%} came. We keep ₹30k to retarget people who read the brochure.</li>
  <li><span class=cut>Paying creators</span>: {inr(T25.loc['C03'].cost_per_visitor)} an attendee, our worst. Only if a sponsor pays.</li>
  <li><span class=cut>Email drips</span>: people who opened them came at the same rate as people who didn't.</li>
  <li><span class=cut>A celebrity headliner</span>: it's a sponsorship decision, and it multiplies the crowd risk at the gates.</li></ul>
  <h2 style="margin-top:12px">Where the bets lean on each other</h2><ul>
  <li>Clubs and ambassadors work the same campuses: each person counts once, and no ambassador payout on a club squad.</li>
  <li>Stretch needs ₹1.2L from sponsors by T−8 weeks; if it doesn't come, we run the base plan.</li></ul></div>
</div>
</section>"""


# ------------------------------------------------------------------ slide 3
def slide3():
    ct02, r02 = CT_0301.loc["C02"], REC_0301.loc["C02"]
    rows = [
        ("1 · Clubs", "sign-ups per club", "≥25 clubs signed and ≥10 sign-ups each by T−10 wk",
         "₹/confirmed ≤ ₹100 and ≥15 per club: add clubs", "<8 per club: richer squad perks", "a club at zero after 3 weeks"),
        ("2 · Squads", "friends who join per registrant", "≥0.25 within two weeks of launch",
         "≥0.3 and ≤ ₹80 per confirmed: add a VIP tier", "<0.15: switch to the other reward", "fakes above 5%, or > ₹150 per confirmed"),
        ("3 · Ambassadors", "confirm rate of their sign-ups", "≥5 sign-ups a week each, ≥90% confirming",
         "top quarter: more passes", "bottom fifth at T−6 wk: replace", "under 75% confirming (padding)"),
        ("4 · Show-up engine", "reconfirmations vs the holdout", "≥5 points ahead of the holdout at T−7 days",
         "roll out to everyone at T−2 days", "1–5 points: change timing and message", "under 1 point: stop, money to clubs"),
        ("5 · Fest circuit", "₹ per confirmed, brochure share", "after the ₹15k pilot, at T−10 wk",
         "≤ ₹150 and ≥50%: scale to ₹60k", "one of two: change format, ₹10k more", "> ₹215 or under 35%"),
    ]
    tr = "".join(f"<tr><td style='width:13%'><b>{a}</b></td><td style='width:15%'>{b}</td><td style='width:21%'>{c}</td>"
                 f"<td style='width:17%'>{d_}</td><td style='width:17%'>{e}</td><td style='width:17%' class=cut>{f}</td></tr>"
                 for a, b, c, d_, e, f in rows)
    return f"""<section class="slide">
{running(3, "How will we know what's working?")}
<h1>We'll know six weeks out, not on event day. Every bet has one number that tells us to scale it, change it or stop it.</h1>
<div class="rule"></div>
<table><tr><th>Bet</th><th>What we watch</th><th>Early signal</th><th>Scale if</th><th>Change if</th><th>Stop if</th></tr>{tr}</table>
<p class="foot">Thresholds come from 2025: ₹110 per confirmed across the portfolio at the end, ₹144 mid-campaign. Money from anything we stop goes to bets 1 and 2.
Every scale, change or stop becomes a task with an owner and a date.</p>
<div class="cols" style="grid-template-columns: 1.1fr 1fr 1fr; margin-top:18px; gap:40px">
 <div><h2>Would this have worked last year? We checked.</h2>
  <p>On 1 March 2025, six weeks before the fest, paid social looked fine: {inr(ct02.cost_per_confirmed)} per confirmed sign-up against {inr(r02.portfolio_avg)} overall.
  But only {hl(f"{ct02.brochure_rate:.0%}")} of its sign-ups had opened the brochure, against {PORT_BROCHURE_0301:.0%} elsewhere. Our rule flags that.</p>
  <p style="margin-top:8px">In the end only {T25.loc['C02'].show_rate:.0%} of them came, at {hl(inr(T25.loc['C02'].cost_per_visitor) + " an attendee")}.
  Paid social and creators spent another {lakh(PS_AFTER + CR_AFTER)} after that date.</p>
  <p class="foot">The same rule also flagged two good channels early, so a person reviews every flag. Brochure share is a campaign-level signal, not proof of cause.</p></div>
 <div><h2>Where the Growth Center comes in</h2><ul>
  <li>Every number is as of a chosen day, against the target that applied then.</li>
  <li>These thresholds live on the Decisions page; a flag becomes a task with an owner in one click.</li>
  <li>The simulator prices a budget move before we make it.</li>
  <li>New spend, sign-ups or status changes update every chart straight away.</li></ul></div>
 <div><h2>And the AI copilot</h2><ul>
  <li>Answers from the live data through tools and a calculator, e.g. "what changed since Monday, and why?"</li>
  <li>Separates what the data shows from what we assumed, and says when a sample is too small.</li>
  <li>Drafts the task or budget change; nothing is saved until someone confirms.</li>
  <li>Says plainly when the data can't answer (age, college, cause and effect).</li></ul>
  <p class="foot">Every Monday: alerts → ask the copilot → simulate → assign. Every Thursday: experiment results.</p></div>
</div>
</section>"""


def main():
    html = (f'<!doctype html><html><head><meta charset="utf-8"><title>CampusFest Bengaluru — Growth Strategy</title>'
            f'<style>{CSS}</style></head><body>{slide1()}{slide2()}{slide3()}</body></html>')
    out = ROOT / "docs" / "slides.html"
    out.write_text(html)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
