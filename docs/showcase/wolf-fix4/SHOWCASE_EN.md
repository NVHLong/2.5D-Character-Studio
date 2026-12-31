# WOLF-01 FIX4 · When the glove lifts away

[Tiếng Việt](README.md) · [PNG](A_rgba.png) · [Rig JSON](rig.json)

At rest, the glove covers one corner of the hip pouch. When the red-scarf wolf waves, the corner needs to reappear while the background shows through between the arm and jacket.

![FIX4 · Idle + Wave](FIX4_combined.gif)

## FIX3 → FIX4

![FIX3 vs FIX4 · Wave](wave_FIX3_FIX4_full.gif)

Watch below the sleeve as the hand rises. FIX3 exposes a dark rectangle and a clipped pouch corner. FIX4 trims the underarm patch and rebuilds the pouch corner and jacket hem. The pouch and underarm edges still look slightly uneven up close.

![FIX3 vs FIX4 · Hip pouch](pockets_FIX3_FIX4.gif)

[Shoulder close-up](shoulder_FIX3_FIX4.gif) · [Check three backgrounds](key_frames_FIX3_vs_FIX4.png)

## 17 layers and 20 repair patches

Each tile is scaled independently. The last tile shows the input. The waving arm has separate sleeve, forearm and glove layers.

![Layers](layers-board.png)

[Layers PNG](layers/) · [Patches PNG](patches/)

## 22 bones at rest

Gold dots mark pivots. The tail has a three-bone chain so its tip can follow its base. In the JSON, rig_spec.bones contains the hierarchy in 415 × 732 working coordinates.

![Rig](rig-board.png)

## Godot · Wolf Lab

![Studio · Wave](studio_wolf_fix4_A.png)

The development build shows the still and the animated rig side by side. A CPU renderer uses the bone hierarchy and soft mesh to generate frames for Godot playback at 20 fps. The main loop spans 110 frames over 5.5 seconds. Sample A uses manual mask corrections and additional reference art for eyes and hand. Automatic results on other inputs remain unverified. The Windows 0.3.0 ZIP predates FIX4.
