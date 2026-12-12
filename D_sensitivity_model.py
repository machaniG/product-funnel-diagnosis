"""
Checkout experiment prioritization: decision model, Monte Carlo and sensitivity analysis
=========================================================================================

Question: with capacity for ~2 experiments / 6 dev-weeks, which checkout fixes should be tested?

How it works
------------
1. Each candidate fix has a measured baseline (from the funnel analysis) and UNCERTAIN inputs
   (effect size, recovery discount, probability the lever works at all, dev effort).
2. Monte Carlo draws those inputs N times. For each draw:
       gross value    = extra purchases per quarter x order value x (1 - recovery discount)
       power          = chance an A/B test of TEST_DAYS detects the effect (traffic limits this)
       decision value = [lever really works] x power x gross value
   A fix only creates value if it truly works AND the test is able to detect it.
3. Portfolios (pairs of fixes) are scored on mean value, downside (P10), feasibility within the
   dev-week budget, and regret versus the best pair in each draw.
4. Sensitivity analysis shows what the ranking depends on:
       - tornado chart (one input at a time)
       - rank correlation across the Monte Carlo draws
       - break-even heatmap (when does the runner-up overtake the leader?)
       - capacity sensitivity (what if the budget is 4 or 10 dev-weeks?)

EVERYTHING IN THE "ASSUMPTIONS" BLOCK IS EDITABLE. Baselines come from the analysis;
effect sizes, evidence probabilities and efforts are judgement calls and are labelled as such.
Values are incremental revenue per 92-day period at the sample dataset's traffic volume.

Run:  python decision_model.py      (needs numpy, pandas, scipy, matplotlib)
"""
import os
from itertools import combinations

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

# ----------------------------------------------------------------------------------------
# SETTINGS
# ----------------------------------------------------------------------------------------
SEED = 42
N_DRAWS = 20_000
DAYS = 92                  # length of the sample window; values are "per this period"
TEST_DAYS = 56             # longest an experiment may run (8 weeks)
ALPHA = 0.05
CAPACITY_WEEKS = 6.0       # dev-week budget for the quarter
OUT_DIR = "model_outputs"

# ----------------------------------------------------------------------------------------
# MEASURED BASELINES (from the analysis, bot-filtered)
# ----------------------------------------------------------------------------------------
NEW_PAY, RET_PAY = 2623, 4188              # sessions reaching payment
NEW_P2P, RET_P2P = 0.678, 0.732            # payment -> purchase
NEW_INFO, RET_INFO = 4012, 5114            # clean sessions reaching the info step
NEW_S2P, RET_S2P = 0.653, 0.816            # info -> payment
NEW_S2PU, RET_S2PU = 0.443, 0.597          # info -> purchase
AOV_NEW, AOV_RET = 68.45, 78.68            # revenue per purchase
MOBILE_SHARE = 0.41                        # share of checkout sessions on mobile
GAP = RET_S2P - NEW_S2P                    # remaining new-vs-returning gap at the info step

# ----------------------------------------------------------------------------------------
# ASSUMPTIONS: distributions are ("tri", low, mode, high), ("unif", low, high) or ("const", v)
# segs = (exposed sessions, baseline conversion of the metric, revenue per converted session)
# effect "rel": effect = r x (current loss rate);  effect "gap": effect = g x real_share x GAP
# p_real = probability the lever works at all (evidence strength).  effort = dev-weeks.
# ----------------------------------------------------------------------------------------
CANDS = {
    "P": dict(
        label="Payment-leg improvement",
        effect="rel",
        segs=[(NEW_PAY, NEW_P2P, AOV_NEW), (RET_PAY, RET_P2P, AOV_RET)],
        r=("tri", 0.05, 0.30, 0.50),           # share of payment-stage drop removed
        rec=("unif", 0.15, 0.35),               # share of "saved" sales that would have returned anyway
        p_real=0.65,                            # leak is real and universal; cause unknown
        effort=("tri", 1.5, 2.5, 5.0),
    ),
    "F": dict(
        label="New-visitor info-form fix",
        effect="gap",
        segs=[(NEW_INFO, NEW_S2P, NEW_P2P * AOV_NEW)],
        g=("tri", 0.05, 0.25, 0.50),            # share of the real gap that a fix can close
        real_share=("tri", 0.4, 0.8, 1.0),      # share of the remaining gap that is real (not residual bots/low intent)
        rec=("tri", 0.0, 0.02, 0.10),           # 14-day recovery at this step was ~1%
        p_real=0.60,
        effort=("tri", 1.0, 2.5, 5.0),
    ),
    "E": dict(
        label="Returning-visitor express checkout",
        effect="rel",
        segs=[(RET_INFO, RET_S2PU, AOV_RET)],
        r=("tri", 0.02, 0.08, 0.20),
        rec=("unif", 0.05, 0.30),
        p_real=0.40,                            # no direct evidence; returning users already convert well
        effort=("tri", 2.0, 3.5, 6.5),
    ),
    "M": dict(
        label="Mobile-specific checkout layout",
        effect="rel",
        segs=[(MOBILE_SHARE * NEW_INFO, NEW_S2PU, AOV_NEW),
              (MOBILE_SHARE * RET_INFO, RET_S2PU, AOV_RET)],
        r=("tri", 0.02, 0.08, 0.20),
        rec=("unif", 0.05, 0.30),
        p_real=0.10,                            # analysis found NO device difference
        effort=("tri", 1.0, 2.0, 4.0),
    ),
}
AOV_NOISE_SD = 0.05                            # shared uncertainty in order value


