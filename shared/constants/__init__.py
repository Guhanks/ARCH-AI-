"""Tolerances and unit conversions. All internal lengths are metres.

Coordinate convention (defined once, tested in tests/unit/test_conventions.py):
* right-handed axes, X and Y in plan, Z up;
* plan angles are counter-clockwise from +X, in degrees;
* ``north_angle`` is the plan angle of the direction that points north, so
  90 means north is +Y. A compass bearing is clockwise from north.
"""

#: $INSUNITS code -> (name, metres per unit)
INSUNITS: dict[int, tuple[str, float]] = {
    1: ("inch", 0.0254),
    2: ("foot", 0.3048),
    4: ("millimetre", 0.001),
    5: ("centimetre", 0.01),
    6: ("metre", 1.0),
    10: ("yard", 0.9144),
    14: ("decimetre", 0.1),
}

UNIT_TO_METRES: dict[str, float] = {name: factor for name, factor in INSUNITS.values()}

#: Two points closer than this are the same point once in metres.
POINT_TOLERANCE = 0.005

#: Wall thickness range accepted when pairing wall lines.
MIN_WALL_THICKNESS = 0.06
MAX_WALL_THICKNESS = 0.50

#: Widths accepted for a door leaf or an unlabelled gap.
MIN_OPENING_WIDTH = 0.30
MAX_OPENING_WIDTH = 8.0


class Tolerance:
    """Validation tolerances for exact (CAD) sources, in metres unless noted."""

    FOOTPRINT_AREA_RATIO = 0.005
    FOOTPRINT_BOUNDARY = 0.02
    OPENING_POSITION = 0.02
    OPENING_SIZE = 0.02
    LEVEL = 0.01
    ANGLE_DEGREES = 1.0
    OVERLAP_VOLUME = 1e-4  # cubic metres


#: Multiplier applied to the tolerances above for each kind of source.
SOURCE_TOLERANCE_FACTOR = {"DXF": 1.0, "PDF_VECTOR": 1.5, "RASTER": 5.0}
