# Unified observations 0.5.1

[Schema](unified.schema.json) · [Audit and reproduction](../reports/M0_5_UNIFIED.md). A folder holds analysis.json, its source, canvas, depth and masks. The JSON embeds the exact parsed input documents under baseline (validate separately with analysis.schema.json), arms, details and visibility. The inputs map contains SHA-256 hashes of the four original JSON files before parsing. The files map covers copied assets and derived masks. All paths are flat and local. Validate with processing.unify.validate before consuming a trusted local bundle. Hashes detect drift, not authenticity.

The masks index maps bundle-local IDs to path, generating stage, pixel area and enabled status. Excluded prompts remain inspectable. Face and hand are unions of the corresponding detector proposals. Arm is arm_coverage. Apparel contact includes arm evidence. These are overlapping observations. Never sum their areas as layer coverage. A visibility joint keeps raw Pose xy and optional refined xy. A null xy is withheld. A limit is a visible endpoint, never a pivot. A relation has a pair of mask IDs, optional front ID and a local exclusive XYXY contact box. Baseline depth edges remain separate.

Conflicts have a code, level, targets and message. Targets refer to masks or joints. Unresolved indicates missing or contradictory evidence, review indicates a diagnostic and resolved records a preserved accessory. Duplicate and whole-body tests use IoU above 0.90. Joint displacement uses 5% of canvas height. Order cycles require a nonempty common intersection of contact boxes. Compare raw and refined order only as a review hint. Damaged files and mismatched provenance fail packaging before the final JSON is written.

# Analysis bundle 0.5.0

[JSON Schema, Draft 2020-12](analysis.schema.json) validates analysis.json. [Sample](../../runs/review/front/analysis.json). A bundle is complete when the JSON has been written and every referenced file validates. Accept only a supported version. Read paths relative to the bundle and reject traversal. This format contains overlapping evidence for review. It has no paint order or reconstructed pixels.

## Pixel contract

- image.width and height are decoded stored raster dimensions before EXIF orientation. The source file is copied byte-for-byte with SHA-256. original.png is its RGBA rendering. The models see RGB over white. No EXIF rotation, cropping or rescaling is applied to the saved canvas.
- Index origin is upper left, positive x right, positive y down. XYXY boxes use exclusive right and bottom. Detector boxes are clipped floats. Mask boxes are integer extents or null if empty. xy is continuous pixel position. uv equals [x / width, y / height]. Never divide by width minus one. All PNG masks are single-channel 0 or 255 in that same frame.
- models records repository, revision where applicable, actual weight hashes, thresholds, text prompt and runtime. elapsed_ms is wall time per stage excluding model construction, disk output and audit. The pinned processors define normalization and inference sizes.

## Evidence

1. detections preserves score-sorted nonempty DINO phrases at box threshold 0.23 and text threshold 0.21. There is no forced synonym resolution or suppression. character.prompt uses the highest exact person box or the full canvas with a warning. character.mask and box come from SAM. predicted_iou is the model's raw quality estimate.
2. regions indexes up to 16 non-person prompts at 0.30 or higher. Each id is local to this bundle. detection indexes the unmerged detections array from zero. confidence is DINO's phrase score. predicted_iou is SAM's independent mask estimate. Neither measures anatomical accuracy. area counts foreground pixels. Duplicate masks, masks beyond the silhouette and empty outputs remain inspectable. Warnings flag IoU above 0.90 with another mask or the character, and over 40% of a region outside the silhouette.
3. pose.mask is independent, including when pose confidence is low. pose.keypoints uses the [MediaPipe order](https://ai.google.dev/edge/mediapipe/solutions/vision/pose_landmarker) with anatomical left and right. Per-point confidence is sigmoid presence, visibility is a separate sigmoid. Below 0.5 pose score or presence, or outside bounds, status is missing with null coordinates. Low visibility can still have estimated coordinates. Never use these as observed joints without corroboration.
4. depth.path stores unsigned 16-bit relative inverse depth. Larger means estimated nearer within this one frame. No distance units, cross-image comparability or geometric accuracy. This profile runs depth every time. Consumers must explicitly reject an absent raster, never substitute zeros.
5. occlusions compares differently labeled masks sharing at least 20 pixels and 2.5% of the smaller area. Around the intersection dilated by 10 pixels, compare exclusive medians if each has at least 30 samples. depth_delta equals first minus second divided by 65535. Absolute delta above 0.055 selects a tentative front ID, otherwise null. Positive favors the first. A hypothesis can come from duplicate or mislabeled masks. Unknown and absent edges give no order. Never sort these into layers automatically.

## Consumer gate

Validate identifiers, dimensions, source hash, coordinate conversion and overlaps before reading masks. Treat label disagreement, overlapping duplicate prompts, uncertain wrists and accessories as unresolved. Review each independent observation. Future changes in transforms or confidence meanings require a new schema version. See [tests](../../tests/test_analysis.py).

## Optional pixel ownership in unified 0.5.1

With the optional `fusion` extension, read `fusion.joints[*].selected` for the chosen points and preserve nulls. Original observations remain in visibility. The active ownership palette includes new assignments tracked by the binary fusion_added mask. The separate fusion_alpha.png is an 8-bit opacity raster in the files manifest, outside the binary partition. See [fusion results](../reports/M0_5_FUSION.md).

When `ownership.panels` exists, the active palette replaces garment with visible surfaces. The disabled garment mask remains available for comparison. Use `audit.panel_baseline` for the immediately preceding counts. The original `supported` and `order_checks` preserve prior hypotheses. The new `order_after` uses only matched manual observations in their local boxes. Each entry of `panels.interfaces` stores a connected boundary, its length in shared pixel sides, prior directions and any local observations. A null front leaves the direction open. Never extend a reviewed direction beyond its observation box. See [surface evaluation](../reports/M0_5_SURFACES.md).

An analysis with `ownership` retains all source observations. Each key in `ownership.palette` names a visible part with a six-digit RGB color and a corresponding `own_<key>` binary mask. These masks plus `own_pending` partition `own_domain` exactly. Diagnostic masks are excluded from the partition. `own_overlap` marks competing normalized source labels, `own_disputed` is its intersection with pending pixels and `own_outside` marks domain pixels beyond the original foreground with weapon.

`ownership.core` records the source digest, model digest and SAM proposals. `ownership.audit` records counts, contact support, cycles and order comparisons. Each `order_checks` entry counts original shared pixels within the contact box. A positive `back_owned` calls for review even when the graph is acyclic. Zero shared pixels provide no direct pixel evidence for that direction. Keep the original `conflicts` and `visibility` separate from these diagnostics. See the [benchmark](../reports/M0_5_OWNERSHIP.md).
