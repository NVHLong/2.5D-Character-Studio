extends Control

const LINKS := [[0,2],[0,5],[2,7],[5,8],[11,12],[11,13],[13,15],[12,14],[14,16],[11,23],[12,24],[23,24],[23,25],[25,27],[24,26],[26,28],[27,31],[28,32]]
const MINT := Color("55efd2")
var data: Dictionary
var textures: Dictionary
var trial := {}
var modes: Dictionary
var panel := VBoxContainer.new()
var regions := OptionButton.new()
var pairs := OptionButton.new()
var note := Label.new()
var title := Label.new()
var dialog := FileDialog.new()
var bundle: Dictionary
var cases := OptionButton.new()
var sections := OptionButton.new()
var items := OptionButton.new()
var summary := Label.new()
var legend := Label.new()
var base_note := ""
var paths: Array[String] = []
var keys: Array[String] = []
var anchors: Array[Dictionary] = []
const GOLD := Color("ffc66e")
const PINK := Color("ff7595")
const SKY := Color("84baff")
const SECTIONS := ["Tổng quan", "Vùng phân tích", "Thứ tự che khuất", "Khớp", "Xung đột", "Ảnh gốc", "Phân tích cũ"]
const LABELS := {
    "upper_arm":"Bắp tay", "thigh":"Đùi", "shin":"Cẳng chân", "neck":"Cổ", "drape":"Vạt tay áo",
    "rear_hem":"Tà sau chân",
    "torso":"Thân trên", "hip":"Giáp hông", "plate":"Giáp vai", "hem":"Tà áo", "train":"Vạt sau",
    "leg":"Chân", "boot":"Ủng", "bag":"Túi", "belt":"Thắt lưng", "garment":"Trang phục bổ sung",
    "arm":"Tay và tay áo", "hair":"Tóc", "face":"Mặt", "cloak":"Áo choàng", "weapon":"Vũ khí",
    "foreground_with_weapon":"Tiền cảnh gồm vũ khí", "hand":"Bàn tay", "fingers":"Ngón tay",
    "apparel_contact":"Trang phục sát tóc", "unknown":"Biên chưa rõ",
    "wrist":"Cổ tay", "ankle":"Mắt cá", "knee":"Đầu gối", "forearm":"Cẳng tay",
    "sleeve":"Tay áo", "elbow":"Khuỷu tay", "wrist_cuff":"Bảo vệ cổ tay",
    "arms_04":"Đã hiệu chỉnh", "visible_limit":"Chỉ thấy mép", "abstain":"Chưa xác định",
    "whole_body":"Trùng toàn thân", "boundary":"Biên chưa rõ", "duplicate":"Vùng trùng",
    "order_disagreement":"Bất đồng thứ tự", "joint_shift":"Khớp lệch", "order_cycle":"Thứ tự vòng",
    "withheld_joint":"Khớp chưa rõ", "weapon_preserved":"Bảo toàn vũ khí", "ownership":"Trùng pixel",
    "weapon_loss":"Thiếu vũ khí", "cloak_rejected":"Áo choàng bị loại",
    "distal_taper":"Độ thuôn ở cuối cẳng tay", "fringe_in_face_box":"Tóc mái phủ trán",
    "outer_contact_with_hanging_hair":"Tiếp xúc với tóc buông hai bên",
    "shaft_on_both_sides":"Cán vũ khí lộ hai phía bàn tay", "small_finger_patch_on_sleeve":"Ngón tay trên tay áo"
}

func caption_for(k: String) -> String:
    if k.begins_with("left_") or k.begins_with("right_"):
        return caption_for(k.substr(k.find("_")+1))+(" trái" if k.begins_with("left_") else " phải")
    return LABELS.get(k,k.capitalize())

func coords(p: Variant) -> String:
    return "(%.1f, %.1f) px" % [p[0],p[1]] if p!=null else "Chưa xác định"

