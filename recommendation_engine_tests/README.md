# Recommendation Engine Simulation Pack

This folder contains a standalone simulation suite for the deal recommendation engine.

Why it exists:
- exercise recommendation logic without a live database
- cover edge cases that are awkward to create through real scraped data
- give us a stable place to add new scenarios as the engine evolves

Contents:
- [test_recommendation_engine.py](/Users/aadit/Downloads/foodeals/recommendation_engine_tests/test_recommendation_engine.py): 50 unit-style simulation tests against the recommendation engine
- [run_recommendation_engine_tests.py](/Users/aadit/Downloads/foodeals/recommendation_engine_tests/run_recommendation_engine_tests.py): lightweight test runner using Python `unittest`

Run locally:

```bash
cd /Users/aadit/Downloads/foodeals
source .venv/bin/activate
python recommendation_engine_tests/run_recommendation_engine_tests.py
```

Coverage areas:
- basket-threshold deal realism
- beverage and dessert exclusion rules
- shake exceptions
- bundle, free-item, fixed-price, fixed-off, and add-on deal logic
- representative item nutrition handling
- alias, exact, and fuzzy menu-item resolution
- completeness and confidence scoring
