# SketchUp

| Part | What it does | How far it is proven |
|---|---|---|
| `writer.py` | Writes a native `.skp` with OpenSKP: one group per component, tags, materials, and an ID, source and origin on every group | Every export is reopened with OpenSKP. Component IDs, sizes, positions and closed solids are compared with the model. **SketchUp itself has never opened these files.** |
| `extension/` | Adds two commands to SketchUp: compare the open model with the delivery package, and show where a selected part comes from | Runs in Ruby 3.2 against a stand-in for SketchUp's interface. **It has never run in SketchUp.** |

There is no SketchUp licence on the development machine. Until the checklist below has been done once,
exports keep the note "Not verified in SketchUp".

## Checklist for someone with SketchUp

1. In the app, export a model with the SketchUp format, download the ZIP and unpack it.
2. Open `model/model.skp`. Note the SketchUp version, and any repair message it shows.
3. Pack the extension: `python -m scripts.run_sketchup_export --extension aiea_checker.rbz`.
4. In SketchUp: Extensions > Extension Manager > Install Extension, and choose the `.rbz`. It is not signed, so
   SketchUp may ask to allow it.
5. Extensions > AI Exterior Architect > Check against the package, and choose `data/components.json`.
   The result should be "No differences". A report is saved beside that file as `sketchup_check.json`.
6. Look at the model: the front faces the right way, textures have a sensible size, glass is see-through,
   and no face shows its back (a blue-grey colour).
7. Hide the tags Window, Door, Roof and Wall one at a time. Only those parts should disappear.
8. Move one group, save, close and open the file again. The change should still be there.
9. Repeat with a gable roof and with a courtyard plan.

If all of this passes, record the SketchUp version in `DEVELOPMENT_PLAN.md` and change `NOTICE` in `writer.py`.
If something fails, the `.dae` file in the same package is the fallback: SketchUp imports COLLADA by itself.

## Testing the extension without SketchUp

    docker run --rm --network none -v "<repository>/geometry_engine/sketchup:/s:ro" ruby:3.2-slim ruby /s/extension_test/checker_test.rb
