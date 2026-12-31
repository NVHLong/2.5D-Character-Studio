# From a Dark-Background Sheet to Blinking & Waving Chibi Wolf in Godot | Wolf Lab

**WOLF-01 FIX4** · [Tiếng Việt](../wolf-fix4/README.md) · [English](../wolf-fix4/SHOWCASE_EN.md)


[Tiếng Việt](README.md)

Can a staff-free chibi character on a black-background RGB sheet (no alpha channel) be automatically matted cleanly, split into 36 independent anatomical & outfit layers, patched in occluded areas, and animated at 20 fps offline on CPU with clean eye blinks and an open 5-finger waving hand?

This showcase presents **WOLF-01 (prioritizing Character A — Red Scarf)** in **2.5D Character Studio · Wolf Lab**. Following the priority scope, W01–W05 are completed in full for **Character A**; **Character B (orange-lined cloak)** is marked **not attempted** (neither failed nor claimed passed).

![Character A Combined Idle + Wave loop — 110 frames, 5.5s at 20 fps](A_combined.gif)

**Highlights of the 5.5-second loop (110 frames · 20 fps):**
- **4-phase blink (open → half → closed → open):** clean reconstructed under-eye skin plus 4× SSAA drawn curved lashes matching each eye's 3/4 perspective, **zero iris/pupil pixels visible when closed**, with crisp white bangs remaining layered cleanly over the upper lids.
- **Staggered L/R wolf ear twitches** rotating from ear bases (backed by `head_behind_ears`) without pulling the front hair.
- **3-bone soft-mesh wolf tail (`tail_root → tail_mid → tail_tip`)** wagging with phase lag strictly behind the arm and outfit.
- **Screen-left arm wave:** shoulder raises → elbow bends → swaps from original fist to mid-open and **drawn 5-finger open hand matching A's black fingerless glove with knuckle cutout** → 2 clear wrist wave cycles → smooth return to rest. Never pulls the red scarf, hip pouch, or tail. Both boots stay firmly planted (**0.00 px heel slip**).

---

## 1. Source Sheet & Native 2K Matting (W01)

The sole art input is the `2688 × 1512` black-background RGB sheet (no alpha). W01 automatically locates the **249 px** vertical gap between the two poses, extracts the silhouette via **border-connected matting** (never thresholding black globally so dark outlines, boots, gloves, and jacket remain intact), and removes the detached 4-point corner star (`3,797 px`) from the character mask.

![Annotated source sheet showing Character A processed, Character B not attempted, and star watermark excluded](sheet_annotated.png)

Character A is cropped at full native **`830 × 1465` (`scale = 1.0`)** resolution and verified on white, gray, and dark backgrounds:

![3-background matting QA for Character A](A_check_3bg.png)

[Download Character A RGBA](A_rgba.png)

---

## 2. Fair Baseline Comparison with Legacy Chibi Lab

Legacy Chibi Lab (`processing/preview_chibi.py`) returned `pose` on the raw multi-figure sheet. Re-running it fairly on the matted single-character `A_rgba.png` also fails with `pose` because the legacy detector searches for a long staff on screen-right. Since legacy Chibi Lab produces no motion on Character A, this labeled static card serves as the baseline comparison:

![Legacy Chibi Lab baseline card](baseline_old_chibi.png)

---

## 3. 36 Visible Layers, 11 Occlusion Patches & 6 Drawn Expressions (W02)

The first automatic pass (`auto_v0`) splits 11 coarse regions. Structured refinement from internal anatomical landmarks (without hardcoding sample coordinates into shared rules) produces **36 disjoint visible layers** reconstructing `A_rgba.png` with **0 missing pixels, 0 overlapping pixels, and 0 RGB/alpha difference**.

![Before/after refinement comparison: 11 coarse auto_v0 layers vs 36 refined layers](before_after_layers.png)

![All 36 extracted visible PNG layers for Character A](layers-board.png)

