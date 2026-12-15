import pytest

from mta.pipeline import run


def test_pipeline_end_to_end(scenario, tmp_path):
    r = run(scenario, n_users=20_000, seed=3, out_dir=tmp_path, verbose=False)

    # Every model's credit adds up to 100%.
    sums = r.attribution.groupby("attribution_model")["attribution_percent"].sum()
    assert set(sums.index) == {"first_touch", "last_touch", "linear", "time_decay", "markov_chain"}
    assert sums.tolist() == pytest.approx([1.0] * 5)

    # The exact chain reproduces the observed purchase rate.
    assert r.markov_conversion_probability == pytest.approx(r.conversion_rate, rel=1e-9)

    # The plan moves money but keeps the total.
    assert r.plan["proposed_spend"].sum() == pytest.approx(scenario.budget, abs=1)
    assert r.plan["current_spend"].sum() == pytest.approx(scenario.budget, abs=1)

    for name in ["summary.md", "tables/budget_plan.csv", "charts/1_attribution_by_model.png", "charts/3_budget_plan.png"]:
        assert (tmp_path / name).exists(), name
