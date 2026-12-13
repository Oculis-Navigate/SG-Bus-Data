# SG-Bus-Data

[NTU Omnibus reference](providers/ntu/README.md) — five Bus patterns, regular timetable bands and reviewed public display links. Independent of Journey.

Versioned Singapore bus reference data for Oculis Bus and SG-Journey-Data. [Latest LTA catalogue](https://github.com/Oculis-Navigate/SG-Bus-Data/releases/latest). [NUS reference and route geometry](providers/nus/README.md) uses a separate `nus-v1-` release channel.

Contains information from [LTA DataMall](https://datamall.lta.gov.sg/content/datamall/en/dynamic-data.html) Bus Stops, Bus Routes and Bus Services under the [Singapore Open Data Licence 1.0](https://data.gov.sg/open-data-licence). See each release manifest for the oldest source acquisition time. This is not an official timetable or live arrival feed.

## Responsibilities

- `tools/lta.py`: acquire, validate and package LTA stops, ordered calls and service profiles for both Bus and Journey. [Independent LTA release contract and rollout](providers/lta/README.md).
- `providers/nus/`: NUS source register, stop and route review, operating periods and headways.
- `interchanges/`: candidate links between provider stops. Linked stops are not necessarily the same boarding stand.
- `tests/`: offline checks. Run `python3 -m unittest discover -s tests -v` from the repository root.

Bus will consume the static dataset independently. Journey must pin a compatible revision and validate walking links and timing before routing. Live arrivals belong in the service adapter, not in this repository.

## Contributing

Use a topic branch and pull request. Cite a source and effective dates for each change. Review upstream changes before accepting them. Do not commit credentials, captures, raw vehicle observations, provider responses, unlicensed posters or generated releases.

CI runs the `test` check. The [LTA workflow](.github/workflows/build-lta.yml) is manual only. Publication requires `main`, `publish=true`, repository variable `ALLOW_LTA_RELEASE=true` and the protected `dataset-production` environment. Reserve stable latest for `lta-v1-*`; any future NUS releases must use an independent channel (`--prerelease --latest=false`). No Journey release, graph or credentials are needed to build LTA.