func _ready() -> void:
    RenderingServer.set_default_clear_color(Color("10161f"))
    var scroll := ScrollContainer.new()
    add_child(scroll)
    scroll.anchor_bottom = 1.0
    scroll.offset_left = 24
    scroll.offset_top = 22
    scroll.offset_bottom = -14
    scroll.offset_right = 344
    panel.custom_minimum_size.x = 298
    panel.add_theme_constant_override("separation",8)
    scroll.add_child(panel)
    title.text = "FORM   /   ANALYSIS    0.5"
    title.add_theme_color_override("font_color",MINT)
    title.add_theme_font_size_override("font_size",21)
    panel.add_child(title)
    var button := Button.new()
    button.text = "Mở analysis.json"
    panel.add_child(button)
    dialog.access = FileDialog.ACCESS_FILESYSTEM
    dialog.file_mode = FileDialog.FILE_MODE_OPEN_FILE
    dialog.filters = PackedStringArray(["analysis.json"])
    add_child(dialog)
    button.pressed.connect(func(): dialog.popup_centered_ratio(0.75))
    dialog.file_selected.connect(load_analysis)
    for menu: OptionButton in [cases,sections,items]:
        menu.fit_to_longest_item = false
        menu.custom_minimum_size.y = 38
        panel.add_child(menu)
        menu.hide()
    cases.item_selected.connect(func(i: int): load_analysis(paths[i]))
    for section: String in SECTIONS:
        sections.add_item(section)
    sections.item_selected.connect(switch_section)
    items.item_selected.connect(show_item)
    for label: Label in [summary,legend]:
        label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
        panel.add_child(label)
        label.add_theme_color_override("font_color",MINT if label==summary else Color("c0cedd"))
    for key: String in ["Original","SAM silhouette","Pose silhouette","Relative depth","Regions","Boxes","Landmarks","Confidence","Occlusions"]:
        var toggle := CheckBox.new()
        toggle.text = key
        toggle.button_pressed = key in ["Original","Landmarks","Confidence"]
        toggle.toggled.connect(func(_enabled: bool): queue_redraw())
        panel.add_child(toggle)
        modes[key] = toggle
    for menu: OptionButton in [regions,pairs]:
        panel.add_child(menu)
        menu.fit_to_longest_item = false
        menu.item_selected.connect(func(_index: int): queue_redraw())
    regions.item_selected.connect(func(_index: int): modes.Regions.button_pressed = true)
    pairs.item_selected.connect(func(index: int): modes.Occlusions.button_pressed = index > 0)
    modes.Occlusions.toggled.connect(func(enabled: bool):
        if enabled and pairs.selected == 0 and pairs.item_count > 1:
            pairs.select(1)
        elif not enabled and pairs.item_count > 0:
            pairs.select(0))
    note.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    note.text = "Choose an analysis bundle to begin."
    panel.add_child(note)
    resized.connect(queue_redraw)
    var args := OS.get_cmdline_user_args()
    var sample := ProjectSettings.globalize_path("res://").path_join("../runs/review/front/analysis.json").simplify_path()
    var current := ProjectSettings.globalize_path("res://").path_join("../runs/unified-01/crossed/analysis.json").simplify_path()
    var latest := current.replace("/unified-01/","/ownership-05/")
    if FileAccess.file_exists(latest):
        current = latest
    var panels := current.get_base_dir().get_base_dir().get_base_dir().path_join("surfaces-05/armor/analysis.json")
    if FileAccess.file_exists(panels):
        current = panels
    var fused := panels.replace("surfaces-05/armor","fusion-02/spear")
    if FileAccess.file_exists(fused):
        current = fused
    var geometry := fused.replace("fusion-02/spear","geometry-04/crossed")
    if FileAccess.file_exists(geometry):
        current = geometry
    if FileAccess.file_exists(current):
        sample = current
    if args.size() and not args[0].begins_with("--"):
        sample = args[0].replace("\\","/")
        if not sample.is_absolute_path():
            sample = ProjectSettings.globalize_path("res://").path_join("../"+sample).simplify_path()
    if FileAccess.file_exists(sample):
        load_analysis(sample)
        dialog.current_dir = sample.get_base_dir().get_base_dir()
    elif args.size():
        note.text = "Cannot find the analysis file."
    if "--check" in args:
        if not bundle.is_empty():
            for i in sections.item_count:
                sections.select(i)
                switch_section(i)
                for j in items.item_count:
                    items.select(j)
                    show_item(j)
                    await get_tree().process_frame
            print("Checked unified sections: ",sections.item_count)
        for toggle: CheckBox in modes.values():
            toggle.button_pressed = true
        if pairs.item_count > 1:
            pairs.select(1)
        queue_redraw()
        await get_tree().process_frame
        await get_tree().process_frame
        print("Loaded ", textures.size(), " analysis rasters")
        get_tree().quit(1 if data.is_empty() else 0)

func read_trial(path: String) -> Dictionary:
    var folder := path.get_base_dir()
    var trial_dir := ""
    for arg in OS.get_cmdline_user_args():
        if arg.begins_with("--trial-root="):
            trial_dir = arg.trim_prefix("--trial-root=")
    if trial_dir.is_empty() and folder.get_base_dir().get_file()=="geometry-04":
        trial_dir = folder.get_base_dir().get_base_dir().path_join("trial-02")
    if trial_dir.is_empty():
        return {}
    var root := trial_dir.path_join(folder.get_file())
    var file := root.path_join("trial.json")
    if not FileAccess.file_exists(file):
        return {}
    var result: Variant = JSON.parse_string(FileAccess.get_file_as_string(file))
    if not result is Dictionary or result.get("source")!=FileAccess.get_sha256(path):
        return {}
    var images := {}
    var names: Array = result.layers.keys()
    names.append_array(["parts_only","residual","reassembled"])
    for k: String in names:
        if k!=k.get_file() or k.contains(":") or k.contains("\\"):
            return {}
        var png := root.path_join(("layers/" if result.layers.has(k) else "")+k+".png")
        if not FileAccess.file_exists(png) or (result.layers.has(k) and FileAccess.get_sha256(png)!=result.layers[k].sha256):
            return {}
        var img := Image.load_from_file(png)
        if img==null or img.get_size()!=Vector2i(data.image.width,data.image.height):
            return {}
        images[k]=ImageTexture.create_from_image(img)
    result["images"]=images
    return result

