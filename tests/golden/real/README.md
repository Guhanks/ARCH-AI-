# Your own drawings

Put real DXF or PDF plans here, two or three to begin with. Every other test plan in this repository was drawn by the
repository itself, so only these files can show how well the app reads your office's drawings.

Do not commit drawings you may not share. Git ignores everything in this folder except this note.

    ./dev.ps1 benchmark

reports what was found in each file. To have the result checked, count things in the drawing yourself and save them
next to it under the same name, for example `villa.dxf` and `villa.json`:

```json
{
  "floors": [
    {"index": 0, "footprint_area": 142.6, "walls": 21, "doors": 9, "windows": 11, "ventilators": 2, "rooms": ["LIVING", "KITCHEN"]}
  ],
  "confirm": {
    "metres_per_unit": 0.001,
    "layer_roles": {"MY-WALLS": "WALL", "MY-GLASS": "WINDOW"}
  }
}
```

- `index` is 0 for the ground floor. Leave out any count you have not checked.
- `walls` includes walls that stand outside the house, such as a garden wall.
- `footprint_area` is in square metres, measured to the outer face of the walls.
- `confirm` is optional and holds what you would confirm on the Drawing review screen, when the app cannot work it
  out.

The report lists every difference, and the questions the app would ask about the drawing.
