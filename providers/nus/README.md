# NUS internal shuttles

Source register for review, not a claim of redistribution rights:

- [NUS Campus Map](https://map.nus.edu.sg/main/mobile/shuttle_routes): route and public stop number associations.
- [NUS campus transportation](https://uci.nus.edu.sg/campus-life/campus-services/transportation/internal-shuttle-bus/): verify poster revisions, service periods and frequency ranges.
- [LTA DataMall](https://datamall.lta.gov.sg/): public stop identities and public service membership.

`../../interchanges/nus-lta.csv` is a **draft review queue**, not a routing asset. Its initial short-code candidates were reconciled against the [Terminus stop list](https://github.com/rcnsh/terminus/blob/HEAD/apps/api/data/stops.json) and NUS Campus Map. Revalidate against current provider inputs before release. Check terminal bays at KRB, coordinate discrepancies at UHALL and S17, and the pickup location at BG-MRT. KV is unresolved. Empty LTA codes are not evidence that transfers are impossible.

## Planned inputs

- `stops.json` and `routes.json`: parent IDs, directed berths, ordered visits and explicit pickup/drop-off. Never continue a ride through a terminal.
- `headways/`: reviewed frequency bands per pattern, operating period and day type. Verify OCR against the original table. First/last times alone do not establish frequency.
- `calendar.json`: operating period date ranges and exceptions only, not the entire university calendar.
- `sources.json`: source revisions, applicability dates, review status and attribution.

No candidate link implies shared boarding, a zero-minute transfer or permission to merge saved stops.
