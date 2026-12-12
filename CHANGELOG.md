# Changelog

## 0.2.0 (2026-12-12), beta

The Nuke node works end to end, as DBS_SceneProjection does. Renamed to
**DBS_SceneProjection for Griptape**.

### Nuke node (DBS_SceneProjection_Griptape)

- Runs the workflow on your own Griptape Nodes engine from Nuke 17.1 and brings the setup back.
- Panel laid out as DBS_SceneProjection's: plate / camera / labels / geometry / output.
- **plate:** reference frame (+ set to current frame) and input color (viewer transform or sRGB).
  Any node can feed the plate (an undistort, a retime...). The frame is written, plus the
  neighbour frames DBS Track Scale needs.
- **camera:** with a tracked camera, its lens and the track scale come from the track. Without
  one: focal (0 = estimate), film back width and camera height (0 = auto).
- **labels:** label preset, show labels, and an extra labels box (text:role, or
  text:object:shape).
- **output:** an output folder with a vNNN subfolder per run.
- **Run:** coloured status with a progress bar and the current step.
- **Import setup:** pastes the setup below the node, named `<node>_setup`, wired to the real
  plate (no extra Read).
- Talks to the engine on its local pipe instead of `gtn request`: 2 ms per request instead
  of ~20 s. Test connection answers at once; a tracked run takes about 1:17.
- Menu icon in the DBS menu.

### Library

- Both workflow templates take `extra_labels`. The still template also takes `fov_x` and
  `camera_height`.
- DBS Nuke Export writes normals in the USD: without them Nuke's 3D viewer showed no
  projection (ScanlineRender did).

### Other

- Renamed DBS_GriptapeNodes / DBS_GriptapeProjection -> DBS_SceneProjection for Griptape (repo
  DBS_SceneProjection-Griptape, Nuke node DBS_SceneProjection_Griptape). The Griptape library
  keeps its name, DBS Library, so saved workflows still find their nodes. Nodes in old scripts
  keep working.
- README: centred header with links and badges; new banner.

## 0.1.0 (2026-12-07), not released

- DBS Library for Griptape Nodes: DBS MoGe Geometry, DBS Segment Labels, DBS Fit Scene,
  DBS Shot Camera, DBS Track Scale and DBS Nuke Export.
- Workflow templates (still and tracked) with Start / End Flow, ready for Publish to Nuke Gizmo:
  drop-down menus, file pickers, optional file_prefix.
- DBS Nuke Export: 'extract for paint' button on the projection Group.
- First Nuke node: Test connection, and Run with any node on the plate.
