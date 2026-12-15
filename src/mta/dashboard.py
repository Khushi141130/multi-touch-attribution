"""Build the results dashboard (one HTML page) from a pipeline output folder.

The page reads outputs/run_info.json, the CSV tables and the PNG charts, so it always shows
the latest run. It is served by serve.py.
"""

from __future__ import annotations

import json
from html import escape
from pathlib import Path

import pandas as pd

CSS = """
:root { --ink:#1d1d1b; --quiet:#6b6b66; --line:#e4e4df; --bg:#fafaf8; --card:#fff; --accent:#2a78d6;
        --good:#2f8f4e; --bad:#c2453c; }
* { box-sizing: border-box; }
body { margin:0; font:15px/1.5 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
       color:var(--ink); background:var(--bg); }
main { max-width:1120px; margin:0 auto; padding:32px 24px 64px; }
h1 { font-size:26px; margin:0 0 4px; }
h2 { font-size:18px; margin:40px 0 12px; }
.sub { color:var(--quiet); margin:0 0 24px; }
.headline { background:var(--card); border:1px solid var(--line); border-left:4px solid var(--accent);
            border-radius:8px; padding:16px 20px; font-size:16px; margin-bottom:24px; }
.kpis { display:grid; grid-template-columns:repeat(4, 1fr); gap:12px; }
.kpi { background:var(--card); border:1px solid var(--line); border-radius:8px; padding:14px 16px; }
.kpi .v { font-size:24px; font-weight:600; }
.kpi .l { color:var(--quiet); font-size:13px; }
img.chart { width:100%; background:#fff; border:1px solid var(--line); border-radius:8px; padding:8px; }
.grid2 { display:grid; grid-template-columns:1fr 1fr; gap:16px; }
table { width:100%; border-collapse:collapse; background:var(--card); border:1px solid var(--line);
        border-radius:8px; overflow:hidden; font-variant-numeric:tabular-nums; }
th, td { padding:9px 12px; text-align:right; border-bottom:1px solid var(--line); }
th:first-child, td:first-child { text-align:left; }
th { background:#f3f3ef; font-weight:600; font-size:13px; }
tr:last-child td { border-bottom:0; }
.up { color:var(--good); font-weight:600; } .down { color:var(--bad); font-weight:600; }
form { display:flex; flex-wrap:wrap; gap:12px; align-items:end; background:var(--card);
       border:1px solid var(--line); border-radius:8px; padding:16px; }
label { display:flex; flex-direction:column; font-size:13px; color:var(--quiet); gap:4px; }
input { font:inherit; padding:7px 10px; border:1px solid #cfcfc8; border-radius:6px; width:150px; }
button { font:inherit; font-weight:600; padding:8px 18px; border:0; border-radius:6px;
         background:var(--accent); color:#fff; cursor:pointer; }
button:disabled { opacity:.6; cursor:wait; }
.note { color:var(--quiet); font-size:13px; }
.error { background:#fdecea; border:1px solid #f3b8b2; color:#8a1f17; border-radius:8px; padding:12px 16px; margin-bottom:16px; }
.files a { margin-right:14px; }
@media (max-width:800px) { .kpis { grid-template-columns:repeat(2, 1fr); } .grid2 { grid-template-columns:1fr; } }
"""


def _money(v: float) -> str:
    return f"${v:,.0f}"


def _table(df: pd.DataFrame, cell=lambda col, v: escape(str(v))) -> str:
    head = "".join(f"<th>{escape(str(c))}</th>" for c in df.columns)
    rows = "".join(
        "<tr>" + "".join(f"<td>{cell(c, v)}</td>" for c, v in zip(df.columns, r, strict=True)) + "</tr>"
        for r in df.itertuples(index=False)
    )
    return f"<table><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table>"


