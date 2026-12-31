extends Control

# This scene is shared by the full Studio and the standalone Windows player.
var embedded := false
var sample_dir := ""
var vi := true
var frame := 6
var playing := false
var speed := 1.0
var timer := 0.0
var mode := 0
var light := false
var zoom := 1.0
var pan := Vector2.ZERO
var dragging := false
var chibi_pick := false
var wolf_pick := false
var picking_rig := false
var pid := -1
var pending := ""
var job := ""
var wolf_root := ""
var wolf_manifest := {}
var wolf_char := "A"
var wolf_clip := "combined"
var total_frames := 48
var frame_fps := 10.0
var rig := {}
var overlay := true
var rest: Texture2D
var layer_tex: Texture2D
var layer := OptionButton.new()
var tools_row: HBoxContainer
var custom := false
var cache := {}
var pair := []
var own_images := []
var buttons := {}
var clips := []
var slider := HSlider.new()
var stage := Control.new()
var message := Label.new()
var counter := Label.new()
var dialog := FileDialog.new()
var last_error := ""
var changed_pixels := 0
const MINT := Color("68ebc2")
const TEXT := Color("eef4fe")
const QUIET := Color("a6b9ce")
const BG := Color("0b121d")
const PANEL := Color("162338")
const LINE := Color("30425b")
const AMBER := Color("ffc597")


func tr2(v: String, e: String) -> String:
    return v if vi else e


func style(bg: Color, border: Color = LINE) -> StyleBoxFlat:
    var s := StyleBoxFlat.new()
    s.bg_color = bg
    s.border_color = border
    s.set_border_width_all(1)
    s.set_corner_radius_all(6)
    s.content_margin_left = 12
    s.content_margin_right = 12
    s.content_margin_top = 7
    s.content_margin_bottom = 7
    return s


func button(parent: Container, key: String, action: Callable) -> Button:
    var b := Button.new()
    b.focus_mode = Control.FOCUS_NONE
    b.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
    b.add_theme_font_size_override("font_size", 14)
    b.add_theme_stylebox_override("hover",style(Color("294158"),MINT))
    b.add_theme_stylebox_override("pressed",style(Color("275568")))
    b.pressed.connect(action)
    parent.add_child(b)
    buttons[key] = b
    return b


func active(key: String, on: bool) -> void:
    var b: Button = buttons[key]
    b.add_theme_stylebox_override("normal",style(Color("173c3e"), MINT) if on else style(PANEL))
    b.add_theme_color_override("font_color",MINT if on else TEXT)


func row(parent: Control) -> HBoxContainer:
    var box := HBoxContainer.new()
    box.alignment = BoxContainer.ALIGNMENT_CENTER
    box.add_theme_constant_override("separation",7)
    parent.add_child(box)
    return box


func spacer(parent: Control) -> void:
    var c := Control.new()
    c.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    parent.add_child(c)


