"""Build the LangGraph graph of each workflow."""

from __future__ import annotations

from functools import lru_cache

from langgraph.graph.state import CompiledStateGraph

from ai_engine.orchestrator.checkpoints import saver
from ai_engine.workflows import analysis, building, concept, export, model, render, revision

BUILDERS = {
    "analysis": analysis.build, "building": building.build, "concept": concept.build, "model": model.build,
    "render": render.build, "revision": revision.build, "export": export.build,
}  # fmt: skip


@lru_cache
def graph(workflow: str) -> CompiledStateGraph:
    return BUILDERS[workflow]().compile(checkpointer=saver())
