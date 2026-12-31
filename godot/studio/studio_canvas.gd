class_name StudioCanvas
extends Control

# Vung xem trung tam ho tro:
# - Phong to, keo, vua khung, nen sang/toi, 1 khung hoac 2 khung song song
# - M1.5-02: chuyen toa do man hinh <-> pixel anh nguon chinh xac o moi muc zoom/pan
# - Chon lop theo alpha, ve duong bien lop dang chon, hien tam goc + tam dang chinh
# - Phan biet ro rang: nhap chon lop (<5px), keo anh (>=5px hoac chuot giua/phai), keo diem xoay (<=14px)

const BG_DARK_A := Color("18202c")
const BG_DARK_B := Color("202a38")
const BG_LIGHT_A := Color("e6ecf2")
const BG_LIGHT_B := Color("d6dfe8")
const BORDER_COLOR := Color("3b4e68")
const TITLE_DARK := Color("e6f0fa")
const TITLE_LIGHT := Color("1c2838")
const ACCENT_MINT := Color("4de0b8")
const ACCENT_GOLD := Color("ffb957")
const TOP_HEADER_H := 32.0
const PIVOT_HIT_RADIUS := 11.0
const CLICK_DRAG_THRESHOLD := 5.0

var left_tex: ImageTexture = null
var right_tex: ImageTexture = null
var left_title: String = ""
var right_title: String = ""
var side_by_side: bool = false
var dark_bg: bool = true
var zoom: float = 1.0
var pan: Vector2 = Vector2.ZERO
var auto_fit: bool = true
var empty_message: String = ""

# M1.5-02 overlay & interactive state
var interactive_edit_enabled: bool = false
var show_overlays: bool = true
var outline_tex: ImageTexture = null
var other_pivots: Array[Vector2i] = []
var has_selected_pivot: bool = false
var base_pivot: Vector2i = Vector2i.ZERO
var current_pivot: Vector2i = Vector2i.ZERO
var selected_pivot_label: String = ""
var preview_angle_active: bool = false
var preview_angle_deg: float = 0.0
var preview_active_pivot: Vector2i = Vector2i.ZERO
var preview_using_base: bool = false
var show_analysis_overlay: bool = false
var analysis_overlay_tex: ImageTexture = null
var selected_analysis_bbox: Rect2i = Rect2i()
var selected_analysis_label: String = ""

# M1.5-06 paint & mask editing state
var paint_mode_enabled: bool = false
var paint_tool_id: String = "brush"
var paint_brush_radius: int = 8
var paint_brush_color: Color = Color("3b7a75")
var _painting_stroke: bool = false

var _panning_mid_right: bool = false
var _lmb_down: bool = false
var _lmb_panning: bool = false
var _lmb_press_pos: Vector2 = Vector2.ZERO
var _dragging_pivot: bool = false
var _hover_pivot: bool = false
var _last_mouse: Vector2 = Vector2.ZERO
var last_hover_pixel: Vector2i = Vector2i(-1, -1)
var last_hover_in_bounds: bool = false

signal zoom_changed(new_zoom: float)
signal image_clicked(pixel: Vector2i)
signal hover_pixel_changed(pixel: Vector2i, in_bounds: bool)
signal pivot_drag_started()
signal pivot_drag_moved(pixel: Vector2i)
signal pivot_drag_ended(pixel: Vector2i)
signal paint_stroke_started(pixel: Vector2i)
signal paint_stroke_moved(pixel: Vector2i)
signal paint_stroke_ended()
signal paint_stroke_canceled()
signal eyedropper_picked(pixel: Vector2i)

func _ready() -> void:
    clip_contents = true
    mouse_filter = Control.MOUSE_FILTER_STOP
    resized.connect(func():
        if auto_fit:
            fit_to_view()
        queue_redraw()
    )