func _ready() -> void:
    if sample_dir.is_empty():
        sample_dir = OS.get_executable_path().get_base_dir().path_join("frames") if OS.has_feature("template") else ProjectSettings.globalize_path("res://../runs/m2-03g/v1/run_2/frames")
    vi = embedded or OS.get_locale_language() == "vi"
    if not embedded:
        get_window().min_size = Vector2i(1000,640)
    var bg := ColorRect.new()
    bg.color = BG
    add_child(bg)
    bg.set_anchors_and_offsets_preset(PRESET_FULL_RECT)
    var layout := VBoxContainer.new()
    add_child(layout)
    layout.set_anchors_and_offsets_preset(PRESET_FULL_RECT)
    layout.offset_left = 18
    layout.offset_top = 15
    layout.offset_right = -18
    layout.offset_bottom = -12
    layout.add_theme_constant_override("separation",10)
    var top := row(layout)
    var brand := Label.new()
    brand.text = "2.5D   /   CHARACTER STUDIO"
    brand.add_theme_font_size_override("font_size",17)
    brand.add_theme_color_override("font_color",MINT)
    top.add_child(brand)
    var tag := Label.new()
    tag.text = "   PREVIEW  0.3"
    tag.add_theme_font_size_override("font_size",12)
    tag.add_theme_color_override("font_color",QUIET)
    top.add_child(tag)
    spacer(top)
    if not OS.has_feature("template"):
        button(top,"wolf",func(): _open_rig(false, true))
        button(top,"chibi",func(): _open_rig(true, false))
    button(top,"rig",func(): _open_rig(false, false))
    button(top,"sample",_sample)
    button(top,"open",_open)
    button(top,"save",_save)
    button(top,"lang",func(): vi = not vi; _sync())
    if embedded:
        button(top,"close",queue_free)
    var options := row(layout)
    for i in 3:
        button(options,"mode"+str(i),func(): mode = i; _sync())
    if not OS.has_feature('template'):
        button(options,'wolf_walk',_open_walk)
    spacer(options)
    button(options,"bg",func(): light = not light; _sync())
    button(options,"minus",func(): _zoom(0.8))
    button(options,"fit",_reset)
    button(options,"plus",func(): _zoom(1.25))
    tools_row = row(layout)
    layer.custom_minimum_size.x = 185
    layer.item_selected.connect(_select_layer)
    tools_row.add_child(layer)
    button(tools_row,"bones",func(): overlay = not overlay; _sync())
    if not OS.has_feature("template"):
        button(tools_row,"wolf_ab",_toggle_wolf_ab)
        button(tools_row,"wolf_comb",func(): _set_wolf_clip("combined"))
        button(tools_row,"wolf_idle",func(): _set_wolf_clip("idle"))
        button(tools_row,"wolf_wave",func(): _set_wolf_clip("wave"))

    spacer(tools_row)
    button(tools_row,"folder",func(): OS.shell_open(job))
    stage.size_flags_vertical = Control.SIZE_EXPAND_FILL
    stage.clip_contents = true
    stage.draw.connect(_draw_stage)
    stage.gui_input.connect(_stage_event)
    stage.mouse_default_cursor_shape = Control.CURSOR_DRAG
    layout.add_child(stage)
    var segments := row(layout)
    for i in 4:
        var b := button(segments,"seg"+str(i),func(): _jump_segment(i))
        b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        clips.append(b)
    var controls := row(layout)
    button(controls,"prev",func(): seek(frame-1))
    button(controls,"play",_toggle).custom_minimum_size.x = 104
    button(controls,"next",func(): seek(frame+1))
    slider.max_value = 47
    slider.step = 1
    slider.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    slider.size_flags_vertical = Control.SIZE_SHRINK_CENTER
    slider.focus_mode = Control.FOCUS_NONE
    slider.value_changed.connect(func(v): seek(int(v)))
    controls.add_child(slider)
    counter.custom_minimum_size.x = 80
    counter.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    controls.add_child(counter)
    button(controls,"speed",func(): speed = 0.5 if speed == 1 else (0.25 if speed == 0.5 else 1.0); _sync())
    message.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    message.add_theme_font_size_override("font_size",14)
    message.clip_text = true
    layout.add_child(message)
    dialog.access = FileDialog.ACCESS_FILESYSTEM
    dialog.use_native_dialog = true
    dialog.file_mode = FileDialog.FILE_MODE_OPEN_FILE
    dialog.filters = PackedStringArray(["*.png ; PNG"])
    dialog.file_selected.connect(func(path):
        if picking_rig: _begin_rig(path)
        else: _import(path))
    add_child(dialog)
    _sample()
    if OS.get_cmdline_user_args().has("--preview-check"):
        _test.call_deferred()


func _sample() -> void:
    _clear_rig()
    own_images.clear()
    custom = false
    _reset()
    seek(6)


func _reset() -> void:
    zoom = 1
    pan = Vector2.ZERO
    _sync()


func _zoom(factor: float) -> void:
    zoom = clampf(zoom*factor,1.0,5.0)
    if zoom == 1:
        pan = Vector2.ZERO
    _sync()


func _stage_event(event: InputEvent) -> void:
    if event is InputEventMouseButton:
        if event.button_index == MOUSE_BUTTON_LEFT:
            dragging = event.pressed
            if event.double_click:
                _reset()
        elif event.pressed and event.button_index == MOUSE_BUTTON_WHEEL_UP:
            _zoom(1.25)
        elif event.pressed and event.button_index == MOUSE_BUTTON_WHEEL_DOWN:
            _zoom(0.8)
    elif event is InputEventMouseMotion and dragging and zoom > 1 and event.button_mask & MOUSE_BUTTON_MASK_LEFT:
        pan = (pan + event.relative).clamp(-stage.size*zoom/2,stage.size*zoom/2)
        stage.queue_redraw()


