"""How a workflow can end early."""

from __future__ import annotations

from shared.contracts.common import Issue


class Stopped(Exception):
    """A gate refused to go on. This is a normal result, not a fault."""

    def __init__(self, message: str, issues: list[Issue] = ()) -> None:
        super().__init__(message)
        self.message, self.issues = message, list(issues)
