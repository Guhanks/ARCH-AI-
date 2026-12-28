# Test strategy

| Kind | Where | What it proves |
|---|---|---|
| Rules between packages | `tests/unit` | A checker cannot reach the designer. Scripts, documents and conventions hold |
| Recognition | `tests/drawing` | 15 kinds of building, as DXF and PDF, against exact known geometry. Missing or contradictory information stops the work |
| Sabotage | `adaptability_engine/tests`, `tests/compliance` | Designs and models broken on purpose are never approved |
| Geometry and export | `tests/geometry`, `tests/export` | Closed solids, stable IDs. GLB and COLLADA files are reopened by readers that share no code with the writer. IFC and SketchUp files are written and read by the same library, so a mistake in that library could go unnoticed |
| Agents | `tests/agent` | Typed results, what is sent to an AI service, and what happens when its answer is wrong |
| Changes | `tests/revision` | Only the requested parts change |
| API and workflows | `backend/tests` | Real Postgres, Redis and storage: access rules, protected history, recovery after a crash |
| Whole stack | `tests/end_to_end` | Real containers, including Blender |
| Browser | `frontend/e2e` | A person's journey from a drawing to a downloaded package, corrections by hand, and roles |
| Benchmark | `scripts/evaluate_benchmarks.py` | The numbers in [benchmark-results.md](benchmark-results.md). Its own tests prove that it notices mistakes |

Tests of the stack are skipped when it is not running, so look at the number of skipped tests.

## Not covered

- Real office drawings, except one. It is private and not in this repository; an invented sheet with the same habits
  (`tests/benchmarks/office_style.py`) stands in for it. See [tests/golden/real](../../tests/golden/real/README.md).
- SketchUp itself. The extension is tested against a stand-in.
- Google's live service. The adapter is tested against a local copy of its interface.
- Many people at the same time. There is one test of simultaneous edits, but no load test.
