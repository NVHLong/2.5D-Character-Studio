extends SceneTree

func _initialize() -> void:
    run.call_deferred()


func check(ok: bool, message: String) -> void:
    if not ok:
        push_error(message)
        quit(3)


func run() -> void:
    var studio = load("res://studio/studio.tscn").instantiate()
    root.add_child(studio)
    await process_frame
    var previous = studio.current_mode
    studio._open_surface_preview()
    await process_frame
    await process_frame
    var p = studio.get_node("SurfacePreview")
    check(p.pair.size()==2, "sample load")
    p.vi = true
    p.seek(6)
    p.buttons["next"].pressed.emit()
    check(p.frame == 7, "step")
    p.buttons["seg2"].pressed.emit()
    check(p.frame == 30, "segment")
    p.buttons["play"].pressed.emit()
    p._process(0.11)
    check(p.frame==31, "play")
    p.seek(6)
    p.buttons["bg"].pressed.emit()
    check(p.light, "light")
    p.buttons["bg"].pressed.emit()
    p.buttons["plus"].pressed.emit()
    check(p.zoom>1.0,"zoom")
    p.buttons["fit"].pressed.emit()
    if OS.get_cmdline_user_args().has("--auto"):
        var target := ProjectSettings.globalize_path("res://../runs/m2-preview/build/session")
        var chibi := OS.get_cmdline_user_args().has("--chibi")
        p.chibi_pick = chibi
        var source := "res://../runs/m2-preview/chibi-auto/input.png" if chibi else "res://../fixtures/front.png"
        p._begin_rig(ProjectSettings.globalize_path(source),target)
        while p.pid>0:
            await create_timer(0.1).timeout
        check(p.playing and p.rig.bones.size()==14,"worker")
        if chibi:
            check(p.rig.get("profile","")=="chibi_idle","chibi")
            print("CHIBI_DIR ",p.job)
            for i in 48: check(p._load_frame(i),"frame")
        p.seek(18)
        var current = p.job
        p._begin_rig(target.path_join("missing.png"),target)
        while p.pid>0:
            await create_timer(0.1).timeout
        check(p.job==current and not p.last_error.is_empty() and p.frame==18,"failed input preserves rig")
        p.layer.select(3)
        p.layer.item_selected.emit(3)
        check(p.layer_tex!=null,"layer")
        p.layer.select(0)
        p.layer.item_selected.emit(0)
        print("STUDIO_AUTO_OK")
    if DisplayServer.get_name()!="headless":
        await RenderingServer.frame_post_draw
        var path := OS.get_cmdline_user_args()[0]
        check(root.get_texture().get_image().save_png(path)==OK,"capture")
    var test_png := ProjectSettings.globalize_path("res://../runs/m2-preview/build/preview-check-"+str(Time.get_ticks_usec())+".png")
    var im := Image.create(32,32,false,Image.FORMAT_RGBA8)
    im.set_pixel(4,5,Color("333333"))
    im.set_pixel(5,5,Color("ffffff80"))
    check(im.save_png(test_png)==OK,"write test PNG")
    p._import(test_png)
    check(p.custom and p.changed_pixels==1,"PNG import")
    if OS.get_cmdline_user_args().has("--check-exports") and DisplayServer.get_name()=="headless":
        var folder := ProjectSettings.globalize_path("user://Exports")
        p._save()
        var saved := String(p.last_error).get_slice("  ",1)
        check(saved.get_base_dir()==folder and FileAccess.file_exists(saved),"write custom PNG")
        var decoded := Image.load_from_file(saved)
        check(decoded.get_pixel(5,5).a8==128 and decoded.get_pixel(5,5).r8==51, "PNG round trip")
        p._sample()
        p._save()
        saved = String(p.last_error).get_slice("  ",1)
        check(FileAccess.get_sha256(saved)==FileAccess.get_sha256(p.sample_dir.path_join("06/after.png")),"export after")
        p.buttons["mode1"].pressed.emit()
        p._save()
        saved = String(p.last_error).get_slice("  ",1)
        check(FileAccess.get_sha256(saved)==FileAccess.get_sha256(p.sample_dir.path_join("06/before.png")),"export before")
        print("EXPORT_OK PNG + demo before/after")
    DirAccess.remove_absolute(ProjectSettings.globalize_path(test_png))
    p.buttons["sample"].pressed.emit()
    check(not p.custom and p.frame==6, "return to sample")
    p.buttons["close"].pressed.emit()
    await process_frame
    await process_frame
    check(not studio.has_node("SurfacePreview") and studio.current_mode==previous, "preserve workspace")
    print("STUDIO_PREVIEW_OK")
    quit()