func _sync() -> void:
    var names := [tr2("Chân trái","Left leg"),tr2("Chân phải","Right leg"),tr2("Tà trước","Front panel"),tr2("Tà sau","Rear panel")]
    var labels := {"sample":tr2("Mẫu Front","Front demo"),"open":tr2("Sửa viền","Edges"),"save":tr2("Xuất PNG","Export PNG"),
        "lang":"EN" if vi else "VI","close":tr2("Trở về","Back"),"mode0":tr2("So sánh","Compare"),
        "mode1":tr2("Trước","Before"),"mode2":tr2("Sau","After"),"minus":"−","plus":"+",
        "fit":tr2("Vừa khung","Fit")+"  %d%%"%roundi(zoom*100),
        "bg":tr2("Nền tối","Dark canvas") if light else tr2("Nền sáng","Light canvas"),
        "prev":"‹","next":"›","play":tr2("Tạm dừng","Pause") if playing else tr2("Phát","Play"),
        "speed":str(speed)+"×"}
    labels.wolf = "Wolf Lab"
    labels.chibi = "Chibi Lab"
    labels.rig = tr2("Gắn xương","Auto rig")
    labels.bones = tr2("Khung xương","Skeleton")
    labels.wolf_ab = ("A / B  (%s)" % wolf_char)
    labels.wolf_comb = tr2("Kết hợp","Combined")
    labels.wolf_idle = "Idle"
    labels.wolf_wave = tr2("Vẫy chào","Wave")
    labels.wolf_walk = tr2("Sói đi bộ","Wolf Walk")
    labels.folder = tr2("Mở thư mục kết quả","Show output folder")
    var is_wolf: bool = rig.get("profile","")=="wolf_lab"
    tools_row.visible = not rig.is_empty()
    if buttons.has("wolf_ab"):
        var chars: Dictionary = wolf_manifest.get("characters",{})
        buttons.wolf_ab.visible = is_wolf and chars.size()>=2
        buttons.wolf_comb.visible = is_wolf
        buttons.wolf_idle.visible = is_wolf
        buttons.wolf_wave.visible = is_wolf
        buttons.wolf_walk.visible = FileAccess.file_exists(ProjectSettings.globalize_path(WALK_SAMPLE).path_join("A/frames_walk/clip.json")) and pid<=0
    if not rig.is_empty():
        names = [tr2("Thở","Breathe"),tr2("Tay trái","Left arm"),tr2("Tay phải","Right arm"),tr2("Hai chân","Legs")]
        labels.mode1 = tr2("Ảnh tĩnh","Still")
        labels.mode2 = tr2("Chuyển động","Motion")
        if rig.get("profile","")=="chibi_idle":
            names = ["Idle  1/4","Idle  2/4","Idle  3/4","Idle  4/4"]
        elif is_wolf:
            names = [tr2("Mở đầu","Start"),tr2("Chớp mắt","Blink"),tr2("Vẫy chào","Wave"),tr2("Hồi về","Return")]
        layer.set_item_text(0,tr2("Tất cả các lớp","All layers"))
    for i in 4:
        labels["seg"+str(i)] = "0%d    %s"%[i+1,names[i]]
    for k in buttons:
        buttons[k].text = labels[k]
        active(k,k=="mode"+str(mode) or (k=="sample" and not custom and rig.is_empty()) or k=="rig" or (k=="wolf" and is_wolf) or (k=="wolf_comb" and is_wolf and wolf_clip=="combined") or (k=="wolf_idle" and is_wolf and wolf_clip=="idle") or (k=="wolf_walk" and is_wolf and wolf_clip=="walk") or (k=="wolf_wave" and is_wolf and wolf_clip=="wave") or (k=="bones" and overlay) or (k=="play" and playing) or k=="save")
    for k in ["play","prev","next","speed"]:
        buttons[k].disabled = custom
    buttons.save.disabled = pair.is_empty()
    slider.editable = not custom
    message.add_theme_color_override("font_color",QUIET if last_error.is_empty() else AMBER)
    message.text = tr2("48 tư thế đã dựng   ·   Space phát / dừng   ·   ← → từng khung   ·   Cuộn để phóng to, kéo để di chuyển","48 rendered poses   ·   Space to play / pause   ·   ← → step   ·   Scroll to zoom, drag to pan")
    if custom:
        message.text = tr2("Ảnh tĩnh   ·   Làm sạch viền PNG thử nghiệm   ·   %d pixel thay đổi   ·   Không gắn xương","Still image   ·   Experimental PNG edge cleanup   ·   %d pixels changed   ·   No rigging")%changed_pixels
    if not rig.is_empty():
        message.text = tr2("14 lớp  ·  Mesh và bù vùng khuất  ·  Chọn lớp ở bên trái  ·  Space phát / dừng","14 layers  ·  Mesh and occlusion fill  ·  Inspect layers on the left  ·  Space to play / pause")
        if rig.review:
            message.text = tr2("Cần kiểm tra các khớp và vùng khuất. Nên dùng ảnh chính diện, hai tay tách khỏi thân.","Check joints and hidden parts. Try a front view with arms away from the torso.")
            message.add_theme_color_override("font_color",AMBER)
    if rig.get("profile","")=="chibi_idle":
        message.text = tr2("Chibi Lab  ·  Idle thử nghiệm  ·  Kiểm tra lớp áo và trượng","Chibi Lab  ·  Experimental Idle  ·  Check coat and staff masks")
    elif is_wolf:
        message.text = tr2("Wolf Lab (%s)  ·  %d lớp  ·  %d khung (%d fps)  ·  Dựng sẵn trên CPU từ rig & mesh mềm","Wolf Lab (%s)  ·  %d layers  ·  %d frames (%d fps)  ·  CPU pre-rendered from rig & soft mesh")%[wolf_char,rig.bones.size(),total_frames,int(frame_fps)]
    if buttons.has("wolf"):
        buttons.wolf.disabled = pid>0
    if buttons.has("chibi"):
        buttons.chibi.disabled = pid>0
    for k in ["sample","open","rig"]:
        buttons[k].disabled = pid>0
    if pid>0:
        message.text = tr2("Đang tách lớp, tạo mesh và dựng 48 khung hình trên CPU…","Separating layers, building meshes and rendering 48 frames on your CPU…")
    elif not last_error.is_empty():
        message.text = last_error
    _position()


