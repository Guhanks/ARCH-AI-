# Orientation

North and front are two separate facts, and both need evidence.

**North** comes from an arrow in the drawing or from a person. The top of the sheet is never treated as north.

| Status | Meaning |
|---|---|
| Unknown | No arrow, or a doubtful one. The person sets north, or states that it is not known |
| Derived | One clear arrow. It still has to be confirmed |
| Conflicted | Arrows differ by more than 5 degrees. The person decides |
| Confirmed | A person confirmed it |

When north stays unknown, the app works with front, left, right and rear only. It gives no compass directions, makes
no statement about sun, and places the light in renders for looks alone.

**Front** is always chosen by a person, because an entrance door does not prove which side is the main one.

`north_angle` is the direction in the plan, counter-clockwise from +X, that points north. The compass bearing of a
plan direction is `(north_angle - direction) mod 360`. Left and right are as seen by someone who stands in front.

The orientation is stored with the building, the design and the model. Gate 2 finds the facades in the finished model
and compares their directions with the confirmed record.
