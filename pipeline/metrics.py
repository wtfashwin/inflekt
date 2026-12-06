"""Turn one company's results snapshot into the metrics the J-curve rules read.

Input is a flat dict with canonical fields (see FIELDS). Values are ₹ crore, percent
or basis points. Any field may be missing. A derived metric is computed only when its
inputs exist; a value supplied directly (for example rev_yoy_q0 from a report or a
Screener export) is used as given.

Quarter suffixes: q0 latest quarter, q1 previous quarter, q4 same quarter last year,
q5 previous quarter last year.
"""

from __future__ import annotations

from pipeline.rules import num

QUARTERS = ("q0", "q1", "q4", "q5")
TEXT_FIELDS = ("symbol", "name", "period", "results_date", "source", "note")
EVIDENCE_FIELDS = ("ev_capacity", "ev_customer", "ev_orders", "ev_utilisation", "ev_guidance")
FIELDS = (
    *[f"revenue_{q}" for q in QUARTERS],
    *[f"ebitda_{q}" for q in QUARTERS],
    *[f"ebitda_margin_{q}" for q in QUARTERS],
    *[f"pat_{q}" for q in QUARTERS],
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
    *EVIDENCE_FIELDS,
)


def growth(now: float | None, before: float | None) -> float | None:
    """Percent change; undefined when the base is zero or negative."""
    if now is None or before is None or before <= 0:
        return None
    return (now / before - 1) * 100


def share(part: float | None, whole: float | None) -> float | None:
    if part is None or whole is None or whole <= 0:
        return None
    return part / whole * 100


def first(*values: float | None) -> float | None:
    for value in values:
        if value is not None:
            return value
    return None


def beats(now: float | None, before: float | None, own_growth: float | None, rev_growth: float | None) -> int | None:
    """1 if a profit line grew faster than revenue. A move from loss to profit counts as faster."""
    if before is not None and before <= 0 and now is not None:
        return 1 if now > 0 else 0
    if own_growth is None or rev_growth is None:
        return None
    return 1 if own_growth > rev_growth else 0


