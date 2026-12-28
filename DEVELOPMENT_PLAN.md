# Development plan: results and limits

State on 28 December 2026. All nine phases of the specification are built. Where something is not proven, it says so.

## Tests

| Suite | Result |
|---|---|
| Python, against the running stack | 1165 passed, none skipped |
| Browser, against the development site | 5 of 5 |
| Browser, against the production site, before the first real drawing and the street view | 4 of 4 |
| Frontend units | 10 passed |
| SketchUp extension against a stand-in for SketchUp | 5 passed |
| [Benchmark](docs/testing/benchmark-results.md), 15 kinds of building as DXF and PDF | Every target met. 0 of 644 deliberately broken designs and models approved |
| Production: backup restored into an empty installation | Same project, same files, new export works |

## Phases

| Phase | Built | Limits |
|---|---|---|
| 0. Foundation | Accounts, roles, projects, uploads, jobs, audit log, versions, containers | No password reset by email; an administrator does it on the command line |
| 1. Drawing intelligence | DXF, PDF with or without layers, several plans on one sheet, layer roles, schedules, basic scans | **One real drawing tested.** On scans, doors and curves can be missed |
| 2. Orientation and geometry | Scale, north, walls, curves, openings, rooms, courtyards, corrections by hand | Correcting has no undo button; earlier versions are kept |
| 3. Architectural intelligence | Shape, wings, facades, room connections, floor alignment, split levels | Elevations and sections are recognised as such, but heights are not read from them |
| 4. Exterior design and AACS | Four styles, three roof types, stair tower and portico on what the plan shows, street setting, ten checks at two gates | Pitched roofs only on outlines made of rectangles. Tower and portico only with a flat roof in the modern styles. Plot limits are not checked Fronts of plans without a drawn stair or columns are correct but plain: a door, windows, sunshades, a floor band and one or two accents |
| 5. 3D geometry | One closed solid per component, GLB, COLLADA, IFC4, Blender | IFC files were read back, but not opened in a BIM program |
| 6. Validation and rendering | Measurement of the finished file, eight views, four kinds of light, plants and sky, three qualities, image check | Processor only: about a minute for the street view in standard quality |
| 7. SketchUp | `.skp` export with groups, tags, materials and IDs; extension to check it | **Never opened in SketchUp.** [Checklist](geometry_engine/sketchup/README.md) |
| 8. Changes and production | Requests in sentences or forms, proof of what stayed the same, rollback, reports, backup, monitoring | Sentences are matched by rules until there is a Gemini key. No load test |

## Not proven, in order of importance

1. **How well it reads your drawings.** The benchmark plans are tidy because this repository draws them. The first real
   one, a ground floor plotted from AutoCAD, could not be read at first: walls, stairs and dimension lines shared one
   layer, and the layer called `WALLS` held something else. The reader now copes, and the result equals a count by hand
   (20 walls, 6 doors, 5 windows, 2 ventilators, 6 rooms, 65.65 m2). It also found two contradictions in the drawing's
   own window list. The next drawing may have other habits. The specification asks for 30 to 50 checked plans, and only
   the office can supply those.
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

1. Read more real drawings, and add each failure to `tests/drawing/`.
2. Do the SketchUp checklist.
3. Read floor heights and openings from sections and elevations.
4. Check setbacks and plot limits.
5. Undo in the geometry editor.
6. Take the boundary wall, gate and levels of the site from the plot plan, when a drawing has one. Today they are staged.
