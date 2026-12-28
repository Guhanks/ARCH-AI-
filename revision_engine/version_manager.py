"""Version rules: numbers only grow, every revision has a parent, nothing is overwritten."""

from __future__ import annotations

from collections.abc import Iterable, Mapping


class VersionError(ValueError):
    pass


def next_version(existing: Iterable[int]) -> int:
    return max(existing, default=0) + 1


def lineage(item: str, parents: Mapping[str, str | None]) -> list[str]:
    """The item followed by its ancestors, newest first."""
    out, seen = [], set()
    current: str | None = item
    while current is not None:
        if current in seen:
            raise VersionError(f"{item} has a loop in its history")
        if current not in parents:
            raise VersionError(f"{current} is missing from the history")
        seen.add(current)
        out.append(current)
        current = parents[current]
    return out


def rollback_target(item: str, target: str, parents: Mapping[str, str | None], approved: set[str]) -> str:
    """Check that ``target`` is an approved ancestor. Rolling back makes a new version from it."""
    if target not in lineage(item, parents)[1:]:
        raise VersionError("You can only go back to an earlier version of the same design.")
    if target not in approved:
        raise VersionError("That version was never approved.")
    return target
