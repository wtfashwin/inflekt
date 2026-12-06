// Mirror of pipeline/metrics.py (derive). tests/test_parity.py checks both give identical metrics.
import { num } from "./rules.js";

export const QUARTERS = ["q0", "q1", "q4", "q5"];
export const EVIDENCE_FIELDS = ["ev_capacity", "ev_customer", "ev_orders", "ev_utilisation", "ev_guidance"];
export const FIELDS = [
  ...QUARTERS.map((q) => `revenue_${q}`),
  ...QUARTERS.map((q) => `ebitda_${q}`),
  ...QUARTERS.map((q) => `ebitda_margin_${q}`),
  ...QUARTERS.map((q) => `pat_${q}`),
  "other_income_q0", "other_income_q4",
  "depreciation_q0", "depreciation_q4",
  "interest_q0", "interest_q4",
  "exceptional_q0", "exceptional_q4",
  "pbt_q0", "pbt_q4",
  "tax_q0",
  "gross_profit_q0", "gross_profit_q4",
  "rev_yoy_q0", "rev_yoy_q1", "ebitda_yoy_q0", "pat_yoy_q0", "core_pbt_yoy_q0",
  "dep_yoy_q0", "interest_yoy_q0",
  "debt", "debt_prev", "cash", "cash_prev", "net_debt", "net_debt_prev",
  "fcf_latest_fy", "capex_latest_fy", "depreciation_latest_fy",
  "cwip", "cwip_prev", "roce", "roce_prev",
  ...EVIDENCE_FIELDS,
];

const growth = (now, before) => (now === null || before === null || before <= 0 ? null : (now / before - 1) * 100);
const share = (part, whole) => (part === null || whole === null || whole <= 0 ? null : (part / whole) * 100);
const first = (...values) => values.find((v) => v !== null && v !== undefined) ?? null;
const both = (a, b) => a !== null && b !== null;

function beats(now, before, ownGrowth, revGrowth) {
  if (before !== null && before <= 0 && now !== null) return now > 0 ? 1 : 0;
  if (ownGrowth === null || revGrowth === null) return null;
  return ownGrowth > revGrowth ? 1 : 0;
}

// Python's round(x, 2). toFixed rounds the exact binary value like Python does, but sends
// exact ties up; Python sends them to the even digit. Exact ties at 2 decimals are only
// x = odd/8 (e.g. 0.125), where x*8 and x*100 are exact.
function round2(x) {
  const eighths = x * 8;
  if (Number.isInteger(eighths) && Math.abs(eighths) % 2 === 1) {
    const f = Math.floor(x * 100);
    return (f % 2 === 0 ? f : f + 1) / 100;
  }
  return Number(x.toFixed(2));
}

