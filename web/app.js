import { defaultParams, evalNode, evaluate } from "./rules.js";
import { derive } from "./metrics.js";

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const ESC = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (ch) => ESC[ch]);
const KEYS = { evidence: "jcurve.evidence.v1", mine: "jcurve.mine.v1" };
const OP_WORD = { ">=": "at least", ">": "above", "<=": "at most", "<": "below", "==": "", "!=": "not" };
const SIGNED = /(_yoy|_chg|_gap|accel|^ret_|pct_from)/;
const RULE_PRICE_FIELDS = ["industry_rs_pct", "above_sma200", "rs_6m_pct", "ret_1y_pct"];

const MAIN_FIELDS = [
  { key: "rev_yoy_q0", label: "Sales growth vs same quarter last year", unit: "%", example: "23", tip: "This quarter's sales (revenue) compared with the same quarter a year ago. Usually in the first lines of the results press release." },
  { key: "ebitda_margin_q0", label: "Operating margin this quarter", unit: "%", example: "8.1", tip: "EBITDA divided by sales. Often written as 'EBITDA margin'." },
  { key: "ebitda_margin_q4", label: "Operating margin same quarter last year", unit: "%", example: "7.3", tip: "The same margin for the same quarter one year earlier." },
  { key: "pat_q0", label: "Net profit this quarter", unit: "₹ cr", example: "70.6", tip: "Profit after tax (PAT) as reported." },
  { key: "pat_q4", label: "Net profit same quarter last year", unit: "₹ cr", example: "-9.5", tip: "Use a minus sign for a loss." },
];
const MORE_FIELDS = [
  { key: "revenue_q0", label: "Sales this quarter", unit: "₹ cr", example: "1241", tip: "Needed for step 1 and the other-income warning." },
  { key: "rev_yoy_q1", label: "Sales growth in the quarter before", unit: "%", example: "18", tip: "Shows whether sales growth is speeding up." },
  { key: "other_income_q0", label: "Other income this quarter", unit: "₹ cr", example: "12", tip: "Income not from the core business (interest, investments). Large amounts trigger a warning." },
  { key: "dep_yoy_q0", label: "Depreciation growth vs last year", unit: "%", example: "20", tip: "Rising depreciation usually means new plants or machines have started." },
  { key: "interest_yoy_q0", label: "Interest cost change vs last year", unit: "%", example: "-15", tip: "Falling interest cost usually means debt is being repaid." },
  { key: "fcf_latest_fy", label: "Free cash flow, last full year", unit: "₹ cr", example: "-292", tip: "Cash from operations minus capital spending. Minus if negative." },
  { key: "net_debt", label: "Net debt now", unit: "₹ cr", example: "1638", tip: "Borrowings minus cash." },
  { key: "net_debt_prev", label: "Net debt a year ago", unit: "₹ cr", example: "1399", tip: "Same measure one year earlier." },
];
const EVIDENCE = [
  { key: "ev_capacity", label: "New plant, product or capacity", tip: "A new plant, product line or capacity is being built or has just started." },
  { key: "ev_customer", label: "New customers or approvals", tip: "Customer qualification, approvals or supply agreements announced." },
  { key: "ev_orders", label: "Strong order book", tip: "Order book or backlog gives visibility of future sales." },
  { key: "ev_utilisation", label: "Plants running fuller", tip: "Management says capacity use is rising." },
  { key: "ev_guidance", label: "Better guidance", tip: "Management raised guidance, or analysts raised estimates." },
];
const METHOD = {
  auto: ["measured", "Read straight from the reported numbers."],
  proxy: ["estimated", "Worked out indirectly, e.g. new capacity from rising depreciation. A hint, not a fact."],
  manual: ["you decide", "Needs human judgement. Set it under 'What you know'."],
};
const STATUS_TIPS = {
  "Inflection under way": "Profits are already growing faster than sales (step 5).",
  "Cash phase": "Profits are turning into cash and debt is falling (step 6).",
  "Close, one test left": "Only one check for the next step is not met, and it is within reach.",
  "Possible, not yet proven": "Sales are growing, but the checks for the next step are not met yet.",
  "Ahead, but not near": "Money is being invested, but customers or sales growth have not shown up yet.",
  "Not enough data": "There are not enough numbers to place this company on any step.",
};
const TIPS = {
  status: "What the step means in plain words.",
  checklist: "The 9-sign J-curve checklist. Each sign present scores 1. Signs without data score 0. 0–3 Story, 4–6 Emerging, 7–8 Strong, 9 Exceptional.",
  price: "Does the market notice? 'Market noticing' = share price above its 200-day average and stronger than 60% of stocks over 6 months. 'Already up a lot' = up 100% or more in a year.",
  warnings: "Signs that a profit jump may not be real business growth.",
  best: "Step 4 or 5, no warnings, and the share price has not already doubled in a year.",
  prices: "Official NSE daily files (bhavcopy) from NSE's public archive. Adjusted for stock splits; very small bonus issues may be missed.",
  pts: "pts = percentage points. A margin moving from 7.3% to 8.1% is +0.8 pts.",
};

const state = {
  data: null,
  model: null,
  universe: new Map(),
  defaults: {},
  params: {},
  evidence: load(KEYS.evidence),
  mine: load(KEYS.mine),
  filters: { q: "", stage: "all" },
  tab: "companies",
  selected: null,
  drawerStage: 0,
  companies: [],
  form: { symbol: null, raw: {} },
};

function load(key) {
  try {
    return JSON.parse(localStorage.getItem(key)) || {};
  } catch {
    return {};
  }
}
const save = (key, value) => localStorage.setItem(key, JSON.stringify(value));
const tip = (text) => `<button type="button" class="tip" data-tip="${esc(text)}" aria-label="${esc(text)}">i</button>`;

// ---------- formatting ----------

const nf = (value, digits = 1) =>
  Number(value).toLocaleString("en-IN", { maximumFractionDigits: digits, minimumFractionDigits: digits });

