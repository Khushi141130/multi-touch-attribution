"""Report charts, saved as PNG files.

Style: heuristic models in greys, the Markov chain (the model the budget follows) in blue.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ACCENT = "#2a78d6"
REFERENCE = "#333333"
MODEL_STYLE = {
    "first_touch": ("First touch", "#e1e1dc"),
    "last_touch": ("Last touch", "#c4c4bb"),
    "linear": ("Linear", "#a5a59c"),
    "time_decay": ("Time decay", "#85857d"),
    "markov_chain": ("Markov chain", ACCENT),
}

plt.rcParams.update(
    {
        "font.size": 11,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.titleweight": "bold",
        "axes.titlesize": 13,
        "axes.titlelocation": "left",
        "figure.dpi": 110,
    }
)


def _pct(v: float) -> str:
    return f"{v * 100:.0f}%"


def _save(fig, path: Path) -> Path:
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def attribution_by_model(attribution: pd.DataFrame, budget_shares: dict[str, float], title: str, path: Path) -> Path:
    models = [m for m in MODEL_STYLE if m in set(attribution["attribution_model"])]
    pivot = attribution.pivot(index="channel", columns="attribution_model", values="attribution_percent")
    pivot = pivot.sort_values("markov_chain", ascending=False)[models]
    n_ch, n_m = pivot.shape
    width = 0.8 / n_m
    x = np.arange(n_ch)
    fig, ax = plt.subplots(figsize=(12, 5.5))
    for i, m in enumerate(models):
        label, color = MODEL_STYLE[m]
        xs = x - 0.4 + width * (i + 0.5)
        bars = ax.bar(xs, pivot[m], width * 0.92, color=color, label=label)
        if m == "markov_chain":
            ax.bar_label(bars, labels=[_pct(v) for v in pivot[m]], padding=3, fontsize=10, fontweight="bold")
    for i, ch in enumerate(pivot.index):
        share = budget_shares.get(ch)
        if share is not None:
            ax.hlines(share, x[i] + 0.42, x[i] + 0.52, colors=REFERENCE, linewidth=3)
            ax.text(x[i] + 0.47, share + 0.006, _pct(share), ha="center", fontsize=9, color=REFERENCE)
    ax.plot([], [], color=REFERENCE, linewidth=3, label="Current budget share")
    ax.set_xticks(x, pivot.index)
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
    ax.set_ylabel("Share of purchases credited")
    ax.set_title(title)
    ax.legend(ncol=len(models) + 1, frameon=False, loc="upper right", fontsize=9.5)
    ax.set_ylim(0, max(pivot.max().max(), max(budget_shares.values())) * 1.25)
    return _save(fig, path)


def cost_per_conversion(cpa: pd.DataFrame, goal: str, title: str, path: Path) -> Path:
    mk = cpa[cpa["attribution_model"] == "markov_chain"].sort_values("cost_per_conversion")
    fig, ax = plt.subplots(figsize=(10, 4.5))
    colors = [ACCENT if i == 0 else MODEL_STYLE["time_decay"][1] for i in range(len(mk))]
    bars = ax.barh(mk["channel"], mk["cost_per_conversion"], color=colors)
    ax.bar_label(bars, labels=[f"${v:,.2f}" for v in mk["cost_per_conversion"]], padding=4)
    ax.invert_yaxis()
    ax.set_xlabel(f"Cost per {goal.lower()} ($, Markov chain credit)")
    ax.set_title(title)
    ax.set_xlim(0, mk["cost_per_conversion"].max() * 1.2)
    return _save(fig, path)


def budget_plan(plan: pd.DataFrame, title: str, path: Path) -> Path:
    p = plan.sort_values("proposed_spend", ascending=False)
    x = np.arange(len(p))
    fig, ax = plt.subplots(figsize=(11, 5))
    ax.bar(x - 0.2, p["current_spend"], 0.38, color=MODEL_STYLE["last_touch"][1], label="Current spend")
    bars = ax.bar(x + 0.2, p["proposed_spend"], 0.38, color=ACCENT, label="Proposed spend")
    ax.bar_label(bars, labels=[f"{'+' if c >= 0 else '−'}${abs(c):,.0f}" for c in p["change"]], padding=3, fontsize=10)
    ax.set_xticks(x, p["channel"])
    ax.yaxis.set_major_formatter(matplotlib.ticker.StrMethodFormatter("${x:,.0f}"))
    ax.set_title(title)
    ax.legend(frameon=False)
    ax.set_ylim(0, max(p["proposed_spend"].max(), p["current_spend"].max()) * 1.18)
    return _save(fig, path)


def transition_heatmap(tp: pd.DataFrame, title: str, path: Path) -> Path:
    pivot = tp.pivot(index="start_state", columns="end_state", values="probability").fillna(0.0)
    rows = ["Start"] + sorted(r for r in pivot.index if r != "Start")
    cols = sorted(c for c in pivot.columns if c not in ("Conversion", "Null")) + [
        c for c in ("Conversion", "Null") if c in pivot.columns
    ]
    pivot = pivot.reindex(index=rows, columns=cols, fill_value=0.0)
    fig, ax = plt.subplots(figsize=(11, 5.5))
    vmax = max(0.3, float(pivot.to_numpy().max()))
    im = ax.imshow(pivot.to_numpy(), cmap="Blues", vmin=0, vmax=vmax)
    for i in range(len(rows)):
        for j in range(len(cols)):
            v = pivot.iat[i, j]
            text = f"{v:.3f}" if 0 < v < 0.05 else f"{v:.2f}"
            ax.text(j, i, text, ha="center", va="center", fontsize=9, color="white" if v > 0.6 * vmax else "#222")
    ax.set_xticks(range(len(cols)), cols, rotation=20, ha="right")
    ax.set_yticks(range(len(rows)), rows)
    ax.set_xlabel("Next step")
    ax.set_ylabel("From")
    ax.set_title(title)
    fig.colorbar(im, ax=ax, shrink=0.8, label="Transition probability")
    return _save(fig, path)


def conversions_by_date(daily: pd.DataFrame, goal: str, title: str, path: Path) -> Path:
    fig, ax = plt.subplots(figsize=(11, 4.2))
    ax.plot(daily["date"], daily["conversions"], color=ACCENT, linewidth=2)
    ax.set_ylabel(f"{goal}s per day")
    ax.set_title(title)
    ax.set_ylim(0, daily["conversions"].max() * 1.15)
    fig.autofmt_xdate()
    return _save(fig, path)
