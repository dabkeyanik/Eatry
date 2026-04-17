# App Feature Tests

This folder holds the reusable app test assets for the Flutter client:

- `fixtures/`: stable JSON payloads that mirror the backend v2 contract
- `support/`: fake services and test helpers shared by widget and integration tests
- `scripts/`: convenience runners for the suite

The Flutter test entrypoints still live under `test/` and `integration_test/`
so standard tooling keeps working, but those files intentionally stay thin and
reuse the assets in this folder.
