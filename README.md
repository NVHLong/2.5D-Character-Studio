# 2.5D Character Studio

**WOLF-01 FIX4** · [Tiếng Việt](docs/showcase/wolf-fix4/README.md) · [English](docs/showcase/wolf-fix4/SHOWCASE_EN.md)

Offline desktop tool built with **Godot 4.7.2** and a local **Python CPU** worker: take a single full-body character PNG (or a 4-view turnaround sheet), decompose semantic body and outfit layers, reconstruct hidden joint and clothing areas, build weighted triangle meshes, and inspect rigged motion side by side with zero cloud uploads.

![2.5D Character Studio Overview](docs/showcase/studio/00_cover_25d_studio_16x9.webp)

---

## Showcases

- **Chibi Lab (Single PNG → 14-Layer Rig):** [Tiếng Việt](docs/showcase/chibi/README.md) · [English](docs/showcase/chibi/SHOWCASE_EN.md)
- **Wolf Lab (V1):** [Tiếng Việt](docs/showcase/wolf/README.md) · [English](docs/showcase/wolf/SHOWCASE_EN.md)
- **Wolf Lab (FIX1):** [Tiếng Việt](docs/showcase/wolf-fix1/README.md) · [English](docs/showcase/wolf-fix1/SHOWCASE_EN.md)
- **M2-PREVIEW 0.3.0 Report:** [Mesh & Occlusion Repair on CPU](docs/reports/M2_PREVIEW_MESH_RESULT.md)

---

## Desktop Tool Interface (Godot 4.7.2)

### Auto-Rig & Soft Mesh Preview (Preview 0.3)
Import a single upright PNG, JPEG, or WebP character to generate 14 layers with weighted triangle meshes, joint occlusion patches, skeleton overlay, and 48 CPU-rendered motion frames playable side by side (`TĨNH` vs `ĐỘNG`).

![2.5D Character Studio Preview 0.3 — Auto-Rig Mesh](docs/showcase/studio/01_studio_preview_mesh.webp)

### Full Editor — 18-Layer Tree, Interactive Pivots & Non-Destructive Layer Paint (M1.5)
Inspect or isolate any of 18 semantic layers, drag integer joint pivots, check rotation gaps, and paint occluded regions behind arms or clothing without altering original source pixels.

![2.5D Character Studio M1.5 Editor](docs/showcase/studio/02_studio_m15_editor.webp)

![Layer Paint & Occlusion Mask Workspace](docs/showcase/studio/03_studio_layer_paint.webp)

---

## 4-View Female Character Normalization & Surface QA (MV-01 → MV-05 & M2-03G)

- **MV-01 5-View Alignment:** Normalizes A-pose, Front, Back, Left Side, and Right Side onto a shared `960 × 1600` canvas using single-pass Lanczos resampling with `0.0 px` crown, foot, and torso-axis spread.
- **MV-04 / MV-05 Shape-Only Occlusion Guidance:** Uses binary side/back silhouettes to bound underarm and rear-hem repair masks while keeping 100% of fill colors strictly from the target front view.
- **M2-03G Surface & Edge Restoration:** Continuous premultiplied UV sampling and same-part color restoration cut bright edge halo along the skirt hem, inner thighs, and boot cuffs from `856 px` down to `0 px`.

![MV-01 5-View Normalized Alignment Board](docs/showcase/studio/04_female_4views_5panel.webp)

![M2-03G Before & After Surface QA](docs/showcase/studio/05_female_surface_qa.webp)

---

## Chibi Lab & Wolf Lab Previews

| Chibi Lab (Single Flat PNG → 14 Layers) | Wolf Lab (22-Bone Soft Mesh Rig) |
|---|---|
| ![Chibi Lab Comparison](docs/showcase/chibi/comparison.gif) | ![Wolf Lab FIX1 Combined](docs/showcase/wolf-fix1/A_combined_dark.gif) |

---

## Open-Source Repositories & Technical Stack

Every model and tool below was integrated or evaluated locally on CPU:

| Project / Model | License | Role in 2.5D Character Studio |
|---|---|---|
| [Godot Engine 4.7.2](https://github.com/godotengine/godot) | MIT | Desktop Studio UI, Skeleton2D/Bone2D checks, interactive viewer, Windows x64 export |
| [SAM 2 / SAM 2.1 Hiera Tiny](https://github.com/facebookresearch/sam2) | Apache-2.0 | Offline CPU silhouette and semantic part segmentation |
| [Grounding DINO Tiny](https://github.com/IDEA-Research/GroundingDINO) | Apache-2.0 | Open-vocabulary region proposals for clothing, limbs, and accessories |
| [MediaPipe Pose / OpenCV Zoo ONNX](https://github.com/google-ai-edge/mediapipe) | Apache-2.0 | 33-landmark CPU pose estimation bundled for fast Preview 0.3 auto-rigging |
| [Depth Anything V2 Small](https://github.com/DepthAnything/Depth-Anything-V2) | Apache-2.0 | Relative depth ordering cues for layered anatomy |
| [LaMa](https://github.com/advimman/lama) & [2DAutoRigger](https://github.com/matbn/2DAutoRigger) | Apache-2.0 / MIT | Evaluated inpainting and 2D auto-rigging adapters (M1 tooling) |
| [See-through](https://github.com/shitagaki-lab/see-through) & [ViTPose+ Small](https://huggingface.co/usyd-community/vitpose-plus-small) | Apache-2.0 | Layered anime decomposition architecture reference & optional CPU wrist landmark check |
| Python 3.12 · OpenCV · NumPy · Pillow · SciPy · PyTorch / ONNX | Open-Source | Offline CPU image processing, soft-mesh rasterization, occlusion patches, and automated regression tests |

---

## Install & Run Locally (Windows PowerShell · Python 3.12 x64)

Model checkpoints, test fixtures, `runs/`, and Windows release ZIP binaries are excluded from Git.

```powershell
py -3.12 -m venv .venv
$python = '.\.venv\Scripts\python.exe'
& $python -m pip install -r requirements.txt
& $python scripts/models.py
& $python -m processing.analyze <path-to-character.png> --out runs/my-test
godot --path godot -- "$PWD/runs/my-test/<stem>/analysis.json"
```

Or launch the Studio interface directly with `RUN_STUDIO.bat` (or open `godot/project.godot` in Godot 4.7.2).

---

## Architecture, Reports & Limitations

- [Image Analysis Research & Licenses](docs/architecture/IMAGE_ANALYSIS_RESEARCH.md) · [Schema Contract](docs/architecture/IMAGE_ANALYSIS_SCHEMA.md) · [Workflow](docs/WORKFLOW.md)
- **Current limitations:** Motion frames are pre-rendered on CPU and played back smoothly at 20 fps inside Godot rather than editing soft-mesh weights live in real time. Single-image auto-rigging works best on an upright humanoid with separated limbs on a clean background; heavily crossed limbs or flowing capes can still require manual mask edits.
