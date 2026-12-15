"""Rule-based (heuristic) attribution models.

All functions return a long table:
    attribution_model, channel, attribution_percent
where attribution_percent is the channel's share of all purchases (shares sum to 1).

    first_touch  all credit to the first ad a buyer saw
    last_touch   all credit to the last ad before the purchase
    linear       equal credit to every ad in a buyer's journey
    time_decay   more credit to ads closer to the purchase; an ad `half_life_days`
                 before the purchase gets half the weight of the final ad
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .journeys import sort_touches


def _to_long(model: str, credit: pd.Series, n_conversions: int, channels: list[str] | None) -> pd.DataFrame:
    share = credit / n_conversions
    if channels is not None:
        share = share.reindex(channels, fill_value=0.0)
    return pd.DataFrame(
        {"attribution_model": model, "channel": share.index.astype(str), "attribution_percent": share.to_numpy(dtype=float)}
    )


def first_last_touch(journeys: pd.DataFrame, channels: list[str] | None = None) -> pd.DataFrame:
    conv = journeys[journeys["conversion"] == 1]
    n = len(conv)
    if n == 0:
        raise ValueError("no conversions in the data")
    return pd.concat(
        [
            _to_long("first_touch", conv.groupby("first_touch").size().astype(float), n, channels),
            _to_long("last_touch", conv.groupby("last_touch").size().astype(float), n, channels),
        ],
        ignore_index=True,
    )


def _converting_touches(touches: pd.DataFrame) -> pd.DataFrame:
    buyers = touches.loc[touches["conversion"] == 1, "uid"].unique()
    return sort_touches(touches[touches["uid"].isin(buyers)])


def linear(touches: pd.DataFrame, channels: list[str] | None = None) -> pd.DataFrame:
    t = _converting_touches(touches)
    n = t["uid"].nunique()
    if n == 0:
        raise ValueError("no conversions in the data")
    weight = 1.0 / t.groupby("uid")["channel"].transform("size")
    return _to_long("linear", weight.groupby(t["channel"]).sum(), n, channels)


def time_decay(touches: pd.DataFrame, half_life_days: float = 7.0, channels: list[str] | None = None) -> pd.DataFrame:
    t = _converting_touches(touches)
    n = t["uid"].nunique()
    if n == 0:
        raise ValueError("no conversions in the data")
    conv_time = t.groupby("uid")["time"].transform("max")
    age_days = (conv_time - t["time"]).dt.total_seconds() / 86_400
    raw = np.power(0.5, age_days / half_life_days)
    weight = raw / raw.groupby(t["uid"]).transform("sum")
    return _to_long("time_decay", weight.groupby(t["channel"]).sum(), n, channels)


def heuristic_attribution(
    touches: pd.DataFrame,
    journeys: pd.DataFrame,
    half_life_days: float = 7.0,
    channels: list[str] | None = None,
) -> pd.DataFrame:
    return pd.concat(
        [
            first_last_touch(journeys, channels),
            linear(touches, channels),
            time_decay(touches, half_life_days, channels),
        ],
        ignore_index=True,
    )
