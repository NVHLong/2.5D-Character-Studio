# M0.5 benchmark · hold full decomposition

**Decision.** Use Grounding DINO and SAM 2.1 Tiny for reviewable proposals. Retain MediaPipe Pose as an independent check. Keep depth experimental. None of the five outputs establishes reliable part ownership or drawing order. Do not use them directly as cutting masks or rig pivots.

[Comparison sheet](../../runs/review/review.png) · [Measurements](../../runs/review/metrics.json) · [Example JSON](../../runs/review/spear/analysis.json) · [License review](../architecture/IMAGE_ANALYSIS_RESEARCH.md)

## Test design

Five separate upright inputs came from one original generated fantasy lineup on white. The lineup was made for analysis while the user's Google Flow input was pending. No existing character was redesigned. This is a controlled single-style diagnostic with shared background and composition. The five examples are not independent evidence of broad robustness. Sheet SHA-256 is 61d6865bfd788613ad19357b2d06eb8de37fd4fffdfa7ebd833b66aad87cb8b4 (case insensitive). The [fixture script](../../scripts/fixtures.py) cuts between subjects before inference. No review mark, white-background mask, or manually supplied detection enters any model.

The [evaluation script](../../scripts/evaluate.py) treats pixels with minimum RGB channel below 235 as a foreground proxy including gear. This misses pale highlights, strands and antialiasing. Proxy IoU is intersection area divided by union area, never true segmentation accuracy. Eye and wrist errors are Euclidean distances in 887-pixel-high inputs to approximate human review marks from the sheet. These marks were recorded during inspection after inference. Crossed wrists were excluded because ownership is ambiguous. No dense semantic, visibility, depth or occlusion annotations exist.

| Illustration | SAM proxy IoU | Pose proxy IoU | Eye errors L/R px | Wrist errors L/R px | Regions | Ordered / overlap pairs |
|---|---:|---:|---|---|---:|---:|
| Front tunic | .9682 | .9542 | 2.7 / 7.8 | 25.7 / 14.9 | 16 | 0 / 9 |
| Plate armor | .9727 | .9348 | 2.1 / 5.3 | 165.5 / 48.1 | 11 | 2 / 11 |
| Long hair and cape | .9488 | .9532 | 5.2 / 17.2 | 81.3 / 71.6 | 6 | 2 / 9 |
| Held spear | .8910 | .7759 | 7.1 / 14.2 | 16.0 / 58.8 | 16 | 1 / 5 |
| Crossed limbs and bags | .9234 | .8784 | 2.3 / 8.6 | excluded | 13 | 0 / 4 |

**Across cases** the unweighted proxy means are 0.9408 for prompted SAM and 0.8993 for Pose. Median eye error is 6.2 px across ten marks. Median wrist error is 53.45 px across eight marks. Pose presence exceeded 0.99 for every subject. The armor left wrist had 0.881 visibility despite a 165.5 px miss.

## What failed

- DINO returned a person box and face and hair proposals on all five. On the tunic, two false cape proposals survived the 0.30 threshold. Duplicate hand, leg and belt labels also survived. Detector scores do not express part accuracy.
- On armor, the landmark network placed one wrist near the upper arm. The pose silhouette filled the spaces between gauntlets and torso. SAM separated those gaps more effectively.
- On the mage, the cape mask had 0.9997 IoU **with the full silhouette**, despite a SAM quality score of 0.984. The armor label also covered virtually the whole mage. Both proposals are flagged. Low visibility on covered ankles is useful evidence for withholding joints.
- On the ranger, 97.0% of the separate “sword spear” proposal lay outside the character silhouette. Clipping proposals to that silhouette would erase the weapon. The pose mask dropped much of the cape.
- On crossed arms, neither hand was independently proposed above the selected threshold. The two wrist estimates cluster around the crossing. The weapon phrase remained ambiguous.
- Depth introduced a strong near-field gradient along the white floor. Of 38 measured overlaps only five passed the depth heuristic. Two involved duplicate armor-versus-hair comparisons, two involved mage clothing versus hair and one compared leg versus leg boot. None resolves the folded arms. No ordering accuracy is claimed.
- OpenPose, Yet Another Anime Segmenter and DensePose have no inference results. The [research matrix](../architecture/IMAGE_ANALYSIS_RESEARCH.md) gives the separate restrictions and unresolved weight terms. They were excluded from rankings.

The contact sheet uses gray for shared foreground, mint for SAM alone and coral for Pose alone. Selected proposals show only the highest-scored instance per displayed label, with hair in mint, face yellow, hand pink, cape purple and weapon blue. Stacked tints are for visual review only. Red rings mark review points. Bright depth means relatively nearer.

## Runtime and reproducibility

Windows, i5-11300H, 15.7 GiB usable RAM, Intel Iris Xe, CPU only. Python 3.12.10, PyTorch 2.9.1, Transformers 4.57.3 and OpenCV 5.1.0. Four Torch threads, one OpenCV thread, seed zero. One sequential five-image pass averaged 26.8 ms Pose, 6997.6 ms DINO, 2758.2 ms SAM and 930.8 ms depth, or 10.71 s total model time per image excluding initialization and output. Separate single-spear peak working set was 2.52 GiB. No GPU benchmark.

The second complete pass produced byte-identical PNGs for all five cases on this machine. Audit warnings were added between runs. A separate unchanged front run differed only in timing. Three automated tests passed, including validation of all five bundles. Godot 4.7.2 headless loaded all five sets with all display modes enabled. Interactive graphics and physical mouse behavior were not visually verified.

## Next experiment before M1

Collect independently drawn examples, including the user's Flow image, varied backgrounds and unusual proportions. Annotate visible limb masks, weapon pixels, occlusion pairs and hidden joints independently of model outputs. Compare DINO boxes alone against SAM prompts with positive and negative points generated from corroborated landmarks. Test separate accessory proposals without clipping. Report per-class IoU, boundary F-score, visible-joint PCK with a stated tolerance, occlusion precision and abstention rate on held-out images. Require reliable separation of garment versus person, supported wrist locations, weapon retention and explicit abstention on ambiguous crossings before committing to decomposition.

