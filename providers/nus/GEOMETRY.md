# Campus Map route alignment audit · 13 December 2026

Separate from the uNivUS guest stop catalogue. Source: [NUS Campus Map shuttle routes](https://map.nus.edu.sg/main/mobile/shuttle_routes). The [linked terms](https://www.nus.edu.sg/terms.php) returned a challenge during inspection. Guest API permission does not establish permission to redistribute Campus Map lines. No HTML or coordinates from this source are checked in, and the release workflow does **not** request geometry. Confirm reuse rights, any attribution requirements and the eight ambiguous calls below before broadening the scope. These are map lines, not measured vehicle paths.

Run `python3 -m tools.nus_geometry --live` for the aggregate audit. Alternatively use `--page PATH` on an authorised capture. For a temporary private compatibility test, pass `--candidate /scratch/lines.json`, then `python3 -m tools.campus_pack --geometry-candidate /scratch/lines.json --output /scratch/preview.json`. Delete both after the test. Do not publish the preview or copy it over the native seed. Without the flag the generated pack is byte-identical to the non-geometry version. Offline tests: `python3 -m unittest discover -s tests`.

Only the labelled checkbox declarations are parsed, never the JavaScript or the duplicate legend controls. Source pairs are longitude/latitude; canonical output is integer latitude/longitude E7. Both directions are tested independently. Project onto segments, not just vertices (especially COM3); minimise total squared cross-track offset over all strictly ordered occurrences. A match requires every call within 50 m, at least 10 m of forward movement between adjacent calls, both endpoint tails within 200 m, and no degenerate or >200 m edge. Reject indeterminate direction. Every observed route matched forward and none matched in reverse. Distances use a local tangent plane at 1.3° N. Full line length includes tails beyond the first and last matched calls.

| Service | Vertices | Line km | Calls | Max offset m | Alternate pass review |
| --- | ---: | ---: | ---: | ---: | --- |
| A1 | 239 | 5.140 | 13 | 37.6 | — |
| A2 | 304 | 5.768 | 14 | 36.6 | MUSEUM |
| D1 | 255 | 5.012 | 14 | 19.5 | MUSEUM |
| D2 | 372 | 7.585 | 16 | 13.3 | MUSEUM, UTOWN |
| K | 302 | 6.637 | 16 | 16.5 | KV |
| P | 1000 | 19.986 | 8 | 16.6 | UTOWN |
| R1 | 419 | 4.070 | 9 | 9.8 | KV, UTOWN |
| R2 | 405 | 3.933 | 9 | 9.8 | — |

The 3,296 vertices cover 58.133 km. All 99 **route calls** pass. This does not mean that nearby parent stops or associated public stands are equally close. An alternative within 15 m of the best cross-track error, over 75 m away along the route and between the neighbouring matches, triggers review. For example, D2 passes UTown twice about 343 m apart in route distance. In the experimental candidate, 77/91 intervals use along-road distances and a separately fitted seconds-per-road-metre factor. Fourteen adjacent intervals retain fallback weights. K and P still honour scheduled anchors. No shape overrides stop pins, establishes a safe crossing or authorises advancing a passenger's journey by itself.

Audit SHA-256 values: sorted canonical **parsed E7 line arrays**, not HTML, `4e90f15d4134f19779809ce3b7ba9dccdc22974e4fa748086a648a4e41305ee9`; canonical parsed `network.json` `d36ec1baaed12fae7ca577709d3c09692d07a82971b051b9627b07cb90f50e92`. These differ from raw-file hashes. A candidate is revalidated against the complete network, ordered code list, source digest and recomputed projections at build time.
