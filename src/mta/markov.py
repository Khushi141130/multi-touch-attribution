"""Markov chain attribution with the removal effect.

1. Count every step shoppers take between states (Start, each channel, Conversion, Null)
   and turn the counts into transition probabilities.
2. Solve the absorbing Markov chain for the probability that a shopper who starts
   at Start ends at Conversion.
3. For each channel, remove it (any step into it goes to Null instead) and solve again.
   Removal effect = (P(conversion) - P(conversion without the channel)) / P(conversion).
4. Each channel's credit = its removal effect / the sum of all removal effects.

The original Databricks accelerator walks the graph recursively and stops when a path
revisits a channel, which undercounts journeys with repeats. Here the chain is solved
exactly as a linear system, so P(conversion) matches the observed purchase rate.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .journeys import SEP

START, CONVERSION, NULL = "Start", "Conversion", "Null"


def transition_counts(paths: pd.Series) -> pd.DataFrame:
    """Count transitions in journey paths such as 'Start > A > B > Conversion'."""
    states = paths.str.split(SEP)
    pairs = states.map(lambda s: list(zip(s[:-1], s[1:], strict=True))).explode().dropna()
    df = pd.DataFrame(pairs.tolist(), columns=["start_state", "end_state"])
    return df.groupby(["start_state", "end_state"], as_index=False).size().rename(columns={"size": "count"})


def transition_probabilities(counts: pd.DataFrame) -> pd.DataFrame:
    df = counts.copy()
    df["probability"] = df["count"] / df.groupby("start_state")["count"].transform("sum")
    return df.sort_values(["start_state", "end_state"]).reset_index(drop=True)


def _without(tp: pd.DataFrame, removed: str) -> pd.DataFrame:
    df = tp.loc[tp["start_state"] != removed, ["start_state", "end_state", "probability"]].copy()
    df.loc[df["end_state"] == removed, "end_state"] = NULL
    return df.groupby(["start_state", "end_state"], as_index=False)["probability"].sum()


def conversion_probability(tp: pd.DataFrame, removed: str | None = None) -> float:
    """P(reaching Conversion from Start), optionally with one channel removed."""
    df = tp if removed is None else _without(tp, removed)
    transient = sorted(set(df["start_state"]))
    if START not in transient:
        raise ValueError("transition table has no 'Start' state")
    idx = {s: i for i, s in enumerate(transient)}
    n = len(transient)
    q = np.zeros((n, n))
    b = np.zeros(n)
    for start, end, p in df[["start_state", "end_state", "probability"]].itertuples(index=False):
        if end == CONVERSION:
            b[idx[start]] += p
        elif end in idx:
            q[idx[start], idx[end]] += p
        # Null, or a state with no outgoing steps, never converts.
    x = np.linalg.solve(np.eye(n) - q, b)
    return float(x[idx[START]])


def markov_attribution(tp: pd.DataFrame, channels: list[str] | None = None) -> tuple[pd.DataFrame, float]:
    """Return (table of channel, removal_effect, attribution_percent) and P(conversion)."""
    total = conversion_probability(tp)
    if total <= 0:
        raise ValueError("no path reaches Conversion")
    found = sorted(set(tp["start_state"]) - {START})
    names = channels if channels is not None else found
    effects = {c: (total - conversion_probability(tp, removed=c)) / total if c in found else 0.0 for c in names}
    re_sum = sum(effects.values())
    out = pd.DataFrame(
        {
            "channel": list(effects),
            "removal_effect": list(effects.values()),
            "attribution_percent": [v / re_sum for v in effects.values()],
        }
    )
    return out, total