# ----------------------------------------------------------------------------------------
# HELPERS
# ----------------------------------------------------------------------------------------
def draw(spec, n, rng):
    if spec[0] == "tri":
        return rng.triangular(spec[1], spec[2], spec[3], n)
    if spec[0] == "unif":
        return rng.uniform(spec[1], spec[2], n)
    return np.full(n, spec[1], dtype=float)


def central(spec):
    if spec[0] == "tri":
        return spec[2]
    if spec[0] == "unif":
        return (spec[1] + spec[2]) / 2
    return spec[1]


def p10_p90(spec):
    s = draw(spec, 200_000, np.random.default_rng(0))
    return np.percentile(s, 10), np.percentile(s, 90)


def power_of_test(d_bar, p_bar, exposed, test_days):
    """Approximate power of a two-sided two-proportion test using the exposed traffic."""
    n_arm = exposed / DAYS * test_days / 2
    p2 = np.clip(p_bar + d_bar, 0, 1)
    se = np.sqrt(p_bar * (1 - p_bar) / n_arm + p2 * (1 - p2) / n_arm)
    return stats.norm.cdf(d_bar / se - stats.norm.ppf(1 - ALPHA / 2))


def evaluate(c, th):
    """Gross value, average effect, baseline and exposure. Works on scalars or arrays."""
    segs = c["segs"]
    exposed = sum(s[0] for s in segs)
    if c["effect"] == "rel":
        deltas = [th["r"] * (1 - s[1]) for s in segs]
    else:
        deltas = [th["delta"] for _ in segs]
    gross = sum(s[0] * d * s[2] for s, d in zip(segs, deltas)) * (1 - th["rec"]) * th["aov_mult"]
    d_bar = sum(s[0] * d for s, d in zip(segs, deltas)) / exposed
    p_bar = sum(s[0] * s[1] for s in segs) / exposed
    return gross, d_bar, p_bar, exposed


def sample_theta(c, n, rng, aov_mult):
    th = {"rec": draw(c["rec"], n, rng), "aov_mult": aov_mult}
    if c["effect"] == "rel":
        th["r"] = draw(c["r"], n, rng)
    else:
        th["g"] = draw(c["g"], n, rng)
        th["real_share"] = draw(c["real_share"], n, rng)
        th["delta"] = th["g"] * th["real_share"] * GAP
    return th


def central_theta(c, over=None):
    over = over or {}
    th = {"rec": central(c["rec"]), "aov_mult": 1.0}
    if c["effect"] == "rel":
        th["r"] = central(c["r"])
    else:
        th["g"] = central(c["g"])
        th["real_share"] = central(c["real_share"])
    th.update({k: v for k, v in over.items() if k in th})
    if c["effect"] == "gap":
        th["delta"] = th["g"] * th["real_share"] * GAP
    return th


def expected_value(key, over=None, test_days=TEST_DAYS):
    """Deterministic expected decision value with every input at its central value."""
    c = CANDS[key]
    over = over or {}
    th = central_theta(c, over)
    gross, d_bar, p_bar, exp = evaluate(c, th)
    return over.get("p_real", c["p_real"]) * power_of_test(d_bar, p_bar, exp, test_days) * gross