func load_analysis(path: String) -> void:
    var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(path))
    if not parsed is Dictionary or parsed.get("version") not in ["0.5.0","0.5.1"]:
        note.text = "Tệp không đọc được hoặc sai phiên bản."
        return
    var incoming := {}
    if parsed.version == "0.5.1":
        if not valid_bundle(parsed,path.get_base_dir()):
            note.text = "Bộ dữ liệu thiếu, sai liên kết hoặc đã bị thay đổi."
            return
        incoming = parsed
        parsed = incoming.baseline
    var files: Array = [parsed.image.original,parsed.character.mask,parsed.pose.mask,parsed.depth.path]
    for r: Dictionary in parsed.regions:
        files.append(r.mask)
    for entry: Dictionary in incoming.get("masks",{}).values():
        if not files.has(entry.path):
            files.append(entry.path)
    var loaded := {}
    if incoming.has("fusion"):
        files.append("fusion_alpha.png")
    for file: String in files:
        if file != file.get_file():
            note.text = "Invalid raster path"
            return
        var img := Image.load_from_file(path.get_base_dir().path_join(file))
        if img == null or img.get_size() != Vector2i(parsed.image.width,parsed.image.height):
            note.text = "Missing or misaligned raster: " + file
            return
        if file == "fusion_alpha.png":
            img.convert(Image.FORMAT_L8)
            var cut := Image.load_from_file(path.get_base_dir().path_join(parsed.image.original))
            cut.convert(Image.FORMAT_RGBA8)
            var pixels := cut.get_data()
            var values := img.get_data()
            for idx in values.size():
                pixels[4*idx+3]=values[idx]
            loaded["cutout"] = ImageTexture.create_from_image(Image.create_from_data(img.get_width(),img.get_height(),false,Image.FORMAT_RGBA8,pixels))
        elif file != parsed.image.original and file != parsed.depth.path:
            img.convert(Image.FORMAT_L8)
            img.convert(Image.FORMAT_LA8)
            var bytes := img.get_data()
            for i in range(0,bytes.size(),2):
                bytes[i+1] = bytes[i]
                bytes[i] = 255
            img = Image.create_from_data(img.get_width(),img.get_height(),false,Image.FORMAT_LA8,bytes)
        loaded[file] = ImageTexture.create_from_image(img)
    data = parsed
    bundle = incoming
    textures = loaded
    trial = read_trial(path)
    modes.Occlusions.button_pressed = false
    regions.clear()
    regions.add_item("All region proposals")
    for r: Dictionary in data.regions:
        regions.add_item("%s  %s    %.2f" % [r.id,r.label,r.confidence])
    pairs.clear()
    pairs.add_item("Select an overlap")
    for pair: Dictionary in data.occlusions:
        pairs.add_item("%s + %s   /   %s" % [pair.pair[0],pair.pair[1],"front? "+str(pair.front) if pair.front else "unknown"])
    note.text = "%s   •   %d × %d\n%d regions   /   %d overlaps\n\nMint indicates high visibility. Orange indicates low visibility. Box scores come from DINO.\n\nOverlap selection highlights both masks. Front order is speculative.\n%s" % [path.get_base_dir().get_file(),data.image.width,data.image.height,data.regions.size(),data.occlusions.size(),"\n".join(data.warnings)]
    base_note = note.text
    list_cases(path)
    sections.visible = not bundle.is_empty()
    while sections.item_count>7:
        sections.remove_item(7)
    if bundle.has("ownership"):
        sections.add_item("Quyền sở hữu pixel")
        if bundle.ownership.has("panels"):
            sections.add_item("Điểm tiếp xúc")
        if bundle.has("fusion"):
            sections.add_item("Hợp nhất mô hình")
        if not trial.is_empty():
            sections.add_item("Thử tách lớp")
            sections.select(10)
        else:
            sections.select(9 if bundle.has("fusion") else 7)
    else:
        sections.select(0 if sections.visible else 6)
    switch_section(sections.selected)
    queue_redraw()

func point(xy: Array) -> Vector2:
    return Vector2(xy[0],xy[1])

func _draw() -> void:
    if data.is_empty() or size.x < 360:
        return
    var canvas := Vector2(data.image.width,data.image.height)
    var factor := minf((size.x-360)/canvas.x,(size.y-48)/canvas.y)
    var origin := (size+Vector2(336,0)-canvas*factor)*0.5
    var rect := Rect2(origin,canvas*factor)
    if not bundle.is_empty() and sections.selected!=6:
        draw_unified(rect,factor)
        return
    if modes.Original.button_pressed:
        draw_texture_rect(textures[data.image.original],rect,false)
    if modes["Relative depth"].button_pressed:
        draw_texture_rect(textures[data.depth.path],rect,false)
    if modes["SAM silhouette"].button_pressed:
        draw_texture_rect(textures[data.character.mask],rect,false,Color(MINT,0.55))
    if modes["Pose silhouette"].button_pressed:
        draw_texture_rect(textures[data.pose.mask],rect,false,Color(Color.CORAL,0.6))
    var pair: Dictionary = data.occlusions[pairs.selected-1] if modes.Occlusions.button_pressed and pairs.selected>0 else {}
    for i in data.regions.size():
        var r: Dictionary = data.regions[i]
        if not pair.is_empty():
            if r.id not in pair.pair:
                continue
        elif regions.selected>0 and regions.selected!=i+1:
            continue
        var c := Color.from_hsv(fmod(i*0.618,1.0),0.85,0.94)
        if modes.Confidence.button_pressed:
            c = Color.ORANGE_RED.lerp(MINT,r.confidence)
        if not pair.is_empty():
            c = MINT if r.id==pair.pair[0] else Color.CORAL
        if modes.Regions.button_pressed or not pair.is_empty():
            draw_texture_rect(textures[r.mask],rect,false,Color(c,0.58))
        if modes.Boxes.button_pressed:
            var b: Array = data.detections[int(r.detection)].box
            var start := origin+point(b)*factor
            draw_rect(Rect2(start,(Vector2(b[2],b[3])-point(b))*factor),c,false,2)
            draw_string(ThemeDB.fallback_font,start,"%s %.2f" % [r.label,r.confidence],HORIZONTAL_ALIGNMENT_LEFT,-1,14,Color.BLACK)
    if modes.Boxes.button_pressed and data.character.box:
        var b: Array = data.character.box
        draw_rect(Rect2(origin+point(b)*factor,(Vector2(b[2],b[3])-point(b))*factor),MINT,false,2)
    if modes.Landmarks.button_pressed:
        var points: Array = data.pose.keypoints
        for link: Array in LINKS:
            var a: Dictionary = points[link[0]]
            var b: Dictionary = points[link[1]]
            if a.xy and b.xy:
                draw_line(origin+factor*point(a.xy),origin+factor*point(b.xy),Color("2275ee"),3,true)
        for p: Dictionary in points:
            if p.xy:
                var col := Color.ORANGE_RED.lerp(MINT,p.visibility) if modes.Confidence.button_pressed else MINT
                draw_circle(origin+factor*point(p.xy),5,Color.BLACK)
                draw_circle(origin+factor*point(p.xy),3.5,col)