[Browse 36 layer PNGs](layers/) · [Inspect rig.json](rig.json)

<details>
<summary>Full table of 36 visible layers (name, parent, material, z-order, pixels, provenance)</summary>

| # | Layer | Parent | Material | Z | Pixels (2K) | Source |
|---:|---|---|---|---:|---:|---|
| 01 | `hair_back` | `head` | `hair` | 5 | 44,395 | `refined_boundary` |
| 02 | `tail` | `hips` | `fur` | 8 | 38,160 | `auto` |
| 03 | `scarf_tail` | `scarf_neck` | `cloth_soft` | 12 | 8,348 | `auto` |
| 04 | `sleeve_R` | `torso` | `cloth_soft` | 16 | 5,080 | `auto` |
| 05 | `forearm_R` | `sleeve_R` | `skin` | 18 | 1,320 | `auto` |
| 06 | `glove_R` | `forearm_R` | `leather` | 20 | 9,341 | `auto` |
| 07 | `thigh_R` | `hips` | `skin` | 24 | 13,596 | `refined_boundary` |
| 08 | `shin_R` | `thigh_R` | `skin` | 26 | 17,068 | `refined_boundary` |
| 09 | `boot_R` | `shin_R` | `leather` | 28 | 39,933 | `auto` |
| 10 | `thigh_L` | `hips` | `skin` | 30 | 4,916 | `refined_boundary` |
| 11 | `thigh_strap_L` | `thigh_L` | `leather` | 32 | 4,714 | `auto` |
| 12 | `shin_L` | `thigh_L` | `skin` | 34 | 18,936 | `refined_boundary` |
| 13 | `boot_L` | `shin_L` | `leather` | 36 | 38,824 | `auto` |
| 14 | `shorts` | `hips` | `apparel_dark` | 40 | 16,498 | `auto` |
| 15 | `shirt_inner` | `torso` | `cloth_soft` | 44 | 16,736 | `auto` |
| 16 | `belt` | `hips` | `metal_rigid` | 48 | 5,235 | `auto` |
| 17 | `jacket_flap_R` | `torso` | `cloth_soft` | 52 | 8,828 | `auto` |
| 18 | `jacket_flap_L` | `torso` | `cloth_soft` | 54 | 10,153 | `auto` |
| 19 | `pouch` | `hips` | `leather` | 58 | 8,635 | `auto` |
| 20 | `sleeve_L` | `torso` | `cloth_soft` | 62 | 21,211 | `refined_boundary` |
| 21 | `forearm_L` | `sleeve_L` | `skin` | 64 | 3,393 | `auto` |
| 22 | `glove_L` | `forearm_L` | `leather` | 66 | 20,756 | `auto` |
| 23 | `scarf_neck` | `torso` | `cloth_soft` | 70 | 18,594 | `auto` |
| 24 | `ear_R` | `head` | `fur` | 74 | 11,501 | `refined_boundary` |
| 25 | `ear_L` | `head` | `fur` | 76 | 26,950 | `refined_boundary` |
| 26 | `face_base` | `head` | `skin` | 80 | 25,298 | `refined_boundary` |
| 27 | `mouth` | `head` | `skin` | 82 | 86 | `auto` |
| 28 | `eye_L_iris` | `head` | `eye` | 84 | 7,507 | `auto` |
| 29 | `eye_L_lash` | `head` | `eye` | 86 | 2,626 | `refined_boundary` |
| 30 | `eye_R_iris` | `head` | `eye` | 88 | 4,114 | `auto` |
| 31 | `eye_R_lash` | `head` | `eye` | 90 | 2,106 | `refined_boundary` |
| 32 | `brow_L` | `head` | `hair` | 92 | 132 | `refined_boundary` |
| 33 | `brow_R` | `head` | `hair` | 94 | 417 | `refined_boundary` |
| 34 | `hair_side_R` | `head` | `hair` | 96 | 10,317 | `refined_boundary` |
| 35 | `hair_side_L` | `head` | `hair` | 98 | 29,386 | `refined_boundary` |
| 36 | `hair_front` | `head` | `hair` | 100 | 122,095 | `refined_boundary` |