function fmtValue(value, unit, signed) {
  if (value === null || value === undefined || Number.isNaN(value)) return "no data";
  const sign = signed && value > 0 ? "+" : "";
  switch (unit) {
    case "₹ cr": return `₹${nf(value, Math.abs(value) >= 100 ? 0 : 1)} cr`;
    case "%": return `${sign}${nf(value, 1)}%`;
    case "bps": return `${sign}${nf(value / 100, 2)} pts`;
    case "pp": return `${sign}${nf(value, 1)} pts`;
    case "x": return `${nf(value, 1)}x`;
    case "pctile": return `top ${Math.max(1, Math.round(100 - value))}%`;
    case "flag": return value >= 1 ? "yes" : "no";
    default: return nf(value, 2);
  }
}
const metricUnit = (m) => state.model.metrics[m]?.unit || "";
const metricLabel = (m) => state.model.metrics[m]?.label || m;
const fmtMetric = (m, v) => fmtValue(v, metricUnit(m), SIGNED.test(m));
const fmtDate = (iso) =>
  iso ? new Date(`${iso.slice(0, 10)}T00:00:00`).toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" }) : "";
const stageSpec = (id) => state.model.stages[id - 1];
const bandTone = (label) => state.model.bands.find((b) => b.label === label)?.tone || "grey";

function periodLabel(period) {
  const m = /^Q([1-4])\s*FY\s*(\d{2})$/i.exec(period || "");
  if (!m) return period || "";
  const q = Number(m[1]);
  const fyEnd = 2000 + Number(m[2]);
  return `Q${q} FY${m[2]} (${["Apr–Jun", "Jul–Sep", "Oct–Dec", "Jan–Mar"][q - 1]} ${q === 4 ? fyEnd : fyEnd - 1})`;
}

function icon(ok) {
  if (ok === true) return '<span class="i ok" aria-label="yes">✓</span>';
  if (ok === false) return '<span class="i bad" aria-label="no">✗</span>';
  return '<span class="i unk" aria-label="no data">?</span>';
}

// ---------- rule text ----------

function targetText(node) {
  const unit = metricUnit(node.metric);
  if (node.rhs_kind === "metric") return metricLabel(node.rhs);
  if (unit === "pctile") return `top ${Math.max(1, Math.round(100 - node.target))}% or better`;
  return `${OP_WORD[node.op]} ${fmtValue(node.target, unit, SIGNED.test(node.metric))}`;
}

function ruleLine(node) {
  const unit = metricUnit(node.metric);
  const label = esc(metricLabel(node.metric));
  if (unit === "flag") return `${label}: <b>${node.value === null ? "not known" : node.value >= 1 ? "yes" : "no"}</b>`;
  const near =
    node.ok === false && node.near
      ? ` <span class="pill tone-amber">${esc(fmtValue(Math.abs(node.target - node.value), unit, false))} short</span>`
      : "";
  return `${label}: <b>${esc(fmtMetric(node.metric, node.value))}</b> <span class="muted">· needs ${esc(targetText(node))}</span>${near}`;
}

function specLine(node) {
  const label = esc(metricLabel(node.metric));
  return metricUnit(node.metric) === "flag" ? label : `${label}: <b>${esc(targetText(node))}</b>`;
}

function treeHtml(node, withValues, depth = 0) {
  if (node.kind === "rule") return withValues ? `<li>${icon(node.ok)}<span>${ruleLine(node)}</span></li>` : `<li>${specLine(node)}</li>`;
  const head = node.kind === "any" ? "Any one of these" : "All of these";
  const inner = node.children.map((child) => treeHtml(child, withValues, depth + 1)).join("");
  const label = node.children.length > 1 ? `<div class="grp">${head}</div>` : "";
  if (!withValues) return depth === 0 ? `${label}<ul>${inner}</ul>` : `<li>${head}:<ul>${inner}</ul></li>`;
  if (depth === 0) return `${label}<ul class="checks">${inner}</ul>`;
  return `<li>${icon(node.ok)}<span><span class="muted">${head}:</span><ul class="checks">${inner}</ul></span></li>`;
}

const leaves = (node) => (node.kind === "rule" ? [node] : node.children.flatMap(leaves));

function phrase(node) {
  const label = metricLabel(node.metric).toLowerCase();
  if (metricUnit(node.metric) === "flag") return `${label}: ${node.value === null ? "not known" : node.value >= 1 ? "yes" : "no"}`;
  return `${label} is ${fmtMetric(node.metric, node.value)} (needs ${targetText(node)})`;
}

function summaryLine(name, result) {
  const who = esc(name);
  if (result.stage === 0) return `${who}: not enough numbers to place it on any step yet.`;
  const text = `${who} is on <b>step ${result.stage} of 6: ${esc(stageSpec(result.stage).short.toLowerCase())}</b>.`;
  if (!result.next_stage) return `${text} It has completed the cycle.`;
  const next = result.stages[result.next_stage - 1];
  const nextName = esc(stageSpec(next.id).short.toLowerCase());
  const nodes = leaves(next.test);
  const near = nodes.find((n) => n.ok === false && n.near);
  const failing = nodes.filter((n) => n.ok === false);
  if (result.close && near) {
    const gap = fmtValue(Math.abs(near.target - near.value), metricUnit(near.metric), false);
    return `${text} For step ${next.id} (${nextName}), ${esc(phrase(near))}: ${esc(gap)} short.`;
  }
  if (!failing.length) return `${text} Step ${next.id} (${nextName}) needs numbers that are missing.`;
  return `${text} Not yet step ${next.id} (${nextName}): ${esc(phrase(failing[0]))}.`;
}

// ---------- companies ----------

function expectedFor(symbol) {
  const v = state.data.validation.find((x) => x.symbol === symbol);
  return v && v.expected_stage !== null ? { stage: v.expected_stage, source: v.source } : null;
}

function userCompany(symbol, entry) {
  const u = state.universe.get(symbol) || {};
  const metrics = derive(entry.raw);
  for (const key of RULE_PRICE_FIELDS) metrics[key] = u[key] ?? null;
  return {
    symbol, name: u.name || symbol, sector: u.sector || null, indices: [], user: true, raw: entry.raw, saved: entry.saved,
    source: `Numbers you typed on ${fmtDate(entry.saved)}`, note: "", metrics, price: u, expected: expectedFor(symbol),
  };
}

function buildCompanies() {
  const list = state.data.companies
    .filter((c) => !state.mine[c.symbol])
    .map((c) => ({ ...c, metrics: { ...c.metrics, ...(state.evidence[c.symbol] || {}) } }));
  for (const [symbol, entry] of Object.entries(state.mine)) list.push(userCompany(symbol, entry));
  for (const c of list) c.result = evaluate(state.model, c.metrics, state.params);
  state.companies = list;
}

