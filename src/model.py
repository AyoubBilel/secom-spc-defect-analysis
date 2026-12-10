"""Failure prediction: which units will fail the in-house test?"""
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, confusion_matrix, fbeta_score,
                             precision_recall_curve, precision_score, recall_score, roc_auc_score)
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


def time_split(df: pd.DataFrame, test_frac: float = 0.25):
    """Train on earlier production, test on the most recent units (no look-ahead)."""
    cut = int(len(df) * (1 - test_frac))
    return df.iloc[:cut], df.iloc[cut:]


def make_models(seed: int = 42) -> dict:
    return {
        "Logistic regression": make_pipeline(
            SimpleImputer(strategy="median"), StandardScaler(),
            LogisticRegression(C=0.1, class_weight="balanced", max_iter=3000)),
        "Random forest": make_pipeline(
            SimpleImputer(strategy="median"),
            RandomForestClassifier(n_estimators=500, min_samples_leaf=3, max_features="sqrt",
                                   class_weight="balanced_subsample", n_jobs=-1, random_state=seed)),
        "Gradient boosting": make_pipeline(
            SimpleImputer(strategy="median"),
            HistGradientBoostingClassifier(learning_rate=0.05, max_iter=300, max_leaf_nodes=15,
                                           l2_regularization=1.0, class_weight="balanced",
                                           random_state=seed)),
    }


def compare_models(models: dict, X: pd.DataFrame, y: pd.Series, seed: int = 42):
    """5-fold stratified CV on the training period. Returns a score table and out-of-fold probabilities."""
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=seed)
    rows, oof = [], {}
    for name, m in models.items():
        p = cross_val_predict(m, X, y, cv=cv, method="predict_proba")[:, 1]
        oof[name] = p
        rows.append({"model": name, "cv_roc_auc": roc_auc_score(y, p),
                     "cv_pr_auc": average_precision_score(y, p)})
    return pd.DataFrame(rows).sort_values("cv_roc_auc", ascending=False).reset_index(drop=True), oof


def best_threshold(y, p, beta: float = 2.0) -> float:
    """Probability cut-off maximising F-beta. beta = 2 weighs catching failures above false alarms."""
    prec, rec, thr = precision_recall_curve(y, p)
    f = (1 + beta**2) * prec * rec / np.clip(beta**2 * prec + rec, 1e-12, None)
    return float(thr[np.nanargmax(f[:-1])])


def evaluate(y, p, threshold: float) -> dict:
    pred = (p >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    return {
        "roc_auc": roc_auc_score(y, p), "pr_auc": average_precision_score(y, p),
        "baseline_pr_auc": float(np.mean(y)), "threshold": threshold,
        "recall": recall_score(y, pred, zero_division=0),
        "precision": precision_score(y, pred, zero_division=0),
        "f2": fbeta_score(y, pred, beta=2, zero_division=0),
        "tp": int(tp), "fp": int(fp), "fn": int(fn), "tn": int(tn),
        "flagged_pct": float(pred.mean() * 100),
    }


def walk_forward(models: dict, df: pd.DataFrame, cols: list[str], start: float = 0.5,
                 n_windows: int = 4, seed: int = 42):
    """Expanding-window backtest: train on everything before a window, predict the window, roll on.

    This mimics retraining a model on the line as production goes on, and exposes drift that
    shuffled cross-validation hides. Each window's alarm threshold is chosen from out-of-fold
    predictions on that window's own training data, so no future information is used.
    """
    n = len(df)
    edges = np.linspace(int(n * start), n, n_windows + 1).astype(int)
    preds, rows = [], []
    for w, (a, b) in enumerate(zip(edges[:-1], edges[1:]), start=1):
        tr, te = df.iloc[:a], df.iloc[a:b]
        for name, m in models.items():
            cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=seed)
            oof = cross_val_predict(m, tr[cols], tr["is_fail"], cv=cv, method="predict_proba")[:, 1]
            thr = best_threshold(tr["is_fail"], oof)
            p = m.fit(tr[cols], tr["is_fail"]).predict_proba(te[cols])[:, 1]
            rows.append({"model": name, "window": w, "start": te["timestamp"].iloc[0],
                         "end": te["timestamp"].iloc[-1], "units": len(te),
                         "fails": int(te["is_fail"].sum()), **evaluate(te["is_fail"], p, thr)})
            preds.append(pd.DataFrame({"unit_id": te["unit_id"].to_numpy(), "model": name, "window": w,
                                       "is_fail": te["is_fail"].to_numpy(), "fail_probability": p,
                                       "predicted_fail": (p >= thr).astype(int)}))
    return pd.DataFrame(rows), pd.concat(preds, ignore_index=True)
