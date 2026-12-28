"""Enumerations shared by contracts, database models and the API."""

from enum import StrEnum


class OriginType(StrEnum):
    """Where a piece of information came from. Never blur these three."""

    CONFIRMED = "CONFIRMED"  # read from the drawing, or stated by the user
    DERIVED = "DERIVED"  # computed from confirmed information
    PROPOSED = "PROPOSED"  # a design suggestion or an assumption


class ApprovalStatus(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    NOT_REQUIRED = "NOT_REQUIRED"


class GateOutcome(StrEnum):
    APPROVED = "APPROVED"
    NEEDS_REVISION = "NEEDS_REVISION"
    REJECTED = "REJECTED"
    INSUFFICIENT_INFORMATION = "INSUFFICIENT_INFORMATION"


class Severity(StrEnum):
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


class WallType(StrEnum):
    EXTERNAL = "EXTERNAL"
    INTERNAL = "INTERNAL"
    UNKNOWN = "UNKNOWN"


class OpeningType(StrEnum):
    DOOR = "DOOR"
    WINDOW = "WINDOW"
    VENTILATOR = "VENTILATOR"
    OPENING = "OPENING"  # a gap with no door or window symbol


class OrientationStatus(StrEnum):
    CONFIRMED = "CONFIRMED"
    DERIVED = "DERIVED"
    CONFLICTED = "CONFLICTED"
    UNKNOWN = "UNKNOWN"


class ScaleStatus(StrEnum):
    CONFIRMED = "CONFIRMED"
    DERIVED = "DERIVED"
    CONFLICTED = "CONFLICTED"
    UNKNOWN = "UNKNOWN"


class DrawingType(StrEnum):
    FLOOR_PLAN = "FLOOR_PLAN"
    SITE_PLAN = "SITE_PLAN"
    ROOF_PLAN = "ROOF_PLAN"
    SECTION = "SECTION"
    ELEVATION = "ELEVATION"
    SCHEDULE = "SCHEDULE"
    DETAIL = "DETAIL"
    UNKNOWN = "UNKNOWN"


class LayerRole(StrEnum):
    WALL = "WALL"
    DOOR = "DOOR"
    WINDOW = "WINDOW"
    COLUMN = "COLUMN"
    STAIR = "STAIR"
    TEXT = "TEXT"
    DIMENSION = "DIMENSION"
    NORTH = "NORTH"
    SITE = "SITE"
    ROAD = "ROAD"
    VOID = "VOID"
    HATCH = "HATCH"
    FURNITURE = "FURNITURE"
    GRID = "GRID"
    IGNORE = "IGNORE"
    UNKNOWN = "UNKNOWN"


class BuildingShape(StrEnum):
    RECTANGULAR = "RECTANGULAR"
    L_SHAPED = "L_SHAPED"
    U_SHAPED = "U_SHAPED"
    T_SHAPED = "T_SHAPED"
    COURTYARD = "COURTYARD"
    CURVED = "CURVED"
    IRREGULAR = "IRREGULAR"
    RECTILINEAR = "RECTILINEAR"
    MULTI_BLOCK = "MULTI_BLOCK"


class Complexity(StrEnum):
    SIMPLE = "SIMPLE"
    MODERATE = "MODERATE"
    COMPLEX = "COMPLEX"


class FacadeSide(StrEnum):
    FRONT = "FRONT"
    REAR = "REAR"
    LEFT = "LEFT"
    RIGHT = "RIGHT"
    COURTYARD = "COURTYARD"


class RoofType(StrEnum):
    FLAT = "FLAT"
    GABLE = "GABLE"
    HIP = "HIP"


class ComponentType(StrEnum):
    # building fabric
    WALL = "WALL"
    SLAB = "SLAB"
    ROOF = "ROOF"
    COLUMN = "COLUMN"
    PLINTH = "PLINTH"
    WINDOW = "WINDOW"
    DOOR = "DOOR"
    # facade additions, always PROPOSED
    PARAPET = "PARAPET"
    COPING = "COPING"
    SUNSHADE = "SUNSHADE"
    CLADDING = "CLADDING"
    BAND = "BAND"
    FIN = "FIN"
    SCREEN = "SCREEN"
    CANOPY = "CANOPY"
    PORTAL = "PORTAL"
    BALCONY = "BALCONY"
    RAILING = "RAILING"
    STEPS = "STEPS"


#: Components a designer may add. Everything else comes from the building itself.
FACADE_ADDITIONS = frozenset(
    {
        ComponentType.SUNSHADE,
        ComponentType.CLADDING,
        ComponentType.BAND,
        ComponentType.FIN,
        ComponentType.SCREEN,
        ComponentType.CANOPY,
        ComponentType.PORTAL,
        ComponentType.BALCONY,
        ComponentType.RAILING,
        ComponentType.STEPS,
    }
)


class DesignStyle(StrEnum):
    CONTEMPORARY = "CONTEMPORARY"
    MINIMALIST = "MINIMALIST"
    TROPICAL = "TROPICAL"
    TRADITIONAL = "TRADITIONAL"


class GeneratorKind(StrEnum):
    RULE_BASED = "RULE_BASED"
    AI = "AI"


class JobStatus(StrEnum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    WAITING_FOR_USER = "WAITING_FOR_USER"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class ProjectRole(StrEnum):
    OWNER = "OWNER"
    EDITOR = "EDITOR"
    VIEWER = "VIEWER"


class RenderQuality(StrEnum):
    DRAFT = "DRAFT"
    STANDARD = "STANDARD"
    HIGH = "HIGH"
