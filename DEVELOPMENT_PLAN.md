# Development plan: results and limits

State on 28 December 2026. All nine phases of the specification are built. Where something is not proven, it says so.

## Tests

| Suite | Result |
|---|---|
| Python, in a fresh copy of the repository started with one command | 1021 passed, none skipped |
| Browser, against the development site and the production site | 4 of 4 on each |
| Frontend units | 9 passed |
| SketchUp extension against a stand-in for SketchUp | 5 passed |
| [Benchmark](docs/testing/benchmark-results.md), 15 kinds of building as DXF and PDF | Every target met. 0 of 644 deliberately broken designs and models approved |
| Production: backup restored into an empty installation | Same project, same files, new export works |

## Phases

| Phase | Built | Limits |
|---|---|---|
| 0. Foundation | Accounts, roles, projects, uploads, jobs, audit log, versions, containers | No password reset by email; an administrator does it on the command line |
| 1. Drawing intelligence | DXF, PDF with or without layers, several plans on one sheet, layer roles, schedules, basic scans | **Real drawings untested.** On scans, doors and curves can be missed |
| 2. Orientation and geometry | Scale, north, walls, curves, openings, rooms, courtyards, corrections by hand | Correcting has no undo button; earlier versions are kept |
| 3. Architectural intelligence | Shape, wings, facades, room connections, floor alignment, split levels | Elevations and sections are recognised as such, but heights are not read from them |
| 4. Exterior design and AACS | Four styles, three roof types, ten checks at two gates | Pitched roofs only on outlines made of rectangles. Plot limits are not checked |
| 5. 3D geometry | One closed solid per component, GLB, COLLADA, IFC4, Blender | IFC files were read back, but not opened in a BIM program |
| 6. Validation and rendering | Measurement of the finished file, seven views, three qualities, image check | Processor only: about a minute for one high-quality view of a small villa |
| 7. SketchUp | `.skp` export with groups, tags, materials and IDs; extension to check it | **Never opened in SketchUp.** [Checklist](geometry_engine/sketchup/README.md) |
| 8. Changes and production | Requests in sentences or forms, proof of what stayed the same, rollback, reports, backup, monitoring | Sentences are matched by rules until there is a Gemini key. No load test |

## Not proven, in order of importance

1. **How well it reads your drawings.** The benchmark plans are tidy because this repository draws them. Two or three
   real files in `tests/golden/real` will show more than all other tests. The specification asks for 30 to 50 checked
   plans, and only the office can supply those.
2. **SketchUp files in SketchUp.** Somebody with a licence needs about half an hour for the checklist.
3. **Gemini.** The connection is written and tested against a local copy of Google's interface, never against Google.
   `./dev.ps1 check-gemini` tests it once there is a key.
4. **Many users at once.**

## Decisions the owner has to make

- **Licences.** PyMuPDF is free only if the source code of the app is offered to its users; otherwise Artifex sells a
  licence. Blender is GPL and kept separate. See [Licences](ARCHITECTURE.md#licences).
- **Virus scanning** of uploads, before strangers can upload.
- **Use of Gemini** with client projects. It is off for every project until its owner allows it.

## Next steps worth doing

1. Read real drawings, and add each failure to `tests/drawing/`.
2. Do the SketchUp checklist.
3. Read floor heights and openings from sections and elevations.
4. Check setbacks and plot limits.
5. Undo in the geometry editor.