func clear_view(message: String = "") -> void:
    left_tex = null
    right_tex = null
    outline_tex = null
    left_title = ""
    right_title = ""
    side_by_side = false
    interactive_edit_enabled = false
    has_selected_pivot = false
    preview_angle_active = false
    preview_angle_deg = 0.0
    show_analysis_overlay = false
    analysis_overlay_tex = null
    selected_analysis_bbox = Rect2i()
    selected_analysis_label = ""
    other_pivots = []
    empty_message = message
    pan = Vector2.ZERO
    auto_fit = true
    _reset_pointer_state()
    queue_redraw()

func _reset_pointer_state() -> void:
    _panning_mid_right = false
    _lmb_down = false
    _lmb_panning = false
    _dragging_pivot = false
    _hover_pivot = false
    _painting_stroke = false

func set_paint_state(enabled: bool, tool_id: String, radius: int, color: Color) -> void:
    paint_mode_enabled = enabled
    paint_tool_id = tool_id
    paint_brush_radius = maxi(1, radius)
    paint_brush_color = color
    if not enabled:
        _painting_stroke = false
    queue_redraw()

func set_single_image(img: Image, title: String = "", reset_camera: bool = false) -> void:
    empty_message = ""
    side_by_side = false
    left_title = title
    right_title = ""
    if img == null:
        left_tex = null
    elif left_tex != null and Vector2i(left_tex.get_size()) == img.get_size():
        left_tex.update(img)
    else:
        left_tex = ImageTexture.create_from_image(img)
    right_tex = null
    if reset_camera:
        pan = Vector2.ZERO
        auto_fit = true
    if auto_fit:
        fit_to_view()
    queue_redraw()

func set_preview_angle_overlay(active: bool, active_pivot: Vector2i, angle_deg: float, using_base: bool) -> void:
    preview_angle_active = active
    preview_active_pivot = active_pivot
    preview_angle_deg = angle_deg
    preview_using_base = using_base
    queue_redraw()

func set_analysis_overlay(enabled: bool, img: Image, sel_bbox: Rect2i = Rect2i(), sel_label: String = "") -> void:
    show_analysis_overlay = enabled
    selected_analysis_bbox = sel_bbox
    selected_analysis_label = sel_label
    if not enabled or img == null:
        analysis_overlay_tex = null
    elif analysis_overlay_tex != null and Vector2i(analysis_overlay_tex.get_size()) == img.get_size():
        analysis_overlay_tex.update(img)
    else:
        analysis_overlay_tex = ImageTexture.create_from_image(img)
    queue_redraw()

func focus_on_rect(bbox: Rect2i) -> void:
    if left_tex == null or side_by_side or bbox.size.x <= 0 or bbox.size.y <= 0:
        return
    var img_sz := Vector2(left_tex.get_size())
    var avail_w := maxf(80.0, size.x - 80.0)
    var avail_h := maxf(80.0, size.y - TOP_HEADER_H - 80.0)
    var pad_w := maxf(float(bbox.size.x) + 48.0, 72.0)
    var pad_h := maxf(float(bbox.size.y) + 48.0, 72.0)
    var target_z := clampf(minf(avail_w / pad_w, avail_h / pad_h), 1.2, 4.5)
    auto_fit = false
    zoom = target_z
    var bbox_center := Vector2(float(bbox.position.x) + float(bbox.size.x) * 0.5, float(bbox.position.y) + float(bbox.size.y) * 0.5)
    var img_center := img_sz * 0.5
    pan = (img_center - bbox_center) * zoom
    zoom_changed.emit(zoom)
    queue_redraw()

func set_pair_images(im_left: Image, title_left: String, im_right: Image, title_right: String, reset_camera: bool = false) -> void:
    empty_message = ""
    side_by_side = true
    left_title = title_left
    right_title = title_right
    left_tex = ImageTexture.create_from_image(im_left) if im_left != null else null
    right_tex = ImageTexture.create_from_image(im_right) if im_right != null else null
    _reset_pointer_state()
    if reset_camera:
        pan = Vector2.ZERO
        auto_fit = true
    if auto_fit:
        fit_to_view()
    queue_redraw()

