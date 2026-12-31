extends SceneTree

# Run with --script res://check_viewer.gd. A graphical run also saves previews.
func _initialize() -> void:
    call_deferred("exercise")

func exercise() -> void:
    var viewer = load("res://analysis.tscn").instantiate()
    root.add_child(viewer)
    var base := ProjectSettings.globalize_path("res://../runs").simplify_path()
    var capture := DisplayServer.get_name()!="headless"
    var out := base.path_join("viewer-"+str(int(Time.get_unix_time_from_system())))
    if capture and DirAccess.make_dir_absolute(out)!=OK:
        quit(1)
        return
    var checked := 0
    for sample: String in ["front","armor","cape","spear","crossed"]:
        for version: String in ["review","unified-01","ownership-05","surfaces-05","fusion-02","geometry-04"]:
            var path := base.path_join(version+"/"+sample+"/analysis.json")
            viewer.load_analysis(path)
            await process_frame
            if viewer.data.is_empty() or viewer.bundle.is_empty()!=(version=="review") or viewer.cases.text.to_lower()!=sample:
                push_error("Failed to load "+path)
                quit(1)
                return
            if version=="review":
                for toggle: CheckBox in viewer.modes.values():
                    toggle.button_pressed = true
                for menu: OptionButton in [viewer.regions,viewer.pairs]:
                    for j in menu.item_count:
                        menu.select(j)
                        menu.item_selected.emit(j)
                        await process_frame
                        checked+=1
                for toggle: CheckBox in viewer.modes.values():
                    toggle.button_pressed = toggle.text in ["Original","Landmarks","Confidence"]
                continue
            if viewer.sections.item_count!={"unified-01":7,"ownership-05":8,"surfaces-05":9,"fusion-02":10,"geometry-04":11}[version]:
                quit(1)
                return
            for section in viewer.sections.item_count:
                viewer.sections.select(section)
                viewer.sections.item_selected.emit(section)
                await process_frame
                for i in maxi(1,viewer.items.item_count):
                    if viewer.items.item_count:
                        viewer.items.select(i)
                        viewer.items.item_selected.emit(i)
                    await process_frame
                    checked+=1
                    var example: bool = section==10 and viewer.keys[i] in ["parts_only","residual","order","left_wrist","left_ankle","move_right_forearm","weapon"]
                    if capture and example:
                        await RenderingServer.frame_post_draw
                        if root.get_texture().get_image().save_png(out.path_join(sample+"-"+viewer.keys[i].trim_suffix(".png")+".png"))!=OK:
                            quit(1)
                            return
    for i in viewer.cases.item_count:
        var expected: String = viewer.cases.get_item_text(i)
        viewer.cases.select(i)
        viewer.cases.item_selected.emit(i)
        await process_frame
        if viewer.cases.text!=expected or viewer.bundle.is_empty():
            push_error("Case switch failed: "+expected)
            quit(1)
            return
        checked+=1
    print("Checked ",checked," viewer selections across 30 bundles. Capture: ",out if capture else "off")
    quit()
