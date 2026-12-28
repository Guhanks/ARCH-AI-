# Rendering

Blender renders the exact GLB file that passed Gate 2, in its own container. A model that has not passed is refused.

| Quality | Size | Samples per pixel, at most | One view of a small villa, 20 cores |
|---|---|---|---|
| Draft | 960 × 540 | 24 | 5 s |
| Standard | 1600 × 900 | 96 | 10 s |
| High | 2560 × 1440 | 256 | 54 s |

**Views:** front, rear, left and right without perspective; two perspectives from eye level; one from above.

**Light:** clear day, overcast or golden hour. When north and the latitude are known, the sun stands where it really
would at an equinox. Otherwise it is placed for looks, and the image record says so.

**Check:** Blender also writes a mask of the pixels that show the building. The expected outline is worked out
separately from the model file and the camera. If the two match by less than 96 %, or an image is dark, clipped or
has missing materials, it is not released.

Textures are made by code in `geometry_engine/textures.py`, so there are no image licences to clear.

The same job writes the `.blend` file, reopens it and lists what it contains. That is why exporting a Blender file
needs a finished render first.
