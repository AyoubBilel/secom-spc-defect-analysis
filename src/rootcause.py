"""Root-cause analysis: defect Pareto of out-of-control sensor signals and sensor ranking."""
import numpy as np
import pandas as pd
from scipy.stats import mannwhitneyu
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.pipeline import make_pipeline

from .spc import D2


def ooc_signals(df: pd.DataFrame, cols: list[str], phase1: pd.Series, k: float = 3.0) -> pd.DataFrame:
    """Boolean matrix: is each unit's reading outside its sensor's Phase I +/- k-sigma limits?"""
    base = df.loc[phase1 & (df["is_fail"] == 0), cols]
    center = base.mean()
    sigma = base.diff().abs().mean() / D2
    sigma = sigma.where(sigma > 0, base.std())
    z = (df[cols] - center) / sigma
    return z.abs() > k  # NaN readings count as "no signal"


def defect_pareto(df: pd.DataFrame, cols: list[str], phase1: pd.Series) -> pd.DataFrame:
    """Pareto of out-of-control (OOC) sensor signals on FAILED units.

    A noisy sensor flags passing and failing units alike, so raw counts would mostly rank noise.
    Each sensor is therefore scored by its *excess* signals: OOC readings on failed units minus
    the number expected if failed units signalled at the passing-unit rate. Only sensors with a
    positive excess are kept.
    """
    ooc = ooc_signals(df, cols, phase1)
    fail = df["is_fail"] == 1
    n_fail, n_pass = int(fail.sum()), int((~fail).sum())
    fail_ooc, pass_ooc = ooc[fail].sum(), ooc[~fail].sum()
    # +0.5 smoothing keeps lift finite when a sensor never signals on passing units
    lift = ((fail_ooc + 0.5) / (n_fail + 1)) / ((pass_ooc + 0.5) / (n_pass + 1))
    p = pd.DataFrame({
        "feature": cols,
        "failed_units_with_signal": fail_ooc.values,
        "passed_units_with_signal": pass_ooc.values,
        "fail_signal_rate": (fail_ooc / n_fail).values,
        "pass_signal_rate": (pass_ooc / n_pass).values,
        "lift": lift.values,
        "excess_signals": (fail_ooc - n_fail * pass_ooc / n_pass).values,
    })
    p = p[p["excess_signals"] > 0]
    p = p.sort_values(["excess_signals", "lift"], ascending=False).reset_index(drop=True)
    p["pct_of_signals"] = p["excess_signals"] / p["excess_signals"].sum() * 100
    p["cumulative_pct"] = p["pct_of_signals"].cumsum()
    p.insert(0, "rank", np.arange(1, len(p) + 1))
    return p


def univariate_screen(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    """Mann-Whitney U test per sensor: do failed units read differently from passing units?"""
    fail = df["is_fail"] == 1
    rows = []
    for c in cols:
        a, b = df.loc[fail, c].dropna(), df.loc[~fail, c].dropna()
        p = mannwhitneyu(a, b).pvalue if len(a) > 5 and len(b) > 5 else np.nan
        rows.append((c, a.median(), b.median(), p))
    out = pd.DataFrame(rows, columns=["feature", "median_fail", "median_pass", "mw_pvalue"])
    return out.sort_values("mw_pvalue").reset_index(drop=True)


def rf_importance(X: pd.DataFrame, y: pd.Series, seed: int = 42) -> pd.Series:
    """Impurity importance from a class-balanced random forest."""
    rf = make_pipeline(
        SimpleImputer(strategy="median"),
        RandomForestClassifier(n_estimators=600, min_samples_leaf=3, class_weight="balanced_subsample",
                               n_jobs=-1, random_state=seed),
    )
    rf.fit(X, y)
    imp = rf[-1].feature_importances_
    return pd.Series(imp, index=X.columns, name="rf_importance").sort_values(ascending=False)
