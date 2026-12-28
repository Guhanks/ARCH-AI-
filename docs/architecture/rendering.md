# Rendering

Blender renders the exact GLB file that passed Gate 2, in its own container. A model that has not passed is refused.

| Quality | Size | Samples per pixel, at most | One view of a small villa, 20 cores |
|---|---|---|---|
| Draft | 960 × 540 | 24 | 5 to 9 s |
| Standard | 1600 × 900 | 96 | 13 s for an elevation, 35 to 75 s with plants and evening light |
| High | 2560 × 1440 | 256 | Several minutes with plants and evening light, not measured |

**Views:** from the street, 4:3 like a photograph and wider for a long, low house; front, rear, left and right without perspective; two perspectives
from eye level; one from above. Corner views look from the side the entrance is on.

**Light:** evening with lamps on, clear day, overcast or golden hour. When north and the latitude are known, the sun
stands where it really would at an equinox. Evening is always staged. Then, and whenever the place is unknown, the sun
is placed for looks, and the image record says so.

## What a picture adds to the model

The house, stair tower, portico, boundary wall, gate, paving and road are parts of the model, so they are the same in
the picture, in SketchUp and in every other file. These exist in the picture only, and are removed before the `.blend`
file is saved: plants, lawn, curtains, lamp light and a photographed sky. "Plants and a real sky" switches off
plants, lawn, curtains and the photographed sky. Elevations never show them, nor anything that stands around the house.

`rendering_engine/surroundings.py` decides where plants stand. `blender/plants.py` and `blender/dressing.py` make them.
Skies and five of the plants are downloaded while the image is built. Without them the renderer uses a painted sky and
simpler plants. See [assets/README.md](../../assets/README.md).

**Check:** Blender also writes a mask of the pixels that show the building. The expected outline is worked out
separately from the model file and the camera. If the two match by less than 96 %, or an image is dark, clipped or
has missing materials, it is not released.

Only the building counts in this check. A plant in front of it does not disturb the mask, and the street may be cut by
the frame.

Textures are photographs under CC0, tinted to the exact colour in the design, or made by code. There are no image
licences to clear.

The same job writes the `.blend` file, reopens it and lists what it contains. That is why exporting a Blender file
needs a finished render first.
