# Working on the code

## Set up

```powershell
./dev.ps1 up                 # everything in Docker, with your code mounted
./dev.ps1 restart            # after changing Python code; the web app reloads by itself
./dev.ps1 test tests/drawing # some tests
./dev.ps1 lint
```

The browser tests and the frontend checks run on your computer and need Node 24 or later:

```powershell
cd frontend; npm ci; npx playwright install chromium
npm run typecheck; npm test; npm run e2e
```

## Rules

- **Never invent a value.** A height, scale or north direction that is not known stays `null` and becomes a question.
- **Never weaken a check to let a design through.** Fix the design. If the check is wrong, first add a test that shows it.
- **Metres, Z up, angles counter-clockwise from +X.** Only `shared/plan_geometry.py` and the exporters convert.
- IDs are stable. The same part keeps its ID through design, model, exports and changes.
- Agents talk through typed contracts in `shared/contracts/`. Do not pass dictionaries around.
- Messages are for architects. Say what is wrong and what to do next, without internal terms.

## When you change something

| You changed | Also do this |
|---|---|
| A contract, an endpoint or a table | `python -m scripts.make_docs`. A test fails until you do |
| An endpoint or its schema | `curl http://localhost:8000/openapi.json -o artifacts/openapi.json`, then `cd frontend; npm run api-types` |
| A table | Add a migration: `alembic revision --autogenerate -m "..."`, and read it before you keep it |
| Drawing recognition | `./dev.ps1 benchmark`, and add the case that failed to `tests/drawing/` |
| A rule in `adaptability_engine` | Add a mutation to `adaptability_engine/tests/test_mutations.py` that only this rule catches |
| The model builder | `tests/geometry` and `tests/compliance`, then look at a render yourself |

A change is finished when it works, handles errors, is tested, is documented, and has produced a real file that
somebody has looked at.
