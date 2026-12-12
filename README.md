![DBS_SceneProjection for Griptape: one plate frame to a projection setup in Nuke](docs/images/banner.jpg)

<div align="center">

# From one frame to a projection setup in Nuke, on Griptape Nodes

Free, open-source Griptape Nodes library and Nuke node. One frame of your plate and your tracked camera in,
floor, walls and objects out, projected and lined up with the track.

**[Install](#install)** · [Nodes](#nodes) · [Workflows](#workflows) · [Changelog](CHANGELOG.md) · [DBS_SceneProjection](https://github.com/dborrull/DBS_SceneProjection) · [DBS_SplatTrain](https://github.com/dborrull/DBS_SplatTrain)

![licence MIT](https://img.shields.io/badge/licence-MIT-blue)
![version 0.2.0](https://img.shields.io/badge/version-0.2.0-blue)
![Nuke 17.1](https://img.shields.io/badge/Nuke-17.1-orange)
![Griptape Nodes 0.115](https://img.shields.io/badge/Griptape_Nodes-0.115-purple)

</div>

DBS_SceneProjection for Griptape is a [Griptape Nodes](https://www.griptapenodes.com/) library for compositors: from one frame of a plate to a projection-ready 3D setup in Nuke, with no ComfyUI or Blender in between. With a tracked camera, the setup is placed in the track's world and renders through the shot camera.

Built on the ideas of [DBS_SceneProjection](https://github.com/dborrull/DBS_SceneProjection) (the fitting code is a copy of its `geofit`, with fixes), using [MoGe-2](https://github.com/microsoft/MoGe) for geometry and [SAM 3](https://github.com/facebookresearch/sam3) for labels.

## Nodes

All nodes are in the **DBS/Geometry** category, in DBS teal.

| Node | What it does |
|---|---|
| **DBS MoGe Geometry** | One plate frame → metric point map, depth, normals and camera with MoGe-2. Optional `fov_x` sets the real lens. Writes `*_geo.npz`, `*_geo.json` and `*_geo.exr` (Z, mask, P, N channels). |
| **DBS Segment Labels** | SAM 3 masks for a whole label preset (`urban`, `interior`, `exterior`, `all`) in one pass, plus your own `text:role` labels → `seg.npz` + `labels.json`. |
| **DBS Fit Scene** | MoGe geometry (+ optional labels) → projection camera, floor, walls and objects (boxes, cylinders, cards or relief meshes) → `fit.json`, a meshes file and a depth preview comparing MoGe with the fitted geometry. |
| **DBS Shot Camera** | A tracked camera (`.dbs_camera.json` from Nuke, or a USD with an animated camera) at the plate's frame → its lens as `fov_x` for DBS MoGe Geometry. |
| **DBS Track Scale** | Scale between MoGe and the track, solved on the plate itself: SIFT matches against other frames of the sequence, lifted with MoGe's points and reprojected through the tracked camera. Frames with real parallax decide; frames where the camera only moves along its view barely count. |
| **DBS Nuke Export** | `fit.json` → USD scene (Y up, metres) + a ready-to-open `.nk`: the plate as a Read and a Group with Camera4, Project3DShader, GeoImport, GeoBindMaterial, GeoTransform (live *scene scale*), GeoVisibility (*show only*), GeoScene and ScanlineRender2. With `camera_file` + `scale_json` it uses the tracked camera. |

## Workflows

The library ships two ready-made workflow templates (in `griptape_nodes_dbs_library/workflows/`, listed among Griptape Nodes' templates once the library is added). Each starts with a **Start Flow** whose fields are the only things to fill in and ends with an **End Flow** that returns the files, so it runs as is and can be published as a Nuke gizmo with Foundry's *Publish to Nuke Gizmo*:

| Template | Fill in | Returns |
|---|---|---|
| **dbs_template_still_projection** | `plate_path` (one frame on disk, with a browse button), `label_preset` and `geometry` (drop-down menus), `file_prefix` (optional) | `nk_file`, `usd_file` |
| **dbs_template_tracked_projection** | the same + `camera_file` (`.dbs_camera.json` or USD) | `nk_file`, `usd_file`, `scale`, `scale_error_px` |

![The tracked template in the Griptape Nodes editor: Inputs (browse buttons for the plate and the camera, drop-down menus for the preset and the geometry), DBS Shot Camera, DBS Segment Labels, DBS MoGe Geometry, DBS Fit Scene, DBS Track Scale, DBS Nuke Export and Outputs](docs/tracked_template.png)

Every DBS node that takes the plate also accepts its file path as text. `file_prefix` is optional everywhere: left empty, the files are named after the plate (`shot.1500.png` → `shot_1500…`). An empty plate or camera stops the run with a message saying where to fill it in.

**Still projection** (any plate):

```
Load Image ─┬─> DBS Segment Labels ──────────────┐
            ├─> DBS MoGe Geometry ──> DBS Fit Scene ──> DBS Nuke Export
            └───────────────────────────────────────────────┘ (plate)
```

**Tracked shot**:

1. In Nuke, select the tracked camera, open the Script Editor and run [`nuke/dbs_export_camera.py`](nuke/dbs_export_camera.py). It writes `<camera>.dbs_camera.json` (world matrix and lens per frame of the script's range). It reads one node only, so it also works in Nuke Non-commercial.

   **Is Griptape connected?** With [`nuke/dbs_griptape.py`](nuke/dbs_griptape.py) installed (see its header), the DBS button of Nuke's Nodes toolbar creates the DBS_SceneProjection_Griptape node; its **Test connection** button checks the engine. It shows the engine version, the GPU and whether DBS Library is loaded, or why it can't connect.
2. Load one frame of the plate sequence (e.g. `plate.1500.png`): its frame number must be a frame of the track, and the other frames must be on disk next to it.
3. **DBS Shot Camera** (camera file + plate) → its `fov_x` into **DBS MoGe Geometry**.
4. **DBS Track Scale** (MoGe's `geo_npz`, the camera, the plate) → `scale_json`. A median error under ~3 px and agreeing *reliable* frames mean a good solve.
5. **DBS Nuke Export** with `camera_file` and `scale_json` connected: the projection camera is the shot camera at the plate's frame and the render goes through the animated camera. Fine-tune with the Group's *scene scale* if needed.

## Install

1. Clone this repository anywhere.
2. In the Griptape Nodes editor: *Settings → Libraries → + Add Library* → `griptape_nodes_dbs_library/griptape-nodes-library.json`. The engine installs the dependencies (PyTorch CUDA 12.8, MoGe, SAM 3, usd-core, OpenCV) in the library's own environment.
3. Download the models:
   - `gtn models download Ruicheng/moge-2-vitl-normal` (vitb / vits for less VRAM)
   - `facebook/sam3` is gated: accept its licence on Hugging Face and set your own Hugging Face token in Griptape Nodes before downloading it.

Requires an NVIDIA GPU (CUDA). The `.nk` needs Nuke 15 or later (USD 3D system); tested in Nuke 17.1. MoGe-2 is pinned to the last commit before MoGe-3, whose `flex-gemm` dependency needs a CUDA build on Windows.

## Conventions

- MoGe files: OpenCV camera space (X right, Y down, Z forward), MoGe metric units (roughly metres, scale not guaranteed). Invalid pixels are 0 with `mask = 0`. Intrinsics in `geo.json` are normalized (fx by width, fy by height).
- `fit.json`: Z-up world, as in DBS_SceneProjection.
- USD and Nuke: Y up, the camera looks down −Z, rotation order XYZ. Geometry is grouped under `/structure`, `/objects` and `/backdrop`; the camera is `/cameras/plate_cam` (still) or `/cameras/shot_cam` (tracked, animated).
- `.dbs_camera.json`: per frame, Nuke's row-major 4×4 world matrix (translation in the last column), focal, haperture, vaperture and win_translate.

## License

MIT © 2026 David Borrull. MoGe is MIT (DINOv2 parts Apache 2.0). SAM 3 is under Meta's SAM License, which allows commercial use; its model weights are downloaded separately under that licence.
