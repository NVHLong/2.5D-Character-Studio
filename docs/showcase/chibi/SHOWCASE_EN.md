# From one flat PNG to a looping chibi Idle in Godot

[Tiếng Việt](README.md)

Can a character raise a staff without bending it or dragging a piece of their coat along?

I built a little goggle-wearing adventurer to test that question in **2.5D Character Studio**. The only art input was [one flattened transparent PNG](input.png). The original layers, masks and rig were kept out of the automatic pipeline.

![Hand-authored reference on the left and automatic result on the right](comparison.gif)

Watch the glove, staff and scarf. The left side is my hand-authored reference. The right side is the experimental Chibi Lab result. The staff follows the glove as a rigid object, the scarf trails the torso and both boots stay planted.

The regular 0.3.0 pose estimator struggled with the oversized head and short legs. For this experiment I used regions separated by dark outlines, silhouette proportions and the long shaft on the right side of the image. Studio extracted 14 layers, estimated pivots and built a 2D hierarchy. A procedural Idle cycle drives the parts. The CPU renders 48 frames for playback in Godot.

## One input, 14 layers

<img src="input.png" width="360" alt="The single transparent input PNG">

Each tile is scaled for inspection. Look at tile 08. The gap in the shaft is where the glove covers it. The staff layer contains only the visible pixels.

![All 14 extracted PNG layers with names and pixel counts](layers-board.png)

[Individual PNGs](layers/) · [Rig data](rig.json)

## How the staff follows the hand

Orange dots mark pivots, mint lines show bones and dashed lines connect children to parents. The right glove and staff share a grip pivot and inherit motion from the right sleeve. Both boots have independent anchors.

![Rest pose and parent links for all 14 layers](rig-board.png)

## Inside Godot

Frame 19 of 48 shows the still image on the left and the Idle pose with its rig overlay on the right. Godot plays frames rendered on the CPU.

![Chibi Lab inside Studio at frame 19](studio.png)

![Automatic Idle](idle.gif)

I tuned the rules on this image after a strip of gold trim moved with the staff. This is a single-character experiment. Sleeve seams can still show, automatic blinking is missing and hidden patterns are only approximated. Chibi Lab is in the development workspace and is not included in the 0.3.0 Windows release.

**Where does the cutout effect stand out most to you?** I'd love feedback on the grip, coat edges and timing, especially from artists working with different chibi proportions.

## Other images tested in Studio

These five earlier benchmarks cover crossed arms, fabric, armor and weapons. They were separate from the Chibi Lab run.

![Five Studio benchmark characters](gallery/characters.png)

[Front](gallery/front.png) · [Armor](gallery/armor.png) · [Cape](gallery/cape.png) · [Crossed](gallery/crossed.png) · [Spear](gallery/spear.png) · [Original sheet](gallery/sheet.png)

<details>
<summary>View the A-pose, four views and earlier versions of Studio</summary>

### Front · A-pose

![Front A-pose](gallery/front_apose.png)

### Front · Turnaround

![Front turnaround](gallery/front_turnaround_4views.png)

### Studio 0.1 · Restoration comparison

![Studio 0.1](gallery/studio.png)

### Studio 0.3 · Motion and skeleton preview

![Studio 0.3](gallery/mesh.png)

</details>
