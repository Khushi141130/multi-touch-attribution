"""Load and validate a scenario file (see config/ecommerce.yaml)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

import yaml

RESERVED_STATES = {"Start", "Conversion", "Null"}


class ConfigError(ValueError):
    """Raised when a scenario file is missing a value or has an invalid one."""


@dataclass(frozen=True)
class Channel:
    name: str
    closer: float
    middle: float
    budget_share: float


@dataclass(frozen=True)
class Scenario:
    title: str
    goal: str
    conversion_rate: float
    max_touches: int
    start: date
    end: date
    budget: float
    time_decay_half_life_days: float
    channels: tuple[Channel, ...]
    mean_days_between_touches: float = 2.0

    @property
    def channel_names(self) -> list[str]:
        return [c.name for c in self.channels]

    @property
    def budget_shares(self) -> dict[str, float]:
        return {c.name: c.budget_share for c in self.channels}


def _require(raw: dict, key: str):
    if key not in raw:
        raise ConfigError(f"missing required setting '{key}'")
    return raw[key]


def scenario_from_dict(raw: dict) -> Scenario:
    channels = tuple(
        Channel(
            name=str(_require(c, "name")),
            closer=float(_require(c, "closer")),
            middle=float(_require(c, "middle")),
            budget_share=float(_require(c, "budget_share")),
        )
        for c in _require(raw, "channels")
    )
    sc = Scenario(
        title=str(_require(raw, "title")),
        goal=str(raw.get("goal", "Conversion")),
        conversion_rate=float(_require(raw, "conversion_rate")),
        max_touches=int(_require(raw, "max_touches")),
        start=date.fromisoformat(str(_require(raw, "start"))),
        end=date.fromisoformat(str(_require(raw, "end"))),
        budget=float(_require(raw, "budget")),
        time_decay_half_life_days=float(raw.get("time_decay_half_life_days", 7)),
        channels=channels,
        mean_days_between_touches=float(raw.get("mean_days_between_touches", 2)),
    )
    validate(sc)
    return sc


def validate(sc: Scenario) -> None:
    names = sc.channel_names
    if len(names) < 2:
        raise ConfigError("at least two channels are needed")
    if len(set(names)) != len(names):
        raise ConfigError("channel names must be unique")
    if RESERVED_STATES & set(names):
        raise ConfigError(f"channel names cannot be any of {sorted(RESERVED_STATES)}")
    if not 0 < sc.conversion_rate < 1:
        raise ConfigError("conversion_rate must be between 0 and 1")
    if sc.max_touches < 1:
        raise ConfigError("max_touches must be at least 1")
    if sc.end <= sc.start:
        raise ConfigError("end must be after start")
    if sc.budget <= 0:
        raise ConfigError("budget must be positive")
    if sc.mean_days_between_touches <= 0:
        raise ConfigError("mean_days_between_touches must be positive")
    if sc.time_decay_half_life_days <= 0:
        raise ConfigError("time_decay_half_life_days must be positive")
    for c in sc.channels:
        if c.closer < 0 or c.middle < 0 or c.budget_share < 0:
            raise ConfigError(f"channel '{c.name}': weights and budget_share cannot be negative")
    if sum(c.closer for c in sc.channels) <= 0 or sum(c.middle for c in sc.channels) <= 0:
        raise ConfigError("closer and middle weights cannot all be zero")
    total_share = sum(c.budget_share for c in sc.channels)
    if abs(total_share - 1.0) > 1e-6:
        raise ConfigError(f"budget_share values add up to {total_share:.4f}; they must add up to 1.0")


def load_scenario(path: str | Path) -> Scenario:
    with open(path) as f:
        raw = yaml.safe_load(f)
    if not isinstance(raw, dict):
        raise ConfigError(f"{path} does not contain a scenario")
    return scenario_from_dict(raw)
