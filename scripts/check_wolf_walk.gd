extends SceneTree

func _initialize():
    run.call_deferred()

func run():
    var studio = load("res://studio/studio.tscn").instantiate()
    root.add_child(studio)
    await process_frame
    studio._open_surface_preview()
    await process_frame
    await process_frame
    var p = studio.get_node("SurfacePreview")
    p.buttons.wolf_walk.pressed.emit()
    if p.wolf_clip != "walk" or p.total_frames != 24 or not p.playing or not p.buttons.wolf_walk.visible:
        quit(2)
        return
    for i in 48:
        p.seek(i%24)
        if not p._load_frame(i%24):
            quit(3)
            return
    print("WALK OK 2 x 24")
    quit()