func set_overlay_state(
    p_interactive: bool,
    p_show_overlays: bool,
    p_outline_tex: ImageTexture,
    p_other_pivots: Array[Vector2i],
    p_has_sel_pivot: bool,
    p_base_pivot: Vector2i,
    p_current_pivot: Vector2i,
    p_label: String = ""
) -> void:
    interactive_edit_enabled = p_interactive
    show_overlays = p_show_overlays
    outline_tex = p_outline_tex
    other_pivots = p_other_pivots
    has_selected_pivot = p_has_sel_pivot
    base_pivot = p_base_pivot
    current_pivot = p_current_pivot
    selected_pivot_label = p_label
    if not interactive_edit_enabled:
        _dragging_pivot = false
    queue_redraw()

func set_dark_background(is_dark: bool) -> void:
    dark_bg = is_dark
    queue_redraw()

func set_zoom_level(z: float) -> void:
    auto_fit = false
    zoom = clampf(z, 0.2, 6.0)
    zoom_changed.emit(zoom)
    queue_redraw()

func fit_to_view() -> void:
    auto_fit = true
    pan = Vector2.ZERO
    if left_tex == null:
        zoom = 1.0
        zoom_changed.emit(zoom)
        queue_redraw()
        return
    var img_sz := Vector2(left_tex.get_size())
    if img_sz.x <= 0.0 or img_sz.y <= 0.0:
        return
    var pad := Vector2(32.0, 56.0)
    var avail := size - pad
    if side_by_side:
        avail.x = (avail.x - 16.0) * 0.5
    avail.x = maxf(avail.x, 60.0)
    avail.y = maxf(avail.y, 60.0)
    zoom = clampf(minf(avail.x / img_sz.x, avail.y / img_sz.y), 0.15, 4.0)
    zoom_changed.emit(zoom)
    queue_redraw()

func get_single_image_rect() -> Rect2:
    if left_tex == null:
        return Rect2()
    var tex_sz := Vector2(left_tex.get_size()) * zoom
    var center := Vector2(size.x * 0.5, TOP_HEADER_H + (size.y - TOP_HEADER_H) * 0.5) + pan
    return Rect2(center - tex_sz * 0.5, tex_sz)

func image_pixel_to_screen(px: Vector2i) -> Vector2:
    var dst := get_single_image_rect()
    return dst.position + Vector2(float(px.x) + 0.5, float(px.y) + 0.5) * zoom

func screen_to_image_pixel(screen_pos: Vector2) -> Dictionary:
    if left_tex == null or side_by_side:
        return {"in_bounds": false, "pixel": Vector2i(-1, -1), "clamped": Vector2i.ZERO}
    var img_sz := left_tex.get_size()
    if img_sz.x <= 0 or img_sz.y <= 0 or zoom <= 0.0:
        return {"in_bounds": false, "pixel": Vector2i(-1, -1), "clamped": Vector2i.ZERO}
    var dst := get_single_image_rect()
    var local := (screen_pos - dst.position) / zoom
    var px := int(floor(local.x))
    var py := int(floor(local.y))
    var in_b := px >= 0 and py >= 0 and px < img_sz.x and py < img_sz.y
    var clamped := Vector2i(clampi(px, 0, img_sz.x - 1), clampi(py, 0, img_sz.y - 1))
    return {"in_bounds": in_b, "pixel": Vector2i(px, py), "clamped": clamped}

func _is_over_selected_pivot(pos: Vector2) -> bool:
    if not interactive_edit_enabled or side_by_side or not show_overlays or not has_selected_pivot or left_tex == null:
        return false
    return pos.distance_to(image_pixel_to_screen(current_pivot)) <= PIVOT_HIT_RADIUS