func valid_bundle(b: Dictionary, folder: String) -> bool:
    if not b.has_all(["baseline","visibility","masks","conflicts","files","arms","details","inputs"]):
        return false
    if not b.baseline is Dictionary or b.baseline.get("version")!="0.5.0":
        return false
    if not b.baseline.has_all(["image","regions","pose","character","occlusions","depth","warnings","detections"]):
        return false
    if not b.visibility is Dictionary or not b.visibility.has_all(["relations","joints"]):
        return false
    if not b.files is Dictionary or not b.masks is Dictionary or not b.conflicts is Array:
        return false
    for file: String in b.files:
        if file!=file.get_file() or file.contains(":") or file.contains("\\") or file in ["",".",".."]:
            return false
        if not FileAccess.file_exists(folder.path_join(file)) or FileAccess.get_sha256(folder.path_join(file))!=b.files[file]:
            return false
    var base: Dictionary = b.baseline
    if b.has("fusion") and (not b.files.has("fusion_alpha.png") or not b.masks.has("fusion_added") or not b.fusion.has_all(["joints","parts","before","prior_review"])):
        return false
    if b.files.get(base.image.source)!=base.image.sha256:
        return false
    for file: String in [base.image.original,base.character.mask,base.pose.mask,base.depth.path]:
        if not b.files.has(file):
            return false
    for r: Dictionary in base.regions:
        if not b.files.has(r.mask):
            return false
    for m: Dictionary in b.masks.values():
        if not m.has_all(["path","enabled","area","stage"]) or not b.files.has(m.path):
            return false
    for edge: Dictionary in b.visibility.relations:
        if not edge.has_all(["pair","front","contact_box","reason"]) or edge.pair.size()!=2 or edge.contact_box.size()!=4:
            return false
        if not b.masks.has_all(edge.pair) or (edge.front!=null and not edge.front in edge.pair):
            return false
    for j: Dictionary in b.visibility.joints.values():
        if not j.has_all(["raw","xy","method"]):
            return false
        for p: Variant in [j.raw,j.xy,j.get("limit")]:
            if p!=null and (not p is Array or p.size()!=2):
                return false
    return true

func list_cases(path: String) -> void:
    cases.clear()
    paths.clear()
    var folder := path.get_base_dir().get_base_dir()
    for sub: String in DirAccess.get_directories_at(folder):
        var file := folder.path_join(sub).path_join("analysis.json")
        if FileAccess.file_exists(file):
            paths.append(file)
            cases.add_item(sub.capitalize())
            if file==path:
                cases.select(paths.size()-1)
    cases.visible = paths.size()>1 and paths.has(path)
    dialog.current_dir = folder

func add_choice(key: String, caption: String) -> void:
    keys.append(key)
    items.add_item(caption)

