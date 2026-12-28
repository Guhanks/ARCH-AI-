# Benchmark results

Made by `python -m scripts.evaluate_benchmarks` on 2026-12-28 12:03 UTC (Python 3.12.10, 55.3 s).

These 15 plans are drawn by this repository, each as DXF and as PDF, so the right answers are
known exactly. Real office drawings are messier. **These numbers do not predict accuracy on real drawings.**

| What | Result | Target | Samples | Met |
|---|---|---|---|---|
| Walls found that are real | 100 % | 100 % | 306 | yes |
| Real walls that were found | 100 % | 100 % | 306 | yes |
| Doors and windows found, right type and size | 100 % | 100 % | 324 | yes |
| Doors and windows found that are real | 100 % | 100 % | 324 | yes |
| Rooms with the right name and place | 100 % | 100 % | 126 | yes |
| Written dimensions read correctly (DXF) | 100 % | 100 % | 78 | yes |
| Scale worked out correctly without help | 100 % | 100 % | 30 | yes |
| Largest footprint error | 2.01 mm | 12 mm | 30 | yes |
| North arrow read within 0.5 degrees | 100 % | 100 % | 30 | yes |
| Broken designs and models approved | 0 % | 0 % | 644 | yes |
| Good designs and models refused | 0 % | 0 % | 120 | yes |
| Expected parts present in the model file | 100 % | 100 % | 3428 | yes |
| Exports that read back identical | 100 % | 100 % | 240 | yes |
| Parts outside an edit left identical | 100 % | 100 % | 548 | yes |

## Misses

None.

## Real drawings

- **gf-plan-rev4.pdf** (compared with a hand check): no difference found
  - floor 0: 20 walls, 6 doors, 5 windows, 65.65 m2
