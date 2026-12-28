# Adaptability check (AACS)

Two gates run the same ten checks. Gate 1 compares a design with the approved building. Gate 2 opens the finished GLB
file, measures its triangles and compares those.

| Check | It fails when |
|---|---|
| Openings | A door or window is missing, moved, resized, invented, of another type, or covered |
| Facade mapping | An external wall or an added part belongs to no facade, or to the wrong one |
| Footprint | The outline of any floor differs from the plan |
| Levels | A floor is missing or added, or a height differs |
| Voids | A courtyard or double-height space is covered |
| Roof | It leaves part of the building open, or covers what it should not |
| Collisions | Parts overlap, float, or are not closed solids |
| Orientation | Front, sides or north differ from the confirmed record |
| Provenance | A part has no source, or claims to be confirmed when it was proposed |
| Assumptions | An assumption that matters was not accepted by a person |

## Parts in front of the house

A stair tower, a portico and the street setting are described in the design as named blocks. The checker accepts one only
if all of this is true:

- It names the drawn stair, walls or columns it stands on, and they exist. The setting names nothing and is on no floor.
- It stays near them: a tower ends at most 0.9 m beyond the drawn stair, its landing and the walls next to it, and
  3.6 m above the roof. A portico ends 0.6 m beyond its columns and 1.3 m above the roof. The setting is at most 2.5 m
  high.
- It keeps out of the house, of every courtyard and of every door and window.
- Its assumption is listed as one that matters, so that a person has to accept it.
- In the finished file it has the planned place and height, and nothing unplanned stands beside it.

## Outcomes

| Outcome | When |
|---|---|
| Approved | All ten checks passed |
| Needs revision | Something failed that a new design can correct. The app tries once more by itself |
| Rejected | Something confirmed would change |
| Insufficient information | A check could not run, for example because a height is unknown. This never counts as a pass |

The score of 0 to 100 is for information. It is not used to decide anything.

## Tolerances

| | DXF | PDF | Scan |
|---|---|---|---|
| Outline, position and size of openings | 2 cm | 3 cm | 10 cm |
| Levels | 1 cm | 1.5 cm | 5 cm |
| Area of the footprint | 0.5 % | 0.75 % | 2.5 % |
| Direction | 1° | 1.5° | 5° |

## How it stays independent

The checker may not import the designer, the model builder or an AI library, and a test reads its imports to make sure.
Deliberately broken designs and models are run through both gates; none may be approved. The number of cases and the
result are in the [benchmark results](../testing/benchmark-results.md).
