# SG-Bus-Data

### Passenger provider envelope v1

New release notes start with `oculis-provider-v1:` followed by one line of JSON from `python3 -m tools.provider <id> <output-directory>`. This additive contract keeps the exact asset counts, SHA-256 tag preimages and independent validation/publication gates intact (including the LTA Worker and pinned Journey consumers). Older releases need no republishing. `id`, `asset`, `bytes` and `tag` bind the network entry point; LTA's entry point in turn verifies its archive. `arrivals` describes the adapter's query scope, not a live endpoint. `capabilities` indicates possible fields, never guaranteed availability at a particular stop. Names and capabilities do not grant transport permissions, boarding equivalence or routing eligibility. Keep the attribution and limitations after the envelope.

[NTU Omnibus reference](providers/ntu/README.md) — five Bus patterns, regular timetable bands and reviewed public display links. Independent of Journey.

Versioned Singapore bus reference data for Oculis Bus and SG-Journey-Data. [Latest LTA catalogue](https://github.com/Oculis-Navigate/SG-Bus-Data/releases/latest). [NUS reference and route geometry](providers/nus/README.md) uses a separate `nus-v1-` release channel.

Contains information from [LTA DataMall](https://datamall.lta.gov.sg/content/datamall/en/dynamic-data.html) Bus Stops, Bus Routes and Bus Services under the [Singapore Open Data Licence 1.0](https://data.gov.sg/open-data-licence). See each release manifest for the oldest source acquisition time. This is not an official timetable or live arrival feed.

## Maintenance

The [Journey maintenance inbox](https://github.com/Oculis-Navigate/SG-Journey-Data/blob/main/MAINTENANCE.md) checks scheduled LTA, NTU and NUS runs and published catalogue age. The separate [Bus heartbeat](.github/workflows/watch-inbox.yml) alerts in Bus if no successful scheduled Journey inbox run is verified for 18 hours. Enable after the first scheduled inbox run. Set `DATASET_MAINTAINER` (login or `Oculis-Navigate/team`, without `@`) or verify the existing dataset-admins team. Manual heartbeat dispatch is read-only. Confirm actual delivery and external monitoring of simultaneous schedule outages.

## Responsibilities

- `tools/lta.py`: acquire, validate and package LTA stops, ordered calls and service profiles for both Bus and Journey. [Independent LTA release contract and rollout](providers/lta/README.md).
- `providers/nus/`: NUS source register, stop and route review, operating periods and headways.
- `interchanges/`: candidate links between provider stops. Linked stops are not necessarily the same boarding stand.
- `tests/`: offline checks. Run `python3 -m unittest discover -s tests -v` from the repository root.

Bus will consume the static dataset independently. Journey must pin a compatible revision and validate walking links and timing before routing. Live arrivals belong in the service adapter, not in this repository.

## Contributing

Use a topic branch and pull request. Cite a source and effective dates for each change. Review upstream changes before accepting them. Do not commit credentials, captures, raw vehicle observations, provider responses, unlicensed posters or generated releases.

CI runs the `test` check. The [LTA workflow](.github/workflows/build-lta.yml) includes Wed/Sat [read-only comparisons](providers/lta/README.md#read-only-freshness-check). Publication requires `main`, `publish=true`, repository variable `ALLOW_LTA_RELEASE=true` and the protected `dataset-production` environment. Reserve stable latest for `lta-v1-*`; any future NUS releases must use an independent channel (`--prerelease --latest=false`). No Journey release, graph or credentials are needed to build LTA.