func _position() -> void:
    slider.max_value = maxi(1, total_frames - 1)
    slider.set_value_no_signal(frame)
    counter.text = "PNG" if custom else "%02d / %d"%[frame+1,total_frames]
    var seg_len := maxi(1, ceili(float(total_frames)/4.0))
    for i in 4:
        clips[i].visible = not custom
        active("seg"+str(i),not custom and i==mini(3,frame/seg_len))
    stage.queue_redraw()


func _jump_segment(i: int) -> void:
    if rig.get("profile","")=="wolf_lab":
        var seg_len := maxi(1, total_frames / 4)
        seek(mini(total_frames - 1, i * seg_len + seg_len / 2))
    else:
        seek(12 * i + 6)


func _draw_stage() -> void:
    var count := 2 if mode==0 else 1
    var w := (stage.size.x-10*(count-1))/count
    for i in count:
        var index := i if mode==0 else mode-1
        var origin := Vector2(i*(w+10),0)
        var area := Rect2(origin,Vector2(w,stage.size.y))
        stage.draw_rect(area, Color("f5f5f5") if light else Color("1a1e28"))
        if pair.size()==2:
            var tex: Texture2D = pair[index]
            if index==0 and layer_tex!=null:
                tex = layer_tex
            var s := tex.get_size()
            var scale_factor := minf(w/s.x,stage.size.y/s.y)*zoom
            var size_px := s*scale_factor
            var dest := Rect2(area.get_center()-size_px/2+pan,size_px)
            var clipped := dest.intersection(area)
            if clipped.has_area():
                stage.draw_texture_rect_region(tex,clipped,Rect2((clipped.position-dest.position)/scale_factor,clipped.size/scale_factor))
                if index==1 and overlay and not rig.is_empty():
                    var active_lines: Array = _current_lines()
                    if frame < active_lines.size():
                        for seg in active_lines[frame]:
                            var a := dest.position+Vector2(seg[0],seg[1])*scale_factor
                            var b := dest.position+Vector2(seg[2],seg[3])*scale_factor
                            if area.grow(-4).has_point(a) and area.grow(-4).has_point(b):
                                stage.draw_line(a,b,BG,4,true)
                                stage.draw_line(a,b,MINT,2,true)
                                stage.draw_circle(a,3.5,BG)
                                stage.draw_circle(a,2.4,AMBER)
        var label := tr2("TRƯỚC","BEFORE") if index==0 else tr2("SAU","AFTER")
        if not rig.is_empty():
            label = tr2("TĨNH","STILL") if index==0 else tr2("ĐỘNG","MOTION")
            if index==0 and layer_tex!=null: label = tr2("LỚP","LAYER")
        var accent := AMBER if index==0 else MINT
        stage.draw_rect(Rect2(origin+Vector2(15,15),Vector2(100,30)),PANEL)
        stage.draw_rect(Rect2(origin+Vector2(15,15),Vector2(3,30)),accent)
        stage.draw_string(ThemeDB.fallback_font,origin+Vector2(29,35),label,HORIZONTAL_ALIGNMENT_LEFT,-1,14,accent)


