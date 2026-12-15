import dataclasses

import pandas as pd
import pytest

from mta.config import Channel, ConfigError, validate
from mta.data_generator import generate_touches


def test_same_seed_same_data(scenario):
    a = generate_touches(scenario, 500, seed=7)
    b = generate_touches(scenario, 500, seed=7)
    assert a.equals(b)


def test_generated_data_is_well_formed(scenario):
    t = generate_touches(scenario, 5_000, seed=1)
    assert t["uid"].nunique() == 5_000
    assert t.groupby("uid").size().between(1, scenario.max_touches).all()
    assert set(t["channel"]) <= set(scenario.channel_names)
    # Only the last touch of a journey can be a purchase.
    last = t.groupby("uid")["touch_order"].transform("max") == t["touch_order"]
    assert (t.loc[~last, "conversion"] == 0).all()
    # Touches move forward in time and stay inside the campaign window.
    assert t.groupby("uid")["time"].apply(lambda s: s.is_monotonic_increasing).all()
    assert t["time"].min() >= pd.Timestamp(scenario.start)
    assert t["time"].max() <= pd.Timestamp(scenario.end)
    rate = t.groupby("uid")["conversion"].max().mean()
    assert rate == pytest.approx(scenario.conversion_rate, abs=0.015)


def test_budget_shares_must_add_to_one(scenario):
    bad = dataclasses.replace(scenario, channels=scenario.channels[:-1] + (Channel("TikTok Ads", 0.05, 20, 0.5),))
    with pytest.raises(ConfigError, match="add up to"):
        validate(bad)


def test_reserved_channel_names_rejected(scenario):
    bad = dataclasses.replace(scenario, channels=scenario.channels[:-1] + (Channel("Null", 0.05, 20, 0.2),))
    with pytest.raises(ConfigError, match="cannot be"):
        validate(bad)


def test_purchases_spread_across_the_campaign(scenario):
    t = generate_touches(scenario, 20_000, seed=5)
    per_day = t.loc[t["conversion"] == 1, "time"].dt.normalize().value_counts(normalize=True)
    # 61 campaign days: an even spread is about 1.6% a day; no single day should dominate.
    assert per_day.max() < 0.05
