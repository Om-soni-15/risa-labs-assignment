// Build an editable PowerPoint of the strategy deck: docs/Growth_Strategy.pptx
// Usage: python scripts/deck_data.py && NODE_PATH=<dir with pptxgenjs> node scripts/build_pptx.js [applyThemePath]
// Design: editorial memo. Cambria throughout, black ink on white, one highlighter for key numbers,
// red pencil only for cuts and stops, a dagger (†) for our own assumptions.
const pptxgen = require("pptxgenjs");
const path = require("path");
const fs = require("fs");

const ROOT = path.resolve(__dirname, "..");
const D = JSON.parse(fs.readFileSync(path.join(ROOT, "docs", "deck_data.json"), "utf8"));
const OUT = path.join(ROOT, "docs", "Growth_Strategy.pptx");

const THEME = {
  name: "CampusFest Memo",
  headFontFace: "Cambria",
  bodyFontFace: "Cambria",
  colors: {
    dk1: "1D1D1B", lt1: "FFFFFF", dk2: "7A776F", lt2: "E6E3DC",
    accent1: "B23A2B", accent2: "FFE46B", accent3: "D9D6CF", accent4: "1D1D1B", accent5: "7A776F", accent6: "B23A2B",
    hlink: "1D1D1B", folHlink: "7A776F",
  },
};
const HEX = { ink: "1D1D1B", grey: "7A776F", rule: "E6E3DC", pencil: "B23A2B", mark: "FFE46B", stone: "D9D6CF" };

const n = (x) => Math.round(x).toLocaleString("en-IN");
const nUS = (x) => Math.round(x).toLocaleString("en-US");
const inr = (x) => "₹" + nUS(x);
const lakh = (x) => "₹" + (x / 1e5).toFixed(1) + "L";
const pct = (x) => Math.round(x * 100) + "%";
const sgn = (x) => (x > 0 ? "+" : x < 0 ? "−" : "") + nUS(Math.abs(x));

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5 in
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.author = D.author;
pres.title = "CampusFest Bengaluru — Attendee Growth Strategy";
const C = pres.SchemeColor;

const X = 0.6, W = 12.13; // content frame

pres.defineSlideMaster({
  title: "MEMO",
  background: { color: "FFFFFF" },
  objects: [
    { placeholder: { options: { name: "kicker", type: "body", x: X, y: 0.32, w: 5.5, h: 0.3, fontSize: 11, italic: true,
      color: C.text2, margin: 0, valign: "middle", align: "left" }, text: "" } },
    { text: { text: `${D.author}, ${D.affil} · CampusFest Bengaluru, attendee growth (Challenge A)`,
      options: { x: X + W - 6.5, y: 0.32, w: 6.5, h: 0.3, fontSize: 11, italic: true, color: C.text2, align: "right",
        valign: "middle", margin: 0, isTextBox: true } } },
    { placeholder: { options: { name: "title", type: "title", x: X, y: 0.75, w: W, h: 0.95, fontSize: 24, bold: true,
      color: C.text1, margin: 0, valign: "top", align: "left", lineSpacingMultiple: 0.95 }, text: "" } },
  ],
});

// ---------- helpers
function txt(slide, runs, o) {
  slide.addText(runs, { isTextBox: true, margin: 0, valign: "top", color: C.text1, fontSize: 13, ...o });
}
function heading(slide, s, x, y, w) {
  txt(slide, s, { x, y, w, h: 0.28, fontSize: 12.5, bold: true, italic: true, objectName: "heading: " + s });
}
const dag = () => ({ text: "†", options: { superscript: true, color: C.text2 } });
const NONE = { type: "none" };
const hair = (c = HEX.rule) => ({ type: "solid", pt: 0.75, color: c });
function memoTable(slide, header, rows, o) {
  const head = header.map((h, i) => ({ text: h, options: { italic: true, color: C.text2, fontSize: 11,
    align: o.align?.[i] || "left", border: [NONE, NONE, hair(HEX.ink), NONE] } }));
  const body = rows.map((r, ri) => r.map((cell, i) => {
    const base = typeof cell === "object" && !Array.isArray(cell) && cell.text !== undefined ? cell : { text: cell };
    return { text: base.text, options: { fontSize: o.fontSize || 12.5, color: C.text1, valign: "top",
      align: o.align?.[i] || "left", border: [ri === rows.length - 1 && o.sumRow ? hair(HEX.ink) : NONE, NONE,
        ri === rows.length - 1 ? NONE : hair(), NONE], ...(base.options || {}) } };
  }));
  const rowH = [0.3, ...rows.map(() => o.rowH)];
  slide.addTable([head, ...body], { x: o.x, y: o.y, w: o.w, colW: o.colW, margin: [3, 6, 3, 0], rowH,
    fontFace: THEME.bodyFontFace, objectName: o.name });
}

