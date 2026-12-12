# SG-Bus-Data

Versioned Singapore bus reference data for Oculis Bus and SG-Journey-Data. **Planning and review only. No dataset is published yet.** Existing LTA releases remain unchanged.

## Responsibilities

- `providers/nus/`: NUS source register, stop and route review, operating periods and headways.
- `interchanges/`: candidate links between provider stops. Linked stops are not necessarily the same boarding stand.
- `tests/`: offline checks. Run `python3 -m unittest discover -s tests -v` from the repository root.

Bus will consume the static dataset independently. Journey must pin a compatible revision and validate walking links and timing before routing. Live arrivals belong in the service adapter, not in this repository.

## Contributing

Use a topic branch and pull request. Cite a source and effective dates for each change. Review upstream changes before accepting them. Do not commit credentials, captures, raw vehicle observations, provider responses, unlicensed posters or generated releases.

CI runs the `test` check. Production publication is reserved for the `dataset-production` environment on `main`; no publishing workflow is enabled.
