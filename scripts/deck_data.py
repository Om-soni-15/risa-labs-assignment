"""Export every number the deck uses to docs/deck_data.json (consumed by scripts/build_pptx.js)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core import db, metrics as m  # noqa: E402

ROOT = db.ROOT
P = json.loads((ROOT / "docs" / "plan_model.json").read_text())
d = m.load(db.connect())
t25 = m.campaign_table(d, "2025-04-20").set_index("campaign_id")
ct = m.campaign_table(d, "2025-03-01").set_index("campaign_id")
rec = m.scale_fix_stop(d, "2025-03-01").set_index("campaign_id")
att = ct.index != m.UNATTRIBUTED


def camp(cid):
    r = t25.loc[cid]
    return {"name": r.campaign_name, "show": round(float(r.show_rate), 3), "cpv": round(float(r.cost_per_visitor)),
            "spend": int(r.spend_inr), "visitors": int(r.visitors)}


B, S = P["scenarios"]["base"], P["scenarios"]["stretch"]
out = {
    "author": "Soni Om Bhaveshkumar", "affil": "IIT BHU",
    "baseline": P["baseline_2025"], "market": P["market"], "sens": P["sensitivity"],
    "base": {"totals": B["totals"], "bridge": B["bridge"], "channels": B["channels"]},
    "stretch": {"totals": S["totals"], "bridge": S["bridge"], "channels": S["channels"]},
    "camp": {c: camp(c) for c in ["C01", "C02", "C03", "C04", "C05", "C06", "C07"]},
    "backtest": {
        "ps_cost_per_confirmed": round(float(ct.loc["C02"].cost_per_confirmed)),
        "portfolio_cost_per_confirmed": round(float(rec.loc["C02"].portfolio_avg)),
        "ps_brochure": round(float(ct.loc["C02"].brochure_rate), 3),
        "portfolio_brochure": round(float(ct.loc[att, "brochure_downloads"].sum() / ct.loc[att, "identified_people"].sum()), 3),
        "spent_after": (m.spend_asof(d, "2025-04-20", "C02") - m.spend_asof(d, "2025-03-01", "C02"))
                       + (m.spend_asof(d, "2025-04-20", "C03") - m.spend_asof(d, "2025-03-01", "C03")),
    },
    "funnel_2025": {"reach": 24645, "people": 3500, "registered": 2800, "confirmed": 2500, "attended": 1925, "walk_ins": 125},
}
(ROOT / "docs" / "deck_data.json").write_text(json.dumps(out, indent=2, default=float))
print("wrote docs/deck_data.json")