def render(out_dir: str | Path, error: str | None = None) -> str:
    out = Path(out_dir)
    info = json.loads((out / "run_info.json").read_text())
    t = out / "tables"
    plan = pd.read_csv(t / "budget_plan.csv")
    cpa = pd.read_csv(t / "cost_per_conversion.csv")
    attr = pd.read_csv(t / "attribution_by_model.csv")
    goal = info["goal"]
    g = goal.lower()

    order = (
        attr[attr["attribution_model"] == "markov_chain"].sort_values("attribution_percent", ascending=False)["channel"].tolist()
    )
    models = {
        "first_touch": "First touch",
        "last_touch": "Last touch",
        "linear": "Linear",
        "time_decay": "Time decay",
        "markov_chain": "Markov chain",
    }
    wide = attr.pivot(index="channel", columns="attribution_model", values="attribution_percent").reindex(order)
    wide = wide[[m for m in models if m in wide.columns]].rename(columns=models)
    wide = wide.map(lambda v: f"{v:.0%}").reset_index().rename(columns={"channel": "Channel"})

    mk = cpa[cpa["attribution_model"] == "markov_chain"].sort_values("cost_per_conversion")
    cpa_view = pd.DataFrame(
        {
            "Channel": mk["channel"],
            f"{goal}s credited": mk["conversions_attributed"].map("{:,}".format),
            "Current spend": mk["current_spend"].map(_money),
            f"Cost per {g}": mk["cost_per_conversion"].map("${:.2f}".format),
        }
    )

    plan_view = pd.DataFrame(
        {
            "Channel": plan["channel"],
            "Budget share": plan["budget_share"].map("{:.0%}".format),
            "Markov credit": plan["credit_share"].map("{:.0%}".format),
            "Credit ÷ budget": plan["credit_to_budget"].map("{:.2f}".format),
            "Current": plan["current_spend"].map(_money),
            "Proposed": plan["proposed_spend"].map(_money),
            "Change": plan["change"],
        }
    )

    def plan_cell(col, v):
        if col == "Change":
            cls = "up" if v > 0 else "down" if v < 0 else ""
            sign = "+" if v > 0 else "−" if v < 0 else ""
            return f'<span class="{cls}">{sign}{_money(abs(v))}</span>'
        return escape(str(v))

    top_credit = order[0]
    gain, loss = plan.iloc[0], plan.iloc[-1]
    headline = (
        f"Keep the {_money(info['budget'])} budget, but move money toward <b>{escape(gain['channel'])}</b> "
        f"(+{_money(gain['change'])}) and away from <b>{escape(loss['channel'])}</b> (−{_money(abs(loss['change']))}). "
        f"The Markov chain gives {escape(top_credit)} the most credit."
    )
    v = int((out / "run_info.json").stat().st_mtime)
    charts = lambda name: f'<img class="chart" src="charts/{name}?v={v}" alt="{escape(name)}">'  # noqa: E731
    err = f'<div class="error">{escape(error)}</div>' if error else ""
    seed = "" if info.get("seed") is None else info["seed"]

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(info["title"])}: multi-touch attribution</title><style>{CSS}</style></head>
<body><main>
{err}
<h1>{escape(info["title"])}: multi-touch attribution</h1>
<p class="sub">{info["users"]:,} simulated shoppers · {info["touches"]:,} ad touches · {info["start"]} to {info["end"]} · seed {escape(str(seed))}</p>
<div class="headline">{headline}</div>
<div class="kpis">
  <div class="kpi"><div class="v">{info["users"]:,}</div><div class="l">Shoppers</div></div>
  <div class="kpi"><div class="v">{info["conversions"]:,}</div><div class="l">{escape(goal)}s</div></div>
  <div class="kpi"><div class="v">{info["conversion_rate"]:.1%}</div><div class="l">{escape(goal)} rate</div></div>
  <div class="kpi"><div class="v">{_money(info["budget"])}</div><div class="l">Total budget</div></div>
</div>

<h2>Re-run with different settings</h2>
<form action="/run" method="get" onsubmit="this.querySelector('button').disabled=true; this.querySelector('button').textContent='Running…';">
  <label>Budget ($)<input name="budget" type="number" min="100" step="100" value="{info["budget"]:.0f}"></label>
  <label>Shoppers<input name="users" type="number" min="1000" max="2000000" step="1000" value="{info["users"]}"></label>
  <label>Random seed<input name="seed" type="number" min="0" step="1" value="{escape(str(seed))}"></label>
  <button type="submit">Run</button>
  <span class="note">500,000 shoppers take about 15 seconds; 50,000 take about 2.</span>
</form>

<h2>Credit by attribution model</h2>
{charts("1_attribution_by_model.png")}
<p></p>
{_table(wide)}

<h2>Budget plan (same {_money(info["budget"])} total)</h2>
{charts("3_budget_plan.png")}
<p></p>
{_table(plan_view, plan_cell)}

<h2>Cost per {escape(g)} (Markov chain)</h2>
{_table(cpa_view)}

<h2>Customer journeys</h2>
<div class="grid2">{charts("4_transition_matrix.png")}{charts("5_conversions_by_date.png")}</div>

<h2>Files</h2>
<p class="files"><a href="summary.md">summary.md</a><a href="tables/budget_plan.csv">budget_plan.csv</a>
<a href="tables/attribution_by_model.csv">attribution_by_model.csv</a><a href="tables/cost_per_conversion.csv">cost_per_conversion.csv</a>
<a href="tables/transition_matrix.csv">transition_matrix.csv</a></p>
<p class="note">Markov chain P({escape(g)}) = {info["markov_conversion_probability"]:.2%}; observed rate = {info["conversion_rate"]:.2%}.</p>
</main></body></html>"""
