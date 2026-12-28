# Geometry

## Reading a drawing

DXF and PDF become the same set of primitives (`shared/contracts/drawing.py`), so recognition is written once.
A person confirms layer roles, scale and views before anything is rebuilt.

**Lines by shape.** In many offices one layer holds walls, stairs, dimension lines and the plot boundary, or a layer
has the wrong name. Once a scale is known, `drawing_engine/detection/elements.py` recognises dimension lines by their
end marks, dashed lines, stairs, columns, door leaves with their arc, and glass inside walls. Shape then wins over the
layer. If no layer name means walls, connected double lines that hold doors give a suggestion. It is never used until
a person confirms it. A new scale makes the app look again. Scans and drawings over 60,000 lines are left out of this.

**Scale** needs two independent sources that agree, such as declared units and dimension texts. One source alone must
be confirmed. If sources disagree by more than 1 %, work stops and the app shows both.

**Walls** come from pairs of parallel lines 6 to 50 cm apart. Each stretch of a line is used once. A gap in a wall is
an opening when a door or window symbol sits in it, and is marked as uncertain when it is only a gap.

**Rooms** are the areas that walls close off. **Footprints** follow the outer wall faces and keep courtyards open. A
wall that touches nothing is left out and reported. Names such as portico or passage, where no walls close the space,
mark open ground.

**Sizes** come from the drawing. A door and window list and the room sizes written in the plan are compared with it, and
every difference is a question. A listed window height sets the sill once the head height is confirmed.

**Floors** are lined up by stairs or columns that match on both plans. When only the corners of the outline match, the
app lines them up but asks for confirmation, because two equal rectangles always match. Otherwise it asks for a common
point on both plans.

## Building the model

`geometry_engine/kernel` makes one closed solid per component with `manifold3d`. The same input always gives the same
model, down to the hash of each component. That is how a change request can prove which parts it left alone.

Each component carries its ID, type, source object, floor, facade, host and origin: `CONFIRMED` (from the plan),
`DERIVED` (follows from it), or `PROPOSED` (added by the design).

Free-standing columns drawn in front of the house, as under a portico, are built from the ground up. A plan does not show
their roof, so the design proposes one and asks for approval. An independent rule refuses any roof that reaches more
than 3 m out without a drawn column under it. Other parts drawn outside the house, such as stairs and garden walls, are
not built, and the design says so.

## Conventions

| | |
|---|---|
| Units | Metres. Drawings keep their own units until rebuilt; the conversion is stored with each floor |
| Axes | X and Y in the plan, Z up. GLB files are Y up, as that format requires |
| Angles | Counter-clockwise from +X in the plan |
| Component names | `WALL-W-G-001`: type, then the ID from the plan. G is the ground floor |
