"""CampusFest Bengaluru (next edition) attendee model — Slides 1-2.

Bottom-up, per channel, from 2025 SOURCED unit economics (core.metrics on the provided dataset) plus explicit,
labelled 2026 ASSUMPTIONS. Writes docs/plan_model.json and docs/plan_model.md.

Per channel c:
  scale factor          f = spend_2026 / spend_2025
  identified people     people_2025 * f / (1 + k * (f - 1))   if f >= 1   (diminishing returns, k assumed)
                        people_2025 * f                         if f <  1   (cut proportionally - conservative)
  registered            people * (identified -> registered rate 2025)
  confirmed             registered * (registered -> confirmed rate 2025)
  attended              confirmed * min(cap, show rate 2025 + show uplift)
Walk-ins = attended_registered * 2025 walk-in ratio. Reach = people * 2025 landing-sessions-per-person (anonymous,
an upper-bound proxy for reach since sessions repeat).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core import db, metrics as m  # noqa: E402

FINAL = "2025-04-20"
OUT_JSON = db.ROOT / "docs" / "plan_model.json"
OUT_MD = db.ROOT / "docs" / "plan_model.md"

# ---- SOURCED external facts (see README for links)
MARKET = {
    "bengaluru_urban_colleges": 1106,          # AISHE 2021-22 via PTI/Deccan Herald: #1 district in India
    "karnataka_colleges": 4430,                # AISHE 2021-22
    "karnataka_enrolment": 2436540,            # AISHE 2021-22 portal data (Careers360 table)
    "free_event_median_no_show": 0.28,         # PheedLoop Event Data Lab, >1,070 events
    "bengaluru_fest_benchmark_footfall": 10000,  # Mount Carmel 'Cul-Ah' reported footfall (Bengaluru)
}
# ---- NEXT-EDITION ASSUMPTIONS
ADDRESSABLE_SHARE = 0.35    # share of Bengaluru Urban students within ~60 min of venue, 17-25, fest-going
K = 0.3                     # diminishing returns when scaling a channel's spend

# Line items (INR). C04+C07 = Idea 1 (clubs & communities), C05 = Idea 2, C01 = Idea 3, SHOW = Idea 4 (show-up
# engine, no direct leads), NEW = Idea 5 (Bengaluru fest-circuit / WhatsApp community test).
# C02/C03 are deliberately CUT to retargeting / sponsor-funded only. C06 held flat.
SCENARIOS = {
    "base": {"budget_note": "₹3.0L approved budget (same as 2025), reallocated",
             "spend": {"C01": 55000, "C02": 30000, "C03": 20000, "C04": 80000, "C05": 50000, "C06": 14000,
                       "C07": 26000, "SHOW": 10000, "NEW": 15000},
             "show_uplift": 0.0, "new_channel_yields": False},
    "stretch": {"budget_note": "₹3.0L + ₹1.2L sponsor co-funded activation budget",
                "spend": {"C01": 70000, "C02": 30000, "C03": 20000, "C04": 105000, "C05": 70000, "C06": 14000,
                          "C07": 36000, "SHOW": 15000, "NEW": 60000},
                "show_uplift": 0.05, "new_channel_yields": True},
}
IDEAS = {  # idea -> line items
    "1. Club & community partnerships": ["C04", "C07"],
    "2. 'Bring your squad' referral loop": ["C05"],
    "3. Ambassadors paid per verified attendee": ["C01"],
    "4. Show-up engine": ["SHOW"],
    "5. Bengaluru fest-circuit & WhatsApp test": ["NEW"],
}
SHOW_CAP = 0.95


def baselines():
    d = m.load(db.connect())
    t = m.campaign_table(d, FINAL)
    o = m.overview(d, FINAL)
    camp = t[t.campaign_id != m.UNATTRIBUTED].set_index("campaign_id")
    ck = d.checkins
    ext = set(d.people.loc[d.people.person_type == "external", "person_id"])
    v = ck[(ck.result == "admitted") & (ck.verification == "verified") & ck.person_id.isin(ext)]
    peak_hour = int(v.groupby(v.occurred_at.dt.floor("h")).size().max())
    peak_day = int(v.groupby(v.occurred_at.dt.date).person_id.nunique().max())
    return d, camp, o, {"peak_hour_admissions": peak_hour, "peak_day_unique": peak_day,
                        "peak_hour_share": peak_hour / o["visitors"], "peak_day_share": peak_day / o["visitors"],
                        "walk_in_ratio": o["walk_in_visitors"] / o["registered_visitors"]}


def quick(camp, o, cap, spend, k, uplift, new_yields, show_delta=0.0):
    port_cpv = o["spend_inr"] / o["visitors"]
    att = 0.0
    for cid, x in spend.items():
        if cid == "SHOW":
            continue
        if cid == "NEW":
            att += x / port_cpv if new_yields else 0
            continue
        r = camp.loc[cid]
        f = x / r.spend_inr
        people = r.identified_people * f / (1 + k * (f - 1)) if f >= 1 else r.identified_people * f
        att += people * r.person_to_reg * r.reg_to_confirmed * min(SHOW_CAP, r.show_rate + uplift + show_delta)
    return round(att * (1 + cap["walk_in_ratio"]))


def sensitivity(camp, o, cap):
    b, s = SCENARIOS["base"], SCENARIOS["stretch"]
    return {
        "base": quick(camp, o, cap, b["spend"], K, 0, False),
        "base_k_0.6": quick(camp, o, cap, b["spend"], 0.6, 0, False),
        "base_show_minus_5pp": quick(camp, o, cap, b["spend"], K, 0, False, -0.05),
        "stretch": quick(camp, o, cap, s["spend"], K, s["show_uplift"], True),
        "stretch_k_0.6": quick(camp, o, cap, s["spend"], 0.6, s["show_uplift"], True),
        "stretch_no_show_uplift": quick(camp, o, cap, s["spend"], K, 0, True),
        "stretch_no_new_channel": quick(camp, o, cap, s["spend"], K, s["show_uplift"], False),
        "same_budget_2025_mix": quick(camp, o, cap, {c: int(camp.loc[c, "spend_inr"]) for c in camp.index}, K, 0, False),
    }


def run():
    db.build_db()
    d, camp, o, cap = baselines()
    port = {"cpv": o["spend_inr"] / o["visitors"]}
    sess_per_person = camp.sessions.sum() / camp.identified_people.sum()
    result = {"market": MARKET, "assumptions": {"addressable_share": ADDRESSABLE_SHARE, "k": K, "show_cap": SHOW_CAP},
              "baseline_2025": {"visitors": o["visitors"], "registered": o["registered_people"],
                                "identified": o["identified_people"], "confirmed": o["confirmed_people"],
                                "spend": o["spend_inr"], "cpv": round(port["cpv"], 1),
                                "show_rate": o["rates"]["confirmed_show_rate"], **cap},
              "scenarios": {}}
    students_blr = MARKET["bengaluru_urban_colleges"] * MARKET["karnataka_enrolment"] / MARKET["karnataka_colleges"]
    result["market"]["bengaluru_students_est"] = round(students_blr)
    result["market"]["addressable_students_est"] = round(students_blr * ADDRESSABLE_SHARE)

    for name, sc in SCENARIOS.items():
        rows = []
        for cid, spend in sc["spend"].items():
            if cid == "SHOW":
                rows.append({"campaign_id": cid, "campaign": "Show-up engine (reminders, reconfirm, group check-in)",
                             "spend": spend, "people": 0, "registered": 0, "confirmed": 0, "attended": 0,
                             "attended_no_uplift": 0, "cpv": None})
                continue
            if cid == "NEW":
                if sc["new_channel_yields"]:
                    # untested channel: assume portfolio-average 2025 cost per visitor, no proven funnel rates
                    att = spend / port["cpv"]
                    rows.append({"campaign_id": cid, "campaign": "New: Bengaluru fest circuit / WhatsApp groups (test)",
                                 "spend": spend, "people": round(att / 0.566), "registered": round(att / 0.566 * 0.772),
                                 "confirmed": round(att / 0.77), "attended": round(att), "attended_no_uplift": att,
                                 "cpv": round(port["cpv"])})
                else:
                    rows.append({"campaign_id": cid, "campaign": "New: Bengaluru fest circuit / WhatsApp groups (test)",
                                 "spend": spend, "people": 0, "registered": 0, "confirmed": 0, "attended": 0,
                                 "attended_no_uplift": 0, "cpv": None, "note": "test budget, no yield assumed"})
                continue
            r = camp.loc[cid]
            f = spend / r.spend_inr
            people = r.identified_people * f / (1 + K * (f - 1)) if f >= 1 else r.identified_people * f
            reg = people * r.person_to_reg
            conf = reg * r.reg_to_confirmed
            show = min(SHOW_CAP, r.show_rate + sc["show_uplift"])
            att = conf * show
            rows.append({"campaign_id": cid, "campaign": r.campaign_name, "spend_2025": int(r.spend_inr), "spend": spend,
                         "scale": round(f, 2), "people": round(people), "registered": round(reg), "confirmed": round(conf),
                         "show_rate": round(show, 3), "attended": round(att), "attended_no_uplift": conf * r.show_rate,
                         "attended_2025": int(r.visitors), "cpv": round(spend / att) if att else None})
        tot = {k: sum(x[k] for x in rows) for k in ["spend", "people", "registered", "confirmed", "attended"]}
        walk = tot["attended"] * cap["walk_in_ratio"]
        visitors = tot["attended"] + walk
        result["scenarios"][name] = {
            "budget_note": sc["budget_note"], "show_uplift": sc["show_uplift"], "channels": rows,
            "totals": {**tot, "walk_ins": round(walk), "visitors": round(visitors),
                       "reach_proxy_sessions": round(tot["people"] * sess_per_person),
                       "cpv": round(tot["spend"] / visitors), "vs_2025": round(visitors / o["visitors"] - 1, 3),
                       "share_of_addressable": round(visitors / result["market"]["addressable_students_est"], 4),
                       "peak_day_unique": round(visitors * cap["peak_day_share"]),
                       "peak_hour_admissions": round(visitors * cap["peak_hour_share"]),
                       "gate_capacity_multiple_vs_2025": round(visitors * cap["peak_hour_share"] / cap["peak_hour_admissions"], 2)}}
        by = {r["campaign_id"]: r for r in rows}
        a25 = {cid: int(camp.loc[cid, "visitors"]) for cid in camp.index}
        uplift = sum(r["attended"] for r in rows) - sum(r["attended_no_uplift"] for r in rows)
        bridge = []
        for idea, items in IDEAS.items():
            inc = sum(by[i]["attended_no_uplift"] - a25.get(i, 0) for i in items) + (uplift if "SHOW" in items else 0)
            spend_inc = sum(by[i]["spend"] - (int(camp.loc[i, "spend_inr"]) if i in camp.index else 0) for i in items)
            bridge.append({"idea": idea, "incremental_attended": round(inc), "incremental_spend": spend_inc})
        cuts = [{"item": camp.loc[c, "campaign_name"], "incremental_attended": round(by[c]["attended_no_uplift"] - a25[c]),
                 "incremental_spend": by[c]["spend"] - int(camp.loc[c, "spend_inr"])} for c in ["C02", "C03", "C06"]]
        result["scenarios"][name]["bridge"] = {"start_2025": o["visitors"], "ideas": bridge, "cuts_and_holds": cuts,
                                               "walk_in_change": round(walk - o["walk_in_visitors"]), "end": round(visitors)}
    result["sensitivity"] = sensitivity(camp, o, cap)
    for name in ("base", "stretch"):  # headline rows must match the scenario totals exactly
        result["sensitivity"][name] = result["scenarios"][name]["totals"]["visitors"]
    OUT_JSON.write_text(json.dumps(result, indent=2, default=float))

    L = ["# Bengaluru next-edition attendee model", "", "_Generated by `scripts/plan_model.py`._", "",
         f"Estimated Bengaluru Urban students: {result['market']['bengaluru_students_est']:,} "
         f"(1,106 colleges × Karnataka avg {MARKET['karnataka_enrolment'] / MARKET['karnataka_colleges']:.0f} students/college). "
         f"Addressable (×{ADDRESSABLE_SHARE}): {result['market']['addressable_students_est']:,}.", ""]
    for name, s in result["scenarios"].items():
        L += [f"## {name.title()} — {s['budget_note']}", "",
              "| Channel | 2025 spend | Next-edition spend | Scale | People | Registered | Confirmed | Show | Attended | ₹/visitor |",
              "|---|---|---|---|---|---|---|---|---|---|"]
        for r in s["channels"]:
            L.append(f"| {r['campaign']} | {r.get('spend_2025', '–')} | {r['spend']} | {r.get('scale', '–')} | {r['people']} | "
                     f"{r['registered']} | {r['confirmed']} | {r.get('show_rate', '–')} | {r['attended']} | {r['cpv'] or '–'} |")
        tt = s["totals"]
        L += ["", f"**Totals:** spend ₹{tt['spend']:,} · people {tt['people']:,} · registered {tt['registered']:,} · "
                  f"confirmed {tt['confirmed']:,} · attended (registered) {tt['attended']:,} + walk-ins {tt['walk_ins']} = "
                  f"**{tt['visitors']:,} visitors** ({tt['vs_2025']:+.0%} vs 2025) · ₹{tt['cpv']}/visitor · "
                  f"peak day {tt['peak_day_unique']:,} · peak hour {tt['peak_hour_admissions']} admissions "
                  f"({tt['gate_capacity_multiple_vs_2025']}× 2025 gate throughput)", "",
              "Bridge from 2025 (2,050 visitors): " + "; ".join(
                  f"{b['idea']} {b['incremental_attended']:+d} (₹{b['incremental_spend']:+,})" for b in s["bridge"]["ideas"])
              + "; " + "; ".join(f"{c['item']} {c['incremental_attended']:+d} (₹{c['incremental_spend']:+,})"
                                 for c in s["bridge"]["cuts_and_holds"])
              + f"; walk-ins {s['bridge']['walk_in_change']:+d} → {s['bridge']['end']:,}", ""]
    L += ["## Sensitivity (visitors incl. walk-ins)", "", "| Case | Visitors |", "|---|---|"]
    L += [f"| {k} | {v:,} |" for k, v in result["sensitivity"].items()]
    OUT_MD.write_text("\n".join(L))
    return result


if __name__ == "__main__":
    r = run()
    for n, s in r["scenarios"].items():
        print(n, s["totals"])
    print(r["market"])
