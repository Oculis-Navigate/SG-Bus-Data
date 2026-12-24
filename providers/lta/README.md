# LTA bus catalogue

One acquisition serves both Oculis Bus and [SG-Journey-Data](https://github.com/Oculis-Navigate/SG-Journey-Data). Neither a graph nor an NUS update is an input. Live arrivals stay with the Worker.

## Preview

From the repository root (Python 3.9+, standard library):

```sh
python3 -m unittest discover -s tests -p 'test_lta.py' -v
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
python3 -m tools.lta --output "$work/lta"
```

Only the last command contacts the public Oculis broker. Do not supply any key. Fetch the three independently cached `stops`, `routes`, `services` tables once, with bounded pagination. The oldest `X-Oculis-Fetched-At` must be within seven days plus 45 s acquisition tolerance. This is not an atomic upstream snapshot. Validation checks row types, coordinates, unique identifiers, call sequences, joins, distances, projection and size limits. It preserves gaps, repeated stop visits, extra service profiles and literal clocks rather than inventing missing data. Floors of 4,500 stops / 23,500 calls / 700 profiles catch large unexpected drops; review smaller changes against prior counts too. Reject a broken generation; never edit a published tag. No raw feeds or generated releases in Git or Actions artifacts.

## Contract

Stable latest is **only** `lta-v1-<lowercase SHA256 of lta-manifest.json>`. Exactly two files:

- `lta-manifest.json` (≤16 KiB): schema 1, `provider: lta`, `oldestPageAt` Unix seconds, counts, SHA-256 of canonical sorted unprojected tables, `busRoutingFingerprint`, attribution, compressed and expanded byte counts and SHA-256 values.
- `lta-reference-v1.json.gz` (≤4 MiB, single gzip member, ≤12 MiB expanded): canonical UTF-8 JSON `{stops, calls, services}`. Only the fields in `tools/lta.py:FIELDS` are distributed. Sort by stop code, operator/service/direction and call sequence. Raw table digest is acquisition provenance, not the digest of this projection.

`bus-routing-v1` uses sorted length-prefixed UTF-8 records over stop identities and coordinates, route occurrences, distances, clocks, endpoints and frequency bands. Binary64 numbers use normalized zero and big-endian hex. Time of acquisition, text labels and road names are not routing facts. Both consumers recompute this fingerprint; neither needs to import this repository. New routing facts require a compatible Journey graph for **routing**, not for **Bus publication**. Keep NUS separately versioned with its own discovery, never stable latest.

## Read-only freshness check

Once merged, the Wednesday/Saturday 03:16 Singapore `build-lta.yml` runs acquire once, pin the stable tag, verify its manifest digest and compare **uncompressed** projection and routing identities. A routing change, a display change, or an oldest page ≥7 days makes the scheduled check fail for attention. Publication remains manual and protected. A reacquisition alone is not content drift. Reproduce with `python3 -m tools.lta_watch "$published_tag" "$published_manifest" "$preview_directory"`.

22 Dec 2026 preview vs stable `lta-v1-c6f2143c…`: 67 broker pages, 5,212 stops unchanged, 26,978→26,950 calls, 805→803 profiles. Only GAS **382** directions 1 and 2 (14 calls each) absent; 382A/G/W remain. No changes to retained projected rows. This is a source difference, not an announcement of service cancellation. Verify it again at release. New `bus-routing-v1:88622996dd759a5947718d0093b20dd5f90c34576aa8342a2ad0629dd88c4c96` requires a matching Journey generation for routing. The preview is **not** a public pin.

24 December follow-up: [hosted preview](https://github.com/Oculis-Navigate/SG-Bus-Data/actions/runs/51602617496) and independent local acquisition again show 5,212 stops / 26,950 calls / 803 profiles. The only removals since `c6f2143c…` are the 28 calls and two service profiles of plain 382. Each former 14-stop loop is an ordered subsequence of the retained 16-stop 382G (direction 1) or 382W (direction 2) loop. They differ in stops and clocks; do not silently relabel trips or infer cancellation. Keep the previous compatible pair available. Review the current uncompressed projection, not gzip bytes or a preview tag, before the separate Bus and Journey cutover.

## Publication and activation

1. Review LTA DataMall redistribution, attribution and [Singapore Open Data Licence](https://data.gov.sg/open-data-licence) applicability. Protect `main`, `dataset-production` (main only, required approvals) and immutable releases/tags. No public release is implied by the source changes.
2. Run **Build LTA bus catalogue** manually from `main` with `publish=false`. Review counts, age, tag, routing fingerprint and the uncompressed catalogue SHA-256 shown in the summary. For publication, set repository variable `ALLOW_LTA_RELEASE=true` and explicitly dispatch with `publish=true` and `projection_sha256` from that preview. If the uncompressed catalogue has changed, stop and review a new preview. That run builds again from current pages and reports its actual tag and fingerprint. Only the release job can write. Use the **published** tag for pinning, not the earlier preview. No scheduled publication.
3. Confirm unauthenticated `/releases/latest` and both public download digests. Allow SG-Journey-Data to consume this tag; the existing graph remains compatible only if the routing fingerprint matches. Do not couple publication to that check. Enable the revised Oculis Worker index separately after app verification. Renew the acquisition weekly, even if the graph is unchanged: consumers reject new installations whose oldest page exceeds 14 days. Do not redate stale bytes. For corrections publish a new tag, retain prior tags.

Local probe on 12 December 2026: 67 broker requests (not measured DataMall misses), 5,210 stops, 26,972 calls, 805 profiles, 7,105,185 projected bytes → 754,160 gzip. Same source, routing and derived timing digests as the published native graph `ee029a2f…`. This comparison was consumer qualification, not part of the Bus build. No live publication.