const bl = D.baseline, BT = D.base.totals, ST = D.stretch.totals, S = D.sens, K = D.camp, F = D.funnel_2025;

// ---------- slide 1
{
  pres.addSection({ title: "Growth strategy" });
  const s = pres.addSlide({ masterName: "MEMO", sectionTitle: "Growth strategy" });
  s.addText("1 of 3 · How high can we aim?", { placeholder: "kicker" });
  s.addText([
    { text: "We can get " }, { text: `about ${nUS(Math.round(ST.visitors / 100) * 100)} people`, options: { highlight: HEX.mark } },
    { text: ` through the gates, ${pct(ST.vs_2025)} more than last year. Even if nothing new works, moving money to the channels whose people actually turn up gets us to ${nUS(Math.round(BT.visitors / 10) * 10)}` },
  ], { placeholder: "title" });

  const L = 6.9;
  const nums = [[bl.visitors, "came in 2025", false], [BT.visitors, "base: same ₹3L, reallocated", false],
    [ST.visitors, "stretch: ₹4.2L with sponsor money", true]];
  nums.forEach(([v, k, hl], i) => {
    const x = X + i * 2.35;
    txt(s, [{ text: nUS(v), options: hl ? { highlight: HEX.mark } : {} }], { x, y: 2.05, w: 2.1, h: 0.7, fontSize: 40, bold: true,
      objectName: "big number " + (i + 1) });
    txt(s, [{ text: k, options: { italic: true, color: C.text2 } }, ...(hl ? [dag()] : [])],
      { x, y: 2.78, w: 2.25, h: 0.28, fontSize: 11 });
  });
  const fr = [
    ["Reach (landing-page visits)", F.reach, BT.reach_proxy_sessions, ST.reach_proxy_sessions],
    ["People who left their details", F.people, BT.people, ST.people],
    ["Registered", F.registered, BT.registered, ST.registered],
    ["Confirmed", F.confirmed, BT.confirmed, ST.confirmed],
    ["Came, with a registration", F.attended, BT.attended, ST.attended],
    ["Walked in without one", F.walk_ins, BT.walk_ins, ST.walk_ins],
  ].map((r) => [r[0], nUS(r[1]), nUS(r[2]), nUS(r[3])]);
  fr.push([{ text: "Verified attendees", options: { bold: true } }, { text: nUS(bl.visitors), options: { bold: true } },
    { text: nUS(BT.visitors), options: { bold: true } }, { text: nUS(ST.visitors), options: { bold: true, highlight: HEX.mark } }]);
  fr.push([{ text: "Spend · per attendee", options: { color: C.text2 } },
    { text: `${lakh(bl.spend)} · ${inr(bl.spend / bl.visitors)}`, options: { color: C.text2 } },
    { text: `${lakh(BT.spend)} · ${inr(BT.cpv)}`, options: { color: C.text2 } },
    { text: `${lakh(ST.spend)} · ${inr(ST.cpv)}`, options: { color: C.text2 } }]);
  memoTable(s, ["The funnel", "2025", "Base", "Stretch"], fr, { x: X, y: 3.25, w: L, colW: [3.0, 1.3, 1.3, 1.3],
    align: ["left", "right", "right", "right"], rowH: 0.29, name: "funnel table" });
  txt(s, [{ text: "Built channel by channel: last year's sign-ups per rupee, registration, confirmation and show rates × the new budget, with each channel getting pricier as it scales (k = 0.3" },
    dag(), { text: `). Fed last year's budget, the model returns exactly ${nUS(S.same_budget_2025_mix)}. Visits are anonymous and repeat, so reach is a proxy.` }],
    { x: X, y: 6.05, w: L, h: 0.5, fontSize: 10, color: C.text2 });

  const R = X + L + 0.45, RW = W - L - 0.45;
  heading(s, "Why Bengaluru", R, 2.05, RW);
  txt(s, [{ text: `Bengaluru Urban has more colleges than any other district in India: 1,106 (AISHE 2021-22), roughly ${(D.market.bengaluru_students_est / 1e5).toFixed(1)} lakh students` },
    dag(), { text: ". Our best channels travel campus to campus, and nowhere are campuses closer together." }],
    { x: R, y: 2.36, w: RW, h: 0.85, fontSize: 12.5 });
  heading(s, "Who we go after, in order", R, 3.3, RW);
  const who = [
    `Clubs at ~40 colleges: ${pct(K.C04.show)} came, ${inr(K.C04.cpv)} each`,
    `Friends of registrants: ${inr(K.C05.cpv)} each, our cheapest`,
    `Peers of ~60 ambassadors: ${inr(K.C01.cpv)} each`,
    `Paid social and creators, last: ~${pct((K.C02.show + K.C03.show) / 2)} came`,
  ];
  txt(s, who.map((t, i) => ({ text: t, options: { bullet: { type: "number", indent: 16 }, breakLine: i < who.length - 1,
    paraSpaceAfter: 3, color: i === 3 ? C.text2 : C.text1 } })), { x: R, y: 3.6, w: RW, h: 1.15, fontSize: 12.5 });
  heading(s, "What would break the number", R, 4.95, RW);
  const brk = [
    `Channels getting expensive twice as fast (k = 0.6): base ${nUS(S["base_k_0.6"])}, stretch ${nUS(S["stretch_k_0.6"])}. We watch this weekly.`,
    `No ₹1.2L from sponsors by T−8 weeks: we run the base plan.`,
    `Gates: ~${ST.peak_hour_admissions} entries an hour vs ${bl.peak_hour_admissions} in 2025, so two more scanner lanes and timed entry.`,
  ];
  txt(s, brk.map((t, i) => ({ text: t, options: { bullet: { code: "2013", indent: 14 }, breakLine: i < brk.length - 1, paraSpaceAfter: 3 } })),
    { x: R, y: 5.25, w: RW, h: 1.35, fontSize: 12.5 });
  txt(s, [dag(), { text: " our assumption; everything else is observed in the cleaned 2025 dataset or cited (AISHE 2021-22 via PTI/Deccan Herald and Careers360). Full workings: README and scripts/plan_model.py." }],
    { x: X, y: 6.85, w: W, h: 0.3, fontSize: 10, color: C.text2 });
  s.addNotes(`Stretch ${ST.visitors} (+${pct(ST.vs_2025)}) on ₹4.2L incl. ₹1.2L sponsor co-funding; base ${BT.visitors} (+${pct(BT.vs_2025)}) on the same ₹3L. ` +
    `Model reproduces 2025 exactly (${S.same_budget_2025_mix}). Biggest risk is diminishing returns (k). Capacity: ${ST.peak_hour_admissions}/hour at peak.`);
}

