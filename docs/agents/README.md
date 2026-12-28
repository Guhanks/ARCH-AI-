<!-- Made by python -m scripts.make_docs. Edit the code, not this file. -->

# The 15 agents

| No. | Agent | What it does | AI model |
|---|---|---|---|
| 01 | [Drawing Intelligence](agent_01_drawing_intelligence.md) | Reads a drawing's linework and says what it seems to contain. It confirms nothing. | optional |
| 02 | [Orientation and Site Understanding](agent_02_orientation.md) | Establishes north and front from evidence, and labels facades with them. | no |
| 03 | [Geometry Reconstruction](agent_03_geometry_reconstruction.md) | Turns confirmed drawings into connected, calibrated plan geometry. | no |
| 04 | [Building Classification](agent_04_building_classification.md) | Classifies outline, wings, courtyards and complexity from the geometry itself. | no |
| 05 | [Architectural Reasoning](agent_05_architectural_reasoning.md) | Works out which rooms connect, which walls face outside and where the entrances are. | no |
| 06 | [Multi-Floor Coordination](agent_06_multi_floor.md) | Compares floors: missing plans, overhangs, split levels and inconsistent heights. | no |
| 07 | [Exterior Design](agent_07_exterior_design.md) | Proposes an exterior. A model may choose parameters; rules place every part. | optional |
| 08 | [Architectural Adaptability](agent_08_adaptability.md) | Independent check of a proposal against the reviewed building. No model takes part. | no |
| 09 | [3D Geometry Construction](agent_09_geometry_construction.md) | Builds one closed solid per component and writes the model file. | no |
| 10 | [Structural and Geometric Plausibility](agent_10_structural_plausibility.md) | Lists spans and projections an engineer should look at. It never says anything is safe. | no |
| 11 | [Compliance and Geometry Validation](agent_11_compliance.md) | Measures the finished file itself and compares it with the drawing. No model takes part. | no |
| 12 | [Material and Rendering](agent_12_material_rendering.md) | Prepares the task for the Blender worker. Refuses a model that has not passed validation. | no |
| 13 | [Visual Quality Assurance](agent_13_visual_qa.md) | Compares every render with the model outline and looks for blank, clipped or broken images. | no |
| 14 | [Revision Management](agent_14_revision_management.md) | Turns a request into structured edits and applies them to a copy of the design. | optional |
| 15 | [Export and Delivery](agent_15_export_delivery.md) | Writes every requested format, reads each one back and packs them with the reports. | no |
