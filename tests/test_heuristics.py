import pandas as pd
import pytest

from mta.heuristics import heuristic_attribution
from mta.journeys import build_journeys


@pytest.fixture
def touches():
    # u1 buys: A on day 0, B on day 7 (the purchase). u2 buys: C only. u3 sees A and does not buy.
    t0 = pd.Timestamp("2026-11-01")
    return pd.DataFrame(
        [
            ("u1", t0, 1, "A", 0),
            ("u1", t0 + pd.Timedelta(days=7), 2, "B", 1),
            ("u2", t0 + pd.Timedelta(days=3), 1, "C", 1),
            ("u3", t0, 1, "A", 0),
        ],
        columns=["uid", "time", "touch_order", "channel", "conversion"],
    )


def _shares(df, model):
    return df[df["attribution_model"] == model].set_index("channel")["attribution_percent"]


def test_journey_paths(touches):
    j = build_journeys(touches).set_index("uid")
    assert j.loc["u1", "path"] == "Start > A > B > Conversion"
    assert j.loc["u3", "path"] == "Start > A > Null"


def test_heuristic_models(touches):
    out = heuristic_attribution(touches, build_journeys(touches), half_life_days=7, channels=["A", "B", "C"])
    assert _shares(out, "first_touch").to_dict() == pytest.approx({"A": 0.5, "B": 0.0, "C": 0.5})
    assert _shares(out, "last_touch").to_dict() == pytest.approx({"A": 0.0, "B": 0.5, "C": 0.5})
    assert _shares(out, "linear").to_dict() == pytest.approx({"A": 0.25, "B": 0.25, "C": 0.5})
    # u1: A is 7 days (one half-life) before purchase -> weights 0.5 and 1 -> 1/3 and 2/3.
    assert _shares(out, "time_decay").to_dict() == pytest.approx({"A": 1 / 6, "B": 1 / 3, "C": 0.5})


def test_every_model_sums_to_one(touches):
    out = heuristic_attribution(touches, build_journeys(touches), channels=["A", "B", "C"])
    sums = out.groupby("attribution_model")["attribution_percent"].sum()
    assert sums.tolist() == pytest.approx([1.0] * 4)
