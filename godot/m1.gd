extends Control

const MINT := Color("60e5c1")
const GOLD := Color("ffc97a")
const NAMES := {"hair":"Tóc","face":"Mặt","neck":"Cổ","belt":"Thắt lưng","torso":"Thân trên","hem":"Tà trước","rear_hem":"Tà sau","forearm":"Cẳng tay","upper_arm":"Bắp tay","thigh":"Đùi","shin":"Cẳng chân","hand":"Bàn tay","boot":"Ủng"}
var root: String
var cases: Dictionary
var who := "front"
var part := "left_upper_arm"
var layers := OptionButton.new()
var modes := OptionButton.new()
var slider := HSlider.new()
var play := CheckButton.new()
var rotate_mode := CheckButton.new()
var info := Label.new()
var pane := VBoxContainer.new()
var images := {}
var cache := {}
var origin: Vector2
var dims: Vector2i
var frame := 0.0
var left: ImageTexture
var right: ImageTexture
var heading := ""
var checking := false

func caption(k: String) -> String:
    return NAMES.get(k.trim_prefix("left_").trim_prefix("right_"),k)+(" trái" if k.begins_with("left_") else (" phải" if k.begins_with("right_") else ""))

func load_png(path: String) -> Image:
    var im := Image.load_from_file(root.path_join(who).path_join(path+".png"))
    im.convert(Image.FORMAT_RGBA8)
    return im

func load_part() -> void:
    cache.clear()
    var data: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(root.path_join(who).path_join("metadata.json")))
    var p: Array = data.parts[part].pivot
    origin = Vector2(p[0],p[1])
    images = {"layer":load_png("layers/"+part)}
    dims = images.layer.get_size()
    for k: String in ["below","above","fixed","extension"]:
        images[k] = load_png("motion/"+part+"/"+k)
    info.text = "Tâm thử  (%d, %d)\nPhục dựng cố định  %d px\nPhần nối di động  %d px" % [origin.x,origin.y,data.parts[part].fixed,data.parts[part].extension]

# Both the interactive viewer and the headless test use this same CPU renderer.
func transform_layer(src: Image, dx: int, angle: int) -> Image:
    if dx==0 and angle==0:
        return src
    var result := Image.create_empty(dims.x,dims.y,false,Image.FORMAT_RGBA8)
    if src.is_empty() or src.get_used_rect().has_area()==false:
        return result
    var rect := Rect2i(Vector2i.ZERO,dims)
    if angle==0:
        result.blit_rect(src,rect,Vector2i(dx,0))
        return result
    var rot := Transform2D(deg_to_rad(float(angle)),Vector2.ZERO)
    rot.origin = origin-rot*origin
    var inv := rot.affine_inverse()
    var box := Rect2i(rot*Rect2(src.get_used_rect())).grow(2).intersection(rect)
    for y in range(box.position.y,box.end.y):
        for x in range(box.position.x,box.end.x):
            var pos := Vector2i((inv*Vector2(x,y)).round())
            if rect.has_point(pos):
                result.set_pixel(x,y,src.get_pixelv(pos))
    return result

func render_pair(dx: int, angle: int) -> Array:
    var moving := transform_layer(images.layer,dx,angle)
    var extra := transform_layer(images.extension,dx,angle)
    var output := []
    var rect := Rect2i(Vector2i.ZERO,dims)
    for recover: bool in [false,true]:
        var canvas := Image.create_empty(dims.x,dims.y,false,Image.FORMAT_RGBA8)
        if recover:
            canvas.blit_rect(extra,rect,Vector2i.ZERO)
            canvas.blit_rect_mask(images.fixed,images.fixed,rect,Vector2i.ZERO)
        for layer: Image in [images.below,moving,images.above]:
            if dx==0 and angle==0:
                canvas.blit_rect_mask(layer,layer,rect,Vector2i.ZERO)
            else:
                canvas.blend_rect(layer,rect,Vector2i.ZERO)
        output.append(canvas)
    return output

func test_all() -> void:
    var count := 0
    for sample: String in cases:
        who = sample
        var path := root.path_join(who).path_join("checks")
        DirAccess.make_dir_recursive_absolute(path)
        var rest := load_png("reassembled")
        for k: String in cases[who]:
            part = k
            load_part()
            for pose: Vector2i in [Vector2i.ZERO,Vector2i(-9,0),Vector2i(9,0),Vector2i(0,-6),Vector2i(0,6)]:
                var pair := render_pair(pose.x,pose.y)
                for i in 2:
                    var im: Image = pair[i]
                    if pose==Vector2i.ZERO:
                        if im.get_data()!=rest.get_data():
                            push_error("Neutral mismatch "+who+" "+part)
                            get_tree().quit(1)
                            return
                    else:
                        var filename := "%s_%d_%d_%d.png" % [part,pose.x,pose.y,i]
                        if im.save_png(path.path_join(filename))!=OK:
                            get_tree().quit(2)
                            return
                    count+=1
    print("M1_CHECK_OK ",count)
    get_tree().quit()

func label_for(s: String,c: Color,sz: int) -> void:
    var l := Label.new()
    l.text=s
    l.add_theme_color_override("font_color",c)
    l.add_theme_font_size_override("font_size",sz)
    pane.add_child(l)