// ---------- slide 2
{
  const s = pres.addSlide({ masterName: "MEMO", sectionTitle: "Growth strategy" });
  s.addText("2 of 3 · Where will we place our bets?", { placeholder: "kicker" });
  s.addText([{ text: "Put the money where people actually turn up: clubs and referrals first, test three more ideas cheaply, and " },
    { text: "cut paid reach whose sign-ups never came", options: { color: C.accent1 } }], { placeholder: "title" });
  const bi = Object.fromEntries(D.stretch.bridge.ideas.map((i) => [i.idea[0], i]));
  const bb = Object.fromEntries(D.base.bridge.ideas.map((i) => [i.idea[0], i]));
  const sp = (sc, ids) => sc.channels.filter((r) => ids.includes(r.campaign_id)).reduce((a, r) => a + r.spend, 0);
  const bets = [
    ["1", "Partner with clubs and communities.", `Squad lane, leaderboard and stage slot for ~40 clubs. ${pct(K.C04.show)} came.`, ["C04", "C07"], "T−14 to T−1 wk", "10-club pilot · sign-ups per club, ₹ per confirmed", [9, 8, 7]],
    ["2", "Bring your squad.", `Three friends confirmed earns priority entry. Referrals: ${inr(K.C05.cpv)} an attendee.`, ["C05"], "T−13 to T−1 wk", "A/B the reward · friends who join per registrant", [7, 8, 8]],
    ["3", "Pay ambassadors for people who show up.", "~₹120 per verified check-in, not per sign-up.", ["C01"], "from T−12 wk", "weekly cohorts · sign-ups per ambassador, confirm rate", [5, 7, 7]],
    ["4", "A show-up engine.", "WhatsApp “still coming?” at T−7 and T−2 days; 23% didn't come last year.", ["SHOW"], "T−6 wk to event", "10% random holdout · lift in reconfirmations", [5, 5, 9]],
    ["5", "Bengaluru fest circuit.", "Booths at other fests, student WhatsApp groups. ₹15k pilot first.", ["NEW"], "pilot T−12, decide T−10", "pass/fail on ₹ per confirmed and brochure share", [8, 3, 5]],
  ];
  const rows = bets.map(([k, name, what, ids, when, test, [I, Cc, E]]) => [
    { text: k, options: { bold: true, color: C.text2 } },
    { text: [{ text: name, options: { bold: true } }, { text: what }] },
    { text: [{ text: sgn(bi[k].incremental_attended), options: { bold: true, breakLine: true } },
      { text: bb[k].incremental_attended ? `${sgn(bb[k].incremental_attended)} base` : "not in base", options: { color: C.text2 } }] },
    { text: [{ text: lakh(sp(D.stretch, ids)), options: { breakLine: true } }, { text: `${lakh(sp(D.base, ids))} base`, options: { color: C.text2 } }] },
    when, test,
    { text: [{ text: String(I * Cc * E), options: { bold: true, breakLine: true } }, { text: `${I}·${Cc}·${E}`, options: { color: C.text2, fontSize: 10 } }] },
  ]);
  memoTable(s, ["", "The bet", "Extra attendees", "Budget", "When", "How we test it", "ICE"], rows,
    { x: X, y: 1.8, w: W, colW: [0.3, 5.05, 1.25, 1.0, 1.45, 2.43, 0.65], align: ["left", "left", "right", "right", "left", "left", "right"],
      fontSize: 11.5, rowH: 0.47, name: "bets table" });
  txt(s, "Ranked by ICE = impact (extra attendees, from the Slide 1 model) × confidence (2025 evidence) × ease, each out of 10. Bet 4's lift is counted in the stretch case only.",
    { x: X, y: 4.82, w: W, h: 0.25, fontSize: 10, color: C.text2 });

  // bridge chart drawn with editable shapes
  heading(s, `From last year's ${nUS(bl.visitors)} to ${nUS(ST.visitors)}`, X, 5.22, 6.3);
  const br = D.stretch.bridge;
  const short = { "Paid Social": "Paid social", "Creator Partners": "Creators" };
  const lab = { 1: "Clubs", 2: "Squads", 3: "Ambass.", 4: "Show-up", 5: "Fest" };
  const steps = [["2025", br.start_2025, "total"],
    ...br.cuts_and_holds.filter((c) => c.incremental_attended).map((c) => [short[c.item] || c.item, c.incremental_attended, "cut"]),
    ...br.ideas.map((i) => [lab[i.idea[0]], i.incremental_attended, "add"]), ["Walk-ins", br.walk_in_change, "add"], ["Target", br.end, "end"]];
  const cx = X, cw = 6.3, axisY = 6.9, topY = 5.78, maxV = br.end * 1.05;
  const sy = (v) => axisY - (v / maxV) * (axisY - topY);
  const bw = cw / steps.length;
  s.addShape(pres.shapes.LINE, { x: cx, y: axisY, w: cw, h: 0, line: { color: C.text1, width: 0.75 }, objectName: "bridge axis" });
  let run = 0;
  steps.forEach(([label, v, kind], i) => {
    const x = cx + i * bw + 0.07, w = bw - 0.14;
    let y0, y1, fill;
    if (kind === "total" || kind === "end") { y0 = sy(v); y1 = axisY; run = v; fill = kind === "end" ? C.accent2 : C.accent3; }
    else { const a = run, b = run + v; y0 = sy(Math.max(a, b)); y1 = sy(Math.min(a, b)); run = b; fill = v < 0 ? C.accent1 : C.text1; }
    s.addShape(pres.shapes.RECTANGLE, { x, y: y0, w, h: Math.max(0.02, y1 - y0), fill: { color: fill },
      line: kind === "total" || kind === "end" ? { color: C.text1, width: 0.5 } : { type: "none" }, objectName: "bridge bar " + label });
    txt(s, kind === "total" || kind === "end" ? nUS(v) : sgn(v), { x: x - 0.1, y: y0 - 0.2, w: w + 0.2, h: 0.18, fontSize: 9.5, bold: true,
      align: "center", color: kind === "cut" ? C.accent1 : C.text1 });
    txt(s, label, { x: x - 0.1, y: axisY + 0.03, w: w + 0.2, h: 0.18, fontSize: 9, italic: true, align: "center", color: C.text2 });
  });

  const R = X + 6.75, RW = W - 6.75;
  heading(s, "What we're not doing", R, 5.22, RW);
  const nots = [
    ["Paid-social prospecting", `: ${inr(K.C02.cpv)} an attendee, ${pct(K.C02.show)} came. Keep ₹30k to retarget brochure readers.`],
    ["Paying creators", `: ${inr(K.C03.cpv)} an attendee, our worst. Only if a sponsor pays.`],
    ["Email drips", ": openers came at the same rate as everyone else."],
    ["A celebrity headliner", ": a sponsorship call, and it multiplies gate risk."],
  ];
  const parts = [];
  nots.forEach(([a, b], i) => {
    parts.push({ text: a, options: { color: C.accent1, bullet: { code: "2013", indent: 14 }, paraSpaceAfter: 2 } });
    parts.push({ text: b, options: { breakLine: i < nots.length - 1 } });
  });
  txt(s, parts, { x: R, y: 5.52, w: RW, h: 1.2, fontSize: 11.5 });
  txt(s, "Stretch needs ₹1.2L from sponsors by T−8 weeks; if it doesn't come, we run the base plan.",
    { x: R, y: 6.82, w: RW, h: 0.25, fontSize: 10.5, italic: true, color: C.text2 });
  s.addNotes("Double down on 1 and 2 (best 2025 unit economics and show rates). 3-5 are tested before scaling. " +
    "Clubs and ambassadors share campuses: each person counts once, no ambassador payout on club squads. Bridge: 2,050 − cuts + bets + walk-ins = stretch.");
}

