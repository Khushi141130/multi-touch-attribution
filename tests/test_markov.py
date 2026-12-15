import pandas as pd
import pytest

from mta.markov import conversion_probability, markov_attribution, transition_counts, transition_probabilities


def _example_graph():
    """The worked example from the Databricks accelerator's Markov chain notebook."""
    rows = [
        ("Start", "Facebook", 0.2),
        ("Start", "Google", 0.8),
        ("Facebook", "Conversion", 0.8),
        ("Facebook", "Email", 0.2),
        ("Email", "Conversion", 0.1),
        ("Email", "Null", 0.9),
        ("Google", "Conversion", 0.6),
        ("Google", "Facebook", 0.4),
    ]
    return pd.DataFrame(rows, columns=["start_state", "end_state", "probability"])


def test_total_conversion_probability_matches_worked_example():
    # 0.2*0.8 + 0.2*0.2*0.1 + 0.8*0.6 + 0.8*0.4*0.8 + 0.8*0.4*0.2*0.1 = 0.9064
    assert conversion_probability(_example_graph()) == pytest.approx(0.9064)


def test_removing_facebook_matches_worked_example():
    assert conversion_probability(_example_graph(), removed="Facebook") == pytest.approx(0.48)


def test_markov_shares_sum_to_one_and_rank_channels():
    out, total = markov_attribution(_example_graph())
    assert out["attribution_percent"].sum() == pytest.approx(1.0)
    shares = out.set_index("channel")["attribution_percent"]
    assert shares["Google"] > shares["Facebook"] > shares["Email"]
    assert total == pytest.approx(0.9064)


def test_self_loops_are_handled():
    # From A: p = 0.25 + 0.5 * p, so p = 0.5.
    tp = pd.DataFrame(
        [("Start", "A", 1.0), ("A", "A", 0.5), ("A", "Conversion", 0.25), ("A", "Null", 0.25)],
        columns=["start_state", "end_state", "probability"],
    )
    assert conversion_probability(tp) == pytest.approx(0.5)


def test_transition_counts_and_probabilities():
    paths = pd.Series(["Start > A > B > Conversion", "Start > A > Null", "Start > B > Null"])
    counts = transition_counts(paths).set_index(["start_state", "end_state"])["count"]
    assert counts[("Start", "A")] == 2
    assert counts[("A", "B")] == 1
    tp = transition_probabilities(transition_counts(paths))
    assert tp.groupby("start_state")["probability"].sum().tolist() == pytest.approx([1.0, 1.0, 1.0])


def test_chain_probability_matches_observed_rate_on_paths():
    paths = pd.Series(["Start > A > Conversion"] * 3 + ["Start > A > Null"] * 7)
    tp = transition_probabilities(transition_counts(paths))
    assert conversion_probability(tp) == pytest.approx(0.3)
