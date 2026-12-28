# AI Exterior Architect

Upload a floor plan as DXF or as a PDF exported from AutoCAD. The app rebuilds its geometry, asks you to confirm what
a drawing cannot prove, designs exteriors that fit the plan, checks that fit independently, and delivers an editable
3D model, renders and a report.

The plan always wins. A design that moves a window, covers a courtyard or changes a floor level is refused by a
checker that takes no part in designing.

## Start

You need Docker Desktop. On Windows:

```powershell
./dev.ps1 up
```

On Linux or macOS use `make up`. The first start downloads and builds several gigabytes; later starts take seconds.
Then open <http://localhost:5173>, create an account, start a project and drop a drawing on it.

To look around first, `./dev.ps1 sample` adds a finished sample project and prints the account to use.

## From drawing to package

1. **Drawings.** Upload DXF or PDF. DWG files are refused with instructions: in AutoCAD, use Save As and choose DXF.
2. **Drawing review.** Confirm which layer is which, the scale, and what each plan shows. When layer names do not say
   where the walls are, the app suggests a layer from the lines themselves and waits for your answer.
3. **Geometry.** Compare the rebuilt walls, doors, windows and rooms with the source, and correct them if needed.
4. **Orientation, heights and site.** Confirm north, the front and the floor heights. Unknown values stay unknown.
5. **Exterior concepts and fit check.** Generate designs, read the check report, accept the assumptions, approve one.
   When the plan shows a stair or columns in front of the house, a modern design builds a stair tower and a portico on
   them.
6. **3D model.** Built from the approved design, then measured against the drawing before it is released.
7. **Materials and changes.** Edit in the forms or in plain sentences, such as "make the window frames black"
   or "remove the gate".
8. **Renders and export.** Photorealistic pictures, best "From the street" in evening light. GLB, COLLADA, IFC, SketchUp and Blender files with a PDF report, in one ZIP.

## Know before you rely on it

- **Only one real office drawing has been read so far**, a ground floor plotted from AutoCAD. After the reader was
  extended for that style, it matched a count by hand. That says little about other drawings: put a few more in
  [tests/golden/real](tests/golden/real/README.md) to find out.
- A stair tower and a portico are proposals. The plan gives no heights for them, so you must accept them, and an
  engineer must check them. With a pitched roof, an outside stair is only named in the design's assumptions.
- The boundary wall, gate, paving, garden and road are not on the plan. They present the house and are not checked
  against the plot. Plants, sky, curtains and lamp light are in the pictures only.
- **SketchUp files have never been opened in SketchUp**, only read back by another program. There is a
  [checklist](geometry_engine/sketchup/README.md) for someone who has it.
- Scanned plans get a basic reading, and everything found must be reviewed.
- Nothing here is a structural, building-code or permit check.
- Rendering uses the processor. On a 20-core computer one view of a small villa took 5 to 9 s as a draft and 35 to 75 s
  in standard quality with plants and evening light. Expect longer on a smaller machine or a larger building.
- PyMuPDF (AGPL or paid) and Blender (GPL) have licences that matter if you sell or host this.
  See [Licences](ARCHITECTURE.md#licences).

The full list with test results is in [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md).

## Google Gemini (optional)

Without a key, built-in rules make the designs and read change requests. To use Gemini:

1. Put `GEMINI_API_KEY=...` in `.env`.
2. Run `./dev.ps1 check-gemini`. It makes one tiny request per model and says whether they work.
3. Run `./dev.ps1 up` again so the containers get the key.
4. Allow AI in the settings of each project that may use it. It is off by default.

What is sent: layer names, facts about the outline (number of floors, facade lengths, how many windows each side has),
and the text of change requests with the material names in use. Drawings, coordinates, project names and people's
names are not sent. Gemini chooses finishes and a few parameters; it cannot move anything or approve anything.

## Commands

| Command | What it does |
|---|---|
| `./dev.ps1 up` / `down` | Start, or stop and keep the data |
| `./dev.ps1 test` | Python tests. Start the stack first, or the tests that need it are skipped |
| `./dev.ps1 e2e` | Browser tests. First time: `cd frontend; npm ci; npx playwright install chromium` |
| `./dev.ps1 benchmark` | Measure recognition, checking, exports and changes on the benchmark plans |
| `./dev.ps1 restart` | Load changed Python code |
| `./dev.ps1 prod ...` | The production stack: see [deployment](deployment/README.md) |

`make` offers the same commands on Linux and macOS.

## More

- [ARCHITECTURE.md](ARCHITECTURE.md): parts, data flow and rules between them
- [CONTRIBUTING.md](CONTRIBUTING.md): how to work on the code
- [docs/](docs/README.md): agents, API, database, geometry, checking and testing