func _load_frame(n: int) -> bool:
    if not cache.has(n):
        var images := []
        for kind in ["before","after"]:
            var path := sample_dir.path_join("%02d/%s.png"%[n,kind])
            var expected := Vector2i(540,940)
            if not rig.is_empty():
                if kind=="before":
                    images.append(rest)
                    continue
                if rig.get("profile","")=="wolf_lab":
                    var cinfo: Dictionary = rig.get("clips",{}).get(wolf_clip,{})
                    var cdir: String = cinfo.get("dir","frames_combined")
                    path = job.path_join("%s/%03d.png"%[cdir,n])
                else:
                    path = job.path_join("frames/%02d.png"%n)
                expected = Vector2i(rest.get_size())
            var im := Image.new()
            if im.load(path)!=OK or im.get_size()!=expected:
                last_error = tr2("Thiếu hoặc hỏng khung hình.","Frame missing or damaged. Check the frames folder.")
                pair = []
                playing = false
                return false
            images.append(ImageTexture.create_from_image(im))
        if cache.size()>=6:
            cache.erase(cache.keys()[0])
        cache[n] = images
    pair = cache[n]
    frame = n
    return true


func seek(n: int) -> void:
    if custom:
        return
    playing = false
    timer = 0
    last_error = ""
    _load_frame(posmod(n,maxi(1,total_frames)))
    _sync()


func _toggle() -> void:
    if not custom and not pair.is_empty():
        playing = not playing
        _sync()


func _process(delta: float) -> void:
    if pid>0 and not OS.is_process_running(pid):
        _finish_rig()
    if playing:
        var step_sec := 1.0 / maxf(1.0, frame_fps)
        timer += delta*speed
        if timer>=step_sec:
            timer = fmod(timer,step_sec)
            if _load_frame((frame+1)%maxi(1,total_frames)):
                _position()
            else:
                _sync()


func _input(event: InputEvent) -> void:
    if event is InputEventKey and event.pressed and not dialog.visible and is_visible_in_tree():
        match event.keycode:
            KEY_SPACE:
                if not event.echo:
                    _toggle()
            KEY_LEFT: seek(frame-1)
            KEY_RIGHT: seek(frame+1)
            KEY_ESCAPE:
                if embedded:
                    queue_free()
                else:
                    _reset()
            _: return
        get_viewport().set_input_as_handled()

func _open() -> void:
    picking_rig = false
    dialog.filters = PackedStringArray(["*.png ; PNG"])
    playing = false
    last_error = ""
    _sync()
    dialog.title = tr2("Mở PNG trong suốt, tối đa 2048 × 2048","Open transparent PNG, up to 2048 × 2048")
    dialog.popup_centered_ratio(0.72)


func _import(path: String) -> void:
    var file := FileAccess.open(path,FileAccess.READ)
    last_error = tr2("Cần PNG trong suốt tối đa 2048 × 2048, 20 MB.","Use a transparent PNG up to 2048 × 2048, 20 MB.")
    if file == null or file.get_length()<33 or file.get_length()>20000000:
        _sync()
        return
    file.big_endian = true
    if file.get_32()!=0x89504e47 or file.get_32()!=0x0d0a1a0a:
        _sync()
        return
    file.seek(16)
    var w := file.get_32()
    var h := file.get_32()
    if mini(w,h)<1 or maxi(w,h)>2048:
        _sync()
        return
    file.seek(0)
    var im := Image.new()
    if im.load_png_from_buffer(file.get_buffer(file.get_length()))!=OK or im.detect_alpha()==Image.ALPHA_NONE:
        _sync()
        return
    im.convert(Image.FORMAT_RGBA8)
    var clean := cleanup(im)
    _clear_rig()
    custom = true
    playing = false
    own_images = [im,clean]
    pair = [ImageTexture.create_from_image(im),ImageTexture.create_from_image(clean)]
    last_error = ""
    _reset()


