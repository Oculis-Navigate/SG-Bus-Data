# NUS internal shuttles

## Oculis v1 reference

[Reviewed NUS Campus Map geometry](GEOMETRY.md) is included for all eight services. Each release rechecks the ordered stops, direction and cumulative distances. Ambiguous calls retain fallback timing weights.

Run `python3 -m unittest discover -s tests` and `python3 -m tools.campus_pack --check-mom --output /new/path/NUS.json` from the repository root. The file is canonical UTF-8; its SHA-256 gives the immutable `nus-v1-<hash>` tag. The manual workflow requires main, an explicit publish input, the dataset-production environment and `ALLOW_NUS_RELEASE=true`. It uses a prerelease to keep LTA as the only GitHub latest channel. Never replace the contents of an existing tag. On correction publish a new reviewed generation. The v1 native reader requires the original stop IDs, links and ordered call codes; network changes need a compatibility review.

The quarterly calendar check compares the current and next annual MOM ICS files with `calendars/singapore.json`. Review changes including exceptional public holidays; do not drop the prior year near midnight. Sunday observances add the following Monday. Term starts at each main semester and includes recess, reading and exams through the 17th Saturday. Orientation and special terms use Vacation. No extrapolation beyond the covered academic year.

`running-times/2026-12-13.json` contains only anonymous adjacent pass intervals (seconds, Sunday vacation morning, 69 samples across 34 directed intervals). Not GPS points, passenger events or official timings. Add a separate file per independently reviewed capture against the matching network hash. Calibration uses the median seconds per metre of repeated interior intervals. Individual repeated service-specific medians are blended with two prior passes; singletons and terminal layovers do not train that segment. Chord lengths are weights, not road distances. K uses the published 16-minute outbound interval; P preserves every trip’s timing anchors and OTH layover. Interpolations are estimates, not measured driving speeds. The small Sunday sample is not a peak, term or reliability study.

The older source review below is provenance, not a claim of stand equivalence.

Source register for review, not a claim of redistribution rights:

- [NUS Campus Map](https://map.nus.edu.sg/main/mobile/shuttle_routes): route and public stop number associations.
- [NUS campus transportation](https://uci.nus.edu.sg/campus-life/campus-services/transportation/internal-shuttle-bus/): verify poster revisions, service periods and frequency ranges.
- [LTA DataMall](https://datamall.lta.gov.sg/): public stop identities and public service membership.

`../../interchanges/nus-lta.csv` is a **draft review queue**, not a routing asset. Its initial short-code candidates were reconciled against the [Terminus stop list](https://github.com/rcnsh/terminus/blob/HEAD/apps/api/data/stops.json) and NUS Campus Map. Revalidate against current provider inputs before release. Check terminal bays at KRB, coordinate discrepancies at UHALL and S17, and the pickup location at BG-MRT. KV is unresolved. Empty LTA codes are not evidence that transfers are impossible.

## Offline review (Python 3.9+, repository root)

```sh
python3 -m unittest discover -s tests -v
python3 -m tools.nus
# Optional: use a trusted, pinned LTA release and a new scratch directory.
tag=lta-v1-c6f2143c912b4cf1341025b37ad6eb7846b745699ea18d215c4a81b4598f1438
gh release download "$tag" -D /scratch/lta
python3 -m tools.nus --lta /scratch/lta --lta-tag "$tag" --preview /scratch/nus.json.gz
```

The tagged preview verifies the manifest hash, asset sizes and hashes, LTA schema, row counts and routing fingerprint. It records the LTA tag, attribution and **LTA-only** fingerprint, not a composite Journey fingerprint. `associations` lists candidate links with `callingServices` from the exact release (not necessarily boardable). A vanished target blocks the preview, not the independent LTA build. Keep NUS and LTA identities distinct. For historical comparison only, `--lta /path/to/Resources/Transit` without a tag reads the legacy native files.

`network.json` is a normalized 2026-12-12 uNivUS guest snapshot. All 33 parent IDs match the queue. All 99 calls matched the independent all-pickups list on route ID, code and position. Parent coordinates are not reliable stand positions: e.g. A2's KRB start is ~76 m from the parent, D2's UTOWN ~59 m. The source retains both positions. The preview requires `--lta`, uses LTA display coordinates for all 19 coded associations by owner default (including `check_stand`), and NUS parent coordinates otherwise. `positionSource` is not proof of a shared stand. Visits reference stops without competing coordinates. The preview scopes call codes to service, numbers visits from one and converts source sequence 32767 to an alighting-only last visit even for K/R1/R2. It contains no schedule, live data or Journey edges.

Owner review: all UTOWN services board together; COM3 D1/D2 board together; PGPR (Foyer) is separate from PGP, road side unconfirmed.

Cross-check (2026-12-12) against [nusbus.app](https://nusbus.app/services): `bus-stops` matches 33 IDs and positions; `pickup-point` matches all 99 ordered codes, sequences and positions. Prefer these over `service-description` summaries (e.g. D2, R1, R2). Of 19 proposed links, `public-bus` returned 17 matching codes and null for S17 and UHALL; KV also returned null. Absence does not disprove a link. Agreement may reflect the same upstream data, not independent field verification. Route IDs are observations, not persistent identities.

To refresh, supply an authorised transient JSON object containing only the following arrays from uNivUS bus-proxy, not HTTP envelopes or session metadata:

- `stops`: `bus-stops`; `visits`: `bus-stops-all-pickups`.
- `patterns` and `hours`: maps keyed by `route_code`, each containing the `pickup-point` and `route-min-max-time` arrays respectively. Fetch a consistent snapshot for all services.

```sh
python3 -m tools.import_nus /scratch/input.json --observed YYYY-MM-DD > /scratch/candidate.json
python3 -m tools.nus --network /scratch/candidate.json
diff -u providers/nus/network.json /scratch/candidate.json
```

Review changes before replacing the input. `inputSHA256` covers compact sorted-key UTF-8 JSON plus LF before projection. Expired special dates are removed, leaving 21 Term windows and no current exceptions in this snapshot. This does not establish today's period, vacation hours or service on missing days.

## Academic date monitoring ([#1](https://github.com/Oculis-Navigate/SG-Bus-Data/issues/1))

`academic-anchors.json` records NUSMods starts in order: Semester 1, Semester 2, Special Term I, Special Term II. These are not shuttle operating periods or holiday dates. Run `python3 -m tools.nus_calendar` online, or use Actions → Check NUS academic dates → Run workflow. The read-only schedule targets 09:17 Singapore time on 5 January, April, July and October. If GitHub disables schedules after 60 days of public repository inactivity, re-enable the workflow and run it manually.

Changes, missing years (including upcoming AY from July), invalid data and network failures fail the check without changing releases. For a date change, verify the NUSMods revision against Registrar dates and transport notices, then update the source permalink and starts in a reviewed PR. Do not use this comparison to switch schedules automatically.

## Frequency review

`swift tools/poster_ocr.swift /scratch/poster.png` on macOS prints candidate text with pixel positions and confidence. Compare visually by column: Vision merged adjacent time/frequency cells on D2. All eight owner-supplied NUS posters were OCR'd and checked visually on 2026-12-12. `headways/*.json` records PNG digests, the printed first/last origin departures (`windows`) and 110 frequency bands `[first minute, last minute, minimum minutes, maximum minutes]` inclusive, Singapore time. `Sun/PH` covers both day types; `null` means explicitly no service. Vacation is poster-only. Dates in `effectiveFrom` identify schedule revisions, not term dates.

- A1 Term weekdays omit 14:01–14:15 and double-list 21:15. Saturday first bus is printed 07:15 in both headers, but Term uNivUS and Vacation bands start 07:17.
- D1 Term weekdays start 07:15 on the poster vs 07:20 in uNivUS. Vacation weekdays show 07:20 in the header but bands start at 07:15.
- D2 Term Sun/PH double-lists 20:00. R2 double-lists 18:30 both periods, but explicitly lists a departure then. `review_range` only inspects poster cells, returning unknown for gaps, overlaps and times outside the printed window. It does not reconcile provider conflicts or select a calendar.
- K lists PGP and KV departures separately. Add weekday extras to the Mon–Sat rows only on non-holiday weekdays. R1 and R2 list weekday departures effective 26 January 2026. Explicit times are preferable to extrapolating bands.
- P has no published frequency. `trips` stores weekday KV departure, OTH arrival/departure and KV terminal arrival. The starred 13:35 (Term only) and 17:25 departures precede the previous trip's return. Never join rides across a terminal. The poster's approximate feeder advice is not a guaranteed transfer or a scheduled departure.

Before publication: review date coverage and exceptions, resolve conflicting times and stand access, confirm rights and add a versioned manifest. No production calendar or routing estimates exist yet.

No candidate link implies shared boarding, a zero-minute transfer or permission to merge saved stops.