const findCompany = (symbol) => state.companies.find((c) => c.symbol === symbol);

// ---------- stage track ----------

function trackHtml(stage, big = false, id = "") {
  const dots = [1, 2, 3, 4, 5, 6].map((i) => `<span class="dot ${i < stage ? "done" : i === stage ? "current" : ""}"></span>`).join("");
  return `<div class="track ${big ? "big" : ""}" ${id ? `id="${id}"` : ""} style="--stage:${Math.max(stage, 1)}" aria-label="Step ${stage} of 6"><span class="line"></span><span class="fill"></span>${dots}</div>`;
}

function setTrack(el, stage) {
  if (!el) return;
  el.style.setProperty("--stage", Math.max(stage, 1));
  el.setAttribute("aria-label", `Step ${stage} of 6`);
  $$(".dot", el).forEach((dot, i) => {
    dot.classList.toggle("done", i + 1 < stage);
    dot.classList.toggle("current", i + 1 === stage);
  });
}

function animateTrack(el, from, to) {
  setTrack(el, from);
  requestAnimationFrame(() => requestAnimationFrame(() => setTrack(el, to)));
}

// ---------- companies tab ----------

function flagText(result) {
  return result.flagged.map((id) => state.model.flags.find((f) => f.id === id)).map((f) => `${f.label}: ${f.why}`).join(" ");
}

function renderTruth() {
  const meta = state.data.meta;
  const report = state.companies.filter((c) => !c.user).length;
  const mine = state.companies.length - report;
  $("#truth").innerHTML = `
    <span class="t ok" data-tip="${esc(TIPS.prices)}">✓ <b>Share prices:</b> real NSE data, ${esc(fmtDate(meta.prices_as_of))}</span>
    <span class="t warn" data-tip="Typed in by hand from the inflection report PDF you shared. Not yet checked against company filings.">! <b>Results:</b> ${report} companies from a report, not yet checked</span>
    ${mine ? `<span class="t mine" data-tip="Numbers you typed in 'Check a company'. Stored only in this browser.">✎ <b>${mine}</b> with your numbers</span>` : ""}
    <button type="button" class="link" data-goto="how" data-acc="acc-real">What's real? →</button>`;
}

function renderStageFilter() {
  const counts = new Map();
  let sweet = 0;
  for (const c of state.companies) {
    counts.set(c.result.stage, (counts.get(c.result.stage) || 0) + 1);
    if (c.result.sweet_spot) sweet += 1;
  }
  const options = [["all", "All", `All companies (${state.companies.length})`]];
  for (const s of state.model.stages) options.push([String(s.id), String(s.id), `Step ${s.id}: ${s.short} (${counts.get(s.id) || 0})`]);
  options.push(["sweet", "Best spot", `${TIPS.best} (${sweet})`]);
  $("#stage-filter").innerHTML = options
    .map(([v, label, t]) => `<button type="button" data-stage="${v}" aria-pressed="${state.filters.stage === v}" data-tip="${esc(t)}">${esc(label)}</button>`)
    .join("");
}

function renderList() {
  $("#list-head").innerHTML = `<div>Company</div>
    <div class="steps-head">${state.model.stages.map((s) => `<div data-tip="${esc(`Step ${s.id} · ${s.name}. ${s.plain}`)}">${esc(s.short)}</div>`).join("")}</div>
    <div>What it means ${tip(TIPS.status)}</div><div></div>`;
  const q = state.filters.q.trim().toLowerCase();
  const stage = state.filters.stage;
  const list = state.companies
    .filter((c) => !q || `${c.name} ${c.symbol}`.toLowerCase().includes(q))
    .filter((c) => (stage === "all" ? true : stage === "sweet" ? c.result.sweet_spot : c.result.stage === Number(stage)))
    .sort((a, b) => b.result.stage - a.result.stage || b.result.score - a.result.score || a.name.localeCompare(b.name));
  $("#rows").innerHTML = list
    .map((c, i) => {
      const r = c.result;
      const flag = r.flagged.length ? `<span class="flag" data-tip="${esc(flagText(r))}">⚑</span>` : "";
      const src = c.user
        ? `<span class="src yours" data-tip="${esc(c.source)}">your numbers</span>`
        : `<span class="src" data-tip="${esc(c.source)}">from report</span>`;
      return `<div class="row ${state.selected === c.symbol ? "selected" : ""}" role="button" tabindex="0" data-symbol="${esc(c.symbol)}" style="--i:${Math.min(i, 12)}">
        <div><div class="co-name">${esc(c.name)} ${flag}</div><div class="co-sub">${esc(c.symbol)}${c.sector ? ` · ${esc(c.sector)}` : ""} ${src}</div></div>
        ${trackHtml(r.stage)}
        <div><span class="pill tone-${r.tone}" data-tip="${esc(STATUS_TIPS[r.status] || "")}">${esc(r.status)}</span></div>
        <span class="chev" aria-hidden="true">›</span>
      </div>`;
    })
    .join("");
  $("#empty").hidden = list.length > 0;
}

function markSelected() {
  $$("#rows .row").forEach((row) => row.classList.toggle("selected", row.dataset.symbol === state.selected));
}

// ---------- drawer ----------

function priceState(result) {
  if (result.price.extended === true) return ["Already up a lot", "amber"];
  if (result.price.confirmed === true) return ["Market noticing", "green"];
  if (result.price.confirmed === false) return ["Not yet", "grey"];
  return ["Too new to tell", "grey"];
}

