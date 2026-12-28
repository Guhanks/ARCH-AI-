"""What each project role may do."""

from __future__ import annotations

from shared.enums import ProjectRole

_RANK = {ProjectRole.VIEWER: 1, ProjectRole.EDITOR: 2, ProjectRole.OWNER: 3}


def allows(role: ProjectRole | str | None, needed: ProjectRole) -> bool:
    return role is not None and _RANK[ProjectRole(role)] >= _RANK[needed]
