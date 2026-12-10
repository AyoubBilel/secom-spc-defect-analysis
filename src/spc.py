"""Statistical process control: I-MR charts, Western Electric rules, p-chart, Cp/Cpk."""
import numpy as np
import pandas as pd
from scipy.stats import norm

D2 = 1.128  # bias constant for moving range of 2
D4 = 3.267  # MR chart upper-limit constant for n = 2

RULES = {
    "rule1_beyond_3sigma": "1 point beyond 3 sigma",
    "rule2_2of3_beyond_2sigma": "2 of 3 beyond 2 sigma (same side)",
    "rule3_4of5_beyond_1sigma": "4 of 5 beyond 1 sigma (same side)",
    "rule4_8_same_side": "8 in a row on one side of center",
}


def within_sigma(x: pd.Series) -> float:
    """Short-term sigma estimated from the average moving range (MR-bar / d2)."""
    x = pd.Series(x).dropna()
    s = x.diff().abs().mean() / D2
    return float(s) if s > 0 else float(x.std(ddof=1))


def imr_limits(x: pd.Series) -> dict:
    x = pd.Series(x).dropna()
    mr_bar = float(x.diff().abs().mean())
    center, sigma = float(x.mean()), within_sigma(x)
    return {
        "center": center, "sigma": sigma,
        "ucl": center + 3 * sigma, "lcl": center - 3 * sigma,
        "mr_bar": mr_bar, "mr_ucl": D4 * mr_bar,
    }


def western_electric_rules(x: pd.Series, center: float, sigma: float) -> pd.DataFrame:
    """Flag each point that completes a Western Electric rule violation."""
    z = (pd.Series(x) - center) / sigma

    def run(cond, window, need):
        return cond.astype(int).rolling(window).sum() >= need

    out = pd.DataFrame(index=z.index)
    out["rule1_beyond_3sigma"] = z.abs() > 3
    out["rule2_2of3_beyond_2sigma"] = run(z > 2, 3, 2) | run(z < -2, 3, 2)
    out["rule3_4of5_beyond_1sigma"] = run(z > 1, 5, 4) | run(z < -1, 5, 4)
    out["rule4_8_same_side"] = run(z > 0, 8, 8) | run(z < 0, 8, 8)
    out["any_violation"] = out.any(axis=1)
    return out


def run_imr(df: pd.DataFrame, feature: str, phase1: pd.Series) -> tuple[pd.DataFrame, dict]:
    """I-MR chart for one sensor. Limits come from passing units in the Phase I baseline."""
    d = df.loc[df[feature].notna(), ["unit_id", "timestamp", "is_fail", feature]]
    d = d.rename(columns={feature: "value"})
    in_p1 = phase1.loc[d.index]
    lim = imr_limits(d.loc[in_p1 & (d["is_fail"] == 0), "value"])
    d["mr"] = d["value"].diff().abs()
    d = d.join(western_electric_rules(d["value"], lim["center"], lim["sigma"]))
    d["phase"] = np.where(in_p1, "Phase I (baseline)", "Phase II (monitoring)")
    d.insert(0, "feature", feature)
    for k, v in lim.items():
        d[k] = v
    return d, lim


def capability(x: pd.Series, lsl: float, usl: float, sigma_within: float) -> dict:
    """Cp/Cpk use short-term (within) sigma; Pp/Ppk use overall sigma."""
    x = pd.Series(x).dropna()
    mu, s = float(x.mean()), float(x.std(ddof=1))
    near = min(usl - mu, mu - lsl)
    return {
        "mean": mu, "sigma_within": sigma_within, "sigma_overall": s,
        "cp": (usl - lsl) / (6 * sigma_within), "cpk": near / (3 * sigma_within),
        "pp": (usl - lsl) / (6 * s), "ppk": near / (3 * s),
        "ppm_expected": float((norm.sf((usl - mu) / s) + norm.cdf((lsl - mu) / s)) * 1e6),
        "ppm_observed": float(((x > usl) | (x < lsl)).mean() * 1e6),
        "n": int(len(x)),
    }


def capability_study(df: pd.DataFrame, feature: str, phase1: pd.Series, spec_k: float = 4.0) -> dict:
    """Capability of Phase II production against proxy spec limits.

    SECOM is anonymised and publishes no engineering specs, so proxy limits are set at the
    Phase I passing-unit mean +/- spec_k * within-sigma (a +/-4 sigma design-tolerance assumption).
    A Phase II Cpk below 1.33 then means the process drifted or widened versus its own good baseline.
    """
    base = df.loc[phase1 & (df["is_fail"] == 0), feature].dropna()
    mu0, s0 = float(base.mean()), within_sigma(base)
    lsl, usl = mu0 - spec_k * s0, mu0 + spec_k * s0
    p2 = df.loc[~phase1, feature].dropna()
    res = capability(p2, lsl, usl, within_sigma(p2))
    return {"feature": feature, "lsl": lsl, "usl": usl, "baseline_mean": mu0, **res}


def p_chart(df: pd.DataFrame, freq: str = "D") -> pd.DataFrame:
    """Fraction-defective chart with variable 3-sigma limits per period."""
    g = (df.set_index("timestamp").resample(freq)["is_fail"]
         .agg(units="count", fails="sum").query("units > 0"))
    p_bar = g["fails"].sum() / g["units"].sum()
    se = np.sqrt(p_bar * (1 - p_bar) / g["units"])
    g["p"] = g["fails"] / g["units"]
    g["center"] = p_bar
    g["ucl"] = (p_bar + 3 * se).clip(upper=1)
    g["lcl"] = (p_bar - 3 * se).clip(lower=0)
    g["out_of_control"] = (g["p"] > g["ucl"]) | (g["p"] < g["lcl"])
    return g.reset_index().rename(columns={"timestamp": "period"})