# Single-layer preview. Only change partially transparent matte pixels with
# a nearby opaque donor. Never feed a corrected pixel back into the search.
func cleanup(im: Image) -> Image:
    var output := im.duplicate() as Image
    var w := im.get_width()
    var h := im.get_height()
    changed_pixels = 0
    for y in h:
        for x in w:
            var c := im.get_pixel(x,y)
            if c.a8==0 or c.a8>=245 or minf(c.r,minf(c.g,c.b))<0.72:
                continue
            var found := false
            for r in range(1,5):
                for offset in [Vector2i.UP,Vector2i.DOWN,Vector2i.LEFT,Vector2i.RIGHT]:
                    var p: Vector2i = Vector2i(x,y)+offset*r
                    if p.x<0 or p.y<0 or p.x>=w or p.y>=h:
                        continue
                    var donor := im.get_pixelv(p)
                    if donor.a8>=250:
                        if donor.v<0.85:
                            donor.a = c.a
                            output.set_pixel(x,y,donor)
                            changed_pixels += 1
                        found = true
                        break
                if found:
                    break
    return output


func _save() -> void:
    if pair.is_empty():
        return
    playing = false
    var index := 0 if mode==1 else 1
    var folder := ProjectSettings.globalize_path("user://Exports")
    var dest := folder.path_join("Studio_%s_%02d_%d_%d.png"%["before" if index==0 else "after",frame+1,Time.get_unix_time_from_system(),Time.get_ticks_usec()])
    var err := DirAccess.make_dir_recursive_absolute(folder)
    if err==OK:
        if not rig.is_empty():
            err = pair[index].get_image().save_png(dest) if index==1 or layer_tex==null else layer_tex.get_image().save_png(dest)
        elif custom:
            err = own_images[index].save_png(dest)
        else:
            var src := sample_dir.path_join("%02d/%s.png"%[frame,"before" if index==0 else "after"])
            err = DirAccess.copy_absolute(src,dest)
    last_error = (tr2("Đã lưu  ","Saved  ")+dest) if err==OK else tr2("Không thể ghi PNG.","Could not write PNG.")
    _sync()
    if err==OK and DisplayServer.get_name()!="headless":
        OS.shell_open(folder)


func _test() -> void:
    for i in 48:
        if not _load_frame(i):
            get_tree().quit(2)
            return
    seek(48)
    var probe := Image.create(4,4,false,Image.FORMAT_RGBA8)
    probe.set_pixel(1,1,Color("233344"))
    probe.set_pixel(2,1,Color("ffffff80"))
    var fixed := cleanup(probe)
    if frame!=0 or changed_pixels!=1 or fixed.get_pixel(2,1).a8!=128 or fixed.get_pixel(2,1).r8!=35 or probe.get_pixel(2,1).r8!=255:
        get_tree().quit(3)
        return
    if OS.get_cmdline_user_args().has("--check-rig"):
        _begin_rig(sample_dir.path_join("06/after.png"),sample_dir.get_base_dir().get_base_dir().path_join("test-rigs"))
        while pid>0:
            await get_tree().create_timer(0.1).timeout
        if rig.is_empty() or not playing or rig.get("surface",[]).size()!=48 or not rig.bones[0].has("mesh"):
            push_error(last_error)
            get_tree().quit(4)
            return
        for i in 48:
            if not _load_frame(i):
                get_tree().quit(5)
                return
        for i in range(1,15):
            _select_layer(i)
            if layer_tex==null:
                get_tree().quit(6)
                return
        _sample()
        print("RIG_OK 48 frames + 14 layers")
    print("PREVIEW_OK 48 pairs + wrap + PNG alpha")
    get_tree().quit(0)

func _clear_rig() -> void:
    rig = {}
    wolf_manifest = {}
    wolf_root = ""
    wolf_char = "A"
    wolf_clip = "combined"
    total_frames = 48
    frame_fps = 10.0
    job = ""
    layer.clear()
    rest = null
    layer_tex = null
    cache.clear()