// ---------- slide 3
{
  const s = pres.addSlide({ masterName: "MEMO", sectionTitle: "Growth strategy" });
  s.addText("3 of 3 · How will we know what's working?", { placeholder: "kicker" });
  s.addText("We'll know six weeks out, not on event day. Every bet has one number that tells us to scale it, change it or stop it",
    { placeholder: "title" });
  const stop = (t) => ({ text: t, options: { color: C.accent1 } });
  const rows = [
    [{ text: "1 · Clubs", options: { bold: true } }, "sign-ups per club", "≥25 clubs signed, ≥10 sign-ups each by T−10 wk", "≤ ₹100 per confirmed and ≥15 per club: add clubs", "<8 per club: richer squad perks", stop("a club at zero after 3 weeks")],
    [{ text: "2 · Squads", options: { bold: true } }, "friends who join per registrant", "≥0.25 within two weeks of launch", "≥0.3 and ≤ ₹80 per confirmed: add a VIP tier", "<0.15: switch to the other reward", stop("fakes above 5%, or > ₹150 per confirmed")],
    [{ text: "3 · Ambassadors", options: { bold: true } }, "confirm rate of their sign-ups", "≥5 sign-ups a week each, ≥90% confirming", "top quarter: more passes", "bottom fifth at T−6 wk: replace", stop("under 75% confirming")],
    [{ text: "4 · Show-up engine", options: { bold: true } }, "reconfirmations vs the holdout", "≥5 points ahead at T−7 days", "roll out to everyone at T−2 days", "1–5 points: change timing and message", stop("under 1 point: stop, money to clubs")],
    [{ text: "5 · Fest circuit", options: { bold: true } }, "₹ per confirmed, brochure share", "after the ₹15k pilot, at T−10 wk", "≤ ₹150 and ≥50%: scale to ₹60k", "one of two: change format, ₹10k more", stop("> ₹215 or under 35%")],
  ];
  memoTable(s, ["Bet", "What we watch", "Early signal", "Scale if", "Change if", "Stop if"], rows,
    { x: X, y: 1.75, w: W, colW: [1.7, 1.95, 2.25, 2.2, 2.0, 2.03], fontSize: 11.5, rowH: 0.45, name: "thresholds table" });
  txt(s, "Thresholds come from 2025: ₹110 per confirmed across the portfolio at the end, ₹144 mid-campaign. Money from anything we stop goes to bets 1 and 2; every call becomes a task with an owner and a date.",
    { x: X, y: 4.62, w: W, h: 0.25, fontSize: 10, color: C.text2 });

  const bt = D.backtest, cw = 3.85, gap = 0.29;
  const c1 = X, c2 = X + cw + gap, c3 = X + 2 * (cw + gap);
  heading(s, "Would this have worked last year? We checked.", c1, 5.05, cw);
  txt(s, [{ text: `On 1 March 2025 paid social looked fine: ${inr(bt.ps_cost_per_confirmed)} per confirmed sign-up against ${inr(bt.portfolio_cost_per_confirmed)} overall. But only ` },
    { text: pct(bt.ps_brochure), options: { highlight: HEX.mark } },
    { text: ` of its sign-ups had opened the brochure, against ${pct(bt.portfolio_brochure)} elsewhere. In the end ${pct(K.C02.show)} came, at ` },
    { text: `${inr(K.C02.cpv)} an attendee`, options: { highlight: HEX.mark } },
    { text: `, and paid social and creators spent another ${lakh(bt.spent_after)} after that date.` }],
    { x: c1, y: 5.36, w: cw, h: 1.55, fontSize: 11.5 });
  txt(s, "The same rule also flagged two good channels early, so a person reviews every flag.", { x: c1, y: 6.6, w: cw, h: 0.25, fontSize: 9.5, color: C.text2 });

  const bullets = (arr, x, y) => txt(s, arr.map((t, i) => ({ text: t, options: { bullet: { code: "2013", indent: 14 }, breakLine: i < arr.length - 1, paraSpaceAfter: 3 } })),
    { x, y, w: cw, h: 1.65, fontSize: 11.5 });
  heading(s, "Where the Growth Center comes in", c2, 5.05, cw);
  bullets(["Every number is as of a chosen day, against the target that applied then.",
    "These thresholds live on the Decisions page; a flag becomes a task with an owner in one click.",
    "The simulator prices a budget move before we make it.",
    "New spend or sign-ups update every chart straight away."], c2, 5.36);
  heading(s, "And the AI copilot", c3, 5.05, cw);
  bullets(["Answers from live data through tools and a calculator: “what changed since Monday, and why?”",
    "Separates what the data shows from what we assumed.",
    "Drafts the task or budget change; nothing is saved until someone confirms.",
    "Says plainly when the data can't answer (age, college, cause and effect)."], c3, 5.36);
  s.addNotes("Leading indicators 4-10 weeks out. Back-test: brochure-share rule flagged Paid Social on 1 Mar 2025 while cost per confirmed looked normal. " +
    "Weekly rhythm: Monday alerts → copilot → simulate → assign; Thursday experiment read-outs; T−8 weeks go/no-go on stretch budget.");
}

(async () => {
  await pres.writeFile({ fileName: OUT });
  const applyPath = process.argv[2];
  if (applyPath) {
    const { applyTheme } = require(applyPath);
    await applyTheme(OUT, THEME);
  }
  console.log("wrote " + OUT);
})();
