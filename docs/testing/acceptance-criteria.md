# Acceptance criteria

Section 23.1 of the specification, and what shows that each one is met.

| Criterion | State | Shown by |
|---|---|---|
| Create a project and upload supported files | Met | `test_drawing_to_package`, browser test |
| Originals are kept with checksum and metadata | Met | `test_uploads_keep_their_name_and_bytes`, `test_stored_files_are_never_replaced` |
| Geometry can be reviewed and corrected | Met | `tests/drawing/test_edits.py`, browser test of corrections |
| Scale and orientation are confirmed or marked unknown | Met | `test_missing_scale_blocks_reconstruction`, `test_missing_north_arrow_is_unknown_not_up` |
| Irregular outlines, openings, voids and several floors | Met on generated plans | `test_reconstruction_matches_ground_truth` |
| Concepts carry sources, assumptions and reasons | Met | `test_components_have_ids_sources_and_origins`, `test_description_names_only_what_the_design_contains` |
| The independent check blocks failures | Met | `test_no_false_approval`, `test_sabotaged_models_are_refused` |
| Editable parts with stable IDs | Met | `test_components_have_ids_sources_and_origins`, `test_ifc_ids_are_stable_and_classes_are_real` |
| The model is validated before approval | Met | `test_a_model_that_fails_validation_is_not_released` |
| Renders match the approved version | Met | `test_picture_of_another_revision_fails` |
| Exports open in the target program, with textures | **Partly** | `test_every_format_reads_back`. Blender files are reopened in Blender. SketchUp files were never opened in SketchUp, nor IFC files in a BIM program |
| Changes keep the other parts and are checked again | Met | `test_only_the_requested_parts_change`, `test_adaptability_still_guards_revisions` |
| Complete audit and version history | Met | `test_the_database_protects_history` |
