"""Run the whole attribution pipeline end to end.

Steps:
    1. generate   simulate shopper touches
    2. journeys   one path per shopper
    3. heuristics first-touch, last-touch, linear, time-decay credit
    4. markov     transition matrix, removal effects, Markov credit
    5. budget     cost per purchase and the proposed budget split
    6. report     tables (CSV), charts (PNG) and summary.md
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from . import charts
from .budget import cost_per_conversion, spend_plan
from .config import Scenario
from .data_generator import generate_touches
from .heuristics import heuristic_attribution
from .journeys import build_journeys
from .markov import markov_attribution, transition_counts, transition_probabilities


@dataclass
class Results:
    scenario: Scenario
    budget: float
    n_users: int
    n_touches: int
    n_conversions: int
    markov_conversion_probability: float
    attribution: pd.DataFrame
    markov: pd.DataFrame
    transitions: pd.DataFrame
    cpa: pd.DataFrame
    plan: pd.DataFrame
    daily: pd.DataFrame
    files: list[Path] = field(default_factory=list)

    @property
    def conversion_rate(self) -> float:
        return self.n_conversions / self.n_users


def _step(name: str, log):
    log(f"\n=== {name}")
    return time.perf_counter()


def run(
    sc: Scenario,
    n_users: int = 500_000,
    seed: int | None = 42,
    budget: float | None = None,
    out_dir: str | Path = "outputs",
    save_raw: bool = False,
    verbose: bool = True,
) -> Results:
    log = print if verbose else (lambda *a, **k: None)
    total_budget = sc.budget if budget is None else budget
    out = Path(out_dir)
    tables, figs = out / "tables", out / "charts"
    for d in (tables, figs):
        d.mkdir(parents=True, exist_ok=True)

    t0 = _step("1. Generate shopper touches", log)
    touches = generate_touches(sc, n_users, seed)
    log(f"  {len(touches):,} touches for {n_users:,} shoppers ({time.perf_counter() - t0:.1f}s)")
    files: list[Path] = []
    if save_raw:
        (out / "data").mkdir(exist_ok=True)
        raw = out / "data" / "touches.csv"
        touches.to_csv(raw, index=False)
        files.append(raw)

    t0 = _step("2. Build journeys", log)
    journeys = build_journeys(touches)
    n_conv = int(journeys["conversion"].sum())
    log(f"  {n_conv:,} {sc.goal.lower()}s ({n_conv / n_users:.1%}) ({time.perf_counter() - t0:.1f}s)")

    t0 = _step("3. Heuristic attribution", log)
    heur = heuristic_attribution(touches, journeys, sc.time_decay_half_life_days, sc.channel_names)
    log(f"  first touch, last touch, linear, time decay ({time.perf_counter() - t0:.1f}s)")

    t0 = _step("4. Markov chain attribution", log)
    tp = transition_probabilities(transition_counts(journeys["path"]))
    markov, p_conv = markov_attribution(tp, sc.channel_names)
    log(f"  P({sc.goal.lower()}) from the chain: {p_conv:.2%} (observed {n_conv / n_users:.2%})")
    log(f"  ({time.perf_counter() - t0:.1f}s)")

    attribution = pd.concat(
        [heur, markov.assign(attribution_model="markov_chain")[["attribution_model", "channel", "attribution_percent"]]],
        ignore_index=True,
    )

    t0 = _step("5. Budget plan", log)
    cpa = cost_per_conversion(sc, attribution, n_conv, total_budget)
    plan = spend_plan(sc, markov, total_budget)
    daily = (
        touches.loc[touches["conversion"] == 1, "time"]
        .dt.normalize()
        .value_counts()
        .sort_index()
        .rename_axis("date")
        .reset_index(name="conversions")
    )
    log(f"  ({time.perf_counter() - t0:.1f}s)")

    res = Results(sc, total_budget, n_users, len(touches), n_conv, p_conv, attribution, markov, tp, cpa, plan, daily, files)

    t0 = _step("6. Write tables, charts and summary", log)
    for name, df in {
        "attribution_by_model": attribution,
        "markov_removal_effects": markov,
        "transition_matrix": tp,
        "cost_per_conversion": cpa,
        "budget_plan": plan,
        "conversions_by_date": daily,
    }.items():
        p = tables / f"{name}.csv"
        df.to_csv(p, index=False)
        files.append(p)

    top = plan.iloc[0]
    files += [
        charts.attribution_by_model(
            attribution,
            sc.budget_shares,
            f"{sc.title}: share of {n_conv:,} {sc.goal.lower()}s credited to each channel",
            figs / "1_attribution_by_model.png",
        ),
        charts.cost_per_conversion(
            cpa, sc.goal, f"{sc.title}: cost per {sc.goal.lower()} by channel", figs / "2_cost_per_conversion.png"
        ),
        charts.budget_plan(
            plan, f"{sc.title}: move budget to {top['channel']} (same ${total_budget:,.0f} total)", figs / "3_budget_plan.png"
        ),
        charts.transition_heatmap(tp, f"{sc.title}: where shoppers go next", figs / "4_transition_matrix.png"),
        charts.conversions_by_date(daily, sc.goal, f"{sc.title}: {sc.goal.lower()}s per day", figs / "5_conversions_by_date.png"),
    ]
    summary = out / "summary.md"
    summary.write_text(render_summary(res))
    files.append(summary)
    info = out / "run_info.json"
    info.write_text(
        json.dumps(
            {
                "title": sc.title,
                "goal": sc.goal,
                "users": n_users,
                "touches": len(touches),
                "conversions": n_conv,
                "conversion_rate": n_conv / n_users,
                "markov_conversion_probability": p_conv,
                "budget": total_budget,
                "seed": seed,
                "start": sc.start.isoformat(),
                "end": sc.end.isoformat(),
                "channels": sc.channel_names,
            },
            indent=2,
        )
    )
    files.append(info)
    log(f"  {len(files)} files in {out.resolve()} ({time.perf_counter() - t0:.1f}s)")
    res.files = files
    return res


def _md_table(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    lines = ["| " + " | ".join(cols) + " |", "| " + " | ".join("---" for _ in cols) + " |"]
    lines += ["| " + " | ".join(str(v) for v in row) + " |" for row in df.itertuples(index=False)]
    return "\n".join(lines)


def render_summary(r: Results) -> str:
    sc = r.scenario
    order = r.markov.sort_values("attribution_percent", ascending=False)["channel"].tolist()
    wide = (
        r.attribution.pivot(index="channel", columns="attribution_model", values="attribution_percent")
        .reindex(order)[["first_touch", "last_touch", "linear", "time_decay", "markov_chain"]]
        .map(lambda v: f"{v:.0%}")
        .reset_index()
    )
    wide.columns = ["Channel", "First touch", "Last touch", "Linear", "Time decay", "Markov chain"]
    mk = r.cpa[r.cpa["attribution_model"] == "markov_chain"].sort_values("cost_per_conversion")
    cpa = pd.DataFrame(
        {
            "Channel": mk["channel"],
            f"{sc.goal}s credited": mk["conversions_attributed"].map("{:,}".format),
            f"Cost per {sc.goal.lower()} ($)": mk["cost_per_conversion"].map("{:.2f}".format),
        }
    )
    plan = pd.DataFrame(
        {
            "Channel": r.plan["channel"],
            "Budget share": r.plan["budget_share"].map("{:.0%}".format),
            "Markov credit": r.plan["credit_share"].map("{:.0%}".format),
            "Credit ÷ budget": r.plan["credit_to_budget"].map("{:.2f}".format),
            "Current ($)": r.plan["current_spend"].map("{:,.0f}".format),
            "Proposed ($)": r.plan["proposed_spend"].map("{:,.0f}".format),
            "Change ($)": r.plan["change"].map("{:+,.0f}".format),
        }
    )
    gain, loss = r.plan.iloc[0], r.plan.iloc[-1]
    top_share = r.markov.set_index("channel").loc[order[0], "attribution_percent"]
    return f"""# {sc.title}: multi-touch attribution results

{r.n_users:,} simulated shoppers, {r.n_touches:,} ad touches, {r.n_conversions:,} {sc.goal.lower()}s ({r.conversion_rate:.1%}),
{sc.start:%d %b %Y} to {sc.end:%d %b %Y}, budget ${r.budget:,.0f}.

**Headline:** the Markov chain gives {order[0]} the most credit ({top_share:.0%}).
The biggest moves are +${gain["change"]:,.0f} to {gain["channel"]} and -${abs(loss["change"]):,.0f} from {loss["channel"]}.

## Share of {sc.goal.lower()}s credited, by model

{_md_table(wide)}

## Cost per {sc.goal.lower()} (Markov chain)

{_md_table(cpa)}

## Budget plan (same ${r.budget:,.0f} total)

{_md_table(plan)}

Markov chain P({sc.goal.lower()}) = {r.markov_conversion_probability:.2%}; observed rate = {r.conversion_rate:.2%}.
"""
