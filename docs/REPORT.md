# Multi-touch attribution for an online store

*Project report, December 2026. All figures come from `python run.py` (500,000 shoppers, seed 42).*

## Summary

The store should keep its $20,000 budget but move about $2,000 from Influencers and TikTok Ads into Email
and Google Shopping. Influencers hold 30% of the budget but earn 22% of the credit for purchases at
$0.90 each. Email holds 10% of the budget, earns 17% of the credit and costs $0.39 per purchase.

## Problem and goal

A shopper usually sees several ads before buying, so it is hard to know which channel deserves credit
for a sale and where the next dollar should go. Simple rules give all the credit to one ad (the first or
the last) and each favours a different kind of channel. The goal is to measure each channel's real
contribution with a data-driven model and turn it into a budget split.

## Data

The data is simulated: 2,750,393 ad touches for 500,000 shoppers between 1 November and 31 December 2026.
Each shopper saw 1–10 ads, about 2 days apart. 29,859 shoppers bought (6.0%).

| Channel | Chance of being the last ad before a purchase | Weight earlier in the journey | Current budget share |
| --- | --- | --- | --- |
| Google Shopping | 0.35 | 20 | 20% |
| Retargeting Ads | 0.30 | 15 | 20% |
| Influencers | 0.15 | 30 | 30% |
| Email | 0.15 | 15 | 10% |
| TikTok Ads | 0.05 | 20 | 20% |

Influencers and TikTok Ads appear often early in a journey but rarely close the sale. Google Shopping and
Retargeting Ads are the usual last step.

## Method

1. **Generate** the shopper touches.
2. **Build journeys**: one time-ordered path per shopper, e.g. `Start > Influencers > Google Shopping > Conversion`.
3. **Rule-based credit**: first touch, last touch, linear (equal split) and time decay (7-day half-life).
4. **Markov chain**: estimate the probability of moving between every pair of states, solve for the
   overall chance of a purchase, then remove each channel in turn. The relative drop is the channel's
   removal effect, and its credit is its removal effect divided by the sum of all removal effects.
5. **Budget plan**: proposed spend = Markov credit share × $20,000.

The Markov chain is solved exactly as an absorbing chain. Its predicted purchase rate (5.97%) matches the
observed rate (5.97%), which confirms the transition model reproduces the data.

## Results

![Attribution by model](../outputs/charts/1_attribution_by_model.png)

| Channel | First touch | Last touch | Linear | Time decay | Markov chain |
| --- | --- | --- | --- | --- | --- |
| Google Shopping | 21% | 35% | 24% | 26% | 23% |
| Influencers | 28% | 15% | 26% | 24% | 22% |
| Retargeting Ads | 16% | 30% | 19% | 21% | 20% |
| TikTok Ads | 19% | 5% | 16% | 15% | 17% |
| Email | 15% | 15% | 15% | 15% | 17% |

The models agree on Email but split sharply on the rest. Last touch gives Google Shopping and Retargeting
Ads 65% between them; first touch gives Influencers and TikTok Ads 47%. Linear, time decay and the Markov
chain all spread credit more evenly because they count every step.

![Cost per purchase](../outputs/charts/2_cost_per_conversion.png)

Email brings in a purchase for $0.39 and Google Shopping for $0.58. Influencers cost the most at $0.90.

## Budget recommendation

![Budget plan](../outputs/charts/3_budget_plan.png)

| Channel | Budget share | Markov credit | Credit ÷ budget | Current ($) | Proposed ($) | Change ($) |
| --- | --- | --- | --- | --- | --- | --- |
| Email | 10% | 17% | 1.70 | 2,000 | 3,410 | +1,410 |
| Google Shopping | 20% | 23% | 1.15 | 4,000 | 4,588 | +588 |
| Retargeting Ads | 20% | 20% | 1.01 | 4,000 | 4,056 | +56 |
| TikTok Ads | 20% | 17% | 0.87 | 4,000 | 3,496 | −504 |
| Influencers | 30% | 22% | 0.74 | 6,000 | 4,450 | −1,550 |

A ratio above 1 means a channel earns more credit than its share of spend. Influencers should not be cut
to zero: they still start more journeys than any other channel and hold 22% of the credit.

## Limitations

- **Simulated data:** results follow from the chosen settings. Real store data is needed before acting.
- **Purchases, not revenue:** a channel with fewer but larger orders would be undervalued.
- **Linear budget rule:** returns usually fall as spend rises, so shifts should be tested in steps.

## Next steps

- Replace the simulator with a real export of touches (`uid, time, channel, conversion`).
- Weight purchases by order value so credit reflects revenue.
- Run the Databricks notebook and build a Databricks SQL dashboard on the gold tables.
- Test the proposed split on a small share of traffic before moving the whole budget.