func switch_section(section: int) -> void:
    anchors.clear()
    items.clear()
    keys.clear()
    for ctrl: CheckBox in modes.values():
        ctrl.visible = section==6
    regions.visible = section==6
    pairs.visible = section==6
    title.text = "FORM   /   "+("0.5.0" if bundle.is_empty() else "0.5.1")
    summary.text = ""
    legend.text = ""
    if section==1:
        for k: String in bundle.masks:
            var m: Dictionary = bundle.masks[k]
            if m.stage not in ["baseline","ownership"] and m.area>0:
                add_choice(k,caption_for(k)+("" if m.enabled else " · loại"))
    elif section==2:
        for e: Dictionary in bundle.visibility.relations:
            add_choice(str(keys.size()),caption_for(e.pair[0])+" + "+caption_for(e.pair[1]))
    elif section==3:
        for k: String in bundle.visibility.joints:
            add_choice(k,caption_for(k))
    elif section==4:
        for c: Dictionary in bundle.conflicts:
            add_choice(str(keys.size()),"%02d  %s" % [keys.size()+1,caption_for(c.code)])
    elif section==7:
        add_choice("all","Bản đồ bộ phận")
        add_choice("own_overlap","Vùng trùng ban đầu")
        add_choice("own_disputed","Còn tranh chấp")
        add_choice("own_pending","Chưa có chủ")
        add_choice("own_outside","Ngoài đường bao cũ")
        for part: String in bundle.ownership.palette:
            if bundle.masks["own_"+part].area>0:
                add_choice("own_"+part,caption_for(part))
    elif section==8:
        var panels: Dictionary = bundle.ownership.panels
        for row: Dictionary in panels.interfaces:
            for obs: Dictionary in row.observations:
                anchors.append({"xy":obs.xy,"pair":row.pair,"front":row.front,"length":row.length,"status":"Đã đối chiếu" if row.front else "Mâu thuẫn"})
        for status: String in ["weak","missing"]:
            for entry: Array in panels.review[status]:
                anchors.append({"xy":entry.slice(2),"pair":entry.slice(0,2),"front":null,"length":0,"status":"Biên quá ngắn" if status=="weak" else "Thiếu tiếp xúc"})
        for a: Dictionary in anchors:
            add_choice(str(keys.size()),"%02d  %s / %s" % [keys.size()+1,caption_for(a.pair[0]),caption_for(a.pair[1])])
    elif section==9:
        add_choice("map","Bản đồ hợp nhất")
        if bundle.has("geometry") and bundle.fusion.parts.has("rear_hem"):
            add_choice("split","Tà trước và sau chân")
        add_choice("added","Pixel được bổ sung")
        add_choice("cutout","Đường viền trên nền tối")
        add_choice("fusion_alpha.png","Kênh alpha")
        for part: String in bundle.fusion.parts:
            add_choice("part_"+part,caption_for(part))
        for joint: String in bundle.fusion.joints:
            add_choice(joint,caption_for(joint))
    elif section==10:
        add_choice("parts_only","Ghép các bộ phận")
        add_choice("residual","Phần dư")
        add_choice("reassembled","Ghép kèm phần dư")
        add_choice("order","Thứ tự tự động")
        for idx in trial.graph.get("fragment_contacts",[]).size():
            var fragment: Dictionary = trial.graph.fragment_contacts[idx]
            add_choice("fragment_"+str(idx),"Sau tách · %s / %s" % [caption_for(fragment.pair[0]),caption_for(fragment.pair[1])])
        for joint: String in trial.joints:
            add_choice(joint,"Kiểm tra "+caption_for(joint))
        for part: String in trial.layers:
            add_choice(part,caption_for(part))
            add_choice("move_"+part,"Dịch "+caption_for(part))
        for idx in trial.order.size():
            var edge: Dictionary = trial.order[idx]
            if edge.length>=6:
                add_choice("edge_"+str(idx),"%d  %s / %s" % [idx+1,caption_for(edge.pair[0]),caption_for(edge.pair[1])])
    items.visible = items.item_count>0
    if items.visible:
        items.select(0)
    show_item(items.selected)

