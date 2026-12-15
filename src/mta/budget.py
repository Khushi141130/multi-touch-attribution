"""Cost per purchase and the proposed budget split."""

from __future__ import annotations

import pandas as pd

from .config import Scenario


def current_spend(sc: Scenario, budget: float | None = None) -> pd.DataFrame:
    total = sc.budget if budget is None else budget
    return pd.DataFrame(
        {
            "channel": sc.channel_names,
            "budget_share": [c.budget_share for c in sc.channels],
            "current_spend": [round(total * c.budget_share, 2) for c in sc.channels],
        }
    )


def cost_per_conversion(sc: Scenario, attribution: pd.DataFrame, n_conversions: int, budget: float | None = None) -> pd.DataFrame:
    """Purchases credited and cost per purchase, for every model and channel."""
    spend = current_spend(sc, budget)
    df = attribution.merge(spend[["channel", "current_spend"]], on="channel", how="left")
    df["conversions_attributed"] = (df["attribution_percent"] * n_conversions).round().astype(int)
    df["cost_per_conversion"] = (
        df["current_spend"] / df["conversions_attributed"].where(df["conversions_attributed"] > 0)
    ).round(2)
    return df[["attribution_model", "channel", "current_spend", "conversions_attributed", "cost_per_conversion"]]


def spend_plan(sc: Scenario, markov: pd.DataFrame, budget: float | None = None) -> pd.DataFrame:
    """Proposed spend: each channel's share of Markov credit times the same total budget.

    credit_to_budget > 1 means the channel earns more credit than its share of spend (underfunded).
    """
    total = sc.budget if budget is None else budget
    df = current_spend(sc, budget).merge(
        markov[["channel", "attribution_percent"]].rename(columns={"attribution_percent": "credit_share"}),
        on="channel",
        how="left",
    )
    df["credit_share"] = df["credit_share"].fillna(0.0)
    df["credit_to_budget"] = (df["credit_share"] / df["budget_share"].where(df["budget_share"] > 0)).round(2)
    df["proposed_spend"] = (df["credit_share"] * total).round(2)
    df["change"] = (df["proposed_spend"] - df["current_spend"]).round(2)
    return df.sort_values("change", ascending=False).reset_index(drop=True)
