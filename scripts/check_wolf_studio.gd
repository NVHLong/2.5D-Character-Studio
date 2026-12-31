extends SceneTree

func _initialize() -> void:
    run.call_deferred()


func check(ok: bool, message: String) -> void:
    if not ok:
        push_error("WOLF_STUDIO_FAIL: " + message)
        quit(3)


func run() -> void:
    var studio = load("res://studio/studio.tscn").instantiate()
    root.add_child(studio)
    await process_frame
    studio._open_surface_preview()
    await process_frame
    await process_frame
    var p = studio.get_node("SurfacePreview")
    p.vi = true

    var args := OS.get_cmdline_user_args()
    var wolf_dir := ProjectSettings.globalize_path("res://../runs/wolf-lab/fix1")
    var out_png := ""
    for a in args:
        if String(a).begins_with("--wolf-dir="):
            wolf_dir = String(a).substr(11)
        elif not String(a).begins_with("--"):
            out_png = String(a)

    check(p._load_wolf_dir(wolf_dir), "load wolf_lab manifest from " + wolf_dir)
    check(p.rig.get("profile", "") == "wolf_lab", "profile wolf_lab")
    check(p.wolf_char == "A", "default char A")
    var exp_layers: int = p.rig.bones.size()
    check(exp_layers >= 10, "dynamic layer count")
    check(p.buttons.has("wolf_ab") and not p.buttons["wolf_ab"].visible, "A/B button hidden when only A exists")

    # Verify Combined clip (110 frames @ 20 fps)
    check(p.wolf_clip == "combined" and p.total_frames == 110 and int(p.frame_fps) == 20, "combined 110f @ 20fps")
    for idx in [0, 27, 50, 75, 109]:
        check(p._load_frame(idx), "combined frame " + str(idx))

    # Verify Idle clip (60 frames @ 20 fps)
    p.buttons["wolf_idle"].pressed.emit()
    check(p.wolf_clip == "idle" and p.total_frames == 60, "idle 60f")
    for idx in [0, 13, 27, 59]:
        check(p._load_frame(idx), "idle frame " + str(idx))

    # Verify Wave clip (60 frames @ 20 fps)
    p.buttons["wolf_wave"].pressed.emit()
    check(p.wolf_clip == "wave" and p.total_frames == 60, "wave 60f")
    for idx in [0, 15, 25, 35, 55, 59]:
        check(p._load_frame(idx), "wave frame " + str(idx))

    # Verify dynamic layer inspection across extracted layers from manifest
    for li in [1, maxi(1, exp_layers / 2), exp_layers]:
        if li < p.layer.item_count:
            p.layer.select(li)
            p.layer.item_selected.emit(li)
            check(p.layer_tex != null, "layer tex " + str(li))
    p.layer.select(0)
    p.layer.item_selected.emit(0)

    # Verify skeleton toggle + frame step
    p.buttons["bones"].pressed.emit()
    check(not p.overlay, "bones off")
    p.buttons["bones"].pressed.emit()
    check(p.overlay, "bones on")
    p.seek(25)
    check(p.frame == 25, "seek wave frame 25")

    # Capture real Studio screenshot when running with display renderer!
    if DisplayServer.get_name() != "headless" and not out_png.is_empty():
        root.size = Vector2i(1360, 820)
        p.playing = false
        p._sync()
        await process_frame
        await process_frame
        await RenderingServer.frame_post_draw
        DirAccess.make_dir_recursive_absolute(out_png.get_base_dir())
        check(root.get_texture().get_image().save_png(out_png) == OK, "capture studio screenshot")
        print("WOLF_STUDIO_CAPTURE_OK ", out_png)

    print("WOLF_STUDIO_OK dir=", wolf_dir, " version=", p.rig.get("version", ""), " layers=", exp_layers, " clips=combined(110)/idle(60)/wave(60) ab_hidden=true")
    quit(0)
