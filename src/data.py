"""Load and clean the UCI SECOM semiconductor manufacturing dataset."""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"


def load_secom(raw_dir: Path = RAW_DIR) -> pd.DataFrame:
    """Return one row per production unit, sorted by time.

    Columns: unit_id, timestamp, is_fail (1 = failed in-house test), F000..F589 (sensor readings).
    """
    X = pd.read_csv(raw_dir / "secom.data", sep=r"\s+", header=None, na_values="NaN")
    X.columns = [f"F{i:03d}" for i in range(X.shape[1])]

    rows = []
    for line in (raw_dir / "secom_labels.data").read_text().splitlines():
        if line.strip():
            label, ts = line.split(maxsplit=1)
            rows.append((int(label), ts.strip().strip('"')))
    labels = pd.DataFrame(rows, columns=["label_raw", "timestamp"])
    labels["timestamp"] = pd.to_datetime(labels["timestamp"], format="%d/%m/%Y %H:%M:%S")

    df = pd.concat([labels, X], axis=1).copy()
    df.insert(0, "unit_id", np.arange(1, len(df) + 1))
    df.insert(2, "is_fail", (df["label_raw"] == 1).astype(int))
    df = df.drop(columns="label_raw")
    return df.sort_values(["timestamp", "unit_id"]).reset_index(drop=True)


def feature_columns(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if c.startswith("F")]


def clean_features(df: pd.DataFrame, missing_max: float = 0.5) -> tuple[list[str], dict]:
    """Drop sensors that are mostly missing or never vary. Uses no labels."""
    cols = feature_columns(df)
    miss = df[cols].isna().mean()
    not_missing = miss[miss <= missing_max].index
    nunique = df[not_missing].nunique()
    keep = nunique[nunique > 1].index.tolist()
    report = {
        "features_raw": len(cols),
        "dropped_high_missing": int((miss > missing_max).sum()),
        "dropped_constant": int(len(not_missing) - len(keep)),
        "features_kept": len(keep),
        "overall_missing_pct": round(float(df[cols].isna().mean().mean() * 100), 2),
    }
    return keep, report


def phase1_mask(df: pd.DataFrame, frac: float = 0.5) -> pd.Series:
    """True for the first `frac` of production (chronological): the SPC baseline period."""
    cut = int(len(df) * frac)
    return pd.Series(np.arange(len(df)) < cut, index=df.index)
