"""Multi-touch attribution for an online store.

Modules:
    config          load and validate a scenario YAML file
    data_generator  simulate shopper ad journeys
    journeys        turn touches into one path per shopper
    heuristics      first-touch, last-touch, linear and time-decay credit
    markov          Markov chain credit using the removal effect
    budget          cost per purchase and the proposed budget split
    charts          save the report charts as PNG files
    pipeline        run every step end to end
"""

__version__ = "1.0.0"
