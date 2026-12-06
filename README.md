# DBS Library for Griptape Nodes

Nodes from [DBS_SceneProjection](https://github.com/dborrull/DBS_SceneProjection) for Griptape Nodes: from one frame of a plate to a projection-ready 3D setup in Nuke, with no ComfyUI or Blender in between.

## Nodes

| Node | What it does |
|---|---|
| **DBS MoGe Geometry** | One plate frame → metric point map, depth, normals and camera with [MoGe-2](https://github.com/microsoft/MoGe) (MIT). Writes `*_geo.npz`, `*_geo.json` and `*_geo.exr` (Z, mask, P, N channels) to the project's outputs, the same files DBS_SceneProjection reads. |

Masks come from the official [SAM3 library](https://github.com/griptape-ai/griptape-nodes-library-sam3).

## Install

1. Clone this repository anywhere.
2. In the Griptape Nodes editor: *Settings → Libraries → + Add Library* → `griptape_nodes_dbs_library/griptape-nodes-library.json`.
3. Download a model: `gtn models download Ruicheng/moge-2-vitl-normal` (vitb / vits for less VRAM).

Requires an NVIDIA GPU (CUDA). MoGe-2 is pinned to the last commit before MoGe-3, whose `flex-gemm` dependency needs a CUDA build on Windows.

## Conventions

OpenCV camera space (X right, Y down, Z forward), MoGe metric units (roughly metres, scale not guaranteed). Invalid pixels are 0 with `mask = 0`. Intrinsics in `geo.json` are normalized (fx by width, fy by height).

## License

MIT © 2026 David Borrull. MoGe is MIT (DINOv2 parts Apache 2.0).