function drawerHtml(c) {
  const r = c.result;
  const model = state.model;
  const price = c.price || {};
  const current = r.stage ? r.stages[r.stage - 1] : null;
  const next = r.next_stage ? r.stages[r.next_stage - 1] : null;
  const [pLabel, pTone] = priceState(r);
  const src = c.user ? `<span class="src yours">your numbers</span>` : `<span class="src">from report, not yet checked</span>`;

  const needs = next
    ? `<section><h4>Needs for step ${next.id}: ${esc(stageSpec(next.id).short.toLowerCase())} ${tip(stageSpec(next.id).plain)}</h4>${treeHtml(next.test, true)}
        <div class="callout"><b>Watch for:</b> ${esc(stageSpec(next.id).watch)}</div></section>`
    : '<section><div class="callout">All six steps done. A new round of investment would start again at step 2.</div></section>';

  const why = current
    ? `<details class="more" data-key="why"><summary>Why it is on step ${current.id}</summary>${treeHtml(current.test, true)}${
        current.support.length ? `<div class="grp" style="margin-top:8px">Extra checks (not required)</div><ul class="checks">${current.support.map((s) => treeHtml(s, true, 1)).join("")}</ul>` : ""
      }</details>`
    : "";

  const unknown = r.items.filter((i) => i.ok === null).length;
  const checklist = `<details class="more" data-key="checklist"><summary>Checklist: ${r.score} of 9 · <span class="t-${bandTone(r.band)}">${esc(r.band)}</span></summary>
    ${unknown ? `<p class="muted small">${unknown} signs have no data. They count as 0, not as a pass.</p>` : ""}
    <ul class="checks">${model.scorecard.map((item, i) => `<li>${icon(r.items[i].ok)}<span>${esc(item.label)} <span class="method ${item.method}" data-tip="${esc(METHOD[item.method][1])}">${METHOD[item.method][0]}</span><span class="why">${esc(item.how)}</span></span></li>`).join("")}</ul></details>`;

  const warnings = `<details class="more" data-key="warnings"><summary>Warnings: ${r.flagged.length ? `<span class="bad">${r.flagged.length} found</span>` : "none found"}</summary>
    <ul class="checks">${model.flags.map((f, i) => {
      const ok = r.flags[i].ok;
      if (ok === true) return `<li><span class="i bad">⚑</span><span><b>${esc(f.label)}</b><span class="why">${esc(f.why)}</span></span></li>`;
      return `<li>${ok === false ? '<span class="i ok">✓</span>' : '<span class="i unk">?</span>'}<span>${esc(f.label)}: ${ok === false ? "not found" : "no data to check"}</span></li>`;
    }).join("")}</ul><p class="muted small">Also check by hand: ${esc(model.manual_checks.join(" · "))}.</p></details>`;

  const kv = (label, value) => `<span>${esc(label)}</span><span>${esc(value)}</span>`;
  const priceBlock = `<details class="more" data-key="price"><summary>Share price: <span class="t-${pTone}">${esc(pLabel)}</span> ${tip(TIPS.price)}</summary>
    <div class="kv">
      ${kv("Last price", price.close != null ? `₹${nf(price.close, 2)}` : "no data")}
      ${kv("200-day average", price.sma200 != null ? `₹${nf(price.sma200, 2)} (price ${price.above_sma200 ? "above" : "below"})` : "no data")}
      ${kv("Change, 1 year", fmtValue(price.ret_1y_pct, "%", true))}
      ${kv("Change, 6 months", fmtValue(price.ret_6m_pct, "%", true))}
      ${kv("Below 1-year high by", fmtValue(price.pct_from_52w_high, "%", true))}
      ${kv("Strength vs all stocks, 6 months", fmtValue(price.rs_6m_pct, "pctile"))}
      ${kv("Delivery %, 20 vs 60 days", price.deliv_20d != null ? `${nf(price.deliv_20d, 1)}% vs ${nf(price.deliv_60d, 1)}%` : "no data")}
    </div><p class="muted small">Real NSE prices up to ${esc(fmtDate(state.data.meta.prices_as_of))}.</p></details>`;

  const exp = c.expected;
  const source = `<details class="more" data-key="source"><summary>Where the numbers come from</summary>
    <p>${src}</p><p class="muted small">${esc(c.source || "")}${c.period ? ` · ${esc(periodLabel(c.period))}` : ""}</p>
    ${c.note ? `<p class="note">${esc(c.note)}</p>` : ""}
    ${exp ? `<p class="muted small">The report puts it on step ${exp.stage}; the app says ${r.stage}.${c.user ? "" : " Not an independent check: the numbers came from the same report."}</p>` : ""}
    <p class="muted small">${esc(TIPS.pts)}</p></details>`;

  const evidence = c.user
    ? ""
    : `<details class="more" data-key="evidence"><summary>Add what you know</summary>
      <p class="muted small">Saved only in this browser. The step updates instantly.</p>
      <div class="evidence">${EVIDENCE.map((e) => {
        const own = state.evidence[c.symbol]?.[e.key];
        const value = own !== undefined ? own : c.metrics[e.key];
        return `<span>${esc(e.label)}${own !== undefined ? ' <span class="src yours">you</span>' : ""}</span>${evidenceSeg(e.key, value, "d-ev")}`;
      }).join("")}</div></details>`;

  const actions = c.user
    ? `<div class="actions"><button type="button" class="primary" data-edit="${esc(c.symbol)}">Edit numbers</button><button type="button" class="ghost danger" data-delete="${esc(c.symbol)}">Delete</button></div>`
    : `<div class="actions"><button type="button" class="ghost" data-edit-new="${esc(c.symbol)}">Check with your own numbers</button></div>`;

  return `
    <div class="d-head">
      <div><h2>${esc(c.name)}</h2><div class="co-sub">${esc(c.symbol)}${c.sector ? ` · ${esc(c.sector)}` : ""}</div></div>
      <button type="button" class="close" data-close>Close</button>
    </div>
    <div class="live-step"><span class="n">Step ${r.stage} of 6</span><span class="pill tone-${r.tone}" data-tip="${esc(STATUS_TIPS[r.status] || "")}">${esc(r.status)}</span></div>
    ${trackHtml(r.stage, true)}
    <p class="summary-line">${summaryLine(c.name, r)}</p>
    ${needs}
    <section>${why}${checklist}${warnings}${priceBlock}${source}${evidence}</section>
    ${actions}`;
}

function evidenceSeg(key, value, attr) {
  const pressed = (v) => (v === "1" && value === 1) || (v === "0" && value === 0) || (v === "" && (value === null || value === undefined));
  return `<span class="seg">${[["1", "Yes"], ["0", "No"], ["", "Don't know"]]
    .map(([v, label]) => `<button type="button" data-${attr}="${key}" data-v="${v}" aria-pressed="${pressed(v)}">${label}</button>`)
    .join("")}</span>`;
}