func show_item(i: int) -> void:
    queue_redraw()
    note.text = ""
    if sections.selected==6:
        note.text = base_note
        return
    var k := keys[i] if i>=0 and i<keys.size() else ""
    var vis: Dictionary = bundle.visibility
    match sections.selected:
        10:
            var part := k.trim_prefix("move_")
            summary.text = "%d lớp   ·   %d px chưa gán\nPhần dư alpha   %d px" % [trial.layers.size(),trial.pending,trial.missing]
            legend.text = "Chỉ có bề mặt nhìn thấy.\nGiữ nguyên kích thước ảnh."
            note.text = "Ghép kèm phần dư\n%d pixel khác ảnh đã tách nền." % trial.mismatched_rgba
            if trial.layers.has(part):
                var layer: Dictionary = trial.layers[part]
                summary.text = "%s   ·   %d px" % [caption_for(part),layer.pixels]
                legend.text = "Dịch phải %d px\nVùng hở   %d px\nVùng trùng   %d px" % [layer.shift_px,layer.vacated,layer.collision]
                note.text = "Thử dịch với ngưỡng alpha 128.\nChưa phục dựng phần khuất."
            elif k=="order":
                summary.text = "Có hướng   %d / %d đoạn\nKhớp mốc   %d / %d" % [trial.review.automatic,trial.review.substantial,trial.review.correct,trial.review.marks]
                legend.text = "Ngọc   Có dự đoán cục bộ\nVàng   Thiếu bằng chứng"
                note.text = "Cặp đảo hướng theo vị trí   %d" % trial.graph.cyclic_pairs.size()
            elif k.begins_with("edge_") or k.begins_with("fragment_"):
                var edge: Dictionary = trial.graph.fragment_contacts[int(k.trim_prefix("fragment_"))] if k.begins_with("fragment_") else trial.order[int(k.trim_prefix("edge_"))]
                var front: Variant = edge.get("predicted",edge.get("front"))
                summary.text = "Phía trước\n"+(caption_for(front) if front else "Chưa xác định")
                legend.text = "Khung vàng   Tiếp xúc\nĐộ dài   %d cạnh" % edge.length
                note.text = "Căn cứ   "+str({"part":"Loại bộ phận","height":"Vị trí so với đùi","depth":"Độ sâu cục bộ","uncertain":"Thiếu bằng chứng","costume_prior":"Giả định theo trang phục","seam":"Có thể là đường nối","limb_boundary":"Ranh giới cánh tay","strip":"Độ sâu hai bên biên","inherited":"Hướng từ biên gốc"}.get(edge.reason,"Chưa rõ"))+"\nChỉ áp dụng tại vùng này."
            elif trial.joints.has(k):
                var test: Dictionary = trial.joints[k]
                summary.text = caption_for(k)+"   ·   %d dự đoán" % test.samples.size()
                legend.text = "Hồng   DWPose\nLam   ViTPose\nVàng   Ước lượng hiện tại"
                note.text = "Độ lệch trung vị   %.1f px\nPhân vị 90   %.1f px\n\nChưa xác nhận điểm xoay." % [test.median,test.p90]
                if test.has("check"):
                    note.text = "Hai mô hình lệch %.1f px\nP90 %.1f px   ·   %s\nChưa xác nhận điểm xoay." % [test.check.gap_px,test.p90,"Ổn định" if test.check.stable else "Cần kiểm tra"]
        9:
            var f: Dictionary = bundle.fusion
            var audit: Dictionary = bundle.ownership.audit
            var review: Dictionary = bundle.ownership.panels.review
            summary.text = "Một chủ   %.1f%% → %.1f%%\nThêm %d px   ·   Còn %d px" % [100.0*f.before.single/f.before.total,100.0*audit.after.single/audit.after.total,bundle.masks.fusion_added.area,audit.after.unclaimed]
            legend.text = "Xám   Chưa gán\nVàng   Còn tranh chấp"
            note.text = "Điểm tiếp xúc   %d → %d / %d\nĐã đối chiếu bằng tay." % [f.prior_review.matched,review.matched,review.marks]
            if k=="split":
                legend.text = "Ngọc   Tà trước\nLam   Chân\nHồng   Tà sau chân"
                note.text = "Tách theo hai điểm tiếp xúc đã đánh dấu. Kiểm tra đường cắt trước khi gắn xương."
            elif k=="added":
                legend.text = "Hồng   Pixel mới từ SegFormer\nvà MODNet"
                if bundle.has("geometry"):
                    legend.text = "Hồng   Pixel mới\nGraph Cut   %d / %d px" % [bundle.geometry.seams.selected,bundle.geometry.seams.disputed]
            elif k in ["fusion_alpha.png","cutout"]:
                legend.text = "SAM + MODNet\nGiữ vùng vũ khí gốc"
            elif k.begins_with("part_"):
                var part := k.trim_prefix("part_")
                var extra: int = int(f.parts[part].added)
                legend.text = caption_for(part)+"  ·  +%d px\n" % extra+("Gốc + SegFormer + MODNet" if extra else "Giữ vùng gốc")
                if bundle.has("geometry"):
                    legend.text = caption_for(part)+"  ·  +%d px\n" % extra+("Bổ sung theo biên và màu" if extra else "Giữ vùng gốc")
            elif f.joints.has(k):
                var joint: Dictionary = f.joints[k]
                summary.text = caption_for(k)+"\n"+("Chưa chọn điểm xoay" if not joint.selected else ("Đồng thuận 3 nguồn" if joint.method=="consensus" else "Giữ điểm gốc"))
                legend.text = "Hồng   DWPose\nLam   ViTPose\nNgọc   Điểm đã chọn"
                note.text = "Hai mô hình lệch %.1f px" % joint.separation
                if bundle.has("geometry") and bundle.geometry.hidden.has(k):
                    legend.text = "Hồng   DWPose\nLam   ViTPose\nVàng   Ước lượng thử"
                    note.text = "Độ lệch lớn nhất so với 3 mô hình   %.1f px\nChưa có nhãn xác minh." % bundle.geometry.hidden[k].spread_px
            if k=="map" and f.parts.has("rear_hem"):
                note.text+="\n\nĐã tách tà trước và sau chân."
            for pair: Array in audit.order_after.cyclic_pairs:
                note.text+="\n\nĐảo thứ tự theo vị trí\n"+caption_for(pair[0])+" / "+caption_for(pair[1])
        8:
            if i>=0:
                var a: Dictionary = anchors[i]
                summary.text = a.status+"   ·   (%d, %d)" % a.xy
                legend.text = "Xanh ngọc   "+caption_for(a.pair[0])+"\nCam   "+caption_for(a.pair[1])
                note.text = "Phía trước   "+caption_for(a.front)+"\nĐộ dài đoạn biên   %d cạnh\n\nTheo đánh dấu thủ công tại vòng tròn." % a.length if a.front else "Chưa xác minh được hướng che khuất ở điểm này."
        7:
            var audit: Dictionary = bundle.ownership.audit
            var ordered := 0
            var contrary := 0
            var review_pair := ""
            for contact: Dictionary in audit.contacts:
                if contact.constrained:
                    ordered+=1
            for check: Dictionary in audit.order_checks:
                contrary+=int(check.back_owned)
                if check.back_owned>0:
                    review_pair+="\n"+caption_for(check.pair[0])+" / "+caption_for(check.pair[1])
            summary.text = "Một chủ   %.1f%% → %.1f%%\nCòn tranh chấp   %d / %d px" % [100.0*audit.before.single/audit.before.total,100.0*audit.after.single/audit.after.total,audit.contested_remaining,audit.before.overlap]
            legend.text = "Xám   Chưa gán · %d px\nVàng   Còn tranh chấp\nXanh lá   Trang phục bổ sung" % audit.after.unclaimed if k=="all" else "Vùng đang chọn   %d px" % bundle.masks[k].area
            note.text = "%d / %d cặp gần nhau có thứ tự\n%d chu trình cục bộ\n%d cặp trong vòng toàn cục\n%d px trái giả thuyết lớp\n\nChỉ xét phần nhìn thấy." % [ordered,audit.contacts.size(),audit.order_after.local_cycles.size(),audit.order_after.cyclic_pairs.size(),contrary]
            note.text+=review_pair
            if bundle.ownership.has("panels"):
                var review: Dictionary = bundle.ownership.panels.review
                var prior: Dictionary = bundle.fusion.before if bundle.has("fusion") else audit.panel_baseline
                summary.text = "Một chủ   %.1f%% → %.1f%%\nChưa gán   %d px" % [100.0*prior.single/audit.after.total,100.0*audit.after.single/audit.after.total,audit.after.unclaimed]
                if k=="all":
                    legend.text = "Xanh lá   Thân trên\nVàng cam   Giáp vai và hông\nXanh lam   Tà áo\nTím xanh   Vạt sau\nXám   Chưa gán"
                note.text = "%d / %d điểm đã đối chiếu\n%d biên quá ngắn\n%d điểm thiếu tiếp xúc\n%d chu trình cục bộ\n%d px trái giả thuyết cũ" % [review.matched,review.marks,review.weak.size(),review.missing.size(),audit.order_after.local_cycles.size(),contrary]
        0:
            var unresolved := 0
            var review := 0
            for c: Dictionary in bundle.conflicts:
                if c.level=="unresolved":
                    unresolved+=1
                elif c.level=="review":
                    review+=1
            summary.text = "%d × %d px   ·   %d vùng gốc\n%d giả thuyết cục bộ" % [data.image.width,data.image.height,data.regions.size(),vis.relations.size()]
            legend.text = "Xanh ngọc    Tóc\nCam    Tay và tay áo\nTím    Áo choàng\nXanh lam    Vũ khí\nHồng    Biên chưa rõ"
            note.text = "%d mục chưa giải quyết\n%d mục cần kiểm tra\n\nMở Xung đột để xem từng vị trí. Các vùng có thể chồng lấn." % [unresolved,review]
        1:
            if k!="":
                var m: Dictionary = bundle.masks[k]
                summary.text = "%s   ·   %d px" % [m.stage,m.area]
                legend.text = "Đề xuất dùng để kiểm tra." if m.enabled else "Đề xuất bị loại, giữ lại để đối chiếu."
        2:
            if k=="":
                summary.text = "Chưa có cặp tiếp xúc."
            else:
                var e: Dictionary = vis.relations[i]
                summary.text = "Giả thuyết phía trước\n"+(caption_for(e.front) if e.front else "Chưa xác định")
                legend.text = "Xanh ngọc    "+caption_for(e.pair[0])+"\nCam    "+caption_for(e.pair[1])+"\nKhung vàng    Vùng tiếp xúc"
                note.text = caption_for(e.reason)+"\nChỉ áp dụng tại vùng tiếp xúc. Trái và phải theo nhân vật."
        3:
            if k!="":
                var j: Dictionary = vis.joints[k]
                summary.text = caption_for(k)+"  ·  "+caption_for(j.method)
                legend.text = "Cam    Pose gốc\nXanh ngọc    Ước lượng\nVòng vàng    Giới hạn nhìn thấy"
                note.text = "Gốc: "+coords(j.raw)+"\n"+("Ước lượng: "+coords(j.xy) if j.xy else "Chưa đủ căn cứ xác định khớp.")
                if j.get("confidence")=="low":
                    note.text+="\nĐộ tin cậy thấp."
        4:
            if k=="":
                summary.text = "Không có cảnh báo tự động."
            else:
                var c: Dictionary = bundle.conflicts[i]
                summary.text = {"review":"Cần kiểm tra","unresolved":"Chưa giải quyết","resolved":"Đã bảo toàn"}[c.level]
                legend.text = " + ".join(c.targets.map(caption_for))
                if vis.joints.has(c.targets[0]):
                    legend.text+="\nCam    Pose gốc\nXanh ngọc    Ước lượng\nVòng vàng    Giới hạn nhìn thấy"
                note.text = c.message
        5:
            summary.text = "Ảnh gốc  ·  %d × %d" % [data.image.width,data.image.height]