export function derive(raw) {
  const g = {};
  for (const key of FIELDS) g[key] = num(raw[key]);

  const rev = {};
  for (const q of QUARTERS) rev[q] = g[`revenue_${q}`];
  const revYoyQ0 = first(g.rev_yoy_q0, growth(rev.q0, rev.q4));
  const revYoyQ1 = first(g.rev_yoy_q1, growth(rev.q1, rev.q5));
  if (rev.q4 === null && rev.q0 !== null && revYoyQ0 !== null && revYoyQ0 > -100) rev.q4 = rev.q0 / (1 + revYoyQ0 / 100);
  if (rev.q5 === null && rev.q1 !== null && revYoyQ1 !== null && revYoyQ1 > -100) rev.q5 = rev.q1 / (1 + revYoyQ1 / 100);

  const margin = {};
  const ebitda = {};
  for (const q of QUARTERS) {
    const given = g[`ebitda_${q}`];
    margin[q] = first(g[`ebitda_margin_${q}`], given !== null ? share(given, rev[q]) : null);
    ebitda[q] = first(given, margin[q] !== null && rev[q] !== null ? (margin[q] * rev[q]) / 100 : null);
  }
  const marginChange = (a, b) => (both(margin[a], margin[b]) ? (margin[a] - margin[b]) * 100 : null);

  let ebitdaYoy = first(g.ebitda_yoy_q0, growth(ebitda.q0, ebitda.q4));
  if (ebitdaYoy === null && revYoyQ0 !== null && margin.q0 !== null && margin.q4 !== null && margin.q4 > 0) {
    ebitdaYoy = ((1 + revYoyQ0 / 100) * (margin.q0 / margin.q4) - 1) * 100;
  }

  const pat = {};
  for (const q of QUARTERS) pat[q] = g[`pat_${q}`];
  const patYoy = first(g.pat_yoy_q0, growth(pat.q0, pat.q4));

  const core = (q) => {
    const pbt = g[`pbt_${q}`];
    const other = g[`other_income_${q}`];
    if (pbt === null || other === null) return null;
    return pbt - other - (g[`exceptional_${q}`] || 0);
  };
  const coreQ0 = core("q0");
  const coreQ4 = core("q4");
  const coreYoy = first(g.core_pbt_yoy_q0, growth(coreQ0, coreQ4));

  const depYoy = first(g.dep_yoy_q0, growth(g.depreciation_q0, g.depreciation_q4));
  const interestYoy = first(g.interest_yoy_q0, growth(g.interest_q0, g.interest_q4));
  const ebitQ0 = both(ebitda.q0, g.depreciation_q0) ? ebitda.q0 - g.depreciation_q0 : null;
  const ebitQ4 = both(ebitda.q4, g.depreciation_q4) ? ebitda.q4 - g.depreciation_q4 : null;
  const ebitYoy = growth(ebitQ0, ebitQ4);

  const netDebt = first(g.net_debt, both(g.debt, g.cash) ? g.debt - g.cash : null);
  const netDebtPrev = first(g.net_debt_prev, both(g.debt_prev, g.cash_prev) ? g.debt_prev - g.cash_prev : null);
  let netDebtFalling = null;
  if (both(netDebt, netDebtPrev)) netDebtFalling = netDebt < netDebtPrev ? 1 : 0;
  else if (both(g.debt, g.debt_prev)) netDebtFalling = g.debt < g.debt_prev ? 1 : 0;

  const capex = g.capex_latest_fy;
  const depFy = g.depreciation_latest_fy;
  let gmChg = null;
  if ([g.gross_profit_q0, g.gross_profit_q4, rev.q0, rev.q4].every((v) => v !== null) && rev.q0 > 0 && rev.q4 > 0) {
    gmChg = (g.gross_profit_q0 / rev.q0 - g.gross_profit_q4 / rev.q4) * 10000;
  }
  const pbt0 = g.pbt_q0;
  const ex0 = g.exceptional_q0;

  const out = {
    revenue_q0: rev.q0,
    ebitda_q0: ebitda.q0,
    rev_yoy_q0: revYoyQ0,
    rev_yoy_q1: revYoyQ1,
    rev_accel_pp: both(revYoyQ0, revYoyQ1) ? revYoyQ0 - revYoyQ1 : null,
    ebitda_margin_q0: margin.q0,
    ebitda_margin_q4: margin.q4,
    margin_chg_bps_q0: marginChange("q0", "q4"),
    margin_chg_bps_q1: marginChange("q1", "q5"),
    ebitda_yoy_q0: ebitdaYoy,
    pat_q0: pat.q0,
    pat_q4: pat.q4,
    pat_yoy_q0: patYoy,
    pat_margin_q4: pat.q4 !== null ? share(pat.q4, rev.q4) : null,
    pat_beats_rev: beats(pat.q0, pat.q4, patYoy, revYoyQ0),
    core_beats_rev: beats(coreQ0, coreQ4, coreYoy, revYoyQ0),
    accel_order: [patYoy, ebitdaYoy, revYoyQ0].every((v) => v !== null) ? (patYoy > ebitdaYoy && ebitdaYoy > revYoyQ0 ? 1 : 0) : null,
    dep_yoy_q0: depYoy,
    interest_yoy_q0: interestYoy,
    turnover_gap_pp: both(revYoyQ0, depYoy) ? revYoyQ0 - depYoy : null,
    roce_gap_pp: both(ebitYoy, depYoy) ? ebitYoy - depYoy : null,
    roce_chg: both(g.roce, g.roce_prev) ? g.roce - g.roce_prev : null,
    capex_to_dep: capex !== null && depFy !== null && depFy > 0 ? Math.abs(capex) / depFy : null,
    cwip_yoy: growth(g.cwip, g.cwip_prev),
    fcf_latest_fy: g.fcf_latest_fy,
    fcf_positive: g.fcf_latest_fy === null ? null : g.fcf_latest_fy > 0 ? 1 : 0,
    net_debt: netDebt,
    net_debt_prev: netDebtPrev,
    net_debt_falling: netDebtFalling,
    other_income_share: share(g.other_income_q0, pbt0),
    other_income_rev_pct: share(g.other_income_q0, rev.q0),
    exceptional_share: ex0 !== null && pbt0 !== null && pbt0 !== 0 ? (Math.abs(ex0) / Math.abs(pbt0)) * 100 : null,
    tax_rate_q0: share(g.tax_q0, pbt0),
    gross_margin_chg_bps: gmChg,
  };
  for (const key of EVIDENCE_FIELDS) out[key] = g[key];
  for (const key of Object.keys(out)) out[key] = out[key] === null ? null : round2(Number(out[key]));
  return out;
}