func choose_case() -> void:
    layers.clear()
    for k: String in cases[who]:
        layers.add_item(caption(k))
    part="left_upper_arm" if who=="front" else "rear_hem"
    layers.select(cases[who].find(part))
    load_part()
    refresh()

func refresh() -> void:
    if modes.selected==0:
        var n:=int(slider.value)
        var key:=str(rotate_mode.button_pressed)+"_"+str(n)
        if not cache.has(key):
            var pair:=render_pair(0 if rotate_mode.button_pressed else n,n if rotate_mode.button_pressed else 0)
            cache[key]=[ImageTexture.create_from_image(pair[0]),ImageTexture.create_from_image(pair[1])]
        left=cache[key][0]
        right=cache[key][1]
        heading=caption(part)+"   /   "+str(n)+("°" if rotate_mode.button_pressed else " px")
    else:
        var views:Array=[[],["original","reassembled"],["layers/"+part,"recovered"],["reassembled","difference"]][modes.selected]
        left=ImageTexture.create_from_image(load_png(views[0]))
        right=ImageTexture.create_from_image(load_png(views[1]))
        heading=modes.get_item_text(modes.selected)
    queue_redraw()

func _ready() -> void:
    var args:=OS.get_cmdline_user_args()
    root=args[0]
    cases=JSON.parse_string(FileAccess.get_file_as_string(root.path_join("cases.json")))
    checking=args.has("--check")
    if checking:
        for control in [layers,modes,slider,play,rotate_mode,info,pane]:
            add_child(control)
        test_all()
        return
    RenderingServer.set_default_clear_color(Color("101620"))
    add_child(pane)
    pane.position=Vector2(24,32)
    pane.custom_minimum_size.x=245
    pane.add_theme_constant_override("separation",13)
    label_for("M1   /   THỬ LỚP",MINT,23)
    var samples:=OptionButton.new()
    samples.add_item("Front · 18 lớp")
    samples.add_item("Crossed · Tà sau")
    for text: String in ["Chuyển động","Gốc và ghép lại","Lớp và vùng phục dựng","Ghép lại và sai khác"]:
        modes.add_item(text)
    for menu: OptionButton in [samples,layers,modes]:
        menu.custom_minimum_size.y=40
        pane.add_child(menu)
    samples.item_selected.connect(func(i): who="front" if i==0 else "crossed"; choose_case())
    layers.item_selected.connect(func(i): part=cases[who][i]; load_part(); refresh())
    modes.item_selected.connect(func(_i): refresh())
    rotate_mode.text="Xoay quanh tâm thử"
    rotate_mode.button_pressed=true
    pane.add_child(rotate_mode)
    play.text="Phát qua lại"
    pane.add_child(play)
    slider.min_value=-6
    slider.max_value=6
    slider.step=1
    slider.value=0
    pane.add_child(slider)
    rotate_mode.toggled.connect(func(on): slider.min_value=-6 if on else -9; slider.max_value=-slider.min_value; refresh())
    slider.value_changed.connect(func(_v): refresh())
    slider.drag_started.connect(func(): play.button_pressed=false)
    var reset:=Button.new()
    reset.text="Về tư thế gốc"
    reset.pressed.connect(func(): play.button_pressed=false; slider.value=0; frame=0.0; modes.select(0); refresh())
    pane.add_child(reset)
    pane.add_child(info)
    label_for("Vùng khuất ước lượng\nĐộ tin cậy thấp",GOLD,16)
    choose_case()
    play.button_pressed=true
    if args.has("--check-ui"):
        play.button_pressed=false
        for i in 2:
            samples.select(i)
            samples.item_selected.emit(i)
            for j in layers.item_count:
                layers.select(j)
                layers.item_selected.emit(j)
                slider.value=-6
                await get_tree().process_frame
                slider.value=6
                await get_tree().process_frame
            for j in modes.item_count:
                modes.select(j)
                modes.item_selected.emit(j)
                await get_tree().process_frame
            reset.pressed.emit()
            rotate_mode.button_pressed=not rotate_mode.button_pressed
            slider.value=slider.max_value
            await get_tree().process_frame
        print("M1_UI_OK")
        get_tree().quit()

func _process(delta: float) -> void:
    if not checking and play.button_pressed and modes.selected==0:
        frame+=min(delta,0.05)
        slider.value=round(sin(frame*1.6)*slider.max_value)

func _draw() -> void:
    if left==null:
        return
    var font:=ThemeDB.fallback_font
    var w:=(size.x-320.0)/2
    var scale_px:=minf((w-14)/dims.x,(size.y-140)/dims.y)
    draw_string(font,Vector2(298,49),heading,HORIZONTAL_ALIGNMENT_LEFT,-1,22,Color.WHITE)
    var titles:Array=[["Không phục dựng","Có phục dựng"],["Ảnh gốc","Ghép kèm phần dư"],["Lớp được chọn","Toàn bộ phần phục dựng"],["Ghép kèm phần dư","Sai khác với tiền cảnh"]][modes.selected]
    for i in 2:
        var x:=296+i*w
        draw_string(font,Vector2(x,87),titles[i],HORIZONTAL_ALIGNMENT_CENTER,w-8,17,GOLD if i==0 else MINT)
        draw_rect(Rect2(x,104,w-8,size.y-126),Color("222e40"))
        var rect:=Rect2(Vector2(x+(w-8-dims.x*scale_px)/2,114),Vector2(dims)*scale_px)
        draw_texture_rect(left if i==0 else right,rect,false)