func _gui_input(event: InputEvent) -> void:
    if event is InputEventMouseButton:
        var mb := event as InputEventMouseButton
        if mb.button_index == MOUSE_BUTTON_WHEEL_UP and mb.pressed:
            set_zoom_level(zoom * 1.15)
            accept_event()
            return
        if mb.button_index == MOUSE_BUTTON_WHEEL_DOWN and mb.pressed:
            set_zoom_level(zoom / 1.15)
            accept_event()
            return
        if mb.button_index == MOUSE_BUTTON_MIDDLE or mb.button_index == MOUSE_BUTTON_RIGHT:
            if mb.pressed and _painting_stroke:
                _painting_stroke = false
                paint_stroke_canceled.emit()
                queue_redraw()
                accept_event()
                return
            _panning_mid_right = mb.pressed
            _last_mouse = mb.position
            accept_event()
            return
        if mb.button_index == MOUSE_BUTTON_LEFT:
            if mb.pressed:
                _last_mouse = mb.position
                if paint_mode_enabled and not side_by_side and left_tex != null and not _panning_mid_right and not Input.is_key_pressed(KEY_SPACE):
                    var phit := screen_to_image_pixel(mb.position)
                    if bool(phit.in_bounds):
                        if paint_tool_id == "eyedropper":
                            eyedropper_picked.emit(phit.pixel)
                        else:
                            _painting_stroke = true
                            paint_stroke_started.emit(phit.pixel)
                        queue_redraw()
                        accept_event()
                        return
                if _is_over_selected_pivot(mb.position):
                    _dragging_pivot = true
                    pivot_drag_started.emit()
                    queue_redraw()
                    accept_event()
                    return
                _lmb_down = true
                _lmb_panning = false
                _lmb_press_pos = mb.position
                accept_event()
                return
            else:
                if _painting_stroke:
                    _painting_stroke = false
                    paint_stroke_ended.emit()
                    queue_redraw()
                    accept_event()
                    return
                if _dragging_pivot:
                    _dragging_pivot = false
                    var fin := screen_to_image_pixel(mb.position)
                    current_pivot = fin.clamped
                    pivot_drag_ended.emit(current_pivot)
                    queue_redraw()
                    accept_event()
                    return
                if _lmb_down:
                    var was_pan := _lmb_panning
                    _lmb_down = false
                    _lmb_panning = false
                    if not was_pan and interactive_edit_enabled and not side_by_side and left_tex != null:
                        var hit := screen_to_image_pixel(mb.position)
                        if bool(hit.in_bounds):
                            image_clicked.emit(hit.pixel)
                    accept_event()
                    return
    elif event is InputEventMouseMotion:
        var mm := event as InputEventMouseMotion
        if _painting_stroke:
            if not _panning_mid_right and not side_by_side and left_tex != null:
                var pmv := screen_to_image_pixel(mm.position)
                last_hover_in_bounds = bool(pmv.in_bounds)
                last_hover_pixel = pmv.clamped
                paint_stroke_moved.emit(pmv.clamped)
                queue_redraw()
            accept_event()
            return
        if _dragging_pivot:
            var mv := screen_to_image_pixel(mm.position)
            current_pivot = mv.clamped
            pivot_drag_moved.emit(current_pivot)
            queue_redraw()
            accept_event()
            return
        if _panning_mid_right:
            auto_fit = false
            pan += mm.position - _last_mouse
            _last_mouse = mm.position
            queue_redraw()
            accept_event()
            return
        if _lmb_down:
            if not _lmb_panning and mm.position.distance_to(_lmb_press_pos) >= CLICK_DRAG_THRESHOLD:
                _lmb_panning = true
                auto_fit = false
            if _lmb_panning:
                pan += mm.position - _last_mouse
                _last_mouse = mm.position
                queue_redraw()
                accept_event()
                return
        # Idle hover feedback
        var hov_p := _is_over_selected_pivot(mm.position)
        if hov_p != _hover_pivot:
            _hover_pivot = hov_p
            queue_redraw()
        if not side_by_side and left_tex != null:
            var hr := screen_to_image_pixel(mm.position)
            var ib := bool(hr.in_bounds)
            var px: Vector2i = hr.pixel
            if ib != last_hover_in_bounds or (ib and px != last_hover_pixel):
                last_hover_in_bounds = ib
                last_hover_pixel = px if ib else Vector2i(-1, -1)
                hover_pixel_changed.emit(last_hover_pixel, ib)

