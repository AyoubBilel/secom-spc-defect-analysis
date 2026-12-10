"""End-to-end SECOM quality analysis.

    python run_analysis.py

Writes figures to reports/figures/, a metrics summary to reports/, and tidy tables for the
Power BI dashboard to powerbi/data/.
"""
import json

import pandas as pd

from src import figures as F
from src.data import ROOT, clean_features, load_secom, phase1_mask
from src.model import compare_models, evaluate, make_models, time_split, walk_forward
from src.powerbi_export import export_extras
from src.rootcause import defect_pareto, rf_importance, univariate_screen
from src.spc import RULES, capability_study, p_chart, run_imr

SEED, N_KEY = 42, 6
FIG, REP, PBI = ROOT / "reports" / "figures", ROOT / "reports", ROOT / "powerbi" / "data"


def main():
    for d in (FIG, PBI):
        d.mkdir(parents=True, exist_ok=True)

    # 1. Data ---------------------------------------------------------------
    df = load_secom()
    cols, clean_report = clean_features(df)
    p1 = phase1_mask(df, 0.5)
    print(f"Units: {len(df)}  fails: {df.is_fail.sum()} ({df.is_fail.mean():.1%})  "
          f"{df.timestamp.min():%Y-%m-%d} -> {df.timestamp.max():%Y-%m-%d}")
    print("Cleaning:", clean_report)

    # 2. Failure-rate p-chart ----------------------------------------------
    pc = p_chart(df, "D")
    F.p_chart_fig(pc, FIG / "01_p_chart_fail_rate.png")

    # 3. Root cause: which sensors separate fails? (training period only) -------
    train, test = time_split(df, 0.25)
    imp = rf_importance(train[cols], train["is_fail"], SEED)
    uni = univariate_screen(df, cols)
    key = imp.index[:N_KEY].tolist()
    F.importance_fig(imp, FIG / "02_root_cause_importance.png")
    print("Key sensors:", key)

    # 4. SPC on key sensors -------------------------------------------------
    charts = [run_imr(df, f, p1) for f in key]
    F.imr_fig(*charts[0], FIG / "03_imr_chart_top_sensor.png")
    F.imr_grid_fig(charts, FIG / "04_imr_charts_key_sensors.png")
    spc_points = pd.concat([d for d, _ in charts], ignore_index=True)
    spc_summary = pd.DataFrame([
        {"feature": d["feature"].iloc[0], **lim,
         **{r: int(d[r].sum()) for r in RULES}, "points": len(d),
         "pct_flagged_phase2": float(d.loc[d.phase != "Phase I (baseline)", "any_violation"].mean() * 100)}
        for d, lim in charts])

    # 5. Capability ---------------------------------------------------------
    caps = pd.DataFrame([capability_study(df, f, p1) for f in key])
    F.capability_grid_fig(df, caps, p1, FIG / "05_capability_key_sensors.png")
    caps_all = pd.DataFrame([capability_study(df, f, p1) for f in cols])

    # 6. Defect Pareto ------------------------------------------------------
    pareto = defect_pareto(df, cols, p1)
    F.pareto_fig(pareto, FIG / "06_defect_pareto.png")

    # 7. Failure prediction -------------------------------------------------
    models = make_models(SEED)
    # 7a. Shuffled 5-fold CV on the first 75% of production (the usual, optimistic estimate)
    cv_table, _ = compare_models(models, train[cols], train["is_fail"], SEED)
    # 7b. Walk-forward backtest over the second half of production (the realistic estimate)
    wf, wf_preds = walk_forward(models, df, cols, start=0.5, n_windows=4, seed=SEED)
    pooled = []
    for name, g in wf_preds.groupby("model", sort=False):
        e = evaluate(g["is_fail"], g["fail_probability"], 0.5)
        pooled.append({"model": name, "wf_mean_roc_auc": wf.loc[wf.model == name, "roc_auc"].mean(),
                       "wf_mean_pr_auc": wf.loc[wf.model == name, "pr_auc"].mean(),
                       "wf_pooled_roc_auc": e["roc_auc"], "wf_pooled_pr_auc": e["pr_auc"],
                       "recall": g["predicted_fail"][g.is_fail == 1].mean(),
                       "precision": g["is_fail"][g.predicted_fail == 1].mean(),
                       "flagged_pct": g["predicted_fail"].mean() * 100,
                       "tp": int(((g.predicted_fail == 1) & (g.is_fail == 1)).sum()),
                       "fp": int(((g.predicted_fail == 1) & (g.is_fail == 0)).sum()),
                       "fn": int(((g.predicted_fail == 0) & (g.is_fail == 1)).sum()),
                       "tn": int(((g.predicted_fail == 0) & (g.is_fail == 0)).sum())})
    model_table = cv_table.merge(pd.DataFrame(pooled), on="model")
    model_table = model_table.sort_values("wf_mean_roc_auc", ascending=False).reset_index(drop=True)
    model_table["base_fail_rate"] = wf_preds.groupby("model")["is_fail"].mean().iloc[0]
    best = model_table["model"].iloc[0]
    bm = model_table.iloc[0].to_dict()
    probs = {n: g["fail_probability"].to_numpy() for n, g in wf_preds.groupby("model", sort=False)}
    y_wf = wf_preds[wf_preds.model == best]["is_fail"].to_numpy()
    F.roc_pr_fig(y_wf, probs, FIG / "07_roc_pr_curves.png")
    F.window_auc_fig(wf, pc, FIG / "08_walk_forward_windows.png")
    F.confusion_fig(bm, f"{best}: walk-forward predictions\n(units {len(y_wf)}, second half of production)",
                    FIG / "09_confusion_matrix.png")
    print(model_table.round(3).to_string())
    print(wf[["model", "window", "start", "end", "fails", "roc_auc", "pr_auc"]].round(3).to_string())

    # 8. Power BI tables ------------------------------------------------------
    units = df[["unit_id", "timestamp", "is_fail"] + key].copy()
    units["result"] = units["is_fail"].map({0: "Pass", 1: "Fail"})
    units["date"] = units["timestamp"].dt.date
    units["phase"] = p1.map({True: "Phase I (baseline)", False: "Phase II (monitoring)"})
    best_preds = wf_preds[wf_preds.model == best][["unit_id", "window", "fail_probability", "predicted_fail"]]
    units = units.merge(best_preds, on="unit_id", how="left")  # blank = unit was only used for training
    units.to_csv(PBI / "fact_units.csv", index=False)
    spc_points.to_csv(PBI / "spc_points.csv", index=False)
    spc_summary.to_csv(PBI / "spc_summary.csv", index=False)
    caps_all.to_csv(PBI / "capability_all_sensors.csv", index=False)
    pareto.to_csv(PBI / "defect_pareto.csv", index=False)
    pc.to_csv(PBI / "p_chart_daily.csv", index=False)
    model_table.to_csv(PBI / "model_metrics.csv", index=False)
    wf.to_csv(PBI / "model_walk_forward_windows.csv", index=False)
    imp.rename_axis("feature").reset_index().merge(uni, on="feature").to_csv(
        PBI / "feature_ranking.csv", index=False)
    export_extras(PBI)

    # 9. Summary ------------------------------------------------------------
    summary = {
        "units": len(df), "fails": int(df.is_fail.sum()), "fail_rate_pct": round(df.is_fail.mean() * 100, 2),
        "date_range": [f"{df.timestamp.min():%Y-%m-%d}", f"{df.timestamp.max():%Y-%m-%d}"],
        "cleaning": clean_report,
        "p_chart": {"days": len(pc), "days_out_of_control": int(pc.out_of_control.sum()),
                    "p_bar_pct": round(pc.center.iloc[0] * 100, 2)},
        "key_sensors": key,
        "capability_key": caps[["feature", "cp", "cpk", "pp", "ppk", "ppm_observed"]].round(2).to_dict("records"),
        "capability_all": {"sensors": len(caps_all),
                           "cpk_below_1": int((caps_all.cpk < 1).sum()),
                           "cpk_below_1_33": int((caps_all.cpk < 1.33).sum())},
        "spc_pct_flagged_phase2": spc_summary.set_index("feature")["pct_flagged_phase2"].round(1).to_dict(),
        "pareto": {"associated_sensors": len(pareto),
                   "top15_cum_pct": round(float(pareto.cumulative_pct.iloc[min(14, len(pareto) - 1)]), 1),
                   "sensors_for_80pct": int((pareto.cumulative_pct < 80).sum() + 1),
                   "top5": pareto.head(5)[["feature", "failed_units_with_signal", "excess_signals", "lift"]].round(2).to_dict("records")},
        "best_model": best,
        "models": model_table.round(3).to_dict("records"),
        "walk_forward_windows": wf.round(3).to_dict("records"),
    }
    (REP / "summary.json").write_text(json.dumps(summary, indent=2, default=str))
    print(json.dumps({k: summary[k] for k in ("p_chart", "capability_all", "pareto", "best_model")}, indent=2))


if __name__ == "__main__":
    main()
