# WOLF-01 FIX1 · Seamless Structure, Clean Outlines & Z-Safe Wave | Character A

[Tiếng Việt](README.md)

**WOLF-01 FIX1** resolves the v1 motion fragmentation defects on **Character A (Red Scarf)**: consolidates fragmented shards into **17 cohesive visible layers**, locks a z-safe outward arm-wave path in front of hair (zero abrupt z-swaps), reconstructs the occluded tail root WITH matching dark ink contour, unifies the right fist, adds bounded same-material rear seam margins (`INTER_AREA` premul), and fixes GIF header/counter collisions.

## 1. Synchronized v1 vs FIX1 Comparisons on Dark & White Backgrounds (110f · 5.5s · 20 fps)

| Dark Background (22, 26, 36) | White Background (255, 255, 255) |
|---|---|
| ![v1 vs FIX1 Combined Dark](v1_vs_fix1_combined_dark.gif) | ![v1 vs FIX1 Combined White](v1_vs_fix1_combined_light.gif) |

### Focused Close-Up Loops (v1 vs FIX1 · White Background · 20 fps)

| Shoulder–Arm Wave (Zero Hair Slicing) | Face–Chin–Scarf–Blink (Zero Cracks) | Tail Root–Hip (Clean Dark Outline) |
|---|---|---|
| ![Arm closeup](v1_vs_fix1_closeup_arm.gif) | ![Face scarf closeup](v1_vs_fix1_closeup_face_scarf.gif) | ![Tail hip closeup](v1_vs_fix1_closeup_tail_hip.gif) |

## 2. Diagnostic Comparison at `wave/025` & 5-Frame 3-BG Sheet

![Direct v1 vs FIX1 at wave/025](v1_vs_fix1_wave025.png)

![FIX1 4-region closeup at wave/025](fix1_wave025_4regions.png)

![FIX1 5 Wave frames on white, gray, and dark backgrounds](fix1_wave_5frames_3bg.png)

## 3. Cohesive 17 Layers, 17 Rear Patches & 22-Bone Rig

![17 visible layers FIX1](layers-board.png)

[Browse 17 layers](layers/) · [Inspect rig.json](rig.json)

![17 rear occlusion patches](patches-board.png)

![Blink & anatomically correct waving hand sprites](expressions-preview.png)

![22-bone FIX1 rig diagram](rig-board.png)

## 4. Godot Studio Wolf Lab Running Directly on `fix1`

![Godot Studio Wolf Lab FIX1](studio.png)

- **Identity render opaque interior drops:** `1,021 px` (v1) → **`45 px`** (FIX1).
- **Arm pixels occluded by hair in Wave:** `8,955 px` (v1) → **`0 px`** (FIX1).
- **Zero flipped triangles**, **`0.00 px` heel slip**, and **`0.0000 px` joint anchor drift** across all 230 rendered frames (Idle 60f, Wave 60f, Combined 110f @ 20 fps).
- **Character B:** not attempted (paused to polish Character A first).
