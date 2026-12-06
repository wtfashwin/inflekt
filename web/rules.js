// Mirror of pipeline/rules.py. Keep the two in step: tests/rules_parity.mjs compares them.
// Truth values are three-state: true, false, or null (unknown because data is missing).

const RULE_RE = /^\s*([a-z0-9_]+)\s*(>=|<=|==|!=|>|<)\s*(-?\d+(?:\.\d+)?|[a-z0-9_]+)\s*$/;
const NUMBER_RE = /^-?\d+(?:\.\d+)?$/;
const OPS = {
  ">=": (a, b) => a >= b,
  "<=": (a, b) => a <= b,
  ">": (a, b) => a > b,
  "<": (a, b) => a < b,
  "==": (a, b) => a === b,
  "!=": (a, b) => a !== b,
};

export function num(value) {
  if (value === null || value === undefined) return null;
  if (typeof value === "string" && !value.trim()) return null;
  if (typeof value === "boolean") return value ? 1 : 0;
  const out = Number(value);
  return Number.isFinite(out) ? out : null;
}

export function defaultParams(model) {
  const out = {};
  for (const [key, spec] of Object.entries(model.params)) out[key] = Number(spec.default);
  return out;
}

export function evalRule(text, metrics, params, tolPct) {
  const match = RULE_RE.exec(text);
  if (!match) throw new Error(`bad rule: ${text}`);
  const [, lhsName, op, rhsTok] = match;
  const lhs = num(metrics[lhsName]);
  let rhs;
  let rhsKind;
  if (NUMBER_RE.test(rhsTok)) {
    rhs = Number(rhsTok);
    rhsKind = "number";
  } else if (rhsTok in params) {
    rhs = num(params[rhsTok]);
    rhsKind = "param";
  } else {
    rhs = num(metrics[rhsTok]);
    rhsKind = "metric";
  }
  const ok = lhs === null || rhs === null ? null : Boolean(OPS[op](lhs, rhs));
  let near = false;
  if (ok === false && rhsKind !== "metric" && rhs !== null && rhs !== 0 && [">=", ">", "<=", "<"].includes(op)) {
    const gap = op === ">=" || op === ">" ? rhs - lhs : lhs - rhs;
    near = gap >= 0 && gap <= (Math.abs(rhs) * tolPct) / 100;
  }
  return { kind: "rule", rule: text, metric: lhsName, op, rhs: rhsTok, rhs_kind: rhsKind, value: lhs, target: rhs, ok, near };
}

export function evalNode(node, metrics, params, tolPct) {
  if (typeof node === "string") return evalRule(node, metrics, params, tolPct);
  const kind = "all" in node ? "all" : "any";
  const children = node[kind].map((child) => evalNode(child, metrics, params, tolPct));
  const oks = children.map((child) => child.ok);
  let ok;
  if (!oks.length) ok = null;
  else if (kind === "all") ok = oks.includes(false) ? false : oks.includes(null) ? null : true;
  else ok = oks.includes(true) ? true : oks.includes(null) ? null : false;
  return { kind, ok, children };
}

export function isNear(node) {
  if (node.kind === "rule") return Boolean(node.near);
  if (node.kind === "any") return node.children.some(isNear);
  const failing = node.children.filter((child) => child.ok !== true);
  return failing.length === 1 && isNear(failing[0]);
}

export function blockers(node) {
  if (node.ok === true) return [0, false];
  if (node.kind === "all") {
    const failing = node.children.filter((child) => child.ok !== true);
    return [failing.length, failing.length === 1 && isNear(failing[0])];
  }
  return [1, isNear(node)];
}

export function statusFor(stage, close) {
  if (stage === 0) return ["Not enough data", "grey"];
  if (stage === 6) return ["Cash phase", "green"];
  if (stage === 5) return ["Inflection under way", "green"];
  if (close) return ["Close, one test left", "amber"];
  if (stage >= 3) return ["Possible, not yet proven", "amber"];
  return ["Ahead, but not near", "blue"];
}

export function bandFor(model, score) {
  return model.bands.find((band) => score <= band.max) || model.bands[model.bands.length - 1];
}

export function evaluate(model, metrics, params) {
  const p = { ...defaultParams(model), ...(params || {}) };
  const tol = p.near_tolerance_pct;

  const stages = model.stages.map((spec) => {
    const test = evalNode(spec.test, metrics, p, tol);
    const support = (spec.support || []).map((s) => evalNode(s, metrics, p, tol));
    return { id: spec.id, ok: test.ok, test, support };
  });

  const passed = stages.filter((s) => s.ok === true).map((s) => s.id);
  const stage = passed.length ? Math.max(...passed) : 0;
  const nextStage = stage < stages.length ? stage + 1 : null;
  const [left, close] = nextStage ? blockers(stages[nextStage - 1].test) : [0, false];
  const [status, tone] = statusFor(stage, close);

  let confidence = null;
  if (stage) {
    const supportOks = stages[stage - 1].support.map((s) => s.ok);
    if (supportOks.length) {
      if (supportOks.every((ok) => ok === true)) confidence = "confirmed";
      else if (supportOks.includes(false)) confidence = "mixed";
      else confidence = "unconfirmed";
    }
  }

  const items = model.scorecard.map((item) => ({ id: item.id, ok: evalNode(item.rule, metrics, p, tol).ok }));
  const score = items.filter((item) => item.ok === true).length;
  const flags = model.flags.map((flag) => ({ id: flag.id, ok: evalNode(flag.rule, metrics, p, tol).ok }));
  const price = {};
  for (const [key, rule] of Object.entries(model.price)) price[key] = evalNode(rule, metrics, p, tol).ok;
  const flagged = flags.filter((flag) => flag.ok === true).map((flag) => flag.id);
  const sweetSpot = (stage === 4 || stage === 5) && !flagged.length && price.extended !== true;

  return {
    stage,
    next_stage: nextStage,
    tests_left: left,
    close,
    status,
    tone,
    confidence,
    stages,
    score,
    band: bandFor(model, score).label,
    items,
    flags,
    flagged,
    price,
    sweet_spot: sweetSpot,
  };
}
