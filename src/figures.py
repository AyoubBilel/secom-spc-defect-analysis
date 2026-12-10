"""Static report figures (matplotlib)."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from sklearn.metrics import precision_recall_curve, roc_curve  # noqa: E402

BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
RED = "#dc3c3d"          # status: critical (violations, failures, spec limits)
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"

plt.rcParams.update({
    "figure.dpi": 110, "savefig.dpi": 150, "savefig.bbox": "tight", "figure.facecolor": "white",
    "axes.edgecolor": GRID, "axes.labelcolor": INK2, "axes.titlecolor": INK, "axes.titlesize": 12,
    "axes.titleweight": "bold", "axes.titlelocation": "left", "axes.spines.top": False,
    "axes.spines.right": False, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
    "xtick.color": INK2, "ytick.color": INK2, "legend.frameon": False, "font.size": 10,
    "lines.linewidth": 1.5, "axes.axisbelow": True,
})


def _limit(ax, y, label, color=INK2, ls="--"):
    ax.axhline(y, color=color, ls=ls, lw=1)
    ax.annotate(label, xy=(1, y), xycoords=("axes fraction", "data"), xytext=(4, 0),
                textcoords="offset points", va="center", fontsize=8, color=INK2)


def p_chart_fig(pc, path):
    fig, ax = plt.subplots(figsize=(11, 4))
    ax.plot(pc["period"], pc["p"] * 100, color=BLUE, marker="o", ms=4, label="Daily fail rate")
    ax.step(pc["period"], pc["ucl"] * 100, where="mid", color=INK2, ls="--", lw=1, label="UCL (3 sigma)")
    _limit(ax, pc["center"].iloc[0] * 100, f"p-bar {pc['center'].iloc[0]*100:.1f}%", ls="-")
    ooc = pc[pc["out_of_control"]]
    ax.scatter(ooc["period"], ooc["p"] * 100, s=60, color=RED, zorder=5, label="Out of control")
    ax.set(title="p-chart: daily fraction of units failing the in-house test", ylabel="Fail rate (%)")
    ax.legend(loc="upper left", ncols=3)
    fig.savefig(path); plt.close(fig)


def imr_fig(d, lim, path):
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(11, 6), sharex=True, height_ratios=[2, 1])
    x = np.arange(len(d))
    a1.plot(x, d["value"], color=BLUE, lw=1, label="Reading")
    for y, lab in [(lim["ucl"], "UCL"), (lim["center"], "CL"), (lim["lcl"], "LCL")]:
        _limit(a1, y, lab, ls="-" if lab == "CL" else "--")
    v = d["any_violation"].to_numpy()
    a1.scatter(x[v], d["value"].to_numpy()[v], s=14, color=RED, zorder=5, label="Western Electric violation")
    p2_start = int((d["phase"] != "Phase I (baseline)").to_numpy().argmax())
    for a in (a1, a2):
        a.axvline(p2_start, color=INK, lw=1, ls=":")
    a1.text(p2_start, a1.get_ylim()[1], "  Phase II (monitoring) →", va="top", fontsize=8, color=INK)
    a1.set(title=f"I-MR chart: sensor {d['feature'].iloc[0]}", ylabel="Individual value")
    a1.legend(loc="upper right", ncols=2, fontsize=8)
    a2.plot(x, d["mr"], color=BLUE, lw=1)
    _limit(a2, lim["mr_ucl"], "UCL"); _limit(a2, lim["mr_bar"], "MR-bar", ls="-")
    a2.set(ylabel="Moving range", xlabel="Unit sequence (chronological)")
    fig.savefig(path); plt.close(fig)


def imr_grid_fig(charts, path):
    fig, axes = plt.subplots(3, 2, figsize=(13, 9))
    for ax, (d, lim) in zip(axes.flat, charts):
        x = np.arange(len(d))
        ax.plot(x, d["value"], color=BLUE, lw=0.8)
        for y in (lim["ucl"], lim["lcl"]):
            ax.axhline(y, color=INK2, ls="--", lw=1)
        ax.axhline(lim["center"], color=INK2, lw=1)
        v = d["any_violation"].to_numpy()
        ax.scatter(x[v], d["value"].to_numpy()[v], s=8, color=RED, zorder=5)
        ax.axvline(int((d["phase"] != "Phase I (baseline)").to_numpy().argmax()), color=INK, lw=1, ls=":")
        ax.set_title(f"{d['feature'].iloc[0]}  ·  {v.mean()*100:.0f}% of points flagged", fontsize=10)
    fig.suptitle("Individuals charts for the 6 sensors most linked to failure (red = rule violation, dotted = Phase II start)",
                 x=0.01, ha="left", fontsize=12, fontweight="bold", color=INK)
    fig.tight_layout(); fig.savefig(path); plt.close(fig)


def capability_grid_fig(df, caps, phase1, path):
    fig, axes = plt.subplots(3, 2, figsize=(13, 9))
    for ax, c in zip(axes.flat, caps.itertuples()):
        x = df.loc[~phase1, c.feature].dropna()
        lo, hi = min(c.lsl, x.quantile(0.005)), max(c.usl, x.quantile(0.995))
        pad = (hi - lo) * 0.05
        ax.hist(x.clip(lo, hi), bins=50, range=(lo, hi), color=BLUE, edgecolor="white", linewidth=0.5)
        ax.set_xlim(lo - pad, hi + pad)
        for s, lab in [(c.lsl, "LSL"), (c.usl, "USL")]:
            ax.axvline(s, color=RED, ls="--", lw=1.5)
            ax.annotate(f" {lab}", xy=(s, 0.97), xycoords=("data", "axes fraction"), ha="left", va="top",
                        fontsize=8, color=INK2)
        ax.set_title(f"{c.feature}  ·  Cp {c.cp:.2f}  ·  Cpk {c.cpk:.2f}  ·  Ppk {c.ppk:.2f}", fontsize=10)
    fig.suptitle("Phase II capability vs proxy spec limits (baseline mean ± 4σ). Cpk ≥ 1.33 = capable",
                 x=0.01, ha="left", fontsize=12, fontweight="bold", color=INK)
    fig.tight_layout(); fig.savefig(path); plt.close(fig)


def pareto_fig(pareto, path, top=15):
    head = pareto.head(top)
    other = pareto["pct_of_signals"].iloc[top:].sum()
    labels = list(head["feature"]) + [f"All other ({len(pareto) - len(head)})"]
    vals = list(head["pct_of_signals"]) + [other]
    cum = np.cumsum(vals)
    fig, ax = plt.subplots(figsize=(12, 5))
    x = np.arange(len(labels))
    ax.grid(axis="x", visible=False)
    ax.bar(x, vals, color=[BLUE] * len(head) + ["#b3b3b3"], width=0.7, label="Share of excess signals (%)")
    ax.plot(x, cum, color=ORANGE, marker="o", ms=5, lw=2, label="Cumulative %")
    ax.axhline(80, color=INK2, ls=":", lw=1)
    ax.annotate(f"{cum[top-1]:.0f}%", xy=(top - 1, cum[top - 1]), xytext=(0, 8),
                textcoords="offset points", ha="center", fontsize=9, color=INK)
    ax.set_xticks(x, labels, rotation=45, ha="right")
    ax.set(ylim=(0, 105), ylabel="Percent of excess OOC signals",
           title="Defect Pareto: sensors with excess out-of-control signals on failed units")
    ax.legend(loc="center right")
    fig.savefig(path); plt.close(fig)


def importance_fig(imp, path, top=15):
    s = imp.head(top)[::-1]
    fig, ax = plt.subplots(figsize=(8, 6))
    ax.barh(s.index, s.values, color=BLUE, height=0.65)
    ax.set(title="Root-cause shortlist: sensors that best separate failed units",
           xlabel="Random-forest importance")
    ax.grid(axis="y", visible=False)
    fig.savefig(path); plt.close(fig)


def roc_pr_fig(y, probs: dict, path):
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(12, 5))
    for (name, p), col in zip(probs.items(), [BLUE, ORANGE, AQUA]):
        fpr, tpr, _ = roc_curve(y, p)
        prec, rec, _ = precision_recall_curve(y, p)
        a1.plot(fpr, tpr, color=col, lw=2, label=name)
        a2.plot(rec, prec, color=col, lw=2, label=name)
    a1.plot([0, 1], [0, 1], color=INK2, ls=":", lw=1, label="Random guess")
    a2.axhline(np.mean(y), color=INK2, ls=":", lw=1, label=f"Base fail rate {np.mean(y)*100:.1f}%")
    a1.set(title="ROC curve (walk-forward, out-of-time)", xlabel="False positive rate", ylabel="True positive rate")
    a2.set(title="Precision-recall (walk-forward, out-of-time)", xlabel="Recall (failures caught)", ylabel="Precision")
    a1.legend(loc="lower right"); a2.legend(loc="upper right")
    fig.savefig(path); plt.close(fig)


def confusion_fig(m, title, path):
    cm = np.array([[m["tn"], m["fp"]], [m["fn"], m["tp"]]])
    fig, ax = plt.subplots(figsize=(5, 4.3))
    ax.imshow(cm, cmap="Blues")
    ax.grid(False)
    for (i, j), v in np.ndenumerate(cm):
        ax.text(j, i, str(v), ha="center", va="center", fontsize=16, fontweight="bold",
                color="white" if v > cm.max() / 2 else INK)
    ax.set_xticks([0, 1], ["Predicted pass", "Predicted fail"])
    ax.set_yticks([0, 1], ["Actual pass", "Actual fail"])
    ax.set_title(title, fontsize=11)
    fig.savefig(path); plt.close(fig)


def window_auc_fig(wf, pc, path):
    """Per-window ROC-AUC next to the number of failures in that window."""
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(12, 4.2))
    names = wf["model"].unique()
    w = np.arange(wf["window"].nunique())
    width = 0.8 / len(names)
    for i, (name, col) in enumerate(zip(names, [BLUE, ORANGE, AQUA])):
        s = wf[wf["model"] == name]
        a1.bar(w + (i - (len(names) - 1) / 2) * width, s["roc_auc"], width=width * 0.9, color=col, label=name)
    a1.axhline(0.5, color=INK2, ls=":", lw=1)
    first = wf[wf["model"] == names[0]]
    a1.set_xticks(w, [f"W{r.window}\n{r.start:%d %b}–{r.end:%d %b}" for r in first.itertuples()])
    a1.set(ylim=(0, 1.08), ylabel="ROC-AUC", title="Model skill per production window")
    a1.grid(axis="x", visible=False); a2.grid(axis="x", visible=False)
    a1.legend(loc="upper left", ncols=3, fontsize=8)
    a2.bar(w, first["fails"] / first["units"] * 100, color=RED, width=0.6)
    a2.set_xticks(w, [f"W{r.window}" for r in first.itertuples()])
    a2.set(ylabel="Fail rate (%)", title="Fail rate per window")
    fig.tight_layout(); fig.savefig(path); plt.close(fig)