func _current_lines() -> Array:
    if rig.get("profile","")=="wolf_lab":
        var cinfo: Dictionary = rig.get("clips",{}).get(wolf_clip,{})
        if cinfo.has("lines"):
            return cinfo["lines"]
    return rig.get("lines",[])


func _open_rig(chibi := false, wolf := false) -> void:
    chibi_pick = chibi
    wolf_pick = wolf
    playing = false
    picking_rig = true
    last_error = ""
    _sync()
    dialog.filters = PackedStringArray(["*.png,*.jpg,*.jpeg,*.webp ; PNG, JPEG, WebP"])
    dialog.title = tr2("Chọn một nhân vật toàn thân, tối đa 20 MB","Choose one full-body character, up to 20 MB")
    if wolf_pick:
        dialog.filters = PackedStringArray(["*.png ; PNG"])
        dialog.title = tr2("Wolf Lab · Chọn sheet PNG nền tối (mặc định hiển thị A)","Wolf Lab · Select dark-background sheet PNG (defaults to A)")
    elif chibi_pick:
        dialog.filters = PackedStringArray(["*.png ; PNG"])
        dialog.title = tr2("Chibi thử nghiệm · PNG trong suốt, trượng ở bên phải ảnh","Experimental chibi · Transparent PNG, staff on screen right")
    dialog.popup_centered_ratio(0.72)


func _begin_rig(path: String, folder := "") -> void:
    if pid>0:
        return
    playing = false
    var portable := OS.has_feature("template")
    var base := OS.get_executable_path().get_base_dir().path_join("engine") if portable else ProjectSettings.globalize_path("res://..")
    var exe := base.path_join("pythonw.exe" if portable else ".venv/Scripts/pythonw.exe")
    var script := base.path_join("worker.py" if portable else "processing/preview_autorig.py")
    if wolf_pick and not portable:
        script = base.path_join("scripts/wolf_lab.py")
    elif chibi_pick and not portable:
        script = base.path_join("processing/preview_chibi.py")
    if folder.is_empty():
        folder = ProjectSettings.globalize_path("user://AutoRig")
    pending = folder.path_join("rig_%d_%d_%d"%[Time.get_unix_time_from_system(),OS.get_process_id(),Time.get_ticks_usec()])
    last_error = ""
    if DirAccess.make_dir_recursive_absolute(folder)!=OK:
        last_error = tr2("Không ghi được thư mục kết quả.","Output folder is not writable.")
    else:
        pid = OS.create_process(exe,["-B",script,path,pending,base.path_join("models/pose.onnx")])
        if pid<=0:
            last_error = tr2("Không chạy được bộ xử lý. Hãy giải nén đủ tệp.","Cannot start engine. Extract the entire archive.")
    _sync()


const WALK_SAMPLE := "res://../runs/wolf-lab/fix4"

func _open_walk() -> void:
    var folder := ProjectSettings.globalize_path(WALK_SAMPLE)
    if wolf_root != folder and not _load_wolf_dir(folder):
        return
    _set_wolf_clip("walk")
    if not playing:
        _toggle()
    _sync()


func _load_wolf_dir(root_dir: String, char_id := "") -> bool:
    var mf_path := root_dir.path_join("wolf_manifest.json")
    var mf = JSON.parse_string(FileAccess.get_file_as_string(mf_path)) if FileAccess.file_exists(mf_path) else null
    if not mf is Dictionary or mf.get("profile","")!="wolf_lab":
        return false
    var chars: Dictionary = mf.get("characters",{})
    var chosen := char_id if (not char_id.is_empty() and chars.has(char_id)) else String(mf.get("default_character","A"))
    if not chars.has(chosen):
        return false
    var cdir := root_dir.path_join(String(chars[chosen].get("dir",chosen)))
    var rpath := cdir.path_join("rig.json")
    var data = JSON.parse_string(FileAccess.get_file_as_string(rpath)) if FileAccess.file_exists(rpath) else null
    var still := Image.new()
    if not data is Dictionary or data.get("bones",[]).is_empty() or still.load(cdir.path_join("rest.png"))!=OK:
        return false
    _clear_rig()
    own_images.clear()
    wolf_root = root_dir
    var walk_path := cdir.path_join("frames_walk/clip.json")
    if FileAccess.file_exists(walk_path):
        var walk = JSON.parse_string(FileAccess.get_file_as_string(walk_path))
        if walk is Dictionary and walk.get("dir") == "frames_walk" and walk.get("frames") == 24:
            data.clips["walk"] = walk
    wolf_manifest = mf
    wolf_char = chosen
    job = cdir
    rig = data
    wolf_clip = String(data.get("default_clip","combined"))
    var cinfo: Dictionary = data.get("clips",{}).get(wolf_clip,{})
    total_frames = int(cinfo.get("frames", data.get("frames", 48)))
    frame_fps = float(cinfo.get("fps", data.get("fps", 20)))
    rest = ImageTexture.create_from_image(still)
    layer.add_item("All")
    for b in rig.bones:
        layer.add_item(String(b.name)+"  ·  "+str(int(b.pixels))+" px")
    custom = false
    mode = 0
    overlay = true
    _reset()
    seek(0)
    _toggle()
    return true