func _draw_checker(rect: Rect2) -> void:
    var c1 := BG_DARK_A if dark_bg else BG_LIGHT_A
    var c2 := BG_DARK_B if dark_bg else BG_LIGHT_B
    draw_rect(rect, c1)
    var step := 20.0
    var x := rect.position.x
    var col_idx := 0
    while x < rect.end.x:
        var y := rect.position.y
        var row_idx := 0
        var w := minf(step, rect.end.x - x)
        while y < rect.end.y:
            if ((col_idx + row_idx) & 1) == 1:
                var h := minf(step, rect.end.y - y)
                draw_rect(Rect2(x, y, w, h), c2)
            y += step
            row_idx += 1
        x += step
        col_idx += 1

func _draw_pivot_overlays(font: Font) -> void:
    # Subtle markers for other editable pivots
    for pt: Vector2i in other_pivots:
        var sp := image_pixel_to_screen(pt)
        draw_circle(sp, 4.2, Color(0.05, 0.08, 0.12, 0.78))
        draw_circle(sp, 2.6, Color(0.95, 0.78, 0.40, 0.72))

    if not has_selected_pivot:
        return

    var p_base := image_pixel_to_screen(base_pivot)
    var p_cur := image_pixel_to_screen(current_pivot)
    var delta := current_pivot - base_pivot

    # Line connecting canonical base -> edited pivot
    if delta != Vector2i.ZERO:
        draw_line(p_base, p_cur, Color(0.05, 0.08, 0.12, 0.85), 4.0)
        draw_line(p_base, p_cur, ACCENT_GOLD, 2.0)

    # Canonical base pivot (gold hollow ring + small cross)
    draw_arc(p_base, 6.5, 0.0, TAU, 24, Color(0.05, 0.08, 0.12, 0.90), 3.6)
    draw_arc(p_base, 6.5, 0.0, TAU, 24, ACCENT_GOLD, 1.8)
    draw_line(p_base + Vector2(-4, 0), p_base + Vector2(4, 0), ACCENT_GOLD, 1.4)
    draw_line(p_base + Vector2(0, -4), p_base + Vector2(0, 4), ACCENT_GOLD, 1.4)

    # Active current pivot handle (mint/cyan target)
    var hcol := Color("a8fff0") if (_dragging_pivot or _hover_pivot) else ACCENT_MINT
    var rad := 9.5 if (_dragging_pivot or _hover_pivot) else 8.0
    draw_circle(p_cur, rad + 1.8, Color(0.05, 0.08, 0.12, 0.92))
    draw_arc(p_cur, rad, 0.0, TAU, 28, hcol, 2.4)
    draw_line(p_cur + Vector2(-13, 0), p_cur + Vector2(-4, 0), hcol, 1.8)
    draw_line(p_cur + Vector2(4, 0), p_cur + Vector2(13, 0), hcol, 1.8)
    draw_line(p_cur + Vector2(0, -13), p_cur + Vector2(0, -4), hcol, 1.8)
    draw_line(p_cur + Vector2(0, 4), p_cur + Vector2(0, 13), hcol, 1.8)
    draw_circle(p_cur, 2.2, hcol)

    # Preview rotation indicator (M1.5-03)
    if preview_angle_active:
        var pa := image_pixel_to_screen(preview_active_pivot)
        var ray_len := 42.0
        var rcol := ACCENT_GOLD if preview_using_base else ACCENT_MINT
        var base_dir := Vector2(0.0, ray_len) # downward reference axis (+Y)
        var rad_a := deg_to_rad(preview_angle_deg)
        var rot_dir := Vector2(-sin(rad_a) * ray_len, cos(rad_a) * ray_len)
        draw_line(pa, pa + base_dir, Color(0.75, 0.82, 0.90, 0.55), 1.5)
        draw_line(pa, pa + rot_dir, Color(0.05, 0.08, 0.12, 0.90), 4.0)
        draw_line(pa, pa + rot_dir, rcol, 2.2)
        if absf(preview_angle_deg) >= 0.5:
            var a0 := PI * 0.5
            var a1 := a0 + rad_a
            draw_arc(pa, 26.0, minf(a0, a1), maxf(a0, a1), 20, rcol, 2.0)

    # Compact coordinate tag next to handle
    var tag_pt := preview_active_pivot if preview_angle_active else current_pivot
    var p_tag_anchor := image_pixel_to_screen(tag_pt)
    var tag := "(%d, %d)" % [tag_pt.x, tag_pt.y]
    if preview_angle_active:
        var src_vi := "Gốc" if preview_using_base else "Chỉnh"
        tag = "%s %s (%d, %d) %+.1f°" % [selected_pivot_label, src_vi, tag_pt.x, tag_pt.y, preview_angle_deg]
    else:
        if delta != Vector2i.ZERO:
            tag = "(%d, %d) Δ%+d,%+d" % [current_pivot.x, current_pivot.y, delta.x, delta.y]
        if not selected_pivot_label.is_empty():
            tag = selected_pivot_label + " " + tag
    var tag_pos := p_tag_anchor + Vector2(14, -10)
    var est_w := maxf(96.0, float(tag.length()) * 7.2 + 12.0)
    if tag_pos.x + est_w > size.x - 8.0:
        tag_pos.x = p_tag_anchor.x - est_w - 14.0
    if tag_pos.y < TOP_HEADER_H + 18.0:
        tag_pos.y = p_tag_anchor.y + 22.0
    var bg_rect := Rect2(tag_pos.x - 4.0, tag_pos.y - 14.0, est_w, 20.0)
    draw_rect(bg_rect, Color(0.06, 0.09, 0.14, 0.88))
    draw_rect(bg_rect, ACCENT_GOLD if (preview_angle_active and preview_using_base) else hcol, false, 1.0)
    draw_string(font, tag_pos, tag, HORIZONTAL_ALIGNMENT_LEFT, est_w - 6.0, 12, Color("eef7ff"))