func tint(k: String, rect: Rect2, color: Color, alpha: float=0.56) -> void:
    if bundle.masks.has(k):
        draw_texture_rect(textures[bundle.masks[k].path],rect,false,Color(color,alpha))

func mark_joint(j: Dictionary, origin: Vector2, factor: float) -> void:
    if j.raw:
        var p := origin+point(j.raw)*factor
        draw_circle(p,7,Color("131b28"))
        draw_circle(p,5,Color.CORAL)
        if j.xy:
            draw_line(p,origin+point(j.xy)*factor,SKY,2,true)
    if j.xy:
        var q := origin+point(j.xy)*factor
        draw_circle(q,6,Color("131b28"))
        draw_circle(q,4,MINT)
    if j.get("limit"):
        draw_arc(origin+point(j.limit)*factor,9,0,TAU,32,GOLD,3,true)

func draw_unified(rect: Rect2,factor: float) -> void:
    draw_texture_rect(textures[data.image.original],rect,false)
    var vis: Dictionary = bundle.visibility
    var i := items.selected
    var k := keys[i] if i>=0 and i<keys.size() else ""
    match sections.selected:
        10:
            if k.begins_with("edge_") or k.begins_with("fragment_"):
                var edge: Dictionary = trial.graph.fragment_contacts[int(k.trim_prefix("fragment_"))] if k.begins_with("fragment_") else trial.order[int(k.trim_prefix("edge_"))]
                var b: Array = edge.contact_box
                var area := Rect2(rect.position+point(b)*factor,(Vector2(b[2],b[3])-point(b))*factor).grow(5)
                draw_rect(area,Color.BLACK,false,5)
                draw_rect(area,GOLD,false,3)
            elif k=="order":
                for edge: Dictionary in trial.order:
                    if edge.length>=6:
                        var b: Array = edge.contact_box
                        draw_circle(rect.position+(point(b)+Vector2(b[2],b[3]))*factor*0.5,3,MINT if edge.predicted else GOLD)
            elif trial.joints.has(k):
                for sample: Dictionary in trial.joints[k].samples:
                    draw_circle(rect.position+point(sample.xy)*factor,4,PINK if sample.model=="dw" else SKY)
                draw_arc(rect.position+point(trial.joints[k].xy)*factor,9,0,TAU,32,GOLD,3,true)
            else:
                draw_rect(rect,Color("213048"))
                if k.begins_with("move_"):
                    var part := k.trim_prefix("move_")
                    for other: String in trial.layers:
                        if other!=part:
                            draw_texture_rect(trial.images[other],rect,false)
                    var moved := rect
                    moved.position.x+=trial.layers[part].shift_px*factor
                    draw_texture_rect(trial.images[part],moved,false)
                else:
                    draw_texture_rect(trial.images[k],rect,false)
        9:
            if k=="map":
                for part: String in bundle.ownership.palette:
                    tint("own_"+part,rect,Color(bundle.ownership.palette[part]),0.72)
                tint("own_pending",rect,Color("45516d"),0.72)
                tint("own_disputed",rect,GOLD,0.95)
            elif k=="split":
                tint("own_hem",rect,MINT,0.8)
                tint("own_leg",rect,SKY,0.7)
                tint("own_rear_hem",rect,PINK,0.8)
                for row: Dictionary in bundle.ownership.panels.interfaces:
                    if row.pair.has("leg") and (row.pair.has("hem") or row.pair.has("rear_hem")):
                        for obs: Dictionary in row.observations:
                            draw_arc(rect.position+point(obs.xy)*factor,10,0,TAU,32,GOLD,3,true)
            elif k=="added":
                tint("fusion_added",rect,Color("ff0066"),0.88)
            elif k in ["fusion_alpha.png","cutout"]:
                draw_rect(rect,Color("213048"))
                draw_texture_rect(textures[k],rect,false)
            elif k.begins_with("part_"):
                tint("own_"+k.trim_prefix("part_"),rect,MINT,0.85)
            elif bundle.fusion.joints.has(k):
                var joint: Dictionary = bundle.fusion.joints[k]
                draw_arc(rect.position+point(joint.dwpose)*factor,11,0,TAU,32,PINK,3,true)
                draw_arc(rect.position+point(joint.vitpose)*factor,7,0,TAU,32,SKY,3,true)
                if joint.selected:
                    draw_circle(rect.position+point(joint.selected)*factor,5,MINT)
                elif bundle.has("geometry") and bundle.geometry.hidden.has(k):
                    var candidate := rect.position+point(bundle.geometry.hidden[k].xy)*factor
                    draw_circle(candidate,6,Color.BLACK)
                    draw_circle(candidate,4,GOLD)
        8:
            if i>=0:
                var a: Dictionary = anchors[i]
                tint("own_"+a.pair[0],rect,MINT)
                tint("own_"+a.pair[1],rect,Color.CORAL)
                var pos := rect.position+point(a.xy)*factor
                draw_arc(pos,12,0,TAU,32,Color.BLACK,5,true)
                draw_arc(pos,12,0,TAU,32,GOLD if a.front else PINK,3,true)
        7:
            if k=="all":
                for part: String in bundle.ownership.palette:
                    tint("own_"+part,rect,Color(bundle.ownership.palette[part]),0.72)
                tint("own_pending",rect,Color("45516d"),0.72)
                tint("own_disputed",rect,GOLD,0.95)
            else:
                tint(k,rect,GOLD if k=="own_disputed" else MINT,0.88)
        0:
            tint("cloak",rect,Color("ab82ef"))
            tint("arm",rect,Color.CORAL)
            tint("hair",rect,MINT)
            tint("weapon",rect,SKY,0.83)
            tint("unknown",rect,PINK,0.95)
        1:
            tint(k,rect,MINT)
        2:
            if k!="":
                var e: Dictionary = vis.relations[i]
                tint(e.pair[0],rect,MINT)
                tint(e.pair[1],rect,Color.CORAL)
                var b: Array = e.contact_box
                var area := Rect2(rect.position+point(b)*factor,(Vector2(b[2],b[3])-point(b))*factor).grow(4)
                draw_rect(area,Color("131b28"),false,4)
                draw_rect(area,GOLD,false,2)
        3:
            if k!="":
                mark_joint(vis.joints[k],rect.position,factor)
        4:
            if k!="":
                for target: String in bundle.conflicts[i].targets:
                    if vis.joints.has(target):
                        mark_joint(vis.joints[target],rect.position,factor)
                    else:
                        tint(target,rect,PINK if target==bundle.conflicts[i].targets[0] else SKY,0.78)