def pair_value(sim, a, b, cap, order):
    """Portfolio value per draw: both run if their combined effort fits the budget,
    otherwise only the higher-ranked fix runs (if it fits on its own)."""
    first, second = (a, b) if order[a] >= order[b] else (b, a)
    fits_both = sim[a]["effort"] + sim[b]["effort"] <= cap
    fits_first = sim[first]["effort"] <= cap
    v = np.where(fits_both, sim[a]["V"] + sim[b]["V"], np.where(fits_first, sim[first]["V"], 0.0))
    return v, fits_both


# ----------------------------------------------------------------------------------------
# 1. MONTE CARLO
# ----------------------------------------------------------------------------------------
os.makedirs(OUT_DIR, exist_ok=True)
rng = np.random.default_rng(SEED)
aov_mult = rng.normal(1.0, AOV_NOISE_SD, N_DRAWS)

sim = {}
for k, c in CANDS.items():
    th = sample_theta(c, N_DRAWS, rng, aov_mult)
    gross, d_bar, p_bar, exp = evaluate(c, th)
    pw = power_of_test(d_bar, p_bar, exp, TEST_DAYS)
    real = rng.random(N_DRAWS) < c["p_real"]
    sim[k] = dict(th=th, gross=gross, delta=d_bar, power=pw, real=real,
                  effort=draw(c["effort"], N_DRAWS, rng), V=np.where(real, gross * pw, 0.0))

mean_v = {k: sim[k]["V"].mean() for k in CANDS}
V_all = np.column_stack([sim[k]["V"] for k in CANDS])
keys = list(CANDS)
best_single = np.bincount(V_all.argmax(axis=1), minlength=len(keys)) / N_DRAWS

rows = []
for i, k in enumerate(keys):
    s = sim[k]
    rows.append({
        "id": k, "candidate": CANDS[k]["label"],
        "p_lever_works": CANDS[k]["p_real"],
        "gross_value_if_works_median": np.median(s["gross"][s["real"]]),
        "avg_test_power": s["power"].mean(),
        "mean_decision_value": s["V"].mean(),
        "p10_decision_value": np.percentile(s["V"], 10),
        "p90_decision_value": np.percentile(s["V"], 90),
        "mean_effort_weeks": s["effort"].mean(),
        "value_per_dev_week": s["V"].mean() / s["effort"].mean(),
        "p_best_single_fix": best_single[i],
    })
cand_df = pd.DataFrame(rows).sort_values("mean_decision_value", ascending=False)
cand_df.to_csv(f"{OUT_DIR}/candidate_summary.csv", index=False)

# ----------------------------------------------------------------------------------------
# 2. PORTFOLIO CHOICE (which pair?)
# ----------------------------------------------------------------------------------------
def portfolio_table(cap):
    pairs = list(combinations(keys, 2))
    vals, fits = {}, {}
    for a, b in pairs:
        vals[(a, b)], fits[(a, b)] = pair_value(sim, a, b, cap, mean_v)
    best_in_draw = np.max(np.column_stack(list(vals.values())), axis=1)
    out = []
    for p in pairs:
        v = vals[p]
        out.append({
            "pair": "+".join(p), "labels": " + ".join(CANDS[x]["label"] for x in p),
            "mean_value": v.mean(), "p10_value": np.percentile(v, 10),
            "p50_value": np.percentile(v, 50), "p90_value": np.percentile(v, 90),
            "p_fits_budget": fits[p].mean(),
            "p_best_pair_in_draw": (v >= best_in_draw - 1e-9).mean(),
            "expected_regret": (best_in_draw - v).mean(),
        })
    return pd.DataFrame(out).sort_values("mean_value", ascending=False)


port_df = portfolio_table(CAPACITY_WEEKS)
port_df.to_csv(f"{OUT_DIR}/portfolio_summary.csv", index=False)

# capacity sensitivity
cap_rows = []
for cap in [3, 4, 5, 6, 7, 8, 10]:
    t = portfolio_table(cap).iloc[0]
    cap_rows.append({"capacity_dev_weeks": cap, "best_pair": t["pair"],
                     "mean_value": t["mean_value"], "p_fits_budget": t["p_fits_budget"]})
cap_df = pd.DataFrame(cap_rows)
cap_df.to_csv(f"{OUT_DIR}/capacity_sensitivity.csv", index=False)

