# Pictures, skies and plants

Everything here comes from [Poly Haven](https://polyhaven.com) and is released under
[CC0](https://polyhaven.com/license): free to use, change and pass on, also in a product, without naming the source.

| Folder | What | In the repository |
|---|---|---|
| `textures/` | Colour, relief and roughness of ten materials, scaled to 1024 px | Yes, 5 MB |
| `library/` | Two skies and five plants for presentation pictures | No, 280 MB. `library.lock.json` names every file and its checksum |

The Blender image downloads the library once, while it is being built. The running app contacts no other website.
To have it on this computer as well, run `python -m scripts.fetch_assets`. Without the library the renderer still
works: it paints a plain sky and grows simpler plants itself.

## Where the textures come from

| Material | Poly Haven name |
|---|---|
| plaster | `plastered_wall_04` |
| brick | `red_brick_03` |
| stone | `white_sandstone_bricks_03` |
| wood | `wood_floor_deck` |
| concrete | `concrete_wall_008` |
| tile | `clay_roof_tiles_02` |
| slate | `granite_tile` |
| veneer | `sapele_veneer` |
| pavers | `brick_pavement_02` |
| grass | `leafy_grass` |

`geometry_engine/textures.py` tints each photograph so that its average is exactly the colour in the design. Travertine,
asphalt and metal are made in code. So are the palms, shrubs, curtains and lawn, in `rendering_engine/blender/`.

## Changing the library

Edit the lists in `scripts/fetch_assets.py`, then run `python -m scripts.fetch_assets --lock` and rebuild the Blender
image. Check that a new file is CC0 before adding it.