func _set_wolf_clip(clip_name: String) -> void:
    if rig.get("profile","")!="wolf_lab":
        return
    var clips_dict: Dictionary = rig.get("clips",{})
    if not clips_dict.has(clip_name):
        return
    wolf_clip = clip_name
    var cinfo: Dictionary = clips_dict[clip_name]
    total_frames = int(cinfo.get("frames",48))
    frame_fps = float(cinfo.get("fps",20))
    cache.clear()
    seek(0)


func _toggle_wolf_ab() -> void:
    var chars: Dictionary = wolf_manifest.get("characters",{})
    if chars.size()<2 or wolf_root.is_empty():
        return
    var nxt := "B" if wolf_char=="A" else "A"
    if chars.has(nxt):
        _load_wolf_dir(wolf_root, nxt)


func _finish_rig() -> void:
    pid = -1
    if FileAccess.file_exists(pending.path_join("wolf_manifest.json")):
        if _load_wolf_dir(pending):
            return
    var manifest := pending.path_join("rig.json")
    var data = JSON.parse_string(FileAccess.get_file_as_string(manifest)) if FileAccess.file_exists(manifest) else null
    var still := Image.new()
    if not data is Dictionary or data.get("bones",[]).size()!=14 or data.get("lines",[]).size()!=48 or still.load(pending.path_join("rest.png"))!=OK:
        var error_file := pending.path_join("error.txt")
        var reason := FileAccess.get_file_as_string(error_file) if FileAccess.file_exists(error_file) else "engine"
        match reason:
            "engine","model":
                last_error = tr2("Lỗi bộ xử lý. Kiểm tra bộ cài và dung lượng ổ đĩa.","Engine error. Check installation and disk space.")
            "pose","full_body","empty":
                last_error = tr2("Không nhận diện được toàn thân. Hãy thử một người đứng thẳng, rõ chân tay.","No full body found. Try one standing person with visible limbs.")
            _:
                last_error = tr2("Cần ảnh tĩnh PNG, JPEG hoặc WebP tối đa 20 MB, 16 MP.","Use a still PNG, JPEG or WebP up to 20 MB, 16 MP.")
        _sync()
        return
    _clear_rig()
    own_images.clear()
    job = pending
    rig = data
    total_frames = int(data.get("frames",48))
    frame_fps = float(data.get("fps",10))
    rest = ImageTexture.create_from_image(still)
    layer.add_item("All")
    for b in rig.bones:
        layer.add_item(String(b.name).capitalize()+"  ·  "+str(int(b.pixels))+" px")
    custom = false
    mode = 0
    overlay = true
    _reset()
    seek(0)
    _toggle()


func _select_layer(i: int) -> void:
    layer_tex = null
    last_error = ""
    if i>0:
        var binfo: Dictionary = rig.bones[i-1]
        var lrel: String = String(binfo.get("layer_file","layers/"+String(binfo.name)+".png"))
        var part := Image.new()
        if part.load(job.path_join(lrel))==OK:
            if part.get_size()==Vector2i(rest.get_size()):
                layer_tex = ImageTexture.create_from_image(part)
            else:
                var padded := Image.create(rest.get_width(),rest.get_height(),false,Image.FORMAT_RGBA8)
                padded.blit_rect(part,Rect2i(Vector2i.ZERO,part.get_size()),Vector2i.ONE*int(rig.padding))
                layer_tex = ImageTexture.create_from_image(padded)
        else:
            last_error = tr2("Thiếu tệp lớp.","Layer file missing.")
    mode = 0
    _sync()
