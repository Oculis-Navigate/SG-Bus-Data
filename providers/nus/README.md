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

## Academic date monitoring ([#1](https://github.com/Oculis-Navigate/SG-Bus-Data/issues/1))

`academic-anchors.json` records NUSMods starts in order: Semester 1, Semester 2, Special Term I, Special Term II. These are not shuttle operating periods or holiday dates. Run `python3 -m tools.nus_calendar` online, or use Actions → Check NUS academic dates → Run workflow. The read-only schedule targets 09:17 Singapore time on 5 January, April, July and October. If GitHub disables schedules after 60 days of public repository inactivity, re-enable the workflow and run it manually.

Changes, missing years (including upcoming AY from July), invalid data and network failures fail the check without changing releases. For a date change, verify the NUSMods revision against Registrar dates and transport notices, then update the source permalink and starts in a reviewed PR. Do not use this comparison to switch schedules automatically.
