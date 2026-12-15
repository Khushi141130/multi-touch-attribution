"""Turn ad touches into one journey per shopper.

A journey path reads like:
    Start > Influencers > Google Shopping > Conversion
    Start > TikTok Ads > Null              (no purchase)
"""

from __future__ import annotations

import numpy as np
import pandas as pd

SEP = " > "


def sort_touches(touches: pd.DataFrame) -> pd.DataFrame:
    return touches.sort_values(["uid", "time", "touch_order"], kind="stable").reset_index(drop=True)


def build_journeys(touches: pd.DataFrame) -> pd.DataFrame:
    t = sort_touches(touches)
    g = t.groupby("uid", sort=False)
    j = g.agg(
        channels=("channel", SEP.join),
        first_touch=("channel", "first"),
        last_touch=("channel", "last"),
        conversion=("conversion", "last"),
        n_touches=("channel", "size"),
        first_time=("time", "first"),
        last_time=("time", "last"),
    ).reset_index()
    end = np.where(j["conversion"] == 1, "Conversion", "Null")
    j["path"] = "Start" + SEP + j["channels"] + SEP + end
    return j.drop(columns="channels")[
        ["uid", "path", "first_touch", "last_touch", "conversion", "n_touches", "first_time", "last_time"]
    ]
