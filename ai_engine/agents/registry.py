"""All 15 agents, by name."""

from __future__ import annotations

from ai_engine.agents.adaptability.agent import AdaptabilityAgent
from ai_engine.agents.architectural_reasoning.agent import ArchitecturalReasoningAgent
from ai_engine.agents.building_classification.agent import BuildingClassificationAgent
from ai_engine.agents.compliance.agent import ComplianceAgent
from ai_engine.agents.drawing_intelligence.agent import DrawingIntelligenceAgent
from ai_engine.agents.export_delivery.agent import ExportDeliveryAgent
from ai_engine.agents.exterior_design.agent import ExteriorDesignAgent
from ai_engine.agents.geometry_construction.agent import GeometryConstructionAgent
from ai_engine.agents.geometry_reconstruction.agent import GeometryReconstructionAgent
from ai_engine.agents.material_rendering.agent import MaterialRenderingAgent
from ai_engine.agents.multi_floor.agent import MultiFloorAgent
from ai_engine.agents.orientation.agent import OrientationAgent
from ai_engine.agents.revision_management.agent import RevisionManagementAgent
from ai_engine.agents.structural_plausibility.agent import StructuralPlausibilityAgent
from ai_engine.agents.visual_qa.agent import VisualQaAgent

AGENTS = {
    a.name: a
    for a in (
        DrawingIntelligenceAgent(),
        OrientationAgent(),
        GeometryReconstructionAgent(),
        BuildingClassificationAgent(),
        ArchitecturalReasoningAgent(),
        MultiFloorAgent(),
        ExteriorDesignAgent(),
        AdaptabilityAgent(),
        GeometryConstructionAgent(),
        StructuralPlausibilityAgent(),
        ComplianceAgent(),
        MaterialRenderingAgent(),
        VisualQaAgent(),
        RevisionManagementAgent(),
        ExportDeliveryAgent(),
    )
}