function renderDrawer(fresh = false) {
  const drawer = $("#drawer");
  const c = findCompany(state.selected);
  if (!c) return closeDrawer();
  const open = new Set($$("details[open]", drawer).map((d) => d.dataset.key));
  const from = fresh ? 0 : state.drawerStage;
  drawer.innerHTML = drawerHtml(c);
  $$("details", drawer).forEach((d) => (d.open = open.has(d.dataset.key)));
  animateTrack($(".track", drawer), from, c.result.stage);
  state.drawerStage = c.result.stage;
}

function openDrawer(symbol) {
  state.selected = symbol;
  renderDrawer(true);
  $("#drawer").classList.add("open");
  $("#drawer").setAttribute("aria-hidden", "false");
  $("#backdrop").classList.add("show");
  markSelected();
  writeHash();
}

function closeDrawer() {
  state.selected = null;
  $("#drawer").classList.remove("open");
  $("#drawer").setAttribute("aria-hidden", "true");
  $("#backdrop").classList.remove("show");
  markSelected();
  writeHash();
}

// ---------- check a company ----------

function renderCheckForm() {
  const field = (f) => `<label class="field"><span class="f-label">${esc(f.label)}${tip(f.tip)}</span>
    <span class="f-input"><input data-key="${f.key}" inputmode="decimal" placeholder="e.g. ${esc(f.example)}" aria-label="${esc(f.label)}"><em>${esc(f.unit)}</em></span></label>`;
  $("#fields-main").innerHTML = MAIN_FIELDS.map(field).join("");
  $("#fields-more").innerHTML = MORE_FIELDS.map(field).join("");
  $("#fields-ev").innerHTML = EVIDENCE.map((e) => `<span>${esc(e.label)}${tip(e.tip)}</span>${evidenceSeg(e.key, null, "f-ev")}`).join("");
  $("#universe").innerHTML = [...state.universe.values()].map((u) => `<option value="${esc(u.symbol)} — ${esc(u.name)}"></option>`).join("");
  $("#live").innerHTML = `
    <div class="live-name" id="live-name"></div>
    <div class="live-sub" id="live-sub"></div>
    ${trackHtml(0, true, "live-track")}
    <div class="live-step"><span class="n" id="live-n">Step –</span><span class="pill tone-grey" id="live-status">Waiting</span></div>
    <p class="summary-line" id="live-summary"></p>
    <div class="needs" id="live-needs"></div>
    <div class="live-foot" id="live-foot"></div>`;
}

function resolvePick(text) {
  const t = text.trim();
  if (!t) return null;
  const head = t.split(" — ")[0].trim().toUpperCase();
  if (state.universe.has(head)) return head;
  const lower = t.toLowerCase();
  const hit = [...state.universe.values()].find((u) => u.name.toLowerCase() === lower);
  return hit ? hit.symbol : null;
}

function renderPickInfo() {
  const box = $("#pick-info");
  const sym = state.form.symbol;
  const text = $("#pick").value.trim();
  if (!sym) {
    box.innerHTML = text ? '<span class="muted">Pick a stock from the list (NSE listed equities).</span>' : "";
    return;
  }
  const u = state.universe.get(sym);
  const metrics = Object.fromEntries(RULE_PRICE_FIELDS.map((k) => [k, u[k]]));
  const confirmed = evalNode(state.model.price.confirmed, metrics, state.params, 0).ok;
  const extended = evalNode(state.model.price.extended, metrics, state.params, 0).ok;
  const trend = extended === true ? "already up a lot" : confirmed === true ? "market noticing" : confirmed === false ? "not yet noticed" : "too new to tell";
  const notes = [];
  if (state.mine[sym]) notes.push(`You saved numbers for this company on ${fmtDate(state.mine[sym].saved)}. Editing them.`);
  else if (state.data.companies.some((c) => c.symbol === sym)) notes.push("This company has report numbers. If you save yours, your version is shown instead (in this browser only).");
  box.innerHTML = `<div class="row-lite"><span class="src yours" data-tip="${esc(TIPS.prices)}">real NSE price</span>
      <span>₹${u.close != null ? nf(u.close, 2) : "–"}</span><span>1 year: ${esc(fmtValue(u.ret_1y_pct, "%", true))}</span><span>Share price: ${esc(trend)}</span></div>
    ${notes.map((n) => `<p class="muted small">${esc(n)}</p>`).join("")}`;
}

function updateLive() {
  if (!$("#live-track")) return;
  const sym = state.form.symbol;
  const u = sym ? state.universe.get(sym) : null;
  const raw = state.form.raw;
  const any = Object.keys(raw).length > 0;
  const filled = MAIN_FIELDS.filter((f) => raw[f.key] !== undefined).length;
  const metrics = derive(raw);
  for (const key of RULE_PRICE_FIELDS) metrics[key] = u ? u[key] ?? null : null;
  const r = evaluate(state.model, metrics, state.params);
  const stage = any ? r.stage : 0;

  $("#live-name").textContent = u ? u.name : "Pick a stock";
  $("#live-sub").textContent = u ? `${u.symbol}${u.sector ? ` · ${u.sector}` : ""}` : "Then type numbers from its results";
  setTrack($("#live-track"), stage);
  const n = $("#live-n");
  const label = any ? `Step ${r.stage} of 6` : "Step –";
  if (n.textContent !== label) {
    n.textContent = label;
    n.classList.remove("pulse");
    void n.offsetWidth;
    n.classList.add("pulse");
  }
  const status = $("#live-status");
  status.className = `pill tone-${any ? r.tone : "grey"}`;
  status.textContent = any ? r.status : "Waiting";
  status.dataset.tip = any ? STATUS_TIPS[r.status] || "" : "";
  $("#live-summary").innerHTML = any
    ? summaryLine(u ? u.name : "This company", r)
    : "Type a number on the left. The step updates as you type.";

  let needs = "";
  if (any && r.next_stage) {
    const nodes = leaves(r.stages[r.next_stage - 1].test).filter((x) => x.ok !== true).slice(0, 3);
    needs = `<h4>Needs for step ${r.next_stage}</h4><ul class="checks">${nodes.map((x) => `<li>${icon(x.ok)}<span>${ruleLine(x)}</span></li>`).join("")}</ul>`;
  }
  $("#live-needs").innerHTML = needs;
  const warn = r.flagged.length ? `<span class="bad" data-tip="${esc(flagText(r))}">⚑ ${esc(r.flagged.map((id) => state.model.flags.find((f) => f.id === id).label).join(", "))}</span>` : "<span>No warnings found</span>";
  $("#live-foot").innerHTML = any
    ? `<span data-tip="${esc(TIPS.checklist)}">Checklist ${r.score}/9</span>${warn}<span>${filled} of ${MAIN_FIELDS.length} key numbers filled</span>`
    : `<span>${filled} of ${MAIN_FIELDS.length} key numbers filled</span>`;
  $("#save").disabled = !(sym && any);
}