func _draw() -> void:
    var full := Rect2(Vector2.ZERO, size)
    _draw_checker(full)
    draw_rect(full, BORDER_COLOR, false, 1.0)
    var font := ThemeDB.fallback_font
    var txt_col := TITLE_DARK if dark_bg else TITLE_LIGHT

    if left_tex == null:
        if not empty_message.is_empty():
            var box_w := minf(size.x - 48.0, 560.0)
            var box_h := 162.0
            var box := Rect2((size.x - box_w) * 0.5, (size.y - box_h) * 0.5, box_w, box_h)
            draw_rect(box, Color(0.08, 0.11, 0.16, 0.92) if dark_bg else Color(1, 1, 1, 0.94))
            draw_rect(box, ACCENT_GOLD, false, 2.0)
            draw_multiline_string(
                font,
                box.position + Vector2(20, 34),
                empty_message,
                HORIZONTAL_ALIGNMENT_CENTER,
                box_w - 40.0,
                15,
                -1,
                txt_col
            )
        return

    var tex_sz := Vector2(left_tex.get_size()) * zoom
    if not side_by_side:
        var dst := get_single_image_rect()
        draw_texture_rect(left_tex, dst, false)
        if show_analysis_overlay and analysis_overlay_tex != null:
            draw_texture_rect(analysis_overlay_tex, dst, false)
            if selected_analysis_bbox.size.x > 0 and selected_analysis_bbox.size.y > 0:
                var sb := selected_analysis_bbox
                var s_pos := dst.position + Vector2(float(sb.position.x), float(sb.position.y)) * zoom
                var s_sz := Vector2(float(sb.size.x), float(sb.size.y)) * zoom
                var s_rect := Rect2(s_pos - Vector2(2.0, 2.0), s_sz + Vector2(4.0, 4.0))
                draw_rect(s_rect, Color(0.05, 0.08, 0.12, 0.92), false, 4.0)
                draw_rect(s_rect, Color("ffffff"), false, 2.0)
                if not selected_analysis_label.is_empty():
                    var lpos := Vector2(s_rect.position.x, maxf(TOP_HEADER_H + 16.0, s_rect.position.y - 6.0))
                    var lw := maxf(80.0, float(selected_analysis_label.length()) * 7.0 + 12.0)
                    draw_rect(Rect2(lpos.x - 2.0, lpos.y - 13.0, lw, 18.0), Color(0.05, 0.08, 0.12, 0.92))
                    draw_rect(Rect2(lpos.x - 2.0, lpos.y - 13.0, lw, 18.0), Color("ffffff"), false, 1.0)
                    draw_string(font, Vector2(lpos.x + 3.0, lpos.y), selected_analysis_label, HORIZONTAL_ALIGNMENT_LEFT, lw - 6.0, 11, Color("ffffff"))
        if show_overlays:
            if outline_tex != null:
                draw_texture_rect(outline_tex, dst, false)
            _draw_pivot_overlays(font)
        if paint_mode_enabled and last_hover_in_bounds and not _panning_mid_right and not _lmb_panning:
            var c_pos := image_pixel_to_screen(last_hover_pixel)
            var r_scr := maxf(3.0, float(paint_brush_radius) * zoom)
            var ring_col := Color("ffffff")
            if paint_tool_id == "brush":
                ring_col = Color(paint_brush_color.r, paint_brush_color.g, paint_brush_color.b, 0.95)
            elif paint_tool_id == "eraser":
                ring_col = Color("ff8fa3")
            elif paint_tool_id == "mask_hide":
                ring_col = Color("ffc76b")
            elif paint_tool_id == "mask_reveal":
                ring_col = ACCENT_MINT
            else:
                ring_col = Color("4cc9f0")
                r_scr = 7.0
            draw_arc(c_pos, r_scr + 1.0, 0.0, TAU, 28, Color(0.05, 0.08, 0.12, 0.85), 2.5)
            draw_arc(c_pos, r_scr, 0.0, TAU, 28, ring_col, 1.5)
        if not left_title.is_empty():
            draw_rect(Rect2(0, 0, size.x, TOP_HEADER_H), Color(0.07, 0.10, 0.15, 0.86) if dark_bg else Color(0.95, 0.97, 0.99, 0.90))
            draw_string(font, Vector2(14, 21), left_title, HORIZONTAL_ALIGNMENT_LEFT, size.x - 28.0, 13, ACCENT_MINT if dark_bg else Color("0f766e"))
    else:
        var half_w := (size.x - 8.0) * 0.5
        var header_bg := Color(0.07, 0.10, 0.15, 0.84) if dark_bg else Color(0.95, 0.97, 0.99, 0.90)
        for i in range(2):
            var px := 0.0 if i == 0 else (half_w + 8.0)
            var slot := Rect2(px, 0.0, half_w, size.y)
            draw_rect(Rect2(px, 0.0, half_w, TOP_HEADER_H), header_bg)
            var title := left_title if i == 0 else right_title
            var tcol := (ACCENT_GOLD if i == 0 else ACCENT_MINT) if dark_bg else (Color("9a5800") if i == 0 else Color("0f766e"))
            draw_string(font, Vector2(px + 10.0, 21.0), title, HORIZONTAL_ALIGNMENT_CENTER, half_w - 20.0, 13, tcol)
            var tex := left_tex if i == 0 else right_tex
            if tex != null:
                var c := Vector2(px + half_w * 0.5, TOP_HEADER_H + (size.y - TOP_HEADER_H) * 0.5) + pan
                var dst := Rect2(c - tex_sz * 0.5, tex_sz)
                draw_texture_rect(tex, dst, false)
            draw_rect(slot, BORDER_COLOR, false, 1.0)