# ----------------------------------------------------------------------------------------
# 3. SENSITIVITY: what does the ranking of the top two fixes depend on?
# ----------------------------------------------------------------------------------------
top2 = list(cand_df["id"].head(2))
A, B = top2
base_diff = expected_value(A) - expected_value(B)

drivers = []                                  # (label, key, name, low, high)
for k in (A, B):
    c = CANDS[k]
    for name in [n for n in ("r", "g", "real_share", "rec") if n in c]:
        lo, hi = p10_p90(c[name])
        drivers.append((f"{k}: {name}", k, name, lo, hi))
    drivers.append((f"{k}: p_real", k, "p_real",
                    max(0.0, c["p_real"] - 0.2), min(1.0, c["p_real"] + 0.2)))

tor = []
for label, k, name, lo, hi in drivers:
    d_lo = (expected_value(A, {name: lo} if k == A else None)
            - expected_value(B, {name: lo} if k == B else None))
    d_hi = (expected_value(A, {name: hi} if k == A else None)
            - expected_value(B, {name: hi} if k == B else None))
    tor.append({"driver": label, "low_input": lo, "high_input": hi,
                f"{A}_minus_{B}_at_low": d_lo, f"{A}_minus_{B}_at_high": d_hi,
                "swing": abs(d_hi - d_lo)})

# Test duration sensitivity (28d vs 84d)
d_28 = expected_value(A, test_days=28) - expected_value(B, test_days=28)
d_84 = expected_value(A, test_days=84) - expected_value(B, test_days=84)
tor.append({"driver": "shared: test_days (28d vs 84d)", "low_input": 28, "high_input": 84,
            f"{A}_minus_{B}_at_low": d_28, f"{A}_minus_{B}_at_high": d_84,
            "swing": abs(d_84 - d_28)})

tor_df = pd.DataFrame(tor).sort_values("swing", ascending=False)
tor_df.to_csv(f"{OUT_DIR}/tornado.csv", index=False)

# rank correlation inside the Monte Carlo: which inputs drive the difference in conditional value?
diff_draw = sim[A]["gross"] * sim[A]["power"] - sim[B]["gross"] * sim[B]["power"]
inputs = {}
for k in (A, B):
    for name, arr in sim[k]["th"].items():
        if name in ("r", "g", "real_share", "rec"):
            inputs[f"{k}: {name}"] = arr
inputs["shared: aov_mult"] = aov_mult
spear = pd.DataFrame({"input": list(inputs),
                      "spearman_with_value_difference": [stats.spearmanr(v, diff_draw)[0] for v in inputs.values()]})
spear = spear.reindex(spear.spearman_with_value_difference.abs().sort_values(ascending=False).index)
spear.to_csv(f"{OUT_DIR}/rank_correlation.csv", index=False)

# break-even grid: A's effect vs B's effect
grid_a_name = "r" if CANDS[A]["effect"] == "rel" else "g"
grid_b_name = "r" if CANDS[B]["effect"] == "rel" else "g"
a_vals = np.linspace(*p10_p90(CANDS[A][grid_a_name]), 25)
b_vals = np.linspace(*p10_p90(CANDS[B][grid_b_name]), 25)
Z = np.array([[expected_value(A, {grid_a_name: x}) - expected_value(B, {grid_b_name: y})
               for x in a_vals] for y in b_vals])

# ----------------------------------------------------------------------------------------
# 4. CHARTS
# ----------------------------------------------------------------------------------------
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
fmt_k = matplotlib.ticker.FuncFormatter(lambda x, _: f"${x/1000:.0f}k")

# 4a. distribution of decision value
fig, ax = plt.subplots(figsize=(8, 4.5))
order = list(cand_df["id"])
box_labels = [CANDS[k]["label"].replace(" ", "\n", 2) for k in order]
try:
    ax.boxplot([sim[k]["V"] for k in order], tick_labels=box_labels,
               showmeans=True, whis=(10, 90), showfliers=False)
except TypeError:
    ax.boxplot([sim[k]["V"] for k in order], labels=box_labels,
               showmeans=True, whis=(10, 90), showfliers=False)
ax.yaxis.set_major_formatter(fmt_k)
ax.set_ylabel("Decision value per quarter")
ax.set_title("Value is uncertain, and zero when the lever does not work\n(box = quartiles, whiskers = P10-P90, triangle = mean)")
fig.tight_layout(); fig.savefig(f"{OUT_DIR}/fig1_value_distribution.png", dpi=160); plt.close(fig)