function fillForm(raw) {
  $$("#check-form input[data-key]").forEach((input) => {
    const v = raw[input.dataset.key];
    input.value = v === undefined ? "" : String(v);
    input.classList.toggle("filled", v !== undefined);
    input.classList.remove("invalid");
  });
  $$("#fields-ev .seg").forEach((seg) => {
    const key = seg.querySelector("button").dataset.fEv;
    const value = raw[key];
    $$("button", seg).forEach((b) => {
      const v = b.dataset.v;
      b.setAttribute("aria-pressed", String((v === "1" && value === 1) || (v === "0" && value === 0) || (v === "" && value === undefined)));
    });
  });
  if (MORE_FIELDS.some((f) => raw[f.key] !== undefined)) $(".more-fields").open = true;
}

function loadForm(symbol, raw) {
  setTab("check");
  const u = state.universe.get(symbol);
  $("#pick").value = u ? `${symbol} — ${u.name}` : symbol;
  state.form = { symbol: u ? symbol : null, raw: { ...raw } };
  fillForm(state.form.raw);
  renderPickInfo();
  updateLive();
  $("#check-form").scrollIntoView({ block: "start" });
}

function clearForm() {
  state.form = { symbol: null, raw: {} };
  $("#pick").value = "";
  fillForm({});
  renderPickInfo();
  updateLive();
}

function renderMine() {
  const entries = Object.keys(state.mine);
  const box = $("#mine");
  box.hidden = entries.length === 0;
  if (!entries.length) return;
  box.innerHTML = `<h3>My companies <span class="muted small">(saved in this browser)</span></h3><div class="mine-list">${entries
    .map((sym) => {
      const c = findCompany(sym);
      return `<span class="mine-item"><b>${esc(c ? c.name : sym)}</b><span class="muted">step ${c ? c.result.stage : "–"}</span>
        <button type="button" data-open="${esc(sym)}">Open</button><button type="button" data-edit="${esc(sym)}">Edit</button><button type="button" data-delete="${esc(sym)}">Delete</button></span>`;
    })
    .join("")}</div>`;
}

function saveForm() {
  const { symbol, raw } = state.form;
  if (!symbol || !Object.keys(raw).length) return;
  state.mine[symbol] = { raw: { ...raw }, saved: new Date().toISOString() };
  save(KEYS.mine, state.mine);
  refresh();
  renderPickInfo();
  const name = state.universe.get(symbol)?.name || symbol;
  toast(`Saved ${name}. It is now in your Companies list.`, { label: "View", fn: () => { setTab("companies"); openDrawer(symbol); } });
}

function deleteMine(symbol) {
  const entry = state.mine[symbol];
  if (!entry) return;
  delete state.mine[symbol];
  save(KEYS.mine, state.mine);
  if (state.selected === symbol) closeDrawer();
  refresh();
  const name = state.universe.get(symbol)?.name || symbol;
  toast(`Removed ${name}.`, { label: "Undo", fn: () => { state.mine[symbol] = entry; save(KEYS.mine, state.mine); refresh(); } });
}

// ---------- how it works ----------

function renderFacts() {
  const meta = state.data.meta;
  const report = state.data.companies.length;
  const waiting = state.data.validation.filter((v) => !state.companies.some((c) => c.symbol === v.symbol)).length;
  const mine = Object.keys(state.mine).length;
  const fact = (mark, cls, html) => `<li><span class="mk ${cls}">${mark}</span><span>${html}</span></li>`;
  $("#facts").innerHTML = [
    fact("✓", "real", `<b>Share prices are real:</b> official NSE daily files for ${meta.priced_universe.toLocaleString("en-IN")} listed stocks, up to ${esc(fmtDate(meta.prices_as_of))}. Adjusted for splits; very small bonus issues may be missed.`),
    fact("!", "partial", `<b>Company results cover only ${report} companies</b>, typed in by hand from the inflection report PDF you shared. Not yet checked against the companies' own filings.`),
    mine ? fact("✎", "yours", `<b>${mine} ${mine === 1 ? "company uses" : "companies use"} numbers you typed.</b> They are stored only in this browser.`) : "",
    fact("○", "none", `<b>${waiting} other companies you named have no results yet</b>, so they get no step. Nothing is guessed. You can add any of them in "Check a company".`),
    fact("!", "partial", "<b>The report's step calls</b> come from that PDF and from a stage chart in a Claude chat screenshot. No named analyst made them."),
    fact("i", "none", "Some checklist signs are <b>estimated</b>, not measured, and are labelled so. Missing numbers show as \"no data\" and never count as a pass."),
  ].join("");
}

function renderCalibration() {
  const rows = state.data.validation.map((v) => {
    const c = findCompany(v.symbol);
    const computed = c ? c.result.stage : null;
    let verdict = "no results yet";
    if (computed !== null && v.expected_stage === null) verdict = `in their scan · app says ${computed}`;
    else if (computed !== null) {
      const d = computed - v.expected_stage;
      verdict = d === 0 ? '<span class="ok">✓ same</span>' : `<span class="bad">differs by ${d > 0 ? "+" : ""}${d}</span>`;
    }
    if (c?.user) verdict += ' <span class="src yours">your numbers</span>';
    return `<tr class="${computed === null ? "nodata" : ""}"><td>${esc(v.name)} <span class="muted">${esc(v.symbol)}</span></td>
      <td class="num">${v.expected_stage ?? "—"}</td><td class="num">${computed ?? "—"}</td><td>${verdict}</td><td class="muted">${esc(v.source)}</td></tr>`;
  });
  $("#calib-caveat").textContent =
    "Honest note: report companies' numbers were typed in from the same report, so a match shows the rules follow the report's reasoning. It is not independent proof. A real test needs numbers from company filings.";
  $("#calib").innerHTML = `<thead><tr><th>Company</th><th class="num">Report says</th><th class="num">App says</th><th>Result</th><th>Where the call comes from</th></tr></thead><tbody>${rows.join("")}</tbody>`;
}

function renderSectors() {
  const min = state.params.sector_rs_min_pct;
  $("#sectors").innerHTML = state.data.sectors
    .map((s) => `<div class="sector ${s.rs_pct >= min ? "" : "weak"}" data-tip="${esc(`${s.members} actively traded stocks; ${nf((s.above_sma200 || 0) * 100, 0)}% above their 200-day average.`)}">
      <span>${esc(s.sector)}</span><span class="bar"><i style="width:${Math.max(4, s.rs_pct)}%"></i></span><span class="val">${esc(fmtValue(s.median_6m, "%", true))}</span></div>`)
    .join("");
}

function renderModel() {
  const model = state.model;
  $("#stages-explain").innerHTML = model.stages
    .map((s) => {
      const test = evalNode(s.test, {}, state.params, 0);
      return `<div class="stage-card"><h4><span>${s.id}</span>${esc(s.short)}</h4><p>${esc(s.plain)}</p>${treeHtml(test, false)}</div>`;
    })
    .join("");
  $("#scorecard-explain").innerHTML = model.scorecard
    .map((i) => `<tr><td>${esc(i.label)}</td><td><span class="method ${i.method}" data-tip="${esc(METHOD[i.method][1])}">${METHOD[i.method][0]}</span></td><td class="muted">${esc(i.how)}</td></tr>`)
    .join("");
  let lo = 0;
  $("#bands").innerHTML = model.bands
    .map((b) => {
      const text = `${lo === b.max ? lo : `${lo}–${b.max}`}: <span class="t-${b.tone}">${esc(b.label)}</span>`;
      lo = b.max + 1;
      return text;
    })
    .join(" · ");
  $("#flags-explain").innerHTML = model.flags.map((f) => `<tr><td>${esc(f.label)}</td><td class="muted">${esc(f.why)}</td></tr>`).join("");
  $("#manual-checks").textContent = `Check by hand: ${model.manual_checks.join(" · ")}.`;
}

function renderParams() {
  $("#params").innerHTML = Object.entries(state.model.params)
    .map(([key, spec]) => `<div class="param ${state.params[key] !== state.defaults[key] ? "changed" : ""}">
      <label for="p-${key}"><span>${esc(spec.label)}</span><b>${esc(fmtValue(state.params[key], spec.unit, false))}</b></label>
      <input id="p-${key}" type="range" data-param="${key}" min="${spec.min}" max="${spec.max}" step="${spec.step}" value="${state.params[key]}"></div>`)
    .join("");
}

// ---------- shell ----------

function setTab(tab) {
  state.tab = tab;
  for (const name of ["companies", "check", "how"]) {
    $(`#tab-${name}`).hidden = name !== tab;
    $(`.tabs [data-tab="${name}"]`).setAttribute("aria-selected", String(name === tab));
  }
  if (tab === "check") updateLive();
  window.scrollTo({ top: 0 });
  writeHash();
}

function refresh() {
  buildCompanies();
  renderTruth();
  renderStageFilter();
  renderList();
  renderFacts();
  renderCalibration();
  renderSectors();
  renderModel();
  renderMine();
  if (state.selected && $("#drawer").classList.contains("open")) renderDrawer();
  updateLive();
}

function readHash() {
  const hash = new URLSearchParams(location.hash.slice(1));
  state.filters = { q: hash.get("q") || "", stage: hash.get("stage") || "all" };
  state.tab = ["check", "how"].includes(hash.get("tab")) ? hash.get("tab") : "companies";
  state.selected = hash.get("co");
  state.params = { ...state.defaults };
  for (const [key, value] of hash) {
    const name = key.startsWith("p.") ? key.slice(2) : null;
    if (name && name in state.defaults && Number.isFinite(Number(value))) state.params[name] = Number(value);
  }
}

function writeHash() {
  const hash = new URLSearchParams();
  if (state.tab !== "companies") hash.set("tab", state.tab);
  if (state.filters.q) hash.set("q", state.filters.q);
  if (state.filters.stage !== "all") hash.set("stage", state.filters.stage);
  if (state.selected) hash.set("co", state.selected);
  for (const [k, v] of Object.entries(state.params)) if (v !== state.defaults[k]) hash.set(`p.${k}`, String(v));
  const text = hash.toString();
  history.replaceState(null, "", text ? `#${text}` : location.pathname + location.search);
}

function toast(message, action) {
  const root = $("#toast-root");
  root.innerHTML = `<div class="toast" role="status"><span>${esc(message)}</span>${action ? `<button type="button">${esc(action.label)}</button>` : ""}</div>`;
  if (action) $("button", root).addEventListener("click", () => { root.innerHTML = ""; action.fn(); });
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => (root.innerHTML = ""), 6000);
}

function setupTooltips() {
  const box = $("#tooltip");
  let anchor = null;
  const show = (el) => {
    const text = el.dataset.tip;
    if (!text) return;
    box.textContent = text;
    box.hidden = false;
    const r = el.getBoundingClientRect();
    const b = box.getBoundingClientRect();
    const left = Math.max(8, Math.min(r.left + r.width / 2 - b.width / 2, window.innerWidth - b.width - 8));
    let top = r.bottom + 8;
    if (top + b.height > window.innerHeight - 8) top = Math.max(8, r.top - b.height - 8);
    box.style.left = `${left}px`;
    box.style.top = `${top}px`;
    anchor = el;
  };
  const hide = () => { box.hidden = true; anchor = null; };
  document.addEventListener("mouseover", (e) => {
    const el = e.target.closest("[data-tip]");
    if (el && el.dataset.tip && el !== anchor) show(el);
    else if (!el && anchor) hide();
  });
  document.addEventListener("focusin", (e) => { const el = e.target.closest(".tip"); if (el) show(el); });
  document.addEventListener("focusout", hide);
  document.addEventListener("click", (e) => {
    const el = e.target.closest(".tip");
    if (!el) return;
    e.preventDefault();
    e.stopPropagation();
    if (anchor === el && !box.hidden) hide(); else show(el);
  }, true);
  window.addEventListener("scroll", hide, { passive: true });
  $("#drawer").addEventListener("scroll", hide, { passive: true });
}

