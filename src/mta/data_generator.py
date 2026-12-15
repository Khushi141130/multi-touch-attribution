"""Simulate shopper ad journeys.

Each shopper sees 1..max_touches ads. A share of shoppers (conversion_rate) buy,
and for them the last ad is drawn from the `closer` weights. Every other ad is
drawn from the `middle` weights. Ads are spaced by random gaps that average
`mean_days_between_touches`, and each journey starts at a random moment in the campaign.

The output has one row per ad touch:
    uid, time, touch_order, interaction, channel, conversion
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .config import Scenario


def _normalise(weights: list[float]) -> np.ndarray:
    w = np.asarray(weights, dtype=float)
    return w / w.sum()


def generate_touches(sc: Scenario, n_users: int, seed: int | None = None) -> pd.DataFrame:
    if n_users < 1:
        raise ValueError("n_users must be at least 1")
    rng = np.random.default_rng(seed)
    names = np.array(sc.channel_names, dtype=object)
    middle_p = _normalise([c.middle for c in sc.channels])
    closer_p = _normalise([c.closer for c in sc.channels])

    steps = rng.integers(1, sc.max_touches + 1, size=n_users)
    converts = rng.random(n_users) < sc.conversion_rate
    total = int(steps.sum())

    # Position of every touch inside its shopper's journey (0-based).
    first_row = np.cumsum(steps) - steps
    pos = np.arange(total) - np.repeat(first_row, steps)
    is_last = pos == np.repeat(steps - 1, steps)
    is_conversion = is_last & np.repeat(converts, steps)

    channel_idx = rng.choice(len(names), size=total, p=middle_p)
    channel_idx[is_conversion] = rng.choice(len(names), size=int(is_conversion.sum()), p=closer_p)

    # Timing: gaps between a shopper's ads are exponential with mean `mean_days_between_touches`.
    # The whole journey then starts at a uniform random moment that still lets it end inside the
    # campaign, so purchases spread across the window instead of piling up on the last day.
    start_s = pd.Timestamp(sc.start).value // 10**9
    end_s = pd.Timestamp(sc.end).value // 10**9
    span = float(end_s - start_s)
    gaps = rng.exponential(sc.mean_days_between_touches * 86_400, size=total)
    gaps[first_row] = 0.0
    cum = np.cumsum(gaps)
    offset = np.repeat(cum[first_row], steps)
    elapsed = cum - offset  # seconds since the shopper's first ad
    duration = elapsed[first_row + steps - 1]  # length of each journey
    scale = np.minimum(1.0, span / np.maximum(duration, 1.0))  # squeeze the rare journey longer than the window
    elapsed *= np.repeat(scale, steps)
    journey_start = start_s + rng.random(n_users) * (span - duration * scale)
    seconds = np.floor(np.repeat(journey_start, steps) + elapsed).astype("int64")

    uid_ints = rng.integers(0, 2**63, size=(n_users, 2), dtype=np.int64)
    uids = np.array([f"{a:016x}{b:016x}" for a, b in uid_ints], dtype=object)

    return pd.DataFrame(
        {
            "uid": np.repeat(uids, steps),
            "time": pd.to_datetime(seconds, unit="s"),
            "touch_order": pos + 1,
            "interaction": np.where(is_conversion, "conversion", "impression"),
            "channel": names[channel_idx],
            "conversion": is_conversion.astype("int8"),
        }
    )