def derive(raw: dict) -> dict:
    g = {key: num(raw.get(key)) for key in FIELDS}

    rev = {q: g[f"revenue_{q}"] for q in QUARTERS}
    rev_yoy_q0 = first(g["rev_yoy_q0"], growth(rev["q0"], rev["q4"]))
    rev_yoy_q1 = first(g["rev_yoy_q1"], growth(rev["q1"], rev["q5"]))
    # A report often gives the level and the growth rate; recover the year-ago level.
    if rev["q4"] is None and rev["q0"] is not None and rev_yoy_q0 is not None and rev_yoy_q0 > -100:
        rev["q4"] = rev["q0"] / (1 + rev_yoy_q0 / 100)
    if rev["q5"] is None and rev["q1"] is not None and rev_yoy_q1 is not None and rev_yoy_q1 > -100:
        rev["q5"] = rev["q1"] / (1 + rev_yoy_q1 / 100)

    margin, ebitda = {}, {}
    for q in QUARTERS:
        given_ebitda = g[f"ebitda_{q}"]
        margin[q] = first(g[f"ebitda_margin_{q}"], share(given_ebitda, rev[q]) if given_ebitda is not None else None)
        ebitda[q] = first(given_ebitda, margin[q] * rev[q] / 100 if margin[q] is not None and rev[q] is not None else None)

    def margin_change(a: str, b: str) -> float | None:
        if margin[a] is None or margin[b] is None:
            return None
        return (margin[a] - margin[b]) * 100

    ebitda_yoy = first(g["ebitda_yoy_q0"], growth(ebitda["q0"], ebitda["q4"]))
    if ebitda_yoy is None and rev_yoy_q0 is not None and margin["q0"] is not None and margin["q4"] not in (None, 0.0) and margin["q4"] > 0:
        ebitda_yoy = ((1 + rev_yoy_q0 / 100) * (margin["q0"] / margin["q4"]) - 1) * 100

    pat = {q: g[f"pat_{q}"] for q in QUARTERS}
    pat_yoy = first(g["pat_yoy_q0"], growth(pat["q0"], pat["q4"]))

    def core(q: str) -> float | None:
        pbt, other = g[f"pbt_{q}"], g[f"other_income_{q}"]
        if pbt is None or other is None:
            return None
        return pbt - other - (g[f"exceptional_{q}"] or 0.0)

    core_q0, core_q4 = core("q0"), core("q4")
    core_yoy = first(g["core_pbt_yoy_q0"], growth(core_q0, core_q4))

    dep_yoy = first(g["dep_yoy_q0"], growth(g["depreciation_q0"], g["depreciation_q4"]))
    interest_yoy = first(g["interest_yoy_q0"], growth(g["interest_q0"], g["interest_q4"]))
    ebit_q0 = ebitda["q0"] - g["depreciation_q0"] if ebitda["q0"] is not None and g["depreciation_q0"] is not None else None
    ebit_q4 = ebitda["q4"] - g["depreciation_q4"] if ebitda["q4"] is not None and g["depreciation_q4"] is not None else None
    ebit_yoy = growth(ebit_q0, ebit_q4)

    net_debt = first(g["net_debt"], g["debt"] - g["cash"] if g["debt"] is not None and g["cash"] is not None else None)
    net_debt_prev = first(
        g["net_debt_prev"],
        g["debt_prev"] - g["cash_prev"] if g["debt_prev"] is not None and g["cash_prev"] is not None else None,
    )
    if net_debt is not None and net_debt_prev is not None:
        net_debt_falling = 1 if net_debt < net_debt_prev else 0
    elif g["debt"] is not None and g["debt_prev"] is not None:
        net_debt_falling = 1 if g["debt"] < g["debt_prev"] else 0
    else:
        net_debt_falling = None

    capex, dep_fy = g["capex_latest_fy"], g["depreciation_latest_fy"]
    gm_chg = None
    if None not in (g["gross_profit_q0"], g["gross_profit_q4"], rev["q0"], rev["q4"]) and rev["q0"] > 0 and rev["q4"] > 0:
        gm_chg = (g["gross_profit_q0"] / rev["q0"] - g["gross_profit_q4"] / rev["q4"]) * 10000
    pbt0, ex0 = g["pbt_q0"], g["exceptional_q0"]

    out = {
        "revenue_q0": rev["q0"],
        "ebitda_q0": ebitda["q0"],
        "rev_yoy_q0": rev_yoy_q0,
        "rev_yoy_q1": rev_yoy_q1,
        "rev_accel_pp": rev_yoy_q0 - rev_yoy_q1 if rev_yoy_q0 is not None and rev_yoy_q1 is not None else None,
        "ebitda_margin_q0": margin["q0"],
        "ebitda_margin_q4": margin["q4"],
        "margin_chg_bps_q0": margin_change("q0", "q4"),
        "margin_chg_bps_q1": margin_change("q1", "q5"),
        "ebitda_yoy_q0": ebitda_yoy,
        "pat_q0": pat["q0"],
        "pat_q4": pat["q4"],
        "pat_yoy_q0": pat_yoy,
        "pat_margin_q4": share(pat["q4"], rev["q4"]) if pat["q4"] is not None else None,
        "pat_beats_rev": beats(pat["q0"], pat["q4"], pat_yoy, rev_yoy_q0),
        "core_beats_rev": beats(core_q0, core_q4, core_yoy, rev_yoy_q0),
        "accel_order": (
            (1 if pat_yoy > ebitda_yoy > rev_yoy_q0 else 0)
            if None not in (pat_yoy, ebitda_yoy, rev_yoy_q0)
            else None
        ),
        "dep_yoy_q0": dep_yoy,
        "interest_yoy_q0": interest_yoy,
        "turnover_gap_pp": rev_yoy_q0 - dep_yoy if rev_yoy_q0 is not None and dep_yoy is not None else None,
        "roce_gap_pp": ebit_yoy - dep_yoy if ebit_yoy is not None and dep_yoy is not None else None,
        "roce_chg": g["roce"] - g["roce_prev"] if g["roce"] is not None and g["roce_prev"] is not None else None,
        "capex_to_dep": abs(capex) / dep_fy if capex is not None and dep_fy is not None and dep_fy > 0 else None,
        "cwip_yoy": growth(g["cwip"], g["cwip_prev"]),
        "fcf_latest_fy": g["fcf_latest_fy"],
        "fcf_positive": None if g["fcf_latest_fy"] is None else (1 if g["fcf_latest_fy"] > 0 else 0),
        "net_debt": net_debt,
        "net_debt_prev": net_debt_prev,
        "net_debt_falling": net_debt_falling,
        "other_income_share": share(g["other_income_q0"], pbt0),
        "other_income_rev_pct": share(g["other_income_q0"], rev["q0"]),
        "exceptional_share": abs(ex0) / abs(pbt0) * 100 if ex0 is not None and pbt0 not in (None, 0.0) else None,
        "tax_rate_q0": share(g["tax_q0"], pbt0),
        "gross_margin_chg_bps": gm_chg,
    }
    for key in EVIDENCE_FIELDS:
        out[key] = g[key]
    return {key: (None if value is None else round(float(value), 2)) for key, value in out.items()}