</details>

- **11 bounded occlusion patches (`patches/`):** `face_under_eyes`, `head_behind_ears`, `face_behind_hair`, `neck_behind_scarf` (the neck is fully occluded by the red scarf in the source art, so it is stored as a patch rather than fabricating visible pixels), `torso_behind_arm_L`, `torso_behind_scarf`, `tail_root`, `elbow_L_cushion`, `wrist_L_cushion`, `hair_seam_bridge`, and `knee_seam_bridge`.
- **6 drawn 4× SSAA replacement sprites (`expressions/`):** `eye_L_half`, `eye_L_closed`, `eye_R_half`, `eye_R_closed` (drawn curved closed/half eyelids), and `hand_L_mid`, `hand_L_open` (drawn fingerless glove + 5-finger waving hand sampled from A's own palette).

![11 bounded occlusion patches](patches-board.png)

![Blink states and drawn waving-hand replacement sprites](expressions-preview.png)

---

## 4. 34-Bone Hierarchical Rig, 7 Soft Meshes & 20 fps Animations (W03)

![34-bone hierarchical rig diagram generated from rig.json](rig-board.png)

| Idle (60 frames · 3.0s · 20 fps) | Wave (60 frames · 3.0s · 20 fps) |
|---|---|
| ![Character A Idle](A_idle.gif) | ![Character A Wave](A_wave.gif) |

### Focused Close-Up Loops (20 fps)

| Blink & Staggered Ear Twitch | Open-Hand Wave & Jacket / Scarf | 3-Bone Lagged Tail Behind Outfit |
|---|---|---|
| ![Close-up eyes and ears](A_closeup_eyes_ears.gif) | ![Close-up waving hand and coat](A_closeup_hand_coat.gif) | ![Close-up tail](A_closeup_tail.gif) |

### Keyframe Verification on Dark & Light Backgrounds

![Keyframes on dark and light backgrounds](keyframes_2bg.png)

---

## 5. Godot Studio · Wolf Lab Mode (W04)

**Wolf Lab** mode is integrated into `godot/studio/surface_preview.gd` in the development workspace: import a sheet, default to Character A, inspect any of the 36 manifest-driven layers, toggle the 34-bone skeleton overlay, switch between **Combined (110f) / Idle (60f) / Wave (60f)** at 20 fps, and scrub frame by frame. The **A / B** toggle stays hidden automatically while only A is present. **Playback mode:** frames are pre-rendered on CPU from the hierarchical rig and soft LBS meshes and played back in Godot with real-time skeleton overlay.

![Real Godot Studio Wolf Lab UI capture at Wave frame 26/60 with skeleton enabled](studio.png)

---

## 6. Measured Counts & Limitations

- **Measured counts (Character A):** `36` visible layers (`0` missing, `0` overlapping, `0` RGB/alpha diff), `11` bounded occlusion patches, `6` drawn expression/hand sprites, `34` acyclic bones, `7` soft LBS meshes (`0` flipped triangles across all 230 rendered frames, `0.00 px` heel slip).
- **Clips & GIFs:** `Idle` 60f (3.0s), `Wave` 60f (3.0s), `Combined` 110f (5.5s) — all at **20 fps (`50 ms/frame`, `loop=0`)**.
- **Scope & limitations:**
  - **Character B (orange-lined cloak):** not attempted under the A-first priority scope; no outfit swap or synchronized A/B GIF yet.
  - Closed/half eyes and open/mid waving hands are **drawn extensions** synthesized at 4× SSAA from A's extracted colors.
  - Occluded behind-ear, behind-scarf neck, behind-arm shoulder, and tail-root patches are bounded local reconstructions, not back-view ground truth.
  - Studio Wolf Lab plays pre-rendered CPU frames with live skeleton overlay rather than interactive viewport bone dragging.