function wire() {
  $(".tabs").addEventListener("click", (e) => { const b = e.target.closest("[data-tab]"); if (b) setTab(b.dataset.tab); });
  document.addEventListener("click", (e) => {
    const go = e.target.closest("[data-goto]");
    if (!go) return;
    setTab(go.dataset.goto);
    if (go.dataset.acc) { const acc = $(`#${go.dataset.acc}`); acc.open = true; acc.scrollIntoView({ behavior: "smooth", block: "start" }); }
  });
  $("#search").value = state.filters.q;
  $("#search").addEventListener("input", (e) => { state.filters.q = e.target.value; renderList(); writeHash(); });
  $("#stage-filter").addEventListener("click", (e) => {
    const b = e.target.closest("[data-stage]");
    if (!b) return;
    state.filters.stage = b.dataset.stage;
    renderStageFilter();
    renderList();
    writeHash();
  });
  $("#rows").addEventListener("click", (e) => { const row = e.target.closest(".row"); if (row && !e.target.closest(".tip")) openDrawer(row.dataset.symbol); });
  $("#rows").addEventListener("keydown", (e) => {
    const row = e.target.closest(".row");
    if (row && e.target === row && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); openDrawer(row.dataset.symbol); }
  });
  $("#backdrop").addEventListener("click", closeDrawer);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && state.selected) closeDrawer(); });

  // Actions shared by the drawer and "My companies".
  document.addEventListener("click", (e) => {
    const t = e.target.closest("[data-close],[data-edit],[data-edit-new],[data-delete],[data-open],[data-d-ev]");
    if (!t) return;
    if (t.matches("[data-close]")) return closeDrawer();
    if (t.dataset.open) { setTab("companies"); return openDrawer(t.dataset.open); }
    if (t.dataset.delete) return deleteMine(t.dataset.delete);
    if (t.dataset.edit) { closeDrawer(); return loadForm(t.dataset.edit, state.mine[t.dataset.edit].raw); }
    if (t.dataset.editNew) { closeDrawer(); return loadForm(t.dataset.editNew, {}); }
    if (t.dataset.dEv) {
      const c = findCompany(state.selected);
      const key = t.dataset.dEv;
      const value = t.dataset.v === "" ? null : Number(t.dataset.v);
      const base = state.data.companies.find((x) => x.symbol === c.symbol)?.metrics[key] ?? null;
      const own = { ...(state.evidence[c.symbol] || {}) };
      if (value === base) delete own[key]; else own[key] = value;
      if (Object.keys(own).length) state.evidence[c.symbol] = own; else delete state.evidence[c.symbol];
      save(KEYS.evidence, state.evidence);
      refresh();
    }
  });

  // Check a company: live as you type.
  const form = $("#check-form");
  form.addEventListener("input", (e) => {
    const input = e.target;
    if (input.id === "pick") {
      const sym = resolvePick(input.value);
      const changed = sym !== state.form.symbol;
      state.form.symbol = sym;
      if (changed && sym && state.mine[sym] && !Object.keys(state.form.raw).length) {
        state.form.raw = { ...state.mine[sym].raw };
        fillForm(state.form.raw);
      }
      renderPickInfo();
      return updateLive();
    }
    const key = input.dataset.key;
    if (!key) return;
    const text = input.value.trim().replace(/,/g, "");
    const n = Number(text);
    if (!text) delete state.form.raw[key];
    else if (Number.isFinite(n)) state.form.raw[key] = n;
    input.classList.toggle("invalid", Boolean(text) && !Number.isFinite(n));
    input.classList.toggle("filled", state.form.raw[key] !== undefined);
    updateLive();
  });
  form.addEventListener("click", (e) => {
    const b = e.target.closest("[data-f-ev]");
    if (!b) return;
    const key = b.dataset.fEv;
    if (b.dataset.v === "") delete state.form.raw[key]; else state.form.raw[key] = Number(b.dataset.v);
    $$("button", b.parentElement).forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
    updateLive();
  });
  form.addEventListener("submit", (e) => { e.preventDefault(); saveForm(); });
  $("#clear").addEventListener("click", clearForm);

  $("#params").addEventListener("input", (e) => {
    const key = e.target.dataset.param;
    if (!key) return;
    state.params[key] = Number(e.target.value);
    refresh();
    const box = e.target.closest(".param");
    box.classList.toggle("changed", state.params[key] !== state.defaults[key]);
    $("b", box).textContent = fmtValue(state.params[key], state.model.params[key].unit, false);
    writeHash();
  });
  $("#reset-params").addEventListener("click", () => { state.params = { ...state.defaults }; renderParams(); refresh(); writeHash(); });

  window.addEventListener("hashchange", () => {
    readHash();
    $("#search").value = state.filters.q;
    renderParams();
    refresh();
    setTab(state.tab);
    if (state.selected) openDrawer(state.selected); else closeDrawer();
  });
}

async function main() {
  const [data, universe] = await Promise.all(
    ["data/jcurve.json", "data/universe.json"].map(async (url) => {
      const res = await fetch(url, { cache: "no-store" });
      if (!res.ok) throw new Error(`${url}: HTTP ${res.status}`);
      return res.json();
    }),
  );
  state.data = data;
  state.model = data.model;
  for (const row of universe.rows) {
    const u = Object.fromEntries(universe.cols.map((col, i) => [col, row[i]]));
    state.universe.set(u.symbol, u);
  }
  state.defaults = defaultParams(state.model);
  readHash();
  $("#meta").innerHTML = `<span class="chip" data-tip="${esc(TIPS.prices)}">Prices ${esc(fmtDate(data.meta.prices_as_of))}</span><span class="chip warn" data-tip="${esc(data.meta.disclaimer)}">Not investment advice</span>`;
  $("#footer").innerHTML = `<p>${esc(data.meta.disclaimer)}</p><p>Model ${esc(data.meta.model_version)} · built ${esc(new Date(data.meta.generated_at).toLocaleString("en-GB"))}</p>`;
  renderCheckForm();
  renderParams();
  setupTooltips();
  wire();
  refresh();
  setTab(state.tab);
  if (state.selected && findCompany(state.selected)) openDrawer(state.selected);
}

main().catch((error) => {
  document.querySelector("main").insertAdjacentHTML("afterbegin", `<p class="card" style="padding:16px">Could not load data: ${esc(error.message)}. Serve the web/ folder over HTTP (see README).</p>`);
});