# 4b. portfolios
fig, ax = plt.subplots(figsize=(8, 4.5))
pd_ = port_df.sort_values("mean_value")
ax.barh(pd_["pair"], pd_["mean_value"], color="#4C72B0")
ax.errorbar(pd_["mean_value"], pd_["pair"],
            xerr=[pd_["mean_value"] - pd_["p10_value"], pd_["p90_value"] - pd_["mean_value"]],
            fmt="none", ecolor="k", capsize=3, lw=1)
for i, (_, r) in enumerate(pd_.iterrows()):
    ax.text(r["p90_value"], i, f"  fits budget {r['p_fits_budget']:.0%}", va="center", fontsize=8)
ax.xaxis.set_major_formatter(fmt_k)
ax.set_xlabel(f"Portfolio value per quarter (mean, P10-P90); budget = {CAPACITY_WEEKS:g} dev-weeks")
ax.set_title("Which pair of experiments?")
fig.tight_layout(); fig.savefig(f"{OUT_DIR}/fig2_portfolios.png", dpi=160); plt.close(fig)

# 4c. tornado
t = tor_df[tor_df.swing > 0].head(10).iloc[::-1]
fig, ax = plt.subplots(figsize=(8, 4.5))
for i, (_, r) in enumerate(t.iterrows()):
    lo, hi = r[f"{A}_minus_{B}_at_low"], r[f"{A}_minus_{B}_at_high"]
    ax.barh(i, hi - lo, left=lo, color="#55A868" if hi > lo else "#C44E52")
ax.axvline(base_diff, color="k", lw=1); ax.axvline(0, color="grey", ls="--", lw=1)
ax.set_yticks(range(len(t))); ax.set_yticklabels(t["driver"])
ax.xaxis.set_major_formatter(fmt_k)
ax.set_xlabel(f"Expected value of {A} minus {B} (right of dashed line: {A} wins)")
ax.set_title(f"What would flip the ranking of {A} ({CANDS[A]['label']}) vs {B} ({CANDS[B]['label']})?")
ax.title.set_fontsize(9)
fig.tight_layout(); fig.savefig(f"{OUT_DIR}/fig3_tornado.png", dpi=160); plt.close(fig)

# 4d. break-even heatmap
fig, ax = plt.subplots(figsize=(7, 5))
lim = np.abs(Z).max()
im = ax.pcolormesh(a_vals, b_vals, Z, cmap="RdBu", vmin=-lim, vmax=lim, shading="auto")
ax.contour(a_vals, b_vals, Z, levels=[0], colors="k", linewidths=1.5)
ax.scatter([central(CANDS[A][grid_a_name])], [central(CANDS[B][grid_b_name])], color="k", zorder=3)
ax.set_xlabel(f"{A}: {grid_a_name}  ({CANDS[A]['label']})")
ax.set_ylabel(f"{B}: {grid_b_name}  ({CANDS[B]['label']})")
ax.set_title(f"Break-even: blue = {A} wins, red = {B} wins (dot = central assumptions)")
ax.title.set_fontsize(9)
fig.colorbar(im, ax=ax, label=f"EV({A}) - EV({B})", format=fmt_k)
fig.tight_layout(); fig.savefig(f"{OUT_DIR}/fig4_breakeven.png", dpi=160); plt.close(fig)

# ----------------------------------------------------------------------------------------
# 5. REPORT
# ----------------------------------------------------------------------------------------
pd.options.display.float_format = "{:,.3f}".format
pd.options.display.width = 200
print("\n=== CANDIDATES (value per quarter at sample traffic) ===")
print(cand_df.to_string(index=False))
print(f"\n=== PORTFOLIOS (budget {CAPACITY_WEEKS:g} dev-weeks) ===")
print(port_df.drop(columns="labels").to_string(index=False))
print("\n=== CAPACITY SENSITIVITY ===")
print(cap_df.to_string(index=False))
print(f"\n=== TORNADO: {A} minus {B} (central difference = {base_diff:,.0f}) ===")
print(tor_df[["driver", "low_input", "high_input", "swing"]].to_string(index=False))
print("\n=== RANK CORRELATION WITH VALUE DIFFERENCE ===")
print(spear.to_string(index=False))
print(f"\nShare of grid where {A} beats {B}: {(Z > 0).mean():.0%}")
print(f"Outputs written to ./{OUT_DIR}/")

# how to run: python decision_model.py