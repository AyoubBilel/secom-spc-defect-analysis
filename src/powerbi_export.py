"""Extra dashboard-ready tables derived from the main Power BI exports."""
from pathlib import Path

import numpy as np
import pandas as pd


def cpk_status(cpk: float) -> str:
    if pd.isna(cpk):
        return "Unknown"
    return "Capable (≥1.33)" if cpk >= 1.33 else "Marginal (1–1.33)" if cpk >= 1 else "Not capable (<1)"


def export_extras(pbi_dir: Path) -> None:
    cap = pd.read_csv(pbi_dir / "capability_all_sensors.csv")
    cap["cpk_status"] = cap["cpk"].map(cpk_status)
    cap.to_csv(pbi_dir / "capability_all_sensors.csv", index=False)

    spc = pd.read_csv(pbi_dir / "spc_summary.csv")
    key = spc.merge(cap[["feature", "lsl", "usl", "cp", "cpk", "pp", "ppk", "ppm_observed", "cpk_status"]],
                    on="feature", how="left")
    key.insert(1, "importance_rank", np.arange(1, len(key) + 1))
    key.to_csv(pbi_dir / "key_sensors.csv", index=False)

    fr = pd.read_csv(pbi_dir / "feature_ranking.csv")
    fr["importance_rank"] = fr["rf_importance"].rank(ascending=False, method="first").astype(int)
    fr.to_csv(pbi_dir / "feature_ranking.csv", index=False)

    wf = pd.read_csv(pbi_dir / "model_walk_forward_windows.csv", parse_dates=["start", "end"])
    wf["window_label"] = [f"W{w}: {s:%d %b}–{e:%d %b}" for w, s, e in zip(wf["window"], wf["start"], wf["end"])]
    wf.to_csv(pbi_dir / "model_walk_forward_windows.csv", index=False)


if __name__ == "__main__":
    export_extras(Path(__file__).resolve().parents[1] / "powerbi" / "data")
