extends Control

const AssetTypes := preload("res://studio/asset_types.gd")
const CharLoader := preload("res://studio/character_loader.gd")
const CanvasScript := preload("res://studio/studio_canvas.gd")
const PivotWorkspace := preload("res://studio/pivot_workspace.gd")
const PivotPreview := preload("res://studio/pivot_preview.gd")
const FourViewsWorkspace := preload("res://studio/four_views_workspace.gd")
const GapAnalyzer := preload("res://studio/rotation_gap_analyzer.gd")
const LayerPaintWorkspace := preload("res://studio/layer_paint_workspace.gd")

const COL_BG := Color("0f1520")
const COL_PANEL := Color("151e2c")
const COL_BAR := Color("121a27")
const COL_CARD := Color("1b2738")
const COL_BORDER := Color("2e4058")
const COL_TEXT := Color("e6eef8")
const COL_MUTED := Color("9bb0c9")
const COL_MINT := Color("56e3be")
const COL_GOLD := Color("ffc76b")
const COL_ERROR_BG := Color("3b1a22")
const COL_ERROR_BORDER := Color("e05268")

# Paths
var repo_root: String = ""
var default_m1_dir: String = ""
var default_m1_04_dir: String = ""
var default_m1_05_json: String = ""
var default_projects_dir: String = ""
var default_four_views_dir: String = ""
var default_gap_export_dir: String = ""
var default_paint_dir: String = ""
var m1_dir: String = ""
var m1_04_dir: String = ""
var m1_05_json: String = ""
var projects_dir: String = ""
var four_views_dir: String = ""
var gap_export_dir: String = ""
var paint_dir: String = ""

# Runtime state
var current_asset_type: String = "character"
var current_sample_id: String = "front"
var current_mode: String = "static" # "static" | "pivot_test" | "motion" | "four_views"
var static_view_mode: String = "composed" # "composed" | "compare_orig"
var motion_compare_mode: String = "pair" # "pair" | "rigid" | "soft"

var static_data: Dictionary = {}
var visible_map: Dictionary = {}
var solo_layer_id: String = ""
var selected_layer_id: String = ""
var pivot_ws := PivotWorkspace.new()
var pivot_preview := PivotPreview.new()
var four_views_ws := FourViewsWorkspace.new()
var paint_ws := LayerPaintWorkspace.new()
var paint_tool_id: String = "brush" # "brush" | "eyedropper" | "eraser" | "mask_hide" | "mask_reveal"
var paint_brush_color: Color = Color("2f6b6bff")
var paint_brush_radius: int = 8
var paint_brush_opacity: float = 1.0
var paint_view_mode: String = "edited" # "edited" | "compare_orig" | "compare_ref"
var paint_show_hint: bool = true
var paint_hint_overlay_img: Image = null
var paint_hint_rotating_layer: String = ""
var paint_hint_angle_deg: float = 0.0
var paint_hint_pivot: Vector2i = Vector2i.ZERO
var paint_hint_use_base: bool = false
var pt_use_paint_edits: bool = true
var fv_selected_slot_id: String = "front"
var fv_view_mode: String = "grid" # "grid" | "slot" | "compare_origin"
var _fv_pending_file_action: String = "" # "origin" | "slot:<id>" | "sheet_2x2" | "open_bundle" | "export_txt"
var _fv_pending_relink_bundle_path: String = ""
var _fv_sheet_split_res: Dictionary = {}
var pt_angle_deg: float = 0.0
var pt_is_playing: bool = false
var pt_play_phase: float = 0.0
var pt_use_base_pivot: bool = false
var pt_layer_stack: Dictionary = {}
var pt_last_render: Dictionary = {}
var pt_gap_overlay_enabled: bool = true
var pt_last_gap: Dictionary = {}
var pt_selected_region_id: String = ""
var pt_compare_summary_text: String = ""
var pt_last_gap_export_path: String = ""
var outline_tex_cache: Dictionary = {}
var show_overlays: bool = true
var last_pick_info: Dictionary = {}
var last_hover_text: String = "—"
var _is_automated_cli: bool = false
var _intercept_quit_for_test: bool = false
var _test_quit_requested: bool = false
var last_saved_batch: Array[Dictionary] = []
var _pending_unsaved_action: String = ""
var _pending_unsaved_payload: String = ""

var motion_catalog: Dictionary = {}
var current_subject_id: String = ""
var current_preset_idx: int = 0
var current_frame_idx: int = 0
var motion_frame_cache: Dictionary = {}
var is_playing: bool = false
var _play_accum: float = 0.0

var m1_05_data: Dictionary = {}
var last_open_ms: float = 0.0
var last_switch_ms: float = 0.0
var has_active_error: bool = false
var active_error_path: String = ""
var active_error_msg: String = ""

# UI references
var asset_buttons: Dictionary = {}
var sample_option := OptionButton.new()
var mode_static_btn := Button.new()
var mode_pivot_test_btn := Button.new()
var mode_paint_btn := Button.new()
var mode_motion_btn := Button.new()
var mode_four_views_btn := Button.new()
var save_project_btn := Button.new()
var open_project_btn := Button.new()
var source_label := Label.new()

var error_panel := PanelContainer.new()
var error_label := Label.new()
var error_reset_btn := Button.new()
var error_relink_open_btn := Button.new()

var left_title := Label.new()
var left_scope_label := Label.new()
var left_actions_box := HBoxContainer.new()
var restore_layers_btn := Button.new()
var clear_solo_btn := Button.new()
var left_list_box := VBoxContainer.new()
var layer_checkboxes: Dictionary = {}
var layer_solo_buttons: Dictionary = {}
var layer_select_buttons: Dictionary = {}

var mode_badge_label := Label.new()
var vp_fit_btn := Button.new()
var vp_zoom_out_btn := Button.new()
var vp_zoom_100_btn := Button.new()
var vp_zoom_in_btn := Button.new()
var vp_zoom_label := Label.new()
var vp_bg_btn := CheckButton.new()
var vp_overlay_btn := CheckButton.new()
var pt_gap_toggle_btn := CheckButton.new()
var vp_compare_orig_btn := CheckButton.new()
var paint_view_option := OptionButton.new()
var paint_hint_btn := CheckButton.new()
var fv_view_option := OptionButton.new()
var canvas: CanvasScript = null

var transport_panel := PanelContainer.new()
var play_btn := Button.new()
var pause_btn := Button.new()
var reset_frame_btn := Button.new()
var frame_slider := HSlider.new()
var frame_info_label := Label.new()
var compare_option := OptionButton.new()

var pivot_test_panel := PanelContainer.new()
var pt_play_btn := Button.new()
var pt_pause_btn := Button.new()
var pt_zero_btn := Button.new()
var pt_angle_spin := SpinBox.new()
var pt_pivot_src_option := OptionButton.new()
var pt_status_label := Label.new()
var pt_angle_slider := HSlider.new()

var fv_slot_panel := PanelContainer.new()
var fv_slot_info_label := Label.new()
var fv_reviewed_cb := CheckBox.new()
var fv_replace_btn := Button.new()
var fv_unlink_btn := Button.new()
var fv_relink_btn := Button.new()

var paint_bar_panel := PanelContainer.new()
var paint_bar_label := Label.new()
var paint_back_to_rotate_btn := Button.new()

var right_detail_card: PanelContainer = null
var right_detail_label := Label.new()
var pivot_card: PanelContainer = null
var pivot_title_label: Label = null
var pivot_info_label := Label.new()
var pivot_x_spin := SpinBox.new()
var pivot_y_spin := SpinBox.new()
var undo_btn := Button.new()
var redo_btn := Button.new()
var reset_pivot_btn := Button.new()
var reset_all_pivots_btn := Button.new()
var fv_prompt_card: PanelContainer = null
var fv_prompt_mode_option := OptionButton.new()
var fv_regen_btn := Button.new()
var fv_traits_edit := TextEdit.new()
var fv_prompt_edit := TextEdit.new()
var fv_notes_edit := TextEdit.new()
var fv_diag_card: PanelContainer = null
var fv_diag_label := Label.new()
var gap_card: PanelContainer = null
var gap_summary_label := Label.new()
var pt_apply_paint_cb := CheckBox.new()
var gap_compare_btn := Button.new()
var gap_compare_paint_btn := Button.new()
var gap_open_paint_btn := Button.new()
var gap_export_btn := Button.new()
var gap_region_detail_label := Label.new()
var gap_regions_box := VBoxContainer.new()
var paint_card: PanelContainer = null
var paint_info_label := Label.new()
var paint_tool_buttons: Dictionary = {}
var paint_color_btn := ColorPickerButton.new()
var paint_color_label := Label.new()
var paint_radius_spin := SpinBox.new()
var paint_opacity_spin := SpinBox.new()
var paint_undo_btn := Button.new()
var paint_redo_btn := Button.new()
var paint_reset_layer_btn := Button.new()
var paint_open_dialog := FileDialog.new()
var right_scope_card: PanelContainer = null
var right_scope_label := Label.new()
var right_m105_card: PanelContainer = null
var right_m105_title_label: Label = null
var right_m105_label := Label.new()
var reset_m105_btn := Button.new()
var status_bar_label := Label.new()
var open_file_dialog := FileDialog.new()
var fv_file_dialog := FileDialog.new()
var fv_export_dialog := FileDialog.new()
var fv_sheet_dialog := ConfirmationDialog.new()
var fv_sheet_margin_spin := SpinBox.new()
var fv_sheet_previews: Array[TextureRect] = []
var fv_sheet_map_options: Array[OptionButton] = []
var fv_sheet_err_label := Label.new()
var unsaved_dialog := ConfirmationDialog.new()
var unsaved_discard_btn: Button = null

var _suppress_ui_signals: bool = false

func _make_style(bg: Color, border: Color = COL_BORDER, bw: int = 1, radius: int = 4, pad_h: int = 8, pad_v: int = 6) -> StyleBoxFlat:
    var sb := StyleBoxFlat.new()
    sb.bg_color = bg
    sb.border_color = border
    sb.set_border_width_all(bw)
    sb.set_corner_radius_all(radius)
    sb.content_margin_left = pad_h
    sb.content_margin_right = pad_h
    sb.content_margin_top = pad_v
    sb.content_margin_bottom = pad_v
    return sb

func _style_button(btn: Button, accent: bool = false) -> void:
    btn.focus_mode = Control.FOCUS_NONE
    var bg := Color("1f3548") if accent else Color("1d293b")
    var hover := Color("284863") if accent else Color("273850")
    var pressed := Color("185449") if accent else Color("20475c")
    var dis := Color("161d28")
    btn.add_theme_stylebox_override("normal", _make_style(bg, COL_MINT if accent else COL_BORDER, 1, 4, 9, 5))
    btn.add_theme_stylebox_override("hover", _make_style(hover, COL_MINT, 1, 4, 9, 5))
    btn.add_theme_stylebox_override("pressed", _make_style(pressed, COL_MINT, 1, 4, 9, 5))
    btn.add_theme_stylebox_override("disabled", _make_style(dis, Color("253040"), 1, 4, 9, 5))
    btn.add_theme_color_override("font_color", COL_TEXT)
    btn.add_theme_color_override("font_pressed_color", COL_MINT)
    btn.add_theme_color_override("font_disabled_color", Color("5f7188"))
    btn.add_theme_font_size_override("font_size", 13)

func _build_ui() -> void:
    RenderingServer.set_default_clear_color(COL_BG)

    var root_bg := ColorRect.new()
    root_bg.color = COL_BG
    root_bg.set_anchors_preset(Control.PRESET_FULL_RECT)
    add_child(root_bg)

    var main_vbox := VBoxContainer.new()
    main_vbox.set_anchors_preset(Control.PRESET_FULL_RECT)
    main_vbox.add_theme_constant_override("separation", 4)
    add_child(main_vbox)

    # --- TOP BAR (2 crisp compact rows so nothing clips at 1280x720 or 1920x1080) ---
    var top_panel := PanelContainer.new()
    top_panel.add_theme_stylebox_override("panel", _make_style(COL_BAR, COL_BORDER, 1, 0, 10, 6))
    main_vbox.add_child(top_panel)

    var top_vbox := VBoxContainer.new()
    top_vbox.add_theme_constant_override("separation", 5)
    top_panel.add_child(top_vbox)

    # Row 1: Brand + 4 Asset Type buttons
    var row1 := HBoxContainer.new()
    row1.add_theme_constant_override("separation", 8)
    top_vbox.add_child(row1)

    var brand := Label.new()
    brand.text = "2.5D CHARACTER STUDIO  ·  M1.5-06"
    brand.add_theme_color_override("font_color", COL_MINT)
    brand.add_theme_font_size_override("font_size", 15)
    row1.add_child(brand)

    var sep1 := VSeparator.new()
    row1.add_child(sep1)

    var type_lbl := Label.new()
    type_lbl.text = "Loại tài sản:"
    type_lbl.add_theme_color_override("font_color", COL_MUTED)
    type_lbl.add_theme_font_size_override("font_size", 13)
    row1.add_child(type_lbl)

    for item: Dictionary in AssetTypes.get_catalog():
        var tid := String(item.id)
        var btn := Button.new()
        btn.toggle_mode = true
        btn.text = "%s (%s)" % [String(item.title), String(item.subtitle)] if item.supported else "%s · Chưa hỗ trợ" % String(item.title)
        btn.tooltip_text = "%s — %s\n%s" % [String(item.title), String(item.subtitle), String(item.note)]
        _style_button(btn, bool(item.supported))
        btn.pressed.connect(func(): select_asset_type(tid))
        row1.add_child(btn)
        asset_buttons[tid] = btn

    # Row 2: Sample selector + Mode selector + Source display
    var row2 := HBoxContainer.new()
    row2.add_theme_constant_override("separation", 8)
    top_vbox.add_child(row2)

    var sample_lbl := Label.new()
    sample_lbl.text = "Mẫu:"
    sample_lbl.add_theme_color_override("font_color", COL_MUTED)
    sample_lbl.add_theme_font_size_override("font_size", 13)
    row2.add_child(sample_lbl)

    sample_option.custom_minimum_size = Vector2(150, 28)
    sample_option.add_item("Front · 18 lớp đầy đủ", 0)
    sample_option.add_item("Crossed · Phạm vi tà sau", 1)
    sample_option.add_theme_font_size_override("font_size", 13)
    sample_option.item_selected.connect(func(idx: int):
        if _suppress_ui_signals:
            return
        var target_sid := "front" if idx == 0 else "crossed"
        if target_sid == current_sample_id:
            return
        _request_switch_sample_ui(target_sid)
    )
    row2.add_child(sample_option)

    var sep2 := VSeparator.new()
    row2.add_child(sep2)

    var mode_lbl := Label.new()
    mode_lbl.text = "Chế độ:"
    mode_lbl.add_theme_color_override("font_color", COL_MUTED)
    mode_lbl.add_theme_font_size_override("font_size", 13)
    row2.add_child(mode_lbl)

    mode_static_btn.toggle_mode = true
    mode_static_btn.text = "Lớp tĩnh"
    mode_static_btn.tooltip_text = "Xem lớp tĩnh M1 và chỉnh điểm xoay thử"
    _style_button(mode_static_btn, true)
    mode_static_btn.pressed.connect(func(): select_mode("static"))
    row2.add_child(mode_static_btn)

    mode_pivot_test_btn.toggle_mode = true
    mode_pivot_test_btn.text = "Thử xoay"
    mode_pivot_test_btn.tooltip_text = "Thử điểm xoay trực tiếp (quay cứng 1 lớp)"
    _style_button(mode_pivot_test_btn, false)
    mode_pivot_test_btn.pressed.connect(func(): select_mode("pivot_test"))
    row2.add_child(mode_pivot_test_btn)

    mode_paint_btn.toggle_mode = true
    mode_paint_btn.text = "Vẽ lớp"
    mode_paint_btn.tooltip_text = "Vẽ bổ sung RGBA và chỉnh mask không phá hủy từng lớp ở hệ tọa độ chuẩn 0°"
    _style_button(mode_paint_btn, false)
    mode_paint_btn.pressed.connect(func(): select_mode("paint"))
    row2.add_child(mode_paint_btn)

    mode_motion_btn.toggle_mode = true
    mode_motion_btn.text = "M1-04"
    mode_motion_btn.tooltip_text = "Phát khung chuyển động đã dựng M1-04 (bản chuẩn)"
    _style_button(mode_motion_btn, false)
    mode_motion_btn.pressed.connect(func(): select_mode("motion"))
    row2.add_child(mode_motion_btn)

    mode_four_views_btn.toggle_mode = true
    mode_four_views_btn.text = "4 góc nhìn"
    mode_four_views_btn.tooltip_text = "Tạo prompt ngoại tuyến và quản lý bộ ảnh tham chiếu bốn góc nhìn cấp 1"
    _style_button(mode_four_views_btn, false)
    mode_four_views_btn.pressed.connect(func(): select_mode("four_views"))
    row2.add_child(mode_four_views_btn)

    var sep_proj := VSeparator.new()
    row2.add_child(sep_proj)

    save_project_btn.text = "Lưu bản mới"
    _style_button(save_project_btn, true)
    save_project_btn.pressed.connect(func():
        if current_mode == "four_views":
            save_current_four_views()
        elif current_mode == "paint":
            save_current_paint()
        else:
            save_current_workspace()
    )
    row2.add_child(save_project_btn)

    open_project_btn.text = "Mở bản đã lưu"
    _style_button(open_project_btn)
    open_project_btn.pressed.connect(func():
        if current_mode == "four_views":
            _request_open_four_views_ui()
        elif current_mode == "paint":
            _request_open_paint_ui()
        else:
            _request_open_project_ui()
    )
    row2.add_child(open_project_btn)

    var preview_button := Button.new()
    preview_button.text = "M2 · Preview"
    preview_button.tooltip_text = "So sánh lớp phục dựng trên 48 tư thế front (M2-03G)"
    _style_button(preview_button, true)
    preview_button.pressed.connect(_open_surface_preview)
    row2.add_child(preview_button)

    var sep3 := VSeparator.new()
    row2.add_child(sep3)

    source_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    source_label.clip_text = true
    source_label.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
    source_label.add_theme_color_override("font_color", COL_MUTED)
    source_label.add_theme_font_size_override("font_size", 12)
    row2.add_child(source_label)

    # --- ERROR BANNER (hidden unless missing/corrupt data) ---
    error_panel.visible = false
    error_panel.add_theme_stylebox_override("panel", _make_style(COL_ERROR_BG, COL_ERROR_BORDER, 2, 4, 12, 8))
    main_vbox.add_child(error_panel)
    var err_hbox := HBoxContainer.new()
    err_hbox.add_theme_constant_override("separation", 10)
    error_panel.add_child(err_hbox)
    error_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    error_label.custom_minimum_size = Vector2(10, 0)
    error_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    error_label.add_theme_color_override("font_color", Color("ffd7de"))
    error_label.add_theme_font_size_override("font_size", 13)
    err_hbox.add_child(error_label)
    error_reset_btn.text = "Trở về dữ liệu chuẩn"
    error_reset_btn.visible = false
    _style_button(error_reset_btn, true)
    error_reset_btn.pressed.connect(reset_all_sources_to_default)
    err_hbox.add_child(error_reset_btn)

    error_relink_open_btn.text = "Mở & liên kết lại ô thiếu"
    error_relink_open_btn.visible = false
    _style_button(error_relink_open_btn, true)
    error_relink_open_btn.pressed.connect(func():
        if not _fv_pending_relink_bundle_path.is_empty():
            open_four_views_file(_fv_pending_relink_bundle_path, true)
    )
    err_hbox.add_child(error_relink_open_btn)

    # --- MAIN 3-COLUMN WORKSPACE ---
    var body_hbox := HBoxContainer.new()
    body_hbox.size_flags_vertical = Control.SIZE_EXPAND_FILL
    body_hbox.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    body_hbox.add_theme_constant_override("separation", 6)
    main_vbox.add_child(body_hbox)

    # LEFT PANEL (252px)
    var left_panel := PanelContainer.new()
    left_panel.custom_minimum_size = Vector2(252, 0)
    left_panel.size_flags_vertical = Control.SIZE_EXPAND_FILL
    left_panel.add_theme_stylebox_override("panel", _make_style(COL_PANEL, COL_BORDER, 1, 4, 8, 8))
    body_hbox.add_child(left_panel)

    var left_vbox := VBoxContainer.new()
    left_vbox.size_flags_vertical = Control.SIZE_EXPAND_FILL
    left_vbox.add_theme_constant_override("separation", 6)
    left_panel.add_child(left_vbox)

    left_title.text = "Cây lớp (trên → dưới)"
    left_title.add_theme_color_override("font_color", COL_MINT)
    left_title.add_theme_font_size_override("font_size", 14)
    left_vbox.add_child(left_title)

    left_scope_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    left_scope_label.add_theme_color_override("font_color", COL_GOLD)
    left_scope_label.add_theme_font_size_override("font_size", 12)
    left_vbox.add_child(left_scope_label)

    left_actions_box.add_theme_constant_override("separation", 6)
    restore_layers_btn.text = "Khôi phục hết"
    restore_layers_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _style_button(restore_layers_btn)
    restore_layers_btn.pressed.connect(restore_all_layers)
    left_actions_box.add_child(restore_layers_btn)

    clear_solo_btn.text = "Bỏ xem riêng"
    clear_solo_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _style_button(clear_solo_btn)
    clear_solo_btn.pressed.connect(func(): set_solo_layer(""))
    left_actions_box.add_child(clear_solo_btn)
    left_vbox.add_child(left_actions_box)

    var left_scroll := ScrollContainer.new()
    left_scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    left_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
    left_vbox.add_child(left_scroll)

    left_list_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    left_list_box.add_theme_constant_override("separation", 4)
    left_scroll.add_child(left_list_box)

    # CENTER VIEWPORT COLUMN
    var center_vbox := VBoxContainer.new()
    center_vbox.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    center_vbox.size_flags_vertical = Control.SIZE_EXPAND_FILL
    center_vbox.add_theme_constant_override("separation", 5)
    body_hbox.add_child(center_vbox)

    # Viewport Toolbar
    var vp_bar := PanelContainer.new()
    vp_bar.add_theme_stylebox_override("panel", _make_style(COL_BAR, COL_BORDER, 1, 4, 8, 5))
    center_vbox.add_child(vp_bar)

    var vp_hbox := HBoxContainer.new()
    vp_hbox.add_theme_constant_override("separation", 6)
    vp_bar.add_child(vp_hbox)

    mode_badge_label.text = "LỚP TĨNH"
    mode_badge_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    mode_badge_label.clip_text = true
    mode_badge_label.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
    mode_badge_label.add_theme_color_override("font_color", COL_MINT)
    mode_badge_label.add_theme_font_size_override("font_size", 12)
    vp_hbox.add_child(mode_badge_label)

    vp_fit_btn.text = "Vừa khung"
    _style_button(vp_fit_btn)
    vp_fit_btn.pressed.connect(func(): canvas.fit_to_view())
    vp_hbox.add_child(vp_fit_btn)

    vp_zoom_out_btn.text = "−"
    _style_button(vp_zoom_out_btn)
    vp_zoom_out_btn.pressed.connect(func(): canvas.set_zoom_level(canvas.zoom / 1.2))
    vp_hbox.add_child(vp_zoom_out_btn)

    vp_zoom_100_btn.text = "100%"
    _style_button(vp_zoom_100_btn)
    vp_zoom_100_btn.pressed.connect(func(): canvas.set_zoom_level(1.0))
    vp_hbox.add_child(vp_zoom_100_btn)

    vp_zoom_in_btn.text = "+"
    _style_button(vp_zoom_in_btn)
    vp_zoom_in_btn.pressed.connect(func(): canvas.set_zoom_level(canvas.zoom * 1.2))
    vp_hbox.add_child(vp_zoom_in_btn)

    vp_zoom_label.text = "100%"
    vp_zoom_label.custom_minimum_size = Vector2(44, 0)
    vp_zoom_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
    vp_zoom_label.add_theme_color_override("font_color", COL_MUTED)
    vp_zoom_label.add_theme_font_size_override("font_size", 12)
    vp_hbox.add_child(vp_zoom_label)

    vp_bg_btn.text = "Nền sáng"
    vp_bg_btn.button_pressed = false
    vp_bg_btn.add_theme_font_size_override("font_size", 12)
    vp_bg_btn.toggled.connect(func(on: bool): canvas.set_dark_background(not on))
    vp_hbox.add_child(vp_bg_btn)

    vp_overlay_btn.text = "Lớp phủ"
    vp_overlay_btn.button_pressed = true
    vp_overlay_btn.tooltip_text = "Hiện / tắt đường biên lớp chọn và điểm xoay thử"
    vp_overlay_btn.add_theme_font_size_override("font_size", 12)
    vp_overlay_btn.toggled.connect(func(on: bool):
        if _suppress_ui_signals:
            return
        show_overlays = on
        _refresh_canvas_overlays()
    )
    vp_hbox.add_child(vp_overlay_btn)

    pt_gap_toggle_btn.text = "Phân tích hở"
    pt_gap_toggle_btn.button_pressed = true
    pt_gap_toggle_btn.visible = false
    pt_gap_toggle_btn.tooltip_text = "Bật / tắt lớp phủ phân tích vùng nghi thiếu ở chỗ nối khi xoay lớp (tắt để xem nguyên ảnh M1.5-03)"
    pt_gap_toggle_btn.add_theme_font_size_override("font_size", 12)
    pt_gap_toggle_btn.toggled.connect(func(on: bool):
        if _suppress_ui_signals:
            return
        set_pivot_test_gap_overlay_enabled(on)
    )
    vp_hbox.add_child(pt_gap_toggle_btn)

    vp_compare_orig_btn.text = "Gốc ↔ Ghép"
    vp_compare_orig_btn.button_pressed = false
    vp_compare_orig_btn.add_theme_font_size_override("font_size", 12)
    vp_compare_orig_btn.toggled.connect(func(on: bool):
        if _suppress_ui_signals:
            return
        static_view_mode = "compare_orig" if on else "composed"
        _refresh_viewport(false)
    )
    vp_hbox.add_child(vp_compare_orig_btn)

    paint_view_option.visible = false
    paint_view_option.custom_minimum_size = Vector2(128, 26)
    paint_view_option.add_item("Bản chỉnh (0°)", 0)
    paint_view_option.add_item("Gốc ↔ Chỉnh", 1)
    paint_view_option.add_item("4 góc ↔ Chỉnh", 2)
    paint_view_option.add_theme_font_size_override("font_size", 12)
    paint_view_option.item_selected.connect(func(idx: int):
        if _suppress_ui_signals:
            return
        paint_view_mode = ["edited", "compare_orig", "compare_ref"][idx]
        _refresh_viewport(false)
        _refresh_paint_card()
    )
    vp_hbox.add_child(paint_view_option)

    paint_hint_btn.text = "Vùng gợi ý"
    paint_hint_btn.button_pressed = true
    paint_hint_btn.visible = false
    paint_hint_btn.tooltip_text = "Bật / tắt lớp phủ vùng gợi ý từ Phân tích hở (chỉ xem, không bị chép màu vào ảnh)"
    paint_hint_btn.add_theme_font_size_override("font_size", 12)
    paint_hint_btn.toggled.connect(func(on: bool):
        if _suppress_ui_signals:
            return
        paint_show_hint = on
        _refresh_paint_canvas_overlay()
    )
    vp_hbox.add_child(paint_hint_btn)

    fv_view_option.visible = false
    fv_view_option.custom_minimum_size = Vector2(126, 26)
    fv_view_option.add_item("Lưới 2×2", 0)
    fv_view_option.add_item("Xem ô chọn", 1)
    fv_view_option.add_item("Gốc ↔ Ô chọn", 2)
    fv_view_option.add_theme_font_size_override("font_size", 12)
    fv_view_option.item_selected.connect(func(idx: int):
        if _suppress_ui_signals:
            return
        fv_view_mode = ["grid", "slot", "compare_origin"][idx]
        _refresh_viewport(true)
    )
    vp_hbox.add_child(fv_view_option)

    # Interactive Canvas
    canvas = CanvasScript.new()
    canvas.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    canvas.size_flags_vertical = Control.SIZE_EXPAND_FILL
    canvas.zoom_changed.connect(func(z: float): vp_zoom_label.text = "%d%%" % int(round(z * 100.0)))
    canvas.image_clicked.connect(_on_canvas_image_clicked)
    canvas.hover_pixel_changed.connect(_on_canvas_hover_pixel_changed)
    canvas.pivot_drag_started.connect(_on_canvas_pivot_drag_started)
    canvas.pivot_drag_moved.connect(_on_canvas_pivot_drag_moved)
    canvas.pivot_drag_ended.connect(_on_canvas_pivot_drag_ended)
    canvas.paint_stroke_started.connect(_on_canvas_paint_stroke_started)
    canvas.paint_stroke_moved.connect(_on_canvas_paint_stroke_moved)
    canvas.paint_stroke_ended.connect(_on_canvas_paint_stroke_ended)
    canvas.paint_stroke_canceled.connect(_on_canvas_paint_stroke_canceled)
    canvas.eyedropper_picked.connect(_on_canvas_eyedropper_picked)
    center_vbox.add_child(canvas)

    # Bottom Transport Panel (Motion Mode)
    transport_panel.visible = false
    transport_panel.add_theme_stylebox_override("panel", _make_style(COL_BAR, COL_BORDER, 1, 4, 10, 6))
    center_vbox.add_child(transport_panel)

    var tr_vbox := VBoxContainer.new()
    tr_vbox.add_theme_constant_override("separation", 5)
    transport_panel.add_child(tr_vbox)

    var tr_row1 := HBoxContainer.new()
    tr_row1.add_theme_constant_override("separation", 6)
    tr_vbox.add_child(tr_row1)

    play_btn.text = "Phát"
    _style_button(play_btn, true)
    play_btn.pressed.connect(func(): set_playing(true))
    tr_row1.add_child(play_btn)

    pause_btn.text = "Dừng"
    _style_button(pause_btn)
    pause_btn.pressed.connect(func(): set_playing(false))
    tr_row1.add_child(pause_btn)

    reset_frame_btn.text = "Về gốc"
    _style_button(reset_frame_btn)
    reset_frame_btn.pressed.connect(reset_motion_to_neutral)
    tr_row1.add_child(reset_frame_btn)

    var cmp_lbl := Label.new()
    cmp_lbl.text = "So sánh:"
    cmp_lbl.add_theme_color_override("font_color", COL_MUTED)
    cmp_lbl.add_theme_font_size_override("font_size", 12)
    tr_row1.add_child(cmp_lbl)

    compare_option.custom_minimum_size = Vector2(138, 26)
    compare_option.add_item("Cứng ↔ Mềm", 0)
    compare_option.add_item("Chỉ Cứng", 1)
    compare_option.add_item("Chỉ Mềm", 2)
    compare_option.add_theme_font_size_override("font_size", 12)
    compare_option.item_selected.connect(func(idx: int):
        if _suppress_ui_signals:
            return
        motion_compare_mode = ["pair", "rigid", "soft"][idx]
        _refresh_viewport(false)
        _refresh_right_panel()
    )
    tr_row1.add_child(compare_option)

    frame_info_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    frame_info_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
    frame_info_label.add_theme_color_override("font_color", COL_GOLD)
    frame_info_label.add_theme_font_size_override("font_size", 13)
    tr_row1.add_child(frame_info_label)

    frame_slider.min_value = 0
    frame_slider.max_value = 12
    frame_slider.step = 1
    frame_slider.value = 0
    frame_slider.drag_started.connect(func(): set_playing(false))
    frame_slider.value_changed.connect(func(v: float):
        if _suppress_ui_signals:
            return
        set_motion_frame(int(v))
    )
    tr_vbox.add_child(frame_slider)

    # Bottom Pivot Preview Panel (M1.5-03 "pivot_test" mode)
    pivot_test_panel.visible = false
    pivot_test_panel.add_theme_stylebox_override("panel", _make_style(COL_BAR, COL_GOLD, 1, 4, 10, 6))
    center_vbox.add_child(pivot_test_panel)

    var pt_vbox := VBoxContainer.new()
    pt_vbox.add_theme_constant_override("separation", 5)
    pivot_test_panel.add_child(pt_vbox)

    var pt_row1 := HBoxContainer.new()
    pt_row1.add_theme_constant_override("separation", 6)
    pt_vbox.add_child(pt_row1)

    pt_play_btn.text = "Phát thử"
    _style_button(pt_play_btn, true)
    pt_play_btn.pressed.connect(func(): set_pivot_test_playing(true))
    pt_row1.add_child(pt_play_btn)

    pt_pause_btn.text = "Dừng"
    _style_button(pt_pause_btn)
    pt_pause_btn.pressed.connect(func(): set_pivot_test_playing(false))
    pt_row1.add_child(pt_pause_btn)

    pt_zero_btn.text = "Về 0°"
    _style_button(pt_zero_btn)
    pt_zero_btn.pressed.connect(reset_pivot_test_angle)
    pt_row1.add_child(pt_zero_btn)

    var ang_lbl := Label.new()
    ang_lbl.text = "Góc (°):"
    ang_lbl.add_theme_color_override("font_color", COL_MUTED)
    ang_lbl.add_theme_font_size_override("font_size", 12)
    pt_row1.add_child(ang_lbl)

    pt_angle_spin.min_value = -60.0
    pt_angle_spin.max_value = 60.0
    pt_angle_spin.step = 0.5
    pt_angle_spin.value = 0.0
    pt_angle_spin.custom_minimum_size = Vector2(74, 26)
    pt_angle_spin.value_changed.connect(func(v: float):
        if _suppress_ui_signals:
            return
        pt_is_playing = false
        set_pivot_test_angle(v)
    )
    pt_row1.add_child(pt_angle_spin)

    pt_pivot_src_option.custom_minimum_size = Vector2(126, 26)
    pt_pivot_src_option.add_item("Tâm đã chỉnh", 0)
    pt_pivot_src_option.add_item("Tâm gốc chuẩn", 1)
    pt_pivot_src_option.add_theme_font_size_override("font_size", 12)
    pt_pivot_src_option.item_selected.connect(func(idx: int):
        if _suppress_ui_signals:
            return
        set_pivot_test_use_base(idx == 1)
    )
    pt_row1.add_child(pt_pivot_src_option)

    pt_status_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    pt_status_label.clip_text = true
    pt_status_label.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
    pt_status_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
    pt_status_label.add_theme_color_override("font_color", COL_MINT)
    pt_status_label.add_theme_font_size_override("font_size", 12)
    pt_row1.add_child(pt_status_label)

    pt_angle_slider.min_value = -60.0
    pt_angle_slider.max_value = 60.0
    pt_angle_slider.step = 0.5
    pt_angle_slider.value = 0.0
    pt_angle_slider.drag_started.connect(func(): set_pivot_test_playing(false))
    pt_angle_slider.value_changed.connect(func(v: float):
        if _suppress_ui_signals:
            return
        set_pivot_test_angle(v)
    )
    pt_vbox.add_child(pt_angle_slider)

    # Bottom Slot Action Bar (M1.5-04 "four_views" mode)
    fv_slot_panel.visible = false
    fv_slot_panel.add_theme_stylebox_override("panel", _make_style(COL_BAR, COL_MINT, 1, 4, 10, 6))
    center_vbox.add_child(fv_slot_panel)

    var fv_bar_hbox := HBoxContainer.new()
    fv_bar_hbox.add_theme_constant_override("separation", 8)
    fv_slot_panel.add_child(fv_bar_hbox)

    fv_slot_info_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    fv_slot_info_label.clip_text = true
    fv_slot_info_label.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
    fv_slot_info_label.add_theme_color_override("font_color", COL_TEXT)
    fv_slot_info_label.add_theme_font_size_override("font_size", 12)
    fv_bar_hbox.add_child(fv_slot_info_label)

    fv_reviewed_cb.text = "Đã xem xét"
    fv_reviewed_cb.add_theme_font_size_override("font_size", 12)
    fv_reviewed_cb.toggled.connect(func(on: bool):
        if _suppress_ui_signals:
            return
        if four_views_ws.set_slot_reviewed(current_sample_id, fv_selected_slot_id, on):
            _refresh_four_views_ui(false)
    )
    fv_bar_hbox.add_child(fv_reviewed_cb)

    fv_replace_btn.text = "Nhập / Thay"
    _style_button(fv_replace_btn, true)
    fv_replace_btn.pressed.connect(func(): _open_fv_image_picker("slot:" + fv_selected_slot_id))
    fv_bar_hbox.add_child(fv_replace_btn)

    fv_relink_btn.text = "Liên kết lại"
    fv_relink_btn.visible = false
    _style_button(fv_relink_btn, true)
    fv_relink_btn.pressed.connect(func(): _open_fv_image_picker("slot:" + fv_selected_slot_id))
    fv_bar_hbox.add_child(fv_relink_btn)

    fv_unlink_btn.text = "Gỡ liên kết"
    _style_button(fv_unlink_btn)
    fv_unlink_btn.pressed.connect(func():
        if four_views_ws.unlink_slot(current_sample_id, fv_selected_slot_id):
            _refresh_four_views_ui(false)
    )
    fv_bar_hbox.add_child(fv_unlink_btn)

    # Bottom Paint Mode Status & Quick-Test Bar (M1.5-06 "paint" mode)
    paint_bar_panel.visible = false
    paint_bar_panel.add_theme_stylebox_override("panel", _make_style(COL_BAR, COL_GOLD, 1, 4, 10, 6))
    center_vbox.add_child(paint_bar_panel)

    var pb_hbox := HBoxContainer.new()
    pb_hbox.add_theme_constant_override("separation", 8)
    paint_bar_panel.add_child(pb_hbox)

    paint_bar_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    paint_bar_label.clip_text = true
    paint_bar_label.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
    paint_bar_label.add_theme_color_override("font_color", COL_TEXT)
    paint_bar_label.add_theme_font_size_override("font_size", 12)
    pb_hbox.add_child(paint_bar_label)

    paint_back_to_rotate_btn.text = "Thử xoay kiểm tra →"
    paint_back_to_rotate_btn.tooltip_text = "Quay lại Thử điểm xoay để kiểm tra bản vẽ chỉnh ở cùng góc, tâm và so sánh trước/sau"
    _style_button(paint_back_to_rotate_btn, true)
    paint_back_to_rotate_btn.pressed.connect(open_pivot_test_from_paint)
    pb_hbox.add_child(paint_back_to_rotate_btn)

    # RIGHT INSPECTOR PANEL (292px)
    var right_panel := PanelContainer.new()
    right_panel.custom_minimum_size = Vector2(292, 0)
    right_panel.size_flags_vertical = Control.SIZE_EXPAND_FILL
    right_panel.add_theme_stylebox_override("panel", _make_style(COL_PANEL, COL_BORDER, 1, 4, 8, 8))
    body_hbox.add_child(right_panel)

    var right_scroll := ScrollContainer.new()
    right_scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    right_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
    right_panel.add_child(right_scroll)

    var right_vbox := VBoxContainer.new()
    right_vbox.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    right_vbox.add_theme_constant_override("separation", 8)
    right_scroll.add_child(right_vbox)

    var det_refs := _add_inspector_card(right_vbox, "THÔNG TIN LỚP & NHẤP CHỌN", right_detail_label, COL_MINT)
    right_detail_card = det_refs.card

    var piv_refs := _add_inspector_card(right_vbox, "CHỈNH ĐIỂM XOAY THỬ (LỚP TĨNH)", pivot_info_label, COL_GOLD)
    pivot_card = piv_refs.card
    pivot_title_label = piv_refs.title
    var piv_vb: VBoxContainer = piv_refs.vbox

    var xy_row := HBoxContainer.new()
    xy_row.add_theme_constant_override("separation", 6)
    piv_vb.add_child(xy_row)

    var xl := Label.new()
    xl.text = "X:"
    xl.add_theme_color_override("font_color", COL_MUTED)
    xl.add_theme_font_size_override("font_size", 12)
    xy_row.add_child(xl)

    pivot_x_spin.rounded = true
    pivot_x_spin.step = 1
    pivot_x_spin.min_value = 0
    pivot_x_spin.max_value = 1000
    pivot_x_spin.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    pivot_x_spin.value_changed.connect(func(v: float):
        if _suppress_ui_signals:
            return
        apply_pivot_numeric_input(Vector2i(int(round(v)), int(round(pivot_y_spin.value))))
    )
    xy_row.add_child(pivot_x_spin)

    var yl := Label.new()
    yl.text = "Y:"
    yl.add_theme_color_override("font_color", COL_MUTED)
    yl.add_theme_font_size_override("font_size", 12)
    xy_row.add_child(yl)

    pivot_y_spin.rounded = true
    pivot_y_spin.step = 1
    pivot_y_spin.min_value = 0
    pivot_y_spin.max_value = 1000
    pivot_y_spin.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    pivot_y_spin.value_changed.connect(func(v: float):
        if _suppress_ui_signals:
            return
        apply_pivot_numeric_input(Vector2i(int(round(pivot_x_spin.value)), int(round(v))))
    )
    xy_row.add_child(pivot_y_spin)

    var ur_row := HBoxContainer.new()
    ur_row.add_theme_constant_override("separation", 6)
    piv_vb.add_child(ur_row)

    undo_btn.text = "Hoàn tác"
    undo_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _style_button(undo_btn)
    undo_btn.pressed.connect(perform_undo)
    ur_row.add_child(undo_btn)

    redo_btn.text = "Làm lại"
    redo_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _style_button(redo_btn)
    redo_btn.pressed.connect(perform_redo)
    ur_row.add_child(redo_btn)

    var rst_row := HBoxContainer.new()
    rst_row.add_theme_constant_override("separation", 6)
    piv_vb.add_child(rst_row)

    reset_pivot_btn.text = "Đặt lại điểm"
    reset_pivot_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _style_button(reset_pivot_btn)
    reset_pivot_btn.pressed.connect(perform_reset_selected_pivot)
    rst_row.add_child(reset_pivot_btn)

    reset_all_pivots_btn.text = "Đặt lại cả mẫu"
    reset_all_pivots_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _style_button(reset_all_pivots_btn)
    reset_all_pivots_btn.pressed.connect(perform_reset_all_pivots)
    rst_row.add_child(reset_all_pivots_btn)

    # Four Views Prompt Card (M1.5-04 — hidden outside "four_views" mode)
    var fvp_hint := Label.new()
    fvp_hint.text = "Đính kèm ảnh gốc ở Google Flow / công cụ ngoài. Studio chạy 100% ngoại tuyến, không gửi ảnh hay gọi API."
    var fvp_refs := _add_inspector_card(right_vbox, "TẠO PROMPT NGOẠI TUYẾN (4 GÓC)", fvp_hint, COL_MINT)
    fv_prompt_card = fvp_refs.card
    fv_prompt_card.visible = false
    var fvp_vb: VBoxContainer = fvp_refs.vbox

    var pm_row := HBoxContainer.new()
    pm_row.add_theme_constant_override("separation", 6)
    fvp_vb.add_child(pm_row)

    var pm_lbl := Label.new()
    pm_lbl.text = "Mẫu:"
    pm_lbl.add_theme_color_override("font_color", COL_MUTED)
    pm_lbl.add_theme_font_size_override("font_size", 12)
    pm_row.add_child(pm_lbl)

    fv_prompt_mode_option.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    fv_prompt_mode_option.add_theme_font_size_override("font_size", 12)
    for mi in range(FourViewsWorkspace.PROMPT_MODES.size()):
        var pm: Dictionary = FourViewsWorkspace.PROMPT_MODES[mi]
        fv_prompt_mode_option.add_item(String(pm.label), mi)
    fv_prompt_mode_option.item_selected.connect(func(idx: int):
        if _suppress_ui_signals:
            return
        if idx >= 0 and idx < FourViewsWorkspace.PROMPT_MODES.size():
            var mode_id := String(FourViewsWorkspace.PROMPT_MODES[idx].id)
            four_views_ws.set_prompt_mode(current_sample_id, mode_id, true)
            _refresh_four_views_ui(false)
    )
    pm_row.add_child(fv_prompt_mode_option)

    var tr_lbl := Label.new()
    tr_lbl.text = "Đặc điểm cần giữ:"
    tr_lbl.add_theme_color_override("font_color", COL_MUTED)
    tr_lbl.add_theme_font_size_override("font_size", 12)
    fvp_vb.add_child(tr_lbl)

    fv_traits_edit.custom_minimum_size = Vector2(0, 52)
    fv_traits_edit.wrap_mode = TextEdit.LINE_WRAPPING_BOUNDARY
    fv_traits_edit.add_theme_font_size_override("font_size", 12)
    fv_traits_edit.text_changed.connect(func():
        if _suppress_ui_signals:
            return
        four_views_ws.set_keep_traits(current_sample_id, fv_traits_edit.text, true)
        var sess := four_views_ws.get_session(current_sample_id)
        if not sess.is_empty() and not bool(sess.prompt_custom_edited):
            _suppress_ui_signals = true
            fv_prompt_edit.text = String(sess.prompt_text)
            _suppress_ui_signals = false
        _refresh_status_bar()
    )
    fvp_vb.add_child(fv_traits_edit)

    var pr_hdr := HBoxContainer.new()
    pr_hdr.add_theme_constant_override("separation", 6)
    fvp_vb.add_child(pr_hdr)

    var pr_lbl := Label.new()
    pr_lbl.text = "Xem trước & chỉnh sửa prompt:"
    pr_lbl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    pr_lbl.add_theme_color_override("font_color", COL_MUTED)
    pr_lbl.add_theme_font_size_override("font_size", 12)
    pr_hdr.add_child(pr_lbl)

    fv_regen_btn.text = "Tạo lại mẫu"
    _style_button(fv_regen_btn)
    fv_regen_btn.pressed.connect(_request_fv_regenerate_prompt_ui)
    pr_hdr.add_child(fv_regen_btn)

    fv_prompt_edit.custom_minimum_size = Vector2(0, 142)
    fv_prompt_edit.wrap_mode = TextEdit.LINE_WRAPPING_BOUNDARY
    fv_prompt_edit.add_theme_font_size_override("font_size", 12)
    fv_prompt_edit.text_changed.connect(func():
        if _suppress_ui_signals:
            return
        four_views_ws.set_prompt_text_custom(current_sample_id, fv_prompt_edit.text)
        _refresh_status_bar()
    )
    fvp_vb.add_child(fv_prompt_edit)

    var cp_row := HBoxContainer.new()
    cp_row.add_theme_constant_override("separation", 6)
    fvp_vb.add_child(cp_row)

    var copy_btn := Button.new()
    copy_btn.text = "Sao chép prompt"
    copy_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _style_button(copy_btn, true)
    copy_btn.pressed.connect(copy_four_views_prompt)
    cp_row.add_child(copy_btn)

    var exp_btn := Button.new()
    exp_btn.text = "Xuất TXT UTF-8"
    exp_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _style_button(exp_btn)
    exp_btn.pressed.connect(_open_fv_export_dialog)
    cp_row.add_child(exp_btn)

    var nt_lbl := Label.new()
    nt_lbl.text = "Ghi chú phiên bản bốn góc nhìn:"
    nt_lbl.add_theme_color_override("font_color", COL_MUTED)
    nt_lbl.add_theme_font_size_override("font_size", 12)
    fvp_vb.add_child(nt_lbl)

    fv_notes_edit.custom_minimum_size = Vector2(0, 44)
    fv_notes_edit.wrap_mode = TextEdit.LINE_WRAPPING_BOUNDARY
    fv_notes_edit.add_theme_font_size_override("font_size", 12)
    fv_notes_edit.text_changed.connect(func():
        if _suppress_ui_signals:
            return
        four_views_ws.set_notes(current_sample_id, fv_notes_edit.text)
        _refresh_status_bar()
    )
    fvp_vb.add_child(fv_notes_edit)

    var fvd_refs := _add_inspector_card(right_vbox, "TRẠNG THÁI & CẢNH BÁO 4 GÓC", fv_diag_label, COL_GOLD)
    fv_diag_card = fvd_refs.card
    fv_diag_card.visible = false

    # Rotation Gap Analysis Card (M1.5-05 — visible only in "pivot_test" mode)
    var gap_refs := _add_inspector_card(right_vbox, "PHÂN TÍCH VÙNG THIẾU KHI XOAY", gap_summary_label, Color("ff7a96"))
    gap_card = gap_refs.card
    gap_card.visible = false
    var gap_vb: VBoxContainer = gap_refs.vbox

    var leg_box := VBoxContainer.new()
    leg_box.add_theme_constant_override("separation", 2)
    gap_vb.add_child(leg_box)
    var leg_items: Array[Dictionary] = [
        {"col": Color("ff4060"), "txt": "Nghi thiếu ở chỗ nối (gần khớp xoay)"},
        {"col": Color("ffc76b"), "txt": "Cần xem xét (thiếu ngữ cảnh / khớp xa tâm)"},
        {"col": Color("4cc9f0"), "txt": "Vùng vừa lộ nền (tự nhiên khi di chuyển)"},
        {"col": Color("d966ff"), "txt": "Vùng vượt biên ảnh nguồn"},
    ]
    for li: Dictionary in leg_items:
        var lr := HBoxContainer.new()
        lr.add_theme_constant_override("separation", 6)
        var sw := ColorRect.new()
        sw.color = li.col
        sw.custom_minimum_size = Vector2(12, 12)
        sw.size_flags_vertical = Control.SIZE_SHRINK_CENTER
        lr.add_child(sw)
        var ll := Label.new()
        ll.text = String(li.txt)
        ll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        ll.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
        ll.add_theme_color_override("font_color", COL_MUTED)
        ll.add_theme_font_size_override("font_size", 11)
        lr.add_child(ll)
        leg_box.add_child(lr)

    var gap_btn_row := HBoxContainer.new()
    gap_btn_row.add_theme_constant_override("separation", 6)
    gap_vb.add_child(gap_btn_row)

    gap_compare_btn.text = "So sánh 2 tâm"
    gap_compare_btn.tooltip_text = "So sánh vùng nghi thiếu ở cùng góc xoay giữa tâm gốc chuẩn và tâm đã chỉnh"
    gap_compare_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _style_button(gap_compare_btn)
    gap_compare_btn.pressed.connect(compare_gap_base_vs_edited)
    gap_btn_row.add_child(gap_compare_btn)

    gap_export_btn.text = "Xuất mask & JSON"
    gap_export_btn.tooltip_text = "Xuất ảnh mask PNG đúng kích thước nguồn và tệp JSON chẩn đoán (không ghi đè tệp cũ)"
    gap_export_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _style_button(gap_export_btn, true)
    gap_export_btn.pressed.connect(func(): export_current_gap_evidence())
    gap_btn_row.add_child(gap_export_btn)

    pt_apply_paint_cb.text = "Áp dụng bản vẽ & mask đã chỉnh"
    pt_apply_paint_cb.button_pressed = true
    pt_apply_paint_cb.add_theme_font_size_override("font_size", 12)
    pt_apply_paint_cb.toggled.connect(func(on: bool):
        if _suppress_ui_signals:
            return
        set_pivot_test_use_paint_edits(on)
    )
    gap_vb.add_child(pt_apply_paint_cb)

    var gap_paint_row := HBoxContainer.new()
    gap_paint_row.add_theme_constant_override("separation", 6)
    gap_vb.add_child(gap_paint_row)

    gap_compare_paint_btn.text = "Trước ↔ Sau sửa"
    gap_compare_paint_btn.tooltip_text = "So sánh số pixel nghi thiếu / cần xem xét / lộ nền / vượt biên giữa bản chuẩn và bản đã vẽ chỉnh"
    gap_compare_paint_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _style_button(gap_compare_paint_btn)
    gap_compare_paint_btn.pressed.connect(compare_gap_before_vs_after_paint)
    gap_paint_row.add_child(gap_compare_paint_btn)

    gap_open_paint_btn.text = "Vẽ sửa vùng thiếu →"
    gap_open_paint_btn.tooltip_text = "Mở chế độ Vẽ lớp ở hệ tọa độ chuẩn 0° kèm vùng gợi ý (chọn lớp đích bất kỳ để vẽ)"
    gap_open_paint_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _style_button(gap_open_paint_btn, true)
    gap_open_paint_btn.pressed.connect(open_paint_from_gap_analysis)
    gap_paint_row.add_child(gap_open_paint_btn)

    gap_region_detail_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    gap_region_detail_label.add_theme_color_override("font_color", COL_TEXT)
    gap_region_detail_label.add_theme_font_size_override("font_size", 11)
    gap_vb.add_child(gap_region_detail_label)

    var reg_hdr := Label.new()
    reg_hdr.text = "Danh sách vùng (bấm để phóng tới):"
    reg_hdr.add_theme_color_override("font_color", COL_MUTED)
    reg_hdr.add_theme_font_size_override("font_size", 11)
    gap_vb.add_child(reg_hdr)

    gap_regions_box.add_theme_constant_override("separation", 3)
    gap_vb.add_child(gap_regions_box)

    # Layer Paint & Non-Destructive Mask Card (M1.5-06 — visible only in "paint" mode)
    var pnt_refs := _add_inspector_card(right_vbox, "VẼ BỔ SUNG & CHỈNH MASK (0°)", paint_info_label, COL_GOLD)
    paint_card = pnt_refs.card
    paint_card.visible = false
    var pnt_vb: VBoxContainer = pnt_refs.vbox

    var tool_row1 := HBoxContainer.new()
    tool_row1.add_theme_constant_override("separation", 4)
    pnt_vb.add_child(tool_row1)
    var tool_row2 := HBoxContainer.new()
    tool_row2.add_theme_constant_override("separation", 4)
    pnt_vb.add_child(tool_row2)

    var tool_defs: Array[Dictionary] = [
        {"id": "brush", "label": "Cọ màu", "tip": "Vẽ màu RGBA lên lớp nét bổ sung (vẽ được ngoài alpha cũ trong biên ảnh)", "row": 1},
        {"id": "eyedropper", "label": "Hút màu", "tip": "Hút màu RGBA từ ảnh nhân vật sạch (không lấy màu lớp phủ gợi ý)", "row": 1},
        {"id": "eraser", "label": "Tẩy nét", "tip": "Chỉ tẩy nét vẽ bổ sung — giữ nguyên pixel ảnh nguồn chuẩn", "row": 1},
        {"id": "mask_hide", "label": "Ẩn nguồn", "tip": "Cọ mask ẩn pixel ảnh nguồn không phá hủy (có thể hiện lại bất cứ lúc nào)", "row": 2},
        {"id": "mask_reveal", "label": "Hiện nguồn", "tip": "Cọ mask khôi phục độ hiện của pixel ảnh nguồn về nguyên vẹn", "row": 2},
    ]
    paint_tool_buttons.clear()
    for td: Dictionary in tool_defs:
        var tid := String(td.id)
        var tb := Button.new()
        tb.toggle_mode = true
        tb.text = String(td.label)
        tb.tooltip_text = String(td.tip)
        tb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        _style_button(tb, tid == paint_tool_id)
        tb.button_pressed = (tid == paint_tool_id)
        tb.pressed.connect(func(): select_paint_tool(tid))
        if int(td.row) == 1:
            tool_row1.add_child(tb)
        else:
            tool_row2.add_child(tb)
        paint_tool_buttons[tid] = tb

    var col_row := HBoxContainer.new()
    col_row.add_theme_constant_override("separation", 6)
    pnt_vb.add_child(col_row)

    var col_lbl := Label.new()
    col_lbl.text = "Màu RGBA:"
    col_lbl.add_theme_color_override("font_color", COL_MUTED)
    col_lbl.add_theme_font_size_override("font_size", 12)
    col_row.add_child(col_lbl)

    paint_color_btn.color = paint_brush_color
    paint_color_btn.edit_alpha = true
    paint_color_btn.custom_minimum_size = Vector2(56, 26)
    paint_color_btn.color_changed.connect(func(c: Color):
        if _suppress_ui_signals:
            return
        set_paint_brush_color(c)
    )
    col_row.add_child(paint_color_btn)

    paint_color_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    paint_color_label.add_theme_color_override("font_color", COL_TEXT)
    paint_color_label.add_theme_font_size_override("font_size", 11)
    col_row.add_child(paint_color_label)

    var ro_row := HBoxContainer.new()
    ro_row.add_theme_constant_override("separation", 6)
    pnt_vb.add_child(ro_row)

    var rl := Label.new()
    rl.text = "Bán kính:"
    rl.add_theme_color_override("font_color", COL_MUTED)
    rl.add_theme_font_size_override("font_size", 12)
    ro_row.add_child(rl)

    paint_radius_spin.min_value = 1
    paint_radius_spin.max_value = 40
    paint_radius_spin.step = 1
    paint_radius_spin.value = paint_brush_radius
    paint_radius_spin.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    paint_radius_spin.value_changed.connect(func(v: float):
        if _suppress_ui_signals:
            return
        paint_brush_radius = clampi(int(round(v)), 1, 40)
        _sync_canvas_paint_state()
    )
    ro_row.add_child(paint_radius_spin)

    var ol := Label.new()
    ol.text = "Đậm (%):"
    ol.add_theme_color_override("font_color", COL_MUTED)
    ol.add_theme_font_size_override("font_size", 12)
    ro_row.add_child(ol)

    paint_opacity_spin.min_value = 5
    paint_opacity_spin.max_value = 100
    paint_opacity_spin.step = 5
    paint_opacity_spin.value = 100
    paint_opacity_spin.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    paint_opacity_spin.value_changed.connect(func(v: float):
        if _suppress_ui_signals:
            return
        paint_brush_opacity = clampf(v / 100.0, 0.05, 1.0)
    )
    ro_row.add_child(paint_opacity_spin)

    var pur_row := HBoxContainer.new()
    pur_row.add_theme_constant_override("separation", 6)
    pnt_vb.add_child(pur_row)

    paint_undo_btn.text = "Hoàn tác nét"
    paint_undo_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _style_button(paint_undo_btn)
    paint_undo_btn.pressed.connect(perform_paint_undo)
    pur_row.add_child(paint_undo_btn)

    paint_redo_btn.text = "Làm lại nét"
    paint_redo_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _style_button(paint_redo_btn)
    paint_redo_btn.pressed.connect(perform_paint_redo)
    pur_row.add_child(paint_redo_btn)

    paint_reset_layer_btn.text = "Đặt lại lớp đích (có xác nhận)..."
    _style_button(paint_reset_layer_btn)
    paint_reset_layer_btn.pressed.connect(_request_paint_reset_layer_ui)
    pnt_vb.add_child(paint_reset_layer_btn)

    var scope_refs := _add_inspector_card(right_vbox, "PHẠM VI MẪU & LOẠI TÀI SẢN", right_scope_label, COL_GOLD)
    right_scope_card = scope_refs.card
    var m105_card_refs := _add_inspector_card(right_vbox, "KIỂM ĐỊNH M1-05", right_m105_label, COL_MINT)
    right_m105_card = m105_card_refs.card
    right_m105_title_label = m105_card_refs.title
    reset_m105_btn.text = "Trở về báo cáo chuẩn"
    reset_m105_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    reset_m105_btn.visible = false
    _style_button(reset_m105_btn, true)
    reset_m105_btn.pressed.connect(reset_m1_05_to_default)
    (m105_card_refs.vbox as VBoxContainer).add_child(reset_m105_btn)

    # FileDialog for opening saved workspace JSON
    open_file_dialog.access = FileDialog.ACCESS_FILESYSTEM
    open_file_dialog.file_mode = FileDialog.FILE_MODE_OPEN_FILE
    open_file_dialog.title = "Mở bản làm việc Studio đã lưu (*.json)"
    open_file_dialog.add_filter("*.json ; Bản làm việc Studio (*.json)")
    open_file_dialog.file_selected.connect(func(path: String): open_workspace_file(path))
    add_child(open_file_dialog)

    # Four Views FileDialog (images or four_views.json)
    fv_file_dialog.access = FileDialog.ACCESS_FILESYSTEM
    fv_file_dialog.file_mode = FileDialog.FILE_MODE_OPEN_FILE
    fv_file_dialog.title = "Chọn tệp ảnh hoặc bộ bốn góc nhìn"
    fv_file_dialog.file_selected.connect(_on_fv_file_selected)
    fv_file_dialog.canceled.connect(func(): _fv_pending_file_action = "")
    add_child(fv_file_dialog)

    # Four Views Prompt Export TXT Dialog
    fv_export_dialog.access = FileDialog.ACCESS_FILESYSTEM
    fv_export_dialog.file_mode = FileDialog.FILE_MODE_SAVE_FILE
    fv_export_dialog.title = "Xuất prompt tiếng Việt (UTF-8 TXT)"
    fv_export_dialog.add_filter("*.txt ; Văn bản UTF-8 (*.txt)")
    fv_export_dialog.file_selected.connect(func(path: String): export_four_views_prompt_txt(path))
    add_child(fv_export_dialog)

    # Layer Paint Open FileDialog (M1.5-06)
    paint_open_dialog.access = FileDialog.ACCESS_FILESYSTEM
    paint_open_dialog.file_mode = FileDialog.FILE_MODE_OPEN_FILE
    paint_open_dialog.title = "Mở bản vẽ bổ sung & chỉnh mask đã lưu (layer_paint.json)"
    paint_open_dialog.add_filter("*.json ; Bản vẽ lớp Studio (*.json)")
    paint_open_dialog.file_selected.connect(func(path: String): open_paint_file(path))
    add_child(paint_open_dialog)

    # Four Views 2x2 Sheet Split Preview & Remap Dialog
    fv_sheet_dialog.title = "Xem trước & gán ô từ bảng 2×2"
    fv_sheet_dialog.ok_button_text = "Áp dụng vào 4 ô"
    fv_sheet_dialog.cancel_button_text = "Hủy"
    fv_sheet_dialog.min_size = Vector2i(560, 520)
    var sh_vb := VBoxContainer.new()
    sh_vb.add_theme_constant_override("separation", 8)
    fv_sheet_dialog.add_child(sh_vb)

    var sh_top := HBoxContainer.new()
    sh_top.add_theme_constant_override("separation", 8)
    sh_vb.add_child(sh_top)

    var mg_lbl := Label.new()
    mg_lbl.text = "Cắt lề mỗi ô (px):"
    mg_lbl.add_theme_font_size_override("font_size", 12)
    sh_top.add_child(mg_lbl)

    fv_sheet_margin_spin.min_value = 0
    fv_sheet_margin_spin.max_value = 120
    fv_sheet_margin_spin.step = 2
    fv_sheet_margin_spin.value = 0
    fv_sheet_margin_spin.value_changed.connect(func(_v: float): _refresh_fv_sheet_preview())
    sh_top.add_child(fv_sheet_margin_spin)

    var sh_note := Label.new()
    sh_note.text = "Quy ước: Nghiêng trái = phía thân trái nhân vật"
    sh_note.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    sh_note.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
    sh_note.add_theme_color_override("font_color", COL_MUTED)
    sh_note.add_theme_font_size_override("font_size", 12)
    sh_top.add_child(sh_note)

    var sh_grid := GridContainer.new()
    sh_grid.columns = 2
    sh_grid.add_theme_constant_override("h_separation", 10)
    sh_grid.add_theme_constant_override("v_separation", 10)
    sh_vb.add_child(sh_grid)

    fv_sheet_previews.clear()
    fv_sheet_map_options.clear()
    var q_titles := ["Ô 1 · Trên-Trái", "Ô 2 · Trên-Phải", "Ô 3 · Dưới-Trái", "Ô 4 · Dưới-Phải"]
    for qi in range(4):
        var cell_box := VBoxContainer.new()
        cell_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        cell_box.add_theme_constant_override("separation", 4)
        sh_grid.add_child(cell_box)

        var ql := Label.new()
        ql.text = q_titles[qi]
        ql.add_theme_color_override("font_color", COL_MINT)
        ql.add_theme_font_size_override("font_size", 12)
        cell_box.add_child(ql)

        var tr := TextureRect.new()
        tr.custom_minimum_size = Vector2(220, 145)
        tr.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
        tr.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
        cell_box.add_child(tr)
        fv_sheet_previews.append(tr)

        var opt := OptionButton.new()
        opt.add_item("Trước", 0)
        opt.add_item("Sau", 1)
        opt.add_item("Nghiêng trái", 2)
        opt.add_item("Nghiêng phải", 3)
        opt.add_item("Bỏ qua ô này", 4)
        opt.select(qi)
        opt.add_theme_font_size_override("font_size", 12)
        opt.item_selected.connect(func(_idx: int): _validate_fv_sheet_mapping())
        cell_box.add_child(opt)
        fv_sheet_map_options.append(opt)

    fv_sheet_err_label.visible = false
    fv_sheet_err_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    fv_sheet_err_label.add_theme_color_override("font_color", Color("ff8fa3"))
    fv_sheet_err_label.add_theme_font_size_override("font_size", 12)
    sh_vb.add_child(fv_sheet_err_label)

    fv_sheet_dialog.confirmed.connect(_on_fv_sheet_confirmed)
    fv_sheet_dialog.canceled.connect(func(): _fv_sheet_split_res = {})
    add_child(fv_sheet_dialog)

    # Unsaved changes guard dialog
    unsaved_dialog.title = "Có thay đổi điểm xoay chưa lưu"
    unsaved_dialog.ok_button_text = "Lưu bản mới & tiếp tục"
    unsaved_dialog.cancel_button_text = "Hủy"
    unsaved_discard_btn = unsaved_dialog.add_button("Giữ tạm & tiếp tục", true, "discard")
    unsaved_dialog.confirmed.connect(_on_unsaved_dialog_save_and_continue)
    unsaved_dialog.custom_action.connect(_on_unsaved_dialog_custom_action)
    unsaved_dialog.canceled.connect(_on_unsaved_dialog_canceled)
    add_child(unsaved_dialog)

    # --- STATUS BAR ---
    var status_panel := PanelContainer.new()
    status_panel.add_theme_stylebox_override("panel", _make_style(COL_BAR, COL_BORDER, 1, 0, 10, 4))
    main_vbox.add_child(status_panel)

    status_bar_label.clip_text = true
    status_bar_label.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
    status_bar_label.add_theme_color_override("font_color", COL_MUTED)
    status_bar_label.add_theme_font_size_override("font_size", 12)
    status_panel.add_child(status_bar_label)

func _add_inspector_card(parent: VBoxContainer, title: String, content_label: Label, title_col: Color) -> Dictionary:
    var card := PanelContainer.new()
    card.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    card.add_theme_stylebox_override("panel", _make_style(COL_CARD, COL_BORDER, 1, 4, 8, 7))
    parent.add_child(card)
    var vb := VBoxContainer.new()
    vb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    vb.add_theme_constant_override("separation", 4)
    card.add_child(vb)
    var tl := Label.new()
    tl.text = title
    tl.custom_minimum_size = Vector2(10, 0)
    tl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    tl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    tl.add_theme_color_override("font_color", title_col)
    tl.add_theme_font_size_override("font_size", 12)
    vb.add_child(tl)
    content_label.custom_minimum_size = Vector2(10, 0)
    content_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    content_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    content_label.add_theme_color_override("font_color", COL_TEXT)
    content_label.add_theme_font_size_override("font_size", 12)
    vb.add_child(content_label)
    return {"card": card, "vbox": vb, "title": tl}

func _show_error(err_path: String, err_msg: String) -> void:
    has_active_error = true
    active_error_path = err_path
    active_error_msg = err_msg
    error_panel.visible = true
    error_reset_btn.visible = (m1_dir != default_m1_dir) or (m1_04_dir != default_m1_04_dir)
    error_label.text = "LỖI DỮ LIỆU: %s\nĐường dẫn: %s\nGợi ý: Chức năng liên quan đã tạm khóa an toàn. Hãy chọn lại mẫu hợp lệ hoặc trở về dữ liệu chuẩn." % [err_msg, err_path]

func _clear_error() -> void:
    has_active_error = false
    active_error_path = ""
    active_error_msg = ""
    error_panel.visible = false
    error_reset_btn.visible = false
    error_relink_open_btn.visible = false
    _fv_pending_relink_bundle_path = ""
    error_label.text = ""

func load_m1_05_from_path(path: String) -> Dictionary:
    m1_05_json = path
    m1_05_data = CharLoader.load_m1_05_report(m1_05_json)
    _refresh_m1_05_card()
    return m1_05_data

func reset_m1_05_to_default() -> void:
    load_m1_05_from_path(default_m1_05_json)

func reset_all_sources_to_default() -> void:
    m1_dir = default_m1_dir
    m1_04_dir = default_m1_04_dir
    motion_catalog = CharLoader.load_motion_catalog(m1_04_dir)
    load_m1_05_from_path(default_m1_05_json)
    if current_asset_type == "character":
        select_sample(current_sample_id)

func _evaluate_m1_05_state() -> Dictionary:
    var is_ok: bool = bool(m1_05_data.get("ok", false))
    return {
        "ok": is_ok,
        "report_status": String(m1_05_data.get("report_status", "invalid")),
        "source_path": String(m1_05_data.get("source_path", m1_05_json)),
        "run_id": String(m1_05_data.get("run_id", "")),
        "hard_gates_passed": bool(m1_05_data.get("hard_gates_passed", false)) if is_ok else false,
        "error_fields": m1_05_data.get("error_fields", []),
        "error_msg": String(m1_05_data.get("error_msg", "")),
    }

func _clear_left_list() -> void:
    for child in left_list_box.get_children():
        left_list_box.remove_child(child)
        child.queue_free()
    layer_checkboxes.clear()
    layer_solo_buttons.clear()
    layer_select_buttons.clear()

func _clear_sample_runtime_state() -> void:
    is_playing = false
    _play_accum = 0.0
    _reset_pivot_test_runtime()
    static_data = {}
    visible_map.clear()
    solo_layer_id = ""
    selected_layer_id = ""
    last_pick_info = {}
    last_hover_text = "—"
    motion_frame_cache.clear()
    current_subject_id = ""
    current_preset_idx = 0
    current_frame_idx = 0
    _clear_left_list()
    canvas.clear_view("")

func _reset_pivot_test_runtime() -> void:
    pt_is_playing = false
    pt_play_phase = 0.0
    pt_angle_deg = 0.0
    pt_layer_stack = {}
    pt_last_render = {}
    _clear_gap_analysis_state()
    _suppress_ui_signals = true
    pt_angle_slider.value = 0.0
    pt_angle_spin.value = 0.0
    _suppress_ui_signals = false
    if canvas != null:
        canvas.set_preview_angle_overlay(false, Vector2i.ZERO, 0.0, false)

func _clear_gap_analysis_state() -> void:
    pt_last_gap = {}
    pt_selected_region_id = ""
    pt_compare_summary_text = ""
    if canvas != null:
        canvas.set_analysis_overlay(false, null, Rect2i(), "")

func _get_visibility_context_info() -> Dictionary:
    var hidden: Array[String] = []
    var total_n: int = 0
    var vis_n: int = 0
    if static_data.get("ok", false):
        var layers: Array = static_data.layers
        total_n = layers.size()
        for it: Dictionary in layers:
            var lid := String(it.id)
            var is_v: bool = (lid == solo_layer_id) if not solo_layer_id.is_empty() else bool(visible_map.get(lid, true))
            if is_v:
                vis_n += 1
            else:
                hidden.append(lid)
    return {
        "solo_layer_id": solo_layer_id,
        "hidden_layers": hidden,
        "visible_layers": vis_n,
        "total_layers": total_n,
    }

func set_pivot_test_gap_overlay_enabled(enabled: bool) -> void:
    pt_gap_overlay_enabled = enabled
    _suppress_ui_signals = true
    pt_gap_toggle_btn.button_pressed = enabled
    _suppress_ui_signals = false
    _update_gap_analysis_for_current_frame()
    _refresh_gap_card()
    _refresh_status_bar()

func _update_gap_analysis_for_current_frame() -> void:
    pt_selected_region_id = ""
    pt_compare_summary_text = ""
    if not pt_gap_overlay_enabled or current_asset_type != "character" or current_mode != "pivot_test" or not static_data.get("ok", false) or pt_layer_stack.is_empty() or not pivot_ws.is_editable(current_sample_id, selected_layer_id):
        _clear_gap_analysis_state()
        return
    var active_piv := get_pivot_test_active_pivot()
    var psrc := "base" if pt_use_base_pivot else "edited"
    pt_last_gap = GapAnalyzer.analyze(pt_layer_stack, pt_last_render, active_piv, pt_angle_deg, _get_visibility_context_info(), psrc)
    _refresh_gap_canvas_overlay()

func _refresh_gap_canvas_overlay() -> void:
    if canvas == null:
        return
    if current_asset_type != "character" or current_mode != "pivot_test" or not pt_gap_overlay_enabled or pt_last_gap.is_empty():
        canvas.set_analysis_overlay(false, null, Rect2i(), "")
        return
    var ov_img: Image = pt_last_gap.get("overlay_image", null)
    var sel_bbox := Rect2i()
    var sel_lbl := ""
    if not pt_selected_region_id.is_empty():
        for r: Dictionary in (pt_last_gap.get("regions", []) as Array):
            if String(r.id) == pt_selected_region_id:
                var bb: Array = r.bbox
                sel_bbox = Rect2i(int(bb[0]), int(bb[1]), int(bb[2]), int(bb[3]))
                sel_lbl = "%s · %d px" % [String(r.category_label_vi), int(r.area_px)]
                break
    canvas.set_analysis_overlay(true, ov_img, sel_bbox, sel_lbl)

func select_gap_region(region_id: String, zoom_to_region: bool = true) -> void:
    pt_selected_region_id = region_id
    if zoom_to_region and not pt_last_gap.is_empty():
        for r: Dictionary in (pt_last_gap.get("regions", []) as Array):
            if String(r.id) == region_id:
                var bb: Array = r.bbox
                canvas.focus_on_rect(Rect2i(int(bb[0]), int(bb[1]), int(bb[2]), int(bb[3])))
                break
    _refresh_gap_canvas_overlay()
    _refresh_gap_card()

func compare_gap_base_vs_edited() -> Dictionary:
    if current_asset_type != "character" or current_mode != "pivot_test" or pt_layer_stack.is_empty() or not pivot_ws.is_editable(current_sample_id, selected_layer_id):
        return {"ok": false}
    var ctx := _get_visibility_context_info()
    var base_p := pivot_ws.get_base_pivot(current_sample_id, selected_layer_id)
    var edit_p := pivot_ws.get_current_pivot(current_sample_id, selected_layer_id)
    var r_base := pivot_preview.render_preview_frame(pt_layer_stack, base_p, pt_angle_deg)
    var g_base := GapAnalyzer.analyze(pt_layer_stack, r_base, base_p, pt_angle_deg, ctx, "base")
    var r_edit := pivot_preview.render_preview_frame(pt_layer_stack, edit_p, pt_angle_deg)
    var g_edit := GapAnalyzer.analyze(pt_layer_stack, r_edit, edit_p, pt_angle_deg, ctx, "edited")
    var cb: Dictionary = g_base.counts
    var ce: Dictionary = g_edit.counts
    pt_compare_summary_text = (
        "So sánh cùng góc %+.1f°:\n" +
        "• Tâm gốc (%d,%d): Nghi thiếu %d px | Xem xét %d px | Lộ nền %d px | Che kín %d px | Vượt biên %d px\n" +
        "• Tâm chỉnh (%d,%d): Nghi thiếu %d px | Xem xét %d px | Lộ nền %d px | Che kín %d px | Vượt biên %d px"
    ) % [
        pt_angle_deg,
        base_p.x, base_p.y,
        int(cb.possible_missing_joint_gap_px), int(cb.needs_review_px), int(cb.newly_exposed_background_px), int(cb.occluded_by_other_layer_px), int(cb.oob_clipped_opaque_px),
        edit_p.x, edit_p.y,
        int(ce.possible_missing_joint_gap_px), int(ce.needs_review_px), int(ce.newly_exposed_background_px), int(ce.occluded_by_other_layer_px), int(ce.oob_clipped_opaque_px),
    ]
    _refresh_gap_card()
    return {"ok": true, "base": g_base, "edited": g_edit}

func export_current_gap_evidence(target_root: String = "") -> Dictionary:
    if pt_last_gap.is_empty():
        return {"ok": false, "error_path": gap_export_dir, "error_msg": "Chưa có dữ liệu phân tích để xuất."}
    var root_dir := target_root if not target_root.is_empty() else gap_export_dir
    var src_meta := {
        "asset_type": current_asset_type,
        "sample_id": current_sample_id,
        "source_id": String(static_data.get("source_id", "")),
        "metadata_sha256": String(static_data.get("metadata_sha256", "")),
        "source_dir": String(static_data.get("source_dir", "")),
    }
    var res := GapAnalyzer.export_evidence(root_dir, pt_last_gap, src_meta)
    if not bool(res.ok):
        _show_error(String(res.get("error_path", root_dir)), String(res.get("error_msg", "Xuất bằng chứng thất bại.")))
        return res
    _clear_error()
    pt_last_gap_export_path = String(res.json_path)
    status_bar_label.text = "Đã xuất bằng chứng phân tích: %s" % String(res.out_dir)
    _refresh_gap_card()
    return res

func _refresh_gap_card() -> void:
    if gap_card == null:
        return
    if current_asset_type != "character" or current_mode != "pivot_test":
        gap_card.visible = false
        return
    gap_card.visible = true
    for ch in gap_regions_box.get_children():
        gap_regions_box.remove_child(ch)
        ch.queue_free()

    if pt_last_gap.is_empty() or not pivot_ws.is_editable(current_sample_id, selected_layer_id):
        gap_summary_label.text = "Chọn lớp có tâm xoay ở cây lớp bên trái và chỉnh góc khác 0° để phân tích vùng nghi thiếu."
        gap_compare_btn.disabled = true
        gap_export_btn.disabled = true
        gap_region_detail_label.text = ""
        return

    gap_compare_btn.disabled = false
    gap_export_btn.disabled = false
    var c: Dictionary = pt_last_gap.counts
    var piv: Vector2i = pt_last_gap.pivot
    var psrc_vi := "Tâm gốc chuẩn" if String(pt_last_gap.pivot_source) == "base" else "Tâm đã chỉnh"
    var ov_state := "BẬT" if pt_gap_overlay_enabled else "TẮT (xem nguyên bản M1.5-03)"
    var ctx_warn := ("\n⚠ " + String(pt_last_gap.context_warning_vi)) if bool(pt_last_gap.context_limited) else ""
    var cmp_blk := ("\n" + pt_compare_summary_text) if not pt_compare_summary_text.is_empty() else ""
    var exp_blk := ("\nĐã xuất gần nhất: " + pt_last_gap_export_path.get_base_dir().get_file()) if not pt_last_gap_export_path.is_empty() else ""
    gap_summary_label.text = (
        "Lớp phủ phân tích: %s · CPU phân tích: %.2f ms\n" +
        "Lớp: %s · %s (%d, %d) · Góc: %+.1f°\n" +
        "• Nghi thiếu chỗ nối: %d px\n" +
        "• Cần xem xét: %d px\n" +
        "• Vùng vừa lộ nền: %d px\n" +
        "• Vượt biên ảnh: %d px (biên: %d px)\n" +
        "• Lớp khác đã che kín: %d px · Vốn trong suốt: %d px%s%s%s"
    ) % [
        ov_state,
        float(pt_last_gap.elapsed_ms),
        CharLoader.caption_part(selected_layer_id),
        psrc_vi, piv.x, piv.y, float(pt_last_gap.angle_deg),
        int(c.possible_missing_joint_gap_px),
        int(c.needs_review_px),
        int(c.newly_exposed_background_px),
        int(c.oob_clipped_opaque_px), int(c.out_of_bounds_edge_px),
        int(c.occluded_by_other_layer_px), int(c.preexisting_transparent_px),
        ctx_warn,
        cmp_blk,
        exp_blk,
    ]

    var regs: Array = pt_last_gap.get("regions", [])
    if regs.is_empty():
        gap_region_detail_label.text = "Không có vùng lộ nền hay nghi thiếu nào ở góc %+.1f°." % float(pt_last_gap.angle_deg)
        return

    var sel_reg := {}
    var max_show: int = mini(10, regs.size())
    for i in range(max_show):
        var r: Dictionary = regs[i]
        var rid := String(r.id)
        if rid == pt_selected_region_id:
            sel_reg = r
        var b := Button.new()
        b.toggle_mode = true
        b.button_pressed = (rid == pt_selected_region_id)
        b.alignment = HORIZONTAL_ALIGNMENT_LEFT
        b.clip_text = true
        var bb: Array = r.bbox
        b.text = "%s · %d px @(%d,%d)" % [String(r.category_label_vi), int(r.area_px), int(bb[0]), int(bb[1])]
        b.tooltip_text = "%s — %s" % [rid, String(r.reason_vi)]
        _style_button(b, rid == pt_selected_region_id)
        var rid_copy := rid
        b.pressed.connect(func(): select_gap_region(rid_copy, true))
        gap_regions_box.add_child(b)

    if sel_reg.is_empty():
        gap_region_detail_label.text = "Tổng %d vùng phát hiện. Bấm vào một vùng bên dưới để phóng tới và xem chi tiết." % regs.size()
    else:
        var sbb: Array = sel_reg.bbox
        var sce: Array = sel_reg.centroid
        gap_region_detail_label.text = (
            "Vùng chọn: %s (%s)\n" +
            "Diện tích: %d px · Khung: (%d,%d, %dx%d) · Tâm vùng: (%d,%d)\n" +
            "Lý do: %s"
        ) % [
            String(sel_reg.category_label_vi), String(sel_reg.id),
            int(sel_reg.area_px), int(sbb[0]), int(sbb[1]), int(sbb[2]), int(sbb[3]), int(sce[0]), int(sce[1]),
            String(sel_reg.reason_vi),
        ]

func _set_pivot_test_controls_enabled(enabled: bool) -> void:
    pt_play_btn.disabled = not enabled
    pt_pause_btn.disabled = not enabled
    pt_zero_btn.disabled = not enabled
    pt_angle_spin.editable = enabled
    pt_angle_slider.editable = enabled
    pt_pivot_src_option.disabled = not enabled

func _get_effective_static_data(use_paint_edits: bool) -> Dictionary:
    if not static_data.get("ok", false):
        return static_data
    if not use_paint_edits or not paint_ws.has_session(current_sample_id) or not paint_ws.has_any_edits_in_sample(current_sample_id):
        return static_data
    var eff_layers: Array[Dictionary] = []
    for item: Dictionary in (static_data.layers as Array):
        var lid := String(item.id)
        var ls := paint_ws.get_layer_state(current_sample_id, lid)
        if not ls.is_empty() and bool(ls.has_edits):
            var copy_it := item.duplicate(false)
            copy_it["image"] = ls.effective_img
            copy_it["has_paint_edits"] = true
            copy_it["paint_revision"] = int(ls.revision)
            eff_layers.append(copy_it)
        else:
            eff_layers.append(item)
    var eff := static_data.duplicate(false)
    eff["layers"] = eff_layers
    return eff

func _rebuild_pivot_test_stack() -> void:
    if not static_data.get("ok", false) or selected_layer_id.is_empty():
        pt_layer_stack = {}
        return
    var src_data := _get_effective_static_data(pt_use_paint_edits)
    pt_layer_stack = pivot_preview.prepare_layer_stack(src_data, visible_map, solo_layer_id, selected_layer_id)

func get_pivot_test_active_pivot() -> Vector2i:
    if not pivot_ws.is_editable(current_sample_id, selected_layer_id):
        return Vector2i.ZERO
    if pt_use_base_pivot:
        return pivot_ws.get_base_pivot(current_sample_id, selected_layer_id)
    return pivot_ws.get_current_pivot(current_sample_id, selected_layer_id)

func set_pivot_test_angle(deg: float) -> void:
    pt_angle_deg = snappedf(clampf(deg, -60.0, 60.0), 0.1)
    _suppress_ui_signals = true
    pt_angle_slider.value = pt_angle_deg
    pt_angle_spin.value = pt_angle_deg
    _suppress_ui_signals = false
    if current_asset_type == "character" and current_mode == "pivot_test":
        _refresh_viewport(false)
        _refresh_right_panel()
        _refresh_status_bar()

func reset_pivot_test_angle() -> void:
    pt_is_playing = false
    pt_play_phase = 0.0
    set_pivot_test_angle(0.0)

func set_pivot_test_playing(playing: bool) -> void:
    if playing and (current_mode != "pivot_test" or not pivot_ws.is_editable(current_sample_id, selected_layer_id)):
        pt_is_playing = false
        return
    pt_is_playing = playing
    if playing:
        pt_play_phase = asin(clampf(pt_angle_deg / 25.0, -1.0, 1.0))
    _refresh_right_panel()
    _refresh_status_bar()

func set_pivot_test_use_base(use_base: bool) -> void:
    pt_use_base_pivot = use_base
    _suppress_ui_signals = true
    pt_pivot_src_option.select(1 if use_base else 0)
    _suppress_ui_signals = false
    if current_asset_type == "character" and current_mode == "pivot_test":
        # Strictly preserve exact same angle, zoom, and pan!
        _refresh_viewport(false)
        _refresh_right_panel()
        _refresh_status_bar()

func _get_layer_outline_tex(sample_id: String, layer_id: String) -> ImageTexture:
    if layer_id.is_empty() or not static_data.get("ok", false):
        return null
    var key := "%s::%s" % [sample_id, layer_id]
    if outline_tex_cache.has(key):
        return outline_tex_cache[key]
    for it: Dictionary in static_data.layers:
        if String(it.id) == layer_id:
            var out_im := CharLoader.build_layer_outline_image(it.image as Image)
            var tex := ImageTexture.create_from_image(out_im)
            outline_tex_cache[key] = tex
            return tex
    return null

func _refresh_canvas_overlays() -> void:
    if canvas == null:
        return
    if current_asset_type != "character" or not static_data.get("ok", false):
        canvas.set_overlay_state(false, false, null, [] as Array[Vector2i], false, Vector2i.ZERO, Vector2i.ZERO, "")
        canvas.set_preview_angle_overlay(false, Vector2i.ZERO, 0.0, false)
        return
    if current_mode == "static":
        if static_view_mode != "composed":
            canvas.set_overlay_state(false, false, null, [] as Array[Vector2i], false, Vector2i.ZERO, Vector2i.ZERO, "")
            canvas.set_preview_angle_overlay(false, Vector2i.ZERO, 0.0, false)
            return
        var outline_tex := _get_layer_outline_tex(current_sample_id, selected_layer_id)
        var others: Array[Vector2i] = []
        var has_sel_piv := false
        var base_pt := Vector2i.ZERO
        var cur_pt := Vector2i.ZERO
        var sel_lbl := ""
        if pivot_ws.has_session(current_sample_id):
            var sess := pivot_ws.get_session(current_sample_id)
            for lid: String in sess.editable_ids:
                if lid == selected_layer_id:
                    has_sel_piv = true
                    base_pt = pivot_ws.get_base_pivot(current_sample_id, lid)
                    cur_pt = pivot_ws.get_current_pivot(current_sample_id, lid)
                    sel_lbl = CharLoader.caption_part(lid)
                else:
                    others.append(pivot_ws.get_current_pivot(current_sample_id, lid))
        canvas.set_overlay_state(true, show_overlays, outline_tex, others, has_sel_piv, base_pt, cur_pt, sel_lbl)
        canvas.set_preview_angle_overlay(false, Vector2i.ZERO, 0.0, false)
    elif current_mode == "pivot_test":
        var has_sel_piv := pivot_ws.is_editable(current_sample_id, selected_layer_id)
        var base_pt := pivot_ws.get_base_pivot(current_sample_id, selected_layer_id) if has_sel_piv else Vector2i.ZERO
        var cur_pt := pivot_ws.get_current_pivot(current_sample_id, selected_layer_id) if has_sel_piv else Vector2i.ZERO
        var sel_lbl := CharLoader.caption_part(selected_layer_id) if has_sel_piv else ""
        # In pivot_test mode, dragging is canvas pan (not editing pivots), while base/edited pivot & angle ray stay visible when show_overlays is ON
        var out_tex: ImageTexture = _get_layer_outline_tex(current_sample_id, selected_layer_id) if absf(pt_angle_deg) < 0.0001 else null
        canvas.set_overlay_state(false, show_overlays, out_tex, [] as Array[Vector2i], has_sel_piv, base_pt, cur_pt, sel_lbl)
        canvas.set_preview_angle_overlay(has_sel_piv, get_pivot_test_active_pivot(), pt_angle_deg, pt_use_base_pivot)
    else:
        canvas.set_overlay_state(false, false, null, [] as Array[Vector2i], false, Vector2i.ZERO, Vector2i.ZERO, "")
        canvas.set_preview_angle_overlay(false, Vector2i.ZERO, 0.0, false)

func _on_canvas_hover_pixel_changed(pixel: Vector2i, in_bounds: bool) -> void:
    if in_bounds:
        last_hover_text = "(%d, %d)" % [pixel.x, pixel.y]
    else:
        last_hover_text = "—"

func _on_canvas_image_clicked(pixel: Vector2i) -> void:
    if current_asset_type != "character" or current_mode != "static" or static_view_mode != "composed" or not static_data.get("ok", false):
        return
    var pick := CharLoader.pick_layer_at_pixel(static_data, visible_map, solo_layer_id, pixel)
    last_pick_info = pick
    if String(pick.hit) == "layer":
        select_layer(String(pick.layer_id))
    else:
        _refresh_right_panel()
        _refresh_status_bar()

func _on_canvas_pivot_drag_started() -> void:
    if current_asset_type != "character" or current_mode != "static":
        return
    if pivot_ws.is_editable(current_sample_id, selected_layer_id):
        pivot_ws.begin_drag(current_sample_id, selected_layer_id)

func _on_canvas_pivot_drag_moved(pixel: Vector2i) -> void:
    if current_asset_type != "character" or current_mode != "static":
        return
    pivot_ws.preview_drag(current_sample_id, pixel)
    _refresh_pivot_card()
    _refresh_status_bar()

func _on_canvas_pivot_drag_ended(pixel: Vector2i) -> void:
    if current_asset_type != "character" or current_mode != "static":
        return
    pivot_ws.commit_drag(current_sample_id, pixel)
    _refresh_canvas_overlays()
    _refresh_right_panel()
    _refresh_status_bar()

func apply_pivot_numeric_input(new_pt: Vector2i) -> void:
    if current_asset_type != "character" or current_mode != "static":
        return
    if not pivot_ws.is_editable(current_sample_id, selected_layer_id):
        return
    if pivot_ws.set_pivot(current_sample_id, selected_layer_id, new_pt):
        _refresh_canvas_overlays()
        _refresh_right_panel()
        _refresh_status_bar()

func perform_undo() -> void:
    if current_asset_type != "character" or current_mode != "static":
        return
    if pivot_ws.undo(current_sample_id):
        _refresh_canvas_overlays()
        _refresh_right_panel()
        _refresh_status_bar()

func perform_redo() -> void:
    if current_asset_type != "character" or current_mode != "static":
        return
    if pivot_ws.redo(current_sample_id):
        _refresh_canvas_overlays()
        _refresh_right_panel()
        _refresh_status_bar()

func perform_reset_selected_pivot() -> void:
    if current_asset_type != "character" or current_mode != "static":
        return
    if pivot_ws.reset_pivot(current_sample_id, selected_layer_id):
        _refresh_canvas_overlays()
        _refresh_right_panel()
        _refresh_status_bar()

func perform_reset_all_pivots() -> void:
    if current_asset_type != "character" or current_mode != "static":
        return
    if pivot_ws.reset_all_pivots(current_sample_id):
        _refresh_canvas_overlays()
        _refresh_right_panel()
        _refresh_status_bar()

func save_current_workspace() -> Dictionary:
    if current_asset_type != "character" or not static_data.get("ok", false):
        return {"ok": false, "error_path": projects_dir, "error_msg": "Chỉ lưu được khi đang mở mẫu Character hợp lệ."}
    var res := pivot_ws.save_new_version(projects_dir, current_sample_id, current_asset_type)
    if not bool(res.ok):
        _show_error(String(res.get("error_path", projects_dir)), String(res.get("error_msg", "Không lưu được bản làm việc.")))
        return res
    _clear_error()
    _refresh_right_panel()
    _refresh_status_bar()
    status_bar_label.text = "Đã lưu phiên bản mới: %s (%s)" % [String(res.version_id), String(res.path)]
    return res

func open_workspace_file(json_path: String) -> Dictionary:
    if current_asset_type != "character" or not static_data.get("ok", false):
        return {"ok": false, "error_path": json_path, "error_msg": "Hãy mở mẫu Character hợp lệ trước khi nạp bản làm việc."}
    var res := pivot_ws.load_project_file(json_path, current_sample_id, current_asset_type)
    if not bool(res.ok):
        _show_error(String(res.get("error_path", json_path)), "Từ chối bản làm việc (giữ nguyên phiên đang làm): " + String(res.get("error_msg", "")))
        return res
    _clear_error()
    if current_mode == "pivot_test":
        _rebuild_pivot_test_stack()
        _refresh_viewport(false)
    else:
        _refresh_canvas_overlays()
    _refresh_right_panel()
    _refresh_status_bar()
    status_bar_label.text = "Đã mở phiên bản đã lưu: %s (%s)" % [String(res.version_id), json_path]
    return res

func set_pivot_test_use_paint_edits(enabled: bool) -> void:
    pt_use_paint_edits = enabled
    _suppress_ui_signals = true
    pt_apply_paint_cb.button_pressed = enabled
    _suppress_ui_signals = false
    if current_asset_type == "character" and current_mode == "pivot_test":
        _rebuild_pivot_test_stack()
        _refresh_viewport(false)
        _refresh_right_panel()
        _refresh_status_bar()

func compare_gap_before_vs_after_paint() -> Dictionary:
    if current_asset_type != "character" or current_mode != "pivot_test" or not static_data.get("ok", false) or not pivot_ws.is_editable(current_sample_id, selected_layer_id):
        return {"ok": false}
    var ctx := _get_visibility_context_info()
    var active_piv := get_pivot_test_active_pivot()
    var psrc := "base" if pt_use_base_pivot else "edited"
    var stack_orig := pivot_preview.prepare_layer_stack(static_data, visible_map, solo_layer_id, selected_layer_id)
    var r_orig := pivot_preview.render_preview_frame(stack_orig, active_piv, pt_angle_deg)
    var g_orig := GapAnalyzer.analyze(stack_orig, r_orig, active_piv, pt_angle_deg, ctx, psrc)

    var eff_data := _get_effective_static_data(true)
    var stack_edit := pivot_preview.prepare_layer_stack(eff_data, visible_map, solo_layer_id, selected_layer_id)
    var r_edit := pivot_preview.render_preview_frame(stack_edit, active_piv, pt_angle_deg)
    var g_edit := GapAnalyzer.analyze(stack_edit, r_edit, active_piv, pt_angle_deg, ctx, psrc)

    var co: Dictionary = g_orig.counts
    var ce: Dictionary = g_edit.counts
    pt_compare_summary_text = (
        "Trước ↔ Sau sửa (%s · %+.1f° · tâm (%d,%d)):\n" +
        "• Trước sửa (ảnh chuẩn): Nghi thiếu %d px | Xem xét %d px | Lộ nền %d px | Vượt biên %d px\n" +
        "• Sau sửa (bản vẽ chỉnh): Nghi thiếu %d px | Xem xét %d px | Lộ nền %d px | Vượt biên %d px\n" +
        "Lưu ý: chỉ là số đo hình học 2D, không tự kết luận đẹp hơn chỉ vì số pixel giảm."
    ) % [
        CharLoader.caption_part(selected_layer_id), pt_angle_deg, active_piv.x, active_piv.y,
        int(co.possible_missing_joint_gap_px), int(co.needs_review_px), int(co.newly_exposed_background_px), int(co.oob_clipped_opaque_px),
        int(ce.possible_missing_joint_gap_px), int(ce.needs_review_px), int(ce.newly_exposed_background_px), int(ce.oob_clipped_opaque_px),
    ]
    _refresh_gap_card()
    return {"ok": true, "before": g_orig, "after": g_edit}

func open_paint_from_gap_analysis() -> void:
    if current_asset_type != "character" or not static_data.get("ok", false):
        return
    if not pt_last_gap.is_empty():
        paint_hint_overlay_img = pt_last_gap.get("overlay_image", null)
        paint_hint_rotating_layer = selected_layer_id
        paint_hint_angle_deg = pt_angle_deg
        paint_hint_pivot = get_pivot_test_active_pivot()
        paint_hint_use_base = pt_use_base_pivot
        paint_show_hint = true
    select_mode("paint")

func open_pivot_test_from_paint() -> void:
    if current_asset_type != "character" or not static_data.get("ok", false):
        return
    var rot_lid := paint_hint_rotating_layer
    if rot_lid.is_empty() or not pivot_ws.is_editable(current_sample_id, rot_lid):
        if pivot_ws.is_editable(current_sample_id, selected_layer_id):
            rot_lid = selected_layer_id
        elif current_sample_id == "crossed":
            rot_lid = "rear_hem"
        else:
            rot_lid = "left_upper_arm"
    var target_ang := paint_hint_angle_deg
    var target_base := paint_hint_use_base
    selected_layer_id = rot_lid
    pt_use_paint_edits = true
    select_mode("pivot_test")
    set_pivot_test_use_base(target_base)
    if absf(target_ang) > 0.01:
        set_pivot_test_angle(target_ang)
    if paint_ws.has_any_edits_in_sample(current_sample_id):
        compare_gap_before_vs_after_paint()

func select_paint_tool(tid: String) -> void:
    paint_tool_id = tid
    for k: String in paint_tool_buttons:
        var tb: Button = paint_tool_buttons[k]
        tb.set_pressed_no_signal(k == tid)
        _style_button(tb, k == tid)
    _sync_canvas_paint_state()
    _refresh_paint_card()

func set_paint_brush_color(c: Color) -> void:
    paint_brush_color = c
    _suppress_ui_signals = true
    paint_color_btn.color = c
    _suppress_ui_signals = false
    paint_color_label.text = "#%02x%02x%02x · A=%d%%" % [int(round(c.r * 255.0)), int(round(c.g * 255.0)), int(round(c.b * 255.0)), int(round(c.a * 100.0))]
    _sync_canvas_paint_state()

func _sync_canvas_paint_state() -> void:
    if canvas == null:
        return
    var can_paint: bool = (current_asset_type == "character" and current_mode == "paint" and paint_view_mode == "edited" and static_data.get("ok", false) and not selected_layer_id.is_empty())
    canvas.set_paint_state(can_paint, paint_tool_id, paint_brush_radius, paint_brush_color)

func _refresh_paint_canvas_overlay() -> void:
    if canvas == null or current_mode != "paint":
        return
    if paint_view_mode == "edited" and paint_show_hint and paint_hint_overlay_img != null:
        canvas.set_analysis_overlay(true, paint_hint_overlay_img, Rect2i(), "")
    else:
        canvas.set_analysis_overlay(false, null, Rect2i(), "")

func _on_canvas_paint_stroke_started(pixel: Vector2i) -> void:
    if current_asset_type != "character" or current_mode != "paint" or paint_view_mode != "edited" or selected_layer_id.is_empty():
        return
    if paint_ws.begin_stroke(current_sample_id, selected_layer_id, paint_tool_id, pixel, paint_brush_color, paint_brush_radius, paint_brush_opacity):
        _refresh_viewport(false)
        _refresh_paint_card()
        _refresh_status_bar()

func _on_canvas_paint_stroke_moved(pixel: Vector2i) -> void:
    if current_asset_type != "character" or current_mode != "paint":
        return
    if paint_ws.continue_stroke(current_sample_id, pixel):
        _refresh_viewport(false)

func _on_canvas_paint_stroke_ended() -> void:
    if current_asset_type != "character" or current_mode != "paint":
        return
    paint_ws.end_stroke(current_sample_id)
    _refresh_viewport(false)
    _refresh_paint_card()
    _refresh_m1_05_card()
    _refresh_status_bar()

func _on_canvas_paint_stroke_canceled() -> void:
    if current_asset_type != "character" or current_mode != "paint":
        return
    if paint_ws.cancel_stroke(current_sample_id):
        _refresh_viewport(false)
        _refresh_paint_card()
        _refresh_status_bar()
        status_bar_label.text = "Đã hủy nét đang vẽ (giữ nguyên trạng thái trước nét)."

func _on_canvas_eyedropper_picked(pixel: Vector2i) -> void:
    if current_asset_type != "character" or current_mode != "paint" or not static_data.get("ok", false):
        return
    # Sample STRICTLY from clean composed character image (NEVER from gap overlay / legend / reference!)
    var clean_img := CharLoader.compose_layers(_get_effective_static_data(true), visible_map, solo_layer_id, true)
    if pixel.x >= 0 and pixel.y >= 0 and pixel.x < clean_img.get_width() and pixel.y < clean_img.get_height():
        var col := clean_img.get_pixel(pixel.x, pixel.y)
        if col.a <= 0.0:
            status_bar_label.text = "Hút màu tại (%d, %d): nền trong suốt (giữ nguyên màu cọ hiện tại)." % [pixel.x, pixel.y]
            return
        set_paint_brush_color(col)
        select_paint_tool("brush")
        status_bar_label.text = "Đã hút màu sạch tại (%d, %d): %s (tự chuyển về Cọ màu)." % [pixel.x, pixel.y, paint_color_label.text]

func perform_paint_undo() -> void:
    if current_asset_type != "character" or not paint_ws.can_undo(current_sample_id):
        return
    var lid := paint_ws.undo(current_sample_id)
    if not lid.is_empty():
        if current_mode == "pivot_test":
            _rebuild_pivot_test_stack()
        _refresh_viewport(false)
        _refresh_right_panel()
        _refresh_status_bar()

func perform_paint_redo() -> void:
    if current_asset_type != "character" or not paint_ws.can_redo(current_sample_id):
        return
    var lid := paint_ws.redo(current_sample_id)
    if not lid.is_empty():
        if current_mode == "pivot_test":
            _rebuild_pivot_test_stack()
        _refresh_viewport(false)
        _refresh_right_panel()
        _refresh_status_bar()

func _request_paint_reset_layer_ui() -> void:
    if current_asset_type != "character" or selected_layer_id.is_empty():
        return
    var ls := paint_ws.get_layer_state(current_sample_id, selected_layer_id)
    if ls.is_empty() or not bool(ls.has_edits):
        return
    _pending_unsaved_action = "paint_reset_layer"
    _pending_unsaved_payload = selected_layer_id
    unsaved_dialog.title = "Đặt lại lớp '%s' về ảnh gốc?" % CharLoader.caption_part(selected_layer_id)
    unsaved_dialog.ok_button_text = "Đặt lại lớp này"
    if unsaved_discard_btn != null:
        unsaved_discard_btn.visible = false
    unsaved_dialog.dialog_text = (
        "Xóa toàn bộ nét vẽ bổ sung (%d px) và khôi phục mask ẩn (%d px) của lớp '%s' (%s) về ảnh chuẩn?\n" +
        "• Đặt lại lớp này: khôi phục riêng lớp này (vẫn có thể Hoàn tác nét).\n" +
        "• Hủy: giữ nguyên toàn bộ nét vẽ và mask hiện tại."
    ) % [int(ls.painted_px), int(ls.masked_px), CharLoader.caption_part(selected_layer_id), selected_layer_id]
    unsaved_dialog.popup_centered()

func save_current_paint() -> Dictionary:
    if current_asset_type != "character" or not static_data.get("ok", false) or not paint_ws.has_session(current_sample_id):
        return {"ok": false, "error_path": paint_dir, "error_msg": "Chỉ lưu bản vẽ lớp khi đang mở mẫu Character hợp lệ."}
    var res := paint_ws.save_new_version(paint_dir, current_sample_id)
    if not bool(res.ok):
        _show_error(String(res.get("error_path", paint_dir)), String(res.get("error_msg", "Không lưu được bản vẽ lớp.")))
        return res
    _clear_error()
    _refresh_right_panel()
    _refresh_status_bar()
    status_bar_label.text = "Đã lưu bản vẽ lớp phiên bản mới: %s (%s)" % [String(res.version_id), String(res.path)]
    return res

func open_paint_file(json_path: String) -> Dictionary:
    if current_asset_type != "character" or not static_data.get("ok", false) or not paint_ws.has_session(current_sample_id):
        return {"ok": false, "error_path": json_path, "error_msg": "Hãy mở mẫu Character hợp lệ trước khi nạp bản vẽ lớp."}
    var res := paint_ws.load_paint_file(json_path, current_sample_id, current_asset_type)
    if not bool(res.ok):
        _show_error(String(res.get("error_path", json_path)), "Từ chối bản vẽ lớp (giữ nguyên phiên đang làm): " + String(res.get("error_msg", "")))
        return res
    _clear_error()
    if current_mode == "pivot_test":
        _rebuild_pivot_test_stack()
    _refresh_viewport(false)
    _refresh_right_panel()
    _refresh_status_bar()
    status_bar_label.text = "Đã mở bản vẽ lớp phiên bản: %s (%d lớp đã sửa)" % [String(res.version_id), int(res.edited_count)]
    return res

func _request_open_paint_ui() -> void:
    if paint_ws.is_dirty(current_sample_id):
        _pending_unsaved_action = "open_paint_dialog"
        _pending_unsaved_payload = ""
        unsaved_dialog.title = "Mở bản vẽ lớp đã lưu cho mẫu '%s'" % current_sample_id
        unsaved_dialog.ok_button_text = "Lưu bản mới & chọn tệp"
        if unsaved_discard_btn != null:
            unsaved_discard_btn.visible = true
            unsaved_discard_btn.text = "Mở tệp không lưu trước"
        unsaved_dialog.dialog_text = (
            "Mẫu '%s' đang có nét vẽ / chỉnh mask chưa lưu.\n" +
            "• Lưu bản mới & chọn tệp: ghi phiên bản mới rồi mở hộp chọn tệp.\n" +
            "• Mở tệp không lưu trước: chỉ thay phiên sau khi tệp hợp lệ được xác thực (hủy hoặc tệp lỗi sẽ giữ nguyên nét vẽ cũ).\n" +
            "• Hủy: quay lại phiên đang vẽ."
        ) % current_sample_id
        unsaved_dialog.popup_centered()
        return
    _open_paint_file_dialog()

func _open_paint_file_dialog() -> void:
    if not FileAccess.file_exists(paint_dir):
        DirAccess.make_dir_recursive_absolute(paint_dir)
    paint_open_dialog.current_dir = paint_dir
    paint_open_dialog.popup_centered_ratio(0.65)

func _refresh_paint_card() -> void:
    if paint_card == null:
        return
    if current_asset_type != "character" or current_mode != "paint":
        paint_card.visible = false
        return
    paint_card.visible = true
    var c := paint_brush_color
    paint_color_label.text = "#%02x%02x%02x · A=%d%%" % [int(round(c.r * 255.0)), int(round(c.g * 255.0)), int(round(c.b * 255.0)), int(round(c.a * 100.0))]
    if not static_data.get("ok", false) or not paint_ws.has_session(current_sample_id):
        paint_info_label.text = "Chưa có dữ liệu lớp hợp lệ để vẽ."
        paint_undo_btn.disabled = true
        paint_redo_btn.disabled = true
        paint_reset_layer_btn.disabled = true
        return
    var ls := paint_ws.get_layer_state(current_sample_id, selected_layer_id)
    var edited_lids := paint_ws.get_edited_layer_ids(current_sample_id)
    var sess := paint_ws.get_session(current_sample_id)
    var dirty := paint_ws.is_dirty(current_sample_id)
    var ver_txt := "Chưa lưu" if String(sess.loaded_version_id).is_empty() else String(sess.loaded_version_id)
    if dirty:
        ver_txt += " (CHƯA LƯU *)"
    var rot_txt := "%s (%+.1f°)" % [CharLoader.caption_part(paint_hint_rotating_layer), paint_hint_angle_deg] if not paint_hint_rotating_layer.is_empty() else "Chưa chọn từ Thử xoay"
    var dims: Vector2i = static_data.dims
    paint_undo_btn.disabled = not paint_ws.can_undo(current_sample_id)
    paint_redo_btn.disabled = not paint_ws.can_redo(current_sample_id)
    paint_reset_layer_btn.disabled = ls.is_empty() or not bool(ls.has_edits)
    paint_info_label.text = (
        "Hệ tọa độ vẽ: 0° chuẩn (%dx%d px)\n" +
        "Lớp đích nhận nét: %s (%s)\n" +
        "Lớp đang thử xoay: %s\n" +
        "Lớp đích đã vẽ / ẩn mask: %d px / %d px\n" +
        "Tổng lớp đã sửa: %d · Phiên bản: %s\n" +
        "Ghi chú: Tẩy nét chỉ xóa nét bổ sung, không ẩn ảnh nguồn; không chép màu lớp gợi ý."
    ) % [
        dims.x, dims.y,
        CharLoader.caption_part(selected_layer_id), selected_layer_id,
        rot_txt,
        int(ls.get("painted_px", 0)), int(ls.get("masked_px", 0)),
        edited_lids.size(), ver_txt,
    ]
    paint_bar_label.text = "Tọa độ 0° (%dx%d) · Lớp đích: %s (%s) · Lớp thử xoay: %s | Chuột phải/giữa hoặc Space để kéo ảnh" % [
        dims.x, dims.y, CharLoader.caption_part(selected_layer_id), selected_layer_id, rot_txt
    ]

func _is_sample_any_dirty(sid: String) -> bool:
    return pivot_ws.is_dirty(sid) or four_views_ws.is_dirty(sid) or paint_ws.is_dirty(sid)

func _has_any_workspace_dirty() -> bool:
    return pivot_ws.has_any_dirty() or four_views_ws.has_any_dirty() or paint_ws.has_any_dirty()

func _describe_dirty_for_sample(sid: String) -> String:
    var parts: PackedStringArray = PackedStringArray()
    if pivot_ws.is_dirty(sid):
        parts.append("điểm xoay (%d điểm lệch chuẩn)" % pivot_ws.get_modified_count(sid))
    if four_views_ws.is_dirty(sid):
        var diag := four_views_ws.get_diagnostics(sid)
        parts.append("bộ 4 góc nhìn (%d/4 ô)" % int(diag.assigned_count))
    if paint_ws.is_dirty(sid):
        parts.append("vẽ & chỉnh mask (%d lớp)" % paint_ws.get_edited_layer_ids(sid).size())
    return " + ".join(parts)

func save_current_four_views() -> Dictionary:
    if current_asset_type != "character" or not static_data.get("ok", false) or not four_views_ws.has_session(current_sample_id):
        return {"ok": false, "error_path": four_views_dir, "error_msg": "Chỉ lưu bộ 4 góc khi đang mở mẫu Character hợp lệ."}
    var res := four_views_ws.save_new_version(four_views_dir, current_sample_id)
    if not bool(res.ok):
        _show_error(String(res.get("error_path", four_views_dir)), String(res.get("error_msg", "Không lưu được bộ bốn góc nhìn.")))
        return res
    _clear_error()
    _refresh_four_views_ui(false)
    status_bar_label.text = "Đã lưu bộ 4 góc phiên bản mới: %s (%s)" % [String(res.version_id), String(res.path)]
    return res

func open_four_views_file(json_path: String, allow_relink_missing: bool = false) -> Dictionary:
    if current_asset_type != "character" or not static_data.get("ok", false) or not four_views_ws.has_session(current_sample_id):
        return {"ok": false, "error_path": json_path, "error_msg": "Hãy mở mẫu Character hợp lệ trước khi nạp bộ bốn góc nhìn."}
    var res := four_views_ws.load_bundle_file(json_path, current_sample_id, current_asset_type, allow_relink_missing)
    if not bool(res.ok):
        var is_struct := bool(res.get("structural_error", true))
        var err_m := String(res.get("error_msg", ""))
        if not is_struct and res.has("recoverable_missing_slots"):
            _show_error(json_path, "Thiếu/hỏng tệp ảnh đã liên kết (đang giữ nguyên phiên hiện tại): " + err_m)
            _fv_pending_relink_bundle_path = json_path
            error_relink_open_btn.visible = true
        else:
            _show_error(String(res.get("error_path", json_path)), "Từ chối bộ bốn góc nhìn (giữ nguyên phiên đang làm): " + err_m)
        return res
    _clear_error()
    if bool(res.get("partial_relink", false)):
        var ms: Array = res.get("missing_slots", [])
        if not ms.is_empty():
            fv_selected_slot_id = String((ms[0] as Dictionary).slot_id)
        _show_error(json_path, "Đã mở bản lưu ở chế độ liên kết lại — vui lòng bấm 'Liên kết lại' cho ô bị thiếu: " + String(res.get("warning_msg", "")))
        error_relink_open_btn.visible = false
    if current_mode == "four_views":
        _refresh_four_views_ui(true)
    else:
        _refresh_status_bar()
    if not bool(res.get("partial_relink", false)):
        status_bar_label.text = "Đã mở bộ 4 góc phiên bản: %s (%s)" % [String(res.version_id), json_path]
    return res

func save_current_sample_dirty_workspaces() -> Dictionary:
    var saved: Array[Dictionary] = []
    if pivot_ws.is_dirty(current_sample_id):
        var r_p := save_current_workspace()
        if not bool(r_p.ok):
            return r_p
        saved.append({"kind": "pivot", "sample_id": current_sample_id, "version_id": String(r_p.version_id), "path": String(r_p.path)})
    if four_views_ws.is_dirty(current_sample_id):
        var r_f := save_current_four_views()
        if not bool(r_f.ok):
            return r_f
        saved.append({"kind": "four_views", "sample_id": current_sample_id, "version_id": String(r_f.version_id), "path": String(r_f.path)})
    if paint_ws.is_dirty(current_sample_id):
        var r_pt := save_current_paint()
        if not bool(r_pt.ok):
            return r_pt
        saved.append({"kind": "layer_paint", "sample_id": current_sample_id, "version_id": String(r_pt.version_id), "path": String(r_pt.path)})
    return {"ok": true, "saved": saved}

func save_all_dirty_workspaces() -> Dictionary:
    # Luu theo loai tai san cua chinh phien dang sua, doc lap voi tab dang xem (ke ca Creature/Object/Environment)
    var saved_all: Array[Dictionary] = []
    var res_piv := pivot_ws.save_all_dirty_versions(projects_dir)
    if not bool(res_piv.ok):
        _show_error(String(res_piv.get("error_path", projects_dir)), String(res_piv.get("error_msg", "Không lưu được toàn bộ điểm xoay chưa lưu.")))
        if current_asset_type == "character":
            _refresh_right_panel()
            _refresh_status_bar()
        else:
            status_bar_label.text = "LỖI LƯU KHI ĐÓNG: %s" % String(res_piv.get("error_msg", ""))
        return res_piv
    for entry: Dictionary in (res_piv.saved as Array):
        var e_copy := entry.duplicate(false)
        e_copy["kind"] = "pivot"
        saved_all.append(e_copy)

    var res_fv := four_views_ws.save_all_dirty_versions(four_views_dir)
    if not bool(res_fv.ok):
        _show_error(String(res_fv.get("error_path", four_views_dir)), String(res_fv.get("error_msg", "Không lưu được toàn bộ bộ bốn góc nhìn chưa lưu.")))
        if current_asset_type == "character":
            _refresh_right_panel()
            _refresh_status_bar()
        else:
            status_bar_label.text = "LỖI LƯU KHI ĐÓNG: %s" % String(res_fv.get("error_msg", ""))
        return res_fv
    for entry_f: Dictionary in (res_fv.saved as Array):
        saved_all.append(entry_f)

    var res_pt := paint_ws.save_all_dirty_versions(paint_dir)
    if not bool(res_pt.ok):
        _show_error(String(res_pt.get("error_path", paint_dir)), String(res_pt.get("error_msg", "Không lưu được toàn bộ bản vẽ lớp chưa lưu.")))
        if current_asset_type == "character":
            _refresh_right_panel()
            _refresh_status_bar()
        else:
            status_bar_label.text = "LỖI LƯU KHI ĐÓNG: %s" % String(res_pt.get("error_msg", ""))
        return res_pt
    for entry_pt: Dictionary in (res_pt.saved as Array):
        saved_all.append(entry_pt)

    last_saved_batch.clear()
    for e_s: Dictionary in saved_all:
        last_saved_batch.append(e_s)
    _clear_error()
    if current_asset_type == "character":
        if current_mode == "four_views":
            _refresh_four_views_ui(false)
        else:
            _refresh_right_panel()
            _refresh_status_bar()
    var saved_names: PackedStringArray = PackedStringArray()
    for entry_n: Dictionary in last_saved_batch:
        var kd := String(entry_n.get("kind", "pivot"))
        var tag_k := "4 góc" if kd == "four_views" else ("vẽ lớp" if kd == "layer_paint" else "điểm xoay")
        saved_names.append("%s/%s (%s)" % [String(entry_n.sample_id), tag_k, String(entry_n.version_id)])
    if not saved_names.is_empty():
        status_bar_label.text = "Đã lưu toàn bộ thay đổi: %s" % ", ".join(saved_names)
    return {"ok": true, "saved": saved_all}

func _request_quit_app() -> void:
    if _intercept_quit_for_test:
        _test_quit_requested = true
        return
    get_tree().quit(0)

func _request_switch_sample_ui(target_sid: String) -> void:
    if _is_sample_any_dirty(current_sample_id):
        _suppress_ui_signals = true
        sample_option.select(0 if current_sample_id == "front" else 1)
        _suppress_ui_signals = false
        var dirty_desc := _describe_dirty_for_sample(current_sample_id)
        _pending_unsaved_action = "switch_sample"
        _pending_unsaved_payload = target_sid
        unsaved_dialog.title = "Thay đổi chưa lưu ở mẫu '%s'" % current_sample_id
        unsaved_dialog.ok_button_text = "Lưu bản mới & chuyển mẫu"
        if unsaved_discard_btn != null:
            unsaved_discard_btn.visible = true
            unsaved_discard_btn.text = "Giữ tạm & chuyển mẫu"
        unsaved_dialog.dialog_text = (
            "Mẫu '%s' đang có thay đổi chưa lưu: %s.\n" +
            "• Lưu bản mới & chuyển mẫu: ghi phiên bản mới cho '%s' rồi chuyển sang '%s'.\n" +
            "• Giữ tạm & chuyển mẫu: giữ nguyên thay đổi '%s' trong bộ nhớ (chưa ghi ra đĩa) và chuyển sang '%s'.\n" +
            "• Hủy: ở lại mẫu '%s'."
        ) % [current_sample_id, dirty_desc, current_sample_id, target_sid, current_sample_id, target_sid, current_sample_id]
        unsaved_dialog.popup_centered()
        return
    select_sample(target_sid)

func _request_open_project_ui() -> void:
    if pivot_ws.is_dirty(current_sample_id):
        _pending_unsaved_action = "open_dialog"
        _pending_unsaved_payload = ""
        unsaved_dialog.title = "Mở bản điểm xoay đã lưu cho mẫu '%s'" % current_sample_id
        unsaved_dialog.ok_button_text = "Lưu bản mới & chọn tệp"
        if unsaved_discard_btn != null:
            unsaved_discard_btn.visible = true
            unsaved_discard_btn.text = "Mở tệp không lưu trước"
        unsaved_dialog.dialog_text = (
            "Mẫu '%s' đang có thay đổi điểm xoay chưa lưu.\n" +
            "• Lưu bản mới & chọn tệp: ghi phiên bản mới rồi mở hộp chọn tệp.\n" +
            "• Mở tệp không lưu trước: mở hộp chọn tệp; chỉ thay phiên hiện tại sau khi chọn tệp hợp lệ và nạp thành công (hủy hoặc tệp lỗi sẽ giữ nguyên phiên).\n" +
            "• Hủy: quay lại phiên đang làm."
        ) % current_sample_id
        unsaved_dialog.popup_centered()
        return
    _open_project_file_dialog()

func _request_open_four_views_ui() -> void:
    if four_views_ws.is_dirty(current_sample_id):
        _pending_unsaved_action = "open_four_views_dialog"
        _pending_unsaved_payload = ""
        unsaved_dialog.title = "Mở bộ bốn góc nhìn đã lưu cho mẫu '%s'" % current_sample_id
        unsaved_dialog.ok_button_text = "Lưu bản mới & chọn tệp"
        if unsaved_discard_btn != null:
            unsaved_discard_btn.visible = true
            unsaved_discard_btn.text = "Mở tệp không lưu trước"
        unsaved_dialog.dialog_text = (
            "Mẫu '%s' đang có thay đổi bộ bốn góc nhìn chưa lưu.\n" +
            "• Lưu bản mới & chọn tệp: ghi phiên bản mới rồi mở hộp chọn tệp.\n" +
            "• Mở tệp không lưu trước: chỉ thay phiên hiện tại sau khi chọn tệp hợp lệ và xác thực thành công (hủy hoặc tệp lỗi sẽ giữ nguyên phiên cũ).\n" +
            "• Hủy: quay lại phiên đang làm."
        ) % current_sample_id
        unsaved_dialog.popup_centered()
        return
    _open_fv_bundle_dialog()

func _open_project_file_dialog() -> void:
    if not FileAccess.file_exists(projects_dir):
        DirAccess.make_dir_recursive_absolute(projects_dir)
    open_file_dialog.current_dir = projects_dir
    open_file_dialog.popup_centered_ratio(0.65)

func _open_fv_bundle_dialog() -> void:
    _fv_pending_file_action = "open_bundle"
    fv_file_dialog.title = "Mở bộ bốn góc nhìn đã lưu (four_views.json)"
    fv_file_dialog.clear_filters()
    fv_file_dialog.add_filter("*.json ; Bộ bốn góc nhìn (*.json)")
    if not FileAccess.file_exists(four_views_dir):
        DirAccess.make_dir_recursive_absolute(four_views_dir)
    fv_file_dialog.current_dir = four_views_dir
    fv_file_dialog.popup_centered_ratio(0.65)

func _request_fv_regenerate_prompt_ui() -> void:
    if not four_views_ws.has_session(current_sample_id):
        return
    if four_views_ws.has_custom_prompt(current_sample_id):
        _pending_unsaved_action = "fv_regen_prompt"
        _pending_unsaved_payload = ""
        unsaved_dialog.title = "Thay prompt chỉnh tay bằng mẫu chuẩn?"
        unsaved_dialog.ok_button_text = "Thay bằng mẫu chuẩn"
        if unsaved_discard_btn != null:
            unsaved_discard_btn.visible = false
        unsaved_dialog.dialog_text = (
            "Mẫu prompt hiện tại đang có nội dung bạn tự chỉnh sửa.\n" +
            "• Thay bằng mẫu chuẩn: thay văn bản chỉnh tay bằng mẫu gợi ý mặc định.\n" +
            "• Hủy: giữ nguyên văn bản đã chỉnh, lựa chọn mẫu và trạng thái chưa lưu."
        )
        unsaved_dialog.popup_centered()
        return
    four_views_ws.regenerate_prompt(current_sample_id)
    _refresh_four_views_ui(false)

func _execute_pending_unsaved_action() -> void:
    var act := _pending_unsaved_action
    var pay := _pending_unsaved_payload
    _pending_unsaved_action = ""
    _pending_unsaved_payload = ""
    if act == "switch_sample":
        select_sample(pay)
    elif act == "open_dialog":
        _open_project_file_dialog()
    elif act == "open_four_views_dialog":
        _open_fv_bundle_dialog()
    elif act == "open_paint_dialog":
        _open_paint_file_dialog()
    elif act == "quit":
        _request_quit_app()

func _on_unsaved_dialog_save_and_continue() -> void:
    var act := _pending_unsaved_action
    if act == "fv_regen_prompt":
        _pending_unsaved_action = ""
        _pending_unsaved_payload = ""
        four_views_ws.regenerate_prompt(current_sample_id)
        _refresh_four_views_ui(false)
        status_bar_label.text = "Đã tạo lại prompt từ mẫu chuẩn theo xác nhận của người dùng."
        return
    if act == "paint_reset_layer":
        var target_lid := _pending_unsaved_payload
        _pending_unsaved_action = ""
        _pending_unsaved_payload = ""
        if paint_ws.reset_layer(current_sample_id, target_lid):
            if current_mode == "pivot_test":
                _rebuild_pivot_test_stack()
            _refresh_viewport(false)
            _refresh_right_panel()
            _refresh_status_bar()
            status_bar_label.text = "Đã đặt lại lớp '%s' về ảnh gốc (vẫn có thể Hoàn tác nét)." % CharLoader.caption_part(target_lid)
        return
    if act == "quit":
        var res_all := save_all_dirty_workspaces()
        if bool(res_all.ok) and not _has_any_workspace_dirty():
            _execute_pending_unsaved_action()
        else:
            # Save failed: do NOT quit, keep all unsaved changes intact!
            _pending_unsaved_action = ""
            _pending_unsaved_payload = ""
        return
    var res := {}
    if act == "switch_sample":
        res = save_current_sample_dirty_workspaces()
    elif act == "open_four_views_dialog":
        res = save_current_four_views()
    elif act == "open_paint_dialog":
        res = save_current_paint()
    else:
        res = save_current_workspace()
    if bool(res.ok):
        _execute_pending_unsaved_action()
    else:
        # Save failed: cancel transition, keep active dirty session intact!
        _pending_unsaved_action = ""
        _pending_unsaved_payload = ""

func _on_unsaved_dialog_custom_action(action: StringName) -> void:
    if String(action) == "discard":
        unsaved_dialog.hide()
        # NEVER discard before validation on open_dialog/open_four_views_dialog or on switch_sample (switch keeps each sample isolated in memory!)
        # ONLY discard explicitly when the user chooses "Bỏ tất cả thay đổi & đóng" on quit!
        if _pending_unsaved_action == "quit":
            pivot_ws.discard_all_dirty_changes()
            four_views_ws.discard_all_dirty_changes()
            paint_ws.discard_all_dirty_changes()
            _refresh_canvas_overlays()
            if current_mode == "four_views":
                _refresh_four_views_ui(false)
            else:
                _refresh_right_panel()
                _refresh_status_bar()
        _execute_pending_unsaved_action()

func _on_unsaved_dialog_canceled() -> void:
    _pending_unsaved_action = ""
    _pending_unsaved_payload = ""

func _open_surface_preview() -> void:
    if has_node("SurfacePreview"):
        return
    var scene := load("res://studio/surface_preview.tscn") as PackedScene
    var panel := scene.instantiate()
    panel.set("sample_dir", repo_root.path_join("runs/m2-03g/v1/run_2/frames"))
    panel.set("embedded", true)
    var resume_motion := is_playing
    var resume_pivot := pt_is_playing
    is_playing = false
    pt_is_playing = false
    panel.tree_exited.connect(func():
        is_playing = resume_motion
        pt_is_playing = resume_pivot
    )
    add_child(panel)

func _notification(what: int) -> void:
    if what == NOTIFICATION_WM_CLOSE_REQUEST:
        if (_is_automated_cli and not _intercept_quit_for_test) or not _has_any_workspace_dirty():
            _request_quit_app()
            return
        var parts_txt: PackedStringArray = PackedStringArray()
        for sid: String in pivot_ws.get_dirty_sample_ids():
            parts_txt.append("%s · điểm xoay (%d điểm lệch chuẩn)" % [sid, pivot_ws.get_modified_count(sid)])
        for fsid: String in four_views_ws.get_dirty_sample_ids():
            var d := four_views_ws.get_diagnostics(fsid)
            parts_txt.append("%s · bộ 4 góc (%d/4 ô)" % [fsid, int(d.assigned_count)])
        for psid: String in paint_ws.get_dirty_sample_ids():
            parts_txt.append("%s · vẽ & chỉnh mask (%d lớp)" % [psid, paint_ws.get_edited_layer_ids(psid).size()])
        _pending_unsaved_action = "quit"
        _pending_unsaved_payload = ""
        unsaved_dialog.title = "Đóng Studio · Còn thay đổi chưa lưu"
        unsaved_dialog.ok_button_text = "Lưu tất cả & đóng"
        if unsaved_discard_btn != null:
            unsaved_discard_btn.visible = true
            unsaved_discard_btn.text = "Bỏ tất cả thay đổi & đóng"
        unsaved_dialog.dialog_text = (
            "Các phiên làm việc sau đang có thay đổi chưa lưu: %s.\n" +
            "• Lưu tất cả & đóng: lưu phiên bản mới riêng cho toàn bộ điểm xoay, bộ 4 góc và bản vẽ lớp chưa lưu rồi thoát.\n" +
            "• Bỏ tất cả thay đổi & đóng: bỏ toàn bộ thay đổi chưa lưu rồi thoát.\n" +
            "• Hủy: không đóng Studio và giữ nguyên dữ liệu."
        ) % "; ".join(parts_txt)
        unsaved_dialog.popup_centered()

func _unhandled_input(event: InputEvent) -> void:
    if has_node("SurfacePreview"):
        return
    if event is InputEventKey:
        var ke := event as InputEventKey
        if ke.pressed and not ke.echo and ke.keycode == KEY_ESCAPE:
            if current_mode == "paint" and paint_ws.is_stroke_active(current_sample_id):
                _on_canvas_paint_stroke_canceled()
                get_viewport().set_input_as_handled()
                return
        if ke.pressed and not ke.echo and ke.ctrl_pressed:
            var focus_ctl := get_viewport().gui_get_focus_owner()
            var typing_text := (focus_ctl is TextEdit) or (focus_ctl is LineEdit)
            if ke.keycode == KEY_S:
                if current_mode == "four_views":
                    save_current_four_views()
                elif current_mode == "paint":
                    save_current_paint()
                else:
                    save_current_workspace()
                get_viewport().set_input_as_handled()
            elif not typing_text:
                if ke.keycode == KEY_Z and ke.shift_pressed:
                    if current_mode == "paint":
                        perform_paint_redo()
                    else:
                        perform_redo()
                    get_viewport().set_input_as_handled()
                elif ke.keycode == KEY_Z:
                    if current_mode == "paint":
                        perform_paint_undo()
                    else:
                        perform_undo()
                    get_viewport().set_input_as_handled()
                elif ke.keycode == KEY_Y:
                    if current_mode == "paint":
                        perform_paint_redo()
                    else:
                        perform_redo()
                    get_viewport().set_input_as_handled()

# --- FOUR VIEWS (M1.5-04) UI & CONTROLLER ---
func _select_fv_slot(slot_id: String) -> void:
    if not FourViewsWorkspace.SLOT_ORDER.has(slot_id):
        return
    fv_selected_slot_id = slot_id
    _refresh_four_views_ui(false)

func _open_fv_image_picker(action: String) -> void:
    _fv_pending_file_action = action
    fv_file_dialog.clear_filters()
    fv_file_dialog.add_filter("*.png, *.jpg, *.jpeg, *.webp ; Ảnh hỗ trợ (PNG, JPG, WebP)")
    fv_file_dialog.add_filter("*.* ; Tất cả tệp (kiểm tra định dạng)")
    if action == "origin":
        fv_file_dialog.title = "Chọn ảnh gốc cục bộ (PNG, JPG/JPEG, WebP)"
    elif action == "sheet_2x2":
        fv_file_dialog.title = "Chọn ảnh bảng 2×2 (sẽ xem trước & gán ô trước khi áp dụng)"
    else:
        var sid := action.trim_prefix("slot:")
        fv_file_dialog.title = "Chọn ảnh cho ô %s (PNG, JPG/JPEG, WebP)" % FourViewsWorkspace.slot_label(sid)
    fv_file_dialog.popup_centered_ratio(0.65)

func _open_fv_export_dialog() -> void:
    fv_export_dialog.current_file = "prompt_%s_%s.txt" % [current_sample_id, String(four_views_ws.get_session(current_sample_id).get("prompt_mode", "sheet_2x2"))]
    fv_export_dialog.popup_centered_ratio(0.65)

func _on_fv_file_selected(path: String) -> void:
    var act := _fv_pending_file_action
    _fv_pending_file_action = ""
    if act == "origin":
        var r := four_views_ws.set_origin_from_file(current_sample_id, path)
        if not bool(r.ok):
            _show_error(String(r.get("error_path", path)), "Không đọc được ảnh gốc (giữ nguyên ảnh cũ): " + String(r.get("error_msg", "")))
            return
        _clear_error()
        _refresh_four_views_ui(true)
        status_bar_label.text = "Đã nạp ảnh gốc cục bộ: %s" % path.get_file()
    elif act.begins_with("slot:"):
        var sid := act.trim_prefix("slot:")
        var r2 := four_views_ws.import_slot_image(current_sample_id, sid, path)
        if not bool(r2.ok):
            _show_error(String(r2.get("error_path", path)), "Không nhập được ô %s (giữ nguyên dữ liệu cũ): %s" % [FourViewsWorkspace.slot_short(sid), String(r2.get("error_msg", ""))])
            return
        _clear_error()
        fv_selected_slot_id = sid
        _refresh_four_views_ui(false)
        status_bar_label.text = "Đã gán ảnh '%s' vào ô %s" % [path.get_file(), FourViewsWorkspace.slot_short(sid)]
    elif act == "sheet_2x2":
        _open_fv_sheet_preview(path)
    elif act == "open_bundle":
        open_four_views_file(path, false)

func _open_fv_sheet_preview(path: String) -> Dictionary:
    var margin_px := int(fv_sheet_margin_spin.value)
    var split_res := FourViewsWorkspace.split_sheet_2x2(path, margin_px)
    if not bool(split_res.ok):
        _show_error(String(split_res.get("error_path", path)), "Không tách được bảng 2×2 (giữ nguyên 4 ô cũ): " + String(split_res.get("error_msg", "")))
        return split_res
    _clear_error()
    _fv_sheet_split_res = split_res
    _suppress_ui_signals = true
    for i in range(4):
        fv_sheet_map_options[i].select(i)
    _suppress_ui_signals = false
    _update_fv_sheet_textures()
    _validate_fv_sheet_mapping()
    fv_sheet_dialog.popup_centered()
    return split_res

func _refresh_fv_sheet_preview() -> void:
    if _fv_sheet_split_res.is_empty():
        return
    var path := String(_fv_sheet_split_res.get("source_path", ""))
    if path.is_empty():
        return
    var sp := FourViewsWorkspace.split_sheet_2x2(path, int(fv_sheet_margin_spin.value))
    if bool(sp.ok):
        _fv_sheet_split_res = sp
        _update_fv_sheet_textures()

func _update_fv_sheet_textures() -> void:
    if not bool(_fv_sheet_split_res.get("ok", false)):
        return
    var cells: Array = _fv_sheet_split_res.cells
    for i in range(min(4, cells.size())):
        var im: Image = (cells[i] as Dictionary).image
        fv_sheet_previews[i].texture = ImageTexture.create_from_image(im)

func _get_fv_sheet_mapping() -> Array[String]:
    var ids: Array[String] = ["front", "back", "left_side", "right_side", "skip"]
    var out: Array[String] = []
    for i in range(4):
        var idx := fv_sheet_map_options[i].selected
        out.append(ids[idx] if idx >= 0 and idx < ids.size() else "skip")
    return out

func _validate_fv_sheet_mapping() -> bool:
    var mapping := _get_fv_sheet_mapping()
    var seen := {}
    var count := 0
    var err := ""
    for m: String in mapping:
        if m == "skip":
            continue
        if seen.has(m):
            err = "Lỗi gán ô: Trùng đích '%s'. Hãy chọn mỗi góc nhìn cho tối đa 1 ô hoặc chọn 'Bỏ qua ô này'." % FourViewsWorkspace.slot_short(m)
            break
        seen[m] = true
        count += 1
    if err.is_empty() and count == 0:
        err = "Lỗi gán ô: Cần chọn ít nhất 1 ô để áp dụng."
    fv_sheet_err_label.visible = not err.is_empty()
    fv_sheet_err_label.text = err
    var ok_btn := fv_sheet_dialog.get_ok_button()
    if ok_btn != null:
        ok_btn.disabled = not err.is_empty()
    return err.is_empty()

func _on_fv_sheet_confirmed() -> void:
    if not _validate_fv_sheet_mapping():
        return
    var mapping := _get_fv_sheet_mapping()
    var res := four_views_ws.apply_sheet_2x2(current_sample_id, _fv_sheet_split_res, mapping)
    if not bool(res.ok):
        _show_error(String(_fv_sheet_split_res.get("source_path", "")), String(res.get("error_msg", "Áp dụng bảng 2×2 thất bại.")))
        return
    _fv_sheet_split_res = {}
    _clear_error()
    _refresh_four_views_ui(true)
    status_bar_label.text = "Đã áp dụng %d ô từ bảng 2×2 vào bộ bốn góc nhìn." % int(res.applied)

func copy_four_views_prompt() -> String:
    var sess := four_views_ws.get_session(current_sample_id)
    if sess.is_empty():
        return ""
    var txt := String(sess.prompt_text)
    DisplayServer.clipboard_set(txt)
    status_bar_label.text = "Đã sao chép prompt tiếng Việt (%d ký tự) vào bảng tạm." % txt.length()
    return txt

func export_four_views_prompt_txt(file_path: String) -> Dictionary:
    var sess := four_views_ws.get_session(current_sample_id)
    if sess.is_empty():
        return {"ok": false, "error_path": file_path, "error_msg": "Chưa có phiên 4 góc nhìn."}
    var res := FourViewsWorkspace.export_prompt_txt(file_path, String(sess.prompt_text))
    if not bool(res.ok):
        _show_error(String(res.get("error_path", file_path)), String(res.get("error_msg", "Xuất TXT thất bại.")))
        return res
    _clear_error()
    status_bar_label.text = "Đã xuất prompt UTF-8: %s (%d byte)" % [file_path, int(res.bytes)]
    return res

func _rebuild_four_views_left_panel() -> void:
    _clear_left_list()
    if not four_views_ws.has_session(current_sample_id):
        left_title.text = "Bốn góc nhìn · Chưa có dữ liệu"
        left_scope_label.text = "Không tải được mẫu tĩnh nguồn."
        return
    var sess := four_views_ws.get_session(current_sample_id)
    var diag := four_views_ws.get_diagnostics(current_sample_id)
    left_title.text = "Bốn góc nhìn · %s (%d/4 · xem %d/4)" % [current_sample_id, int(diag.assigned_count), int(diag.reviewed_count)]
    left_scope_label.text = "Quy ước: Nghiêng trái = phía thân trái nhân vật; Nghiêng phải = phía thân phải nhân vật. Không mặc định ảnh gốc là chính diện."

    # 1. Origin block
    var orig_hdr := Label.new()
    orig_hdr.text = "1. Ảnh gốc (giữ riêng & nguyên vẹn):"
    orig_hdr.add_theme_color_override("font_color", COL_MINT)
    orig_hdr.add_theme_font_size_override("font_size", 12)
    left_list_box.add_child(orig_hdr)

    var orig: Dictionary = sess.origin
    var od: Vector2i = orig.get("dims", Vector2i.ZERO)
    var oar := float(od.x) / float(od.y) if od.y > 0 else 0.0
    var o_kind_vi := "Chuẩn M1" if String(orig.source_kind) == "canonical_m1" else "Tệp cục bộ"
    var orig_meta := Label.new()
    orig_meta.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    orig_meta.text = "%s · %s (%dx%d · tỷ lệ %.2f)" % [o_kind_vi, String(orig.source_path).get_file(), od.x, od.y, oar]
    orig_meta.add_theme_color_override("font_color", COL_TEXT)
    orig_meta.add_theme_font_size_override("font_size", 11)
    left_list_box.add_child(orig_meta)

    var orig_row := HBoxContainer.new()
    orig_row.add_theme_constant_override("separation", 4)
    left_list_box.add_child(orig_row)

    var pick_orig_btn := Button.new()
    pick_orig_btn.text = "Nhập ảnh gốc..."
    pick_orig_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _style_button(pick_orig_btn)
    pick_orig_btn.pressed.connect(func(): _open_fv_image_picker("origin"))
    orig_row.add_child(pick_orig_btn)

    var rst_orig_btn := Button.new()
    rst_orig_btn.text = "Gốc M1"
    rst_orig_btn.disabled = (String(orig.source_kind) == "canonical_m1")
    _style_button(rst_orig_btn)
    rst_orig_btn.pressed.connect(func():
        four_views_ws.restore_canonical_origin(current_sample_id)
        _refresh_four_views_ui(true)
    )
    orig_row.add_child(rst_orig_btn)

    var use_front_btn := Button.new()
    use_front_btn.text = "Dùng ảnh gốc làm góc Trước"
    use_front_btn.tooltip_text = "Chỉ gán khi người dùng chủ động xác nhận ảnh gốc là chính diện"
    _style_button(use_front_btn, true)
    use_front_btn.pressed.connect(func():
        var r := four_views_ws.assign_origin_as_front(current_sample_id)
        if bool(r.ok):
            fv_selected_slot_id = "front"
            _refresh_four_views_ui(false)
            status_bar_label.text = "Đã gán bản sao ảnh gốc làm góc Trước (ảnh gốc vẫn giữ nguyên vẹn)."
    )
    left_list_box.add_child(use_front_btn)

    left_list_box.add_child(HSeparator.new())

    # 2. 2x2 Sheet & Swap actions
    var act_hdr := Label.new()
    act_hdr.text = "2. Nhập bảng 2×2 & Đổi vị trí ô:"
    act_hdr.add_theme_color_override("font_color", COL_MINT)
    act_hdr.add_theme_font_size_override("font_size", 12)
    left_list_box.add_child(act_hdr)

    var sheet_btn := Button.new()
    sheet_btn.text = "Nhập bảng 2×2 (xem trước & gán)..."
    _style_button(sheet_btn, true)
    sheet_btn.pressed.connect(func(): _open_fv_image_picker("sheet_2x2"))
    left_list_box.add_child(sheet_btn)

    var swap_row := HBoxContainer.new()
    swap_row.add_theme_constant_override("separation", 4)
    left_list_box.add_child(swap_row)

    var swap_lr_btn := Button.new()
    swap_lr_btn.text = "Đổi Trái ↔ Phải"
    swap_lr_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _style_button(swap_lr_btn)
    swap_lr_btn.pressed.connect(func():
        if four_views_ws.swap_slots(current_sample_id, "left_side", "right_side"):
            _refresh_four_views_ui(false)
            status_bar_label.text = "Đã đổi chỗ ô Nghiêng trái ↔ Nghiêng phải."
    )
    swap_row.add_child(swap_lr_btn)

    var swap_fb_btn := Button.new()
    swap_fb_btn.text = "Đổi Trước ↔ Sau"
    swap_fb_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _style_button(swap_fb_btn)
    swap_fb_btn.pressed.connect(func():
        if four_views_ws.swap_slots(current_sample_id, "front", "back"):
            _refresh_four_views_ui(false)
            status_bar_label.text = "Đã đổi chỗ ô Trước ↔ Sau."
    )
    swap_row.add_child(swap_fb_btn)

    left_list_box.add_child(HSeparator.new())

    # 3. Four slots list
    var sl_hdr := Label.new()
    sl_hdr.text = "3. Bốn ô góc nhìn (chọn để xem/nhập):"
    sl_hdr.add_theme_color_override("font_color", COL_MINT)
    sl_hdr.add_theme_font_size_override("font_size", 12)
    left_list_box.add_child(sl_hdr)

    for sid: String in FourViewsWorkspace.SLOT_ORDER:
        var sl: Dictionary = sess.slots[sid]
        var st := String(sl.status)
        var badge := "○ Trống"
        if st == "assigned":
            var sd: Vector2i = sl.dims
            badge = ("✓ %dx%d" if bool(sl.reviewed) else "● %dx%d") % [sd.x, sd.y]
        elif st == "missing":
            badge = "⚠ Thiếu tệp"
        var btn := Button.new()
        btn.toggle_mode = true
        btn.button_pressed = (sid == fv_selected_slot_id)
        btn.alignment = HORIZONTAL_ALIGNMENT_LEFT
        btn.clip_text = true
        btn.text = "%s · %s" % [FourViewsWorkspace.slot_short(sid), badge]
        btn.tooltip_text = FourViewsWorkspace.slot_label(sid)
        _style_button(btn, sid == fv_selected_slot_id)
        var sid_copy := sid
        btn.pressed.connect(func(): _select_fv_slot(sid_copy))
        left_list_box.add_child(btn)

func _refresh_four_views_ui(reset_camera: bool = false) -> void:
    if current_asset_type != "character" or current_mode != "four_views":
        return
    _rebuild_four_views_left_panel()
    _refresh_fv_slot_bar()
    _refresh_viewport(reset_camera)
    _refresh_right_panel()
    _refresh_status_bar()

func _refresh_fv_slot_bar() -> void:
    if not four_views_ws.has_session(current_sample_id):
        fv_slot_info_label.text = "Chưa có dữ liệu 4 góc nhìn."
        fv_reviewed_cb.disabled = true
        fv_replace_btn.disabled = true
        fv_relink_btn.visible = false
        fv_unlink_btn.disabled = true
        return
    var sess := four_views_ws.get_session(current_sample_id)
    var sl: Dictionary = sess.slots[fv_selected_slot_id]
    var st := String(sl.status)
    var lbl := FourViewsWorkspace.slot_short(fv_selected_slot_id)
    _suppress_ui_signals = true
    fv_reviewed_cb.button_pressed = bool(sl.reviewed)
    _suppress_ui_signals = false
    if st == "assigned":
        var d: Vector2i = sl.dims
        var ar := float(d.x) / float(d.y) if d.y > 0 else 0.0
        var src_n := String(sl.source_path).get_file()
        fv_slot_info_label.text = "Ô %s: %dx%d (tỷ lệ %.2f) · %s · %s" % [lbl, d.x, d.y, ar, src_n, "Đã xem xét" if bool(sl.reviewed) else "Chưa xem xét"]
        fv_reviewed_cb.disabled = false
        fv_replace_btn.disabled = false
        fv_relink_btn.visible = false
        fv_unlink_btn.disabled = false
    elif st == "missing":
        fv_slot_info_label.text = "Ô %s: ⚠ THIẾU/HỎNG TỆP (%s)" % [lbl, String(sl.rel_path)]
        fv_reviewed_cb.disabled = true
        fv_replace_btn.disabled = false
        fv_relink_btn.visible = true
        fv_unlink_btn.disabled = false
    else:
        fv_slot_info_label.text = "Ô %s: Trống — bấm 'Nhập / Thay' hoặc nhập bảng 2×2" % FourViewsWorkspace.slot_label(fv_selected_slot_id)
        fv_reviewed_cb.disabled = true
        fv_replace_btn.disabled = false
        fv_relink_btn.visible = false
        fv_unlink_btn.disabled = true

func select_asset_type(type_id: String) -> void:
    current_asset_type = type_id
    for tid: String in asset_buttons:
        (asset_buttons[tid] as Button).set_pressed_no_signal(tid == type_id)

    var info := AssetTypes.get_by_id(type_id)
    if not bool(info.get("supported", false)):
        _clear_error()
        _clear_sample_runtime_state()
        sample_option.disabled = true
        mode_static_btn.disabled = true
        mode_pivot_test_btn.disabled = true
        mode_paint_btn.disabled = true
        mode_motion_btn.disabled = true
        mode_four_views_btn.disabled = true
        save_project_btn.disabled = true
        open_project_btn.disabled = true
        vp_overlay_btn.visible = false
        pt_gap_toggle_btn.visible = false
        vp_compare_orig_btn.disabled = true
        paint_view_option.visible = false
        paint_hint_btn.visible = false
        fv_view_option.visible = false
        restore_layers_btn.disabled = true
        clear_solo_btn.disabled = true
        left_actions_box.visible = false
        transport_panel.visible = false
        pivot_test_panel.visible = false
        fv_slot_panel.visible = false
        paint_bar_panel.visible = false
        if right_detail_card != null:
            right_detail_card.visible = true
        if right_scope_card != null:
            right_scope_card.visible = true
        if pivot_card != null:
            pivot_card.visible = false
        if fv_prompt_card != null:
            fv_prompt_card.visible = false
        if fv_diag_card != null:
            fv_diag_card.visible = false
        if gap_card != null:
            gap_card.visible = false
        if paint_card != null:
            paint_card.visible = false
        canvas.set_paint_state(false, paint_tool_id, paint_brush_radius, paint_brush_color)
        left_title.text = "%s · Chưa hỗ trợ" % String(info.title)
        left_scope_label.text = String(info.note)
        mode_badge_label.text = "%s · CHƯA HỖ TRỢ" % String(info.title).to_upper()
        source_label.text = "Nguồn: Không áp dụng (loại %s chưa hỗ trợ)" % String(info.title)
        canvas.clear_view("%s (%s)\n\nCHƯA HỖ TRỢ\n%s" % [String(info.title), String(info.subtitle), String(info.note)])
        right_detail_label.text = "Loại tài sản: %s (%s)\nTrạng thái: Chưa hỗ trợ\nKhông tự áp khớp người lên loại tài sản này." % [String(info.title), String(info.subtitle)]
        right_scope_label.text = String(info.note) + "\n\nChọn lại Character ở thanh trên để xem dữ liệu M1 / M1-04."
        _refresh_m1_05_card()
        var dirty_note := ""
        var d_parts: PackedStringArray = PackedStringArray()
        for pid: String in pivot_ws.get_dirty_sample_ids():
            d_parts.append("%s(tâm)" % pid)
        for fid: String in four_views_ws.get_dirty_sample_ids():
            d_parts.append("%s(4góc)" % fid)
        for ptid: String in paint_ws.get_dirty_sample_ids():
            d_parts.append("%s(vẽ)" % ptid)
        if not d_parts.is_empty():
            dirty_note = " | Phiên Character chưa lưu: %s" % ", ".join(d_parts)
        status_bar_label.text = "Loại: %s · Chưa hỗ trợ%s | Chọn Character để tiếp tục." % [String(info.title), dirty_note]
        return

    # Supported Character type
    sample_option.disabled = false
    mode_static_btn.disabled = false
    mode_pivot_test_btn.disabled = false
    mode_paint_btn.disabled = false
    mode_motion_btn.disabled = false
    mode_four_views_btn.disabled = false
    save_project_btn.disabled = false
    open_project_btn.disabled = false
    select_sample(current_sample_id)

func select_sample(sample_id: String) -> void:
    var t0 := Time.get_ticks_usec()
    current_sample_id = sample_id
    _suppress_ui_signals = true
    sample_option.select(0 if sample_id == "front" else 1)
    _suppress_ui_signals = false

    _clear_error()
    _clear_sample_runtime_state()

    # Load static M1 sample
    var s_res := CharLoader.load_static_sample(m1_dir, sample_id)
    if s_res.ok:
        static_data = s_res
        pivot_ws.init_sample(static_data)
        four_views_ws.init_sample(static_data, current_asset_type)
        paint_ws.init_sample(static_data, current_asset_type)
        paint_hint_overlay_img = null
        paint_hint_rotating_layer = ""
        paint_hint_angle_deg = 0.0
        for item: Dictionary in static_data.layers:
            visible_map[String(item.id)] = true
        if static_data.layers.size() > 0:
            selected_layer_id = String(static_data.layers[static_data.layers.size() - 1].id)
            if sample_id == "crossed":
                selected_layer_id = "rear_hem"
    else:
        static_data = s_res
        _show_error(String(s_res.error_path), String(s_res.error_msg))

    # Reload/verify motion catalog for current sample
    if motion_catalog.is_empty():
        motion_catalog = CharLoader.load_motion_catalog(m1_04_dir)
    if motion_catalog.ok:
        var subjs: Array = motion_catalog.subjects_by_char.get(sample_id, [])
        if subjs.size() > 0:
            current_subject_id = String(subjs[0].id)
            current_preset_idx = 0
            current_frame_idx = 0

    last_switch_ms = snappedf(float(Time.get_ticks_usec() - t0) / 1000.0, 0.01)
    select_mode(current_mode)

func select_mode(mode_id: String) -> void:
    var prev_mode := current_mode
    current_mode = mode_id
    is_playing = false
    _reset_pivot_test_runtime()
    mode_static_btn.set_pressed_no_signal(mode_id == "static")
    mode_pivot_test_btn.set_pressed_no_signal(mode_id == "pivot_test")
    mode_paint_btn.set_pressed_no_signal(mode_id == "paint")
    mode_motion_btn.set_pressed_no_signal(mode_id == "motion")
    mode_four_views_btn.set_pressed_no_signal(mode_id == "four_views")
    _style_button(mode_static_btn, mode_id == "static")
    _style_button(mode_pivot_test_btn, mode_id == "pivot_test")
    _style_button(mode_paint_btn, mode_id == "paint")
    _style_button(mode_motion_btn, mode_id == "motion")
    _style_button(mode_four_views_btn, mode_id == "four_views")

    if current_asset_type != "character":
        return

    _clear_error()
    var is_fv := (mode_id == "four_views")
    var is_pt := (mode_id == "pivot_test")
    var is_pnt := (mode_id == "paint")
    fv_slot_panel.visible = is_fv
    fv_view_option.visible = is_fv
    pt_gap_toggle_btn.visible = is_pt
    paint_bar_panel.visible = is_pnt
    paint_view_option.visible = is_pnt
    paint_hint_btn.visible = is_pnt
    if right_detail_card != null:
        right_detail_card.visible = (not is_fv) and (not is_pnt)
    if right_scope_card != null:
        right_scope_card.visible = (not is_fv) and (not is_pnt)
    if fv_prompt_card != null:
        fv_prompt_card.visible = is_fv
    if fv_diag_card != null:
        fv_diag_card.visible = is_fv
    if gap_card != null:
        gap_card.visible = is_pt
    if paint_card != null:
        paint_card.visible = is_pnt
    if not is_pt:
        _clear_gap_analysis_state()
    if not is_pnt:
        canvas.set_paint_state(false, paint_tool_id, paint_brush_radius, paint_brush_color)
    if mode_id == "static":
        transport_panel.visible = false
        pivot_test_panel.visible = false
        left_actions_box.visible = true
        vp_overlay_btn.visible = true
        vp_compare_orig_btn.visible = true
        if pivot_card != null:
            pivot_card.visible = true
        if not static_data.get("ok", false):
            _show_error(String(static_data.get("error_path", m1_dir)), String(static_data.get("error_msg", "Không đọc được mẫu tĩnh.")))
            restore_layers_btn.disabled = true
            clear_solo_btn.disabled = true
            vp_overlay_btn.disabled = true
            vp_compare_orig_btn.disabled = true
            save_project_btn.disabled = true
            open_project_btn.disabled = true
            left_title.text = "Cây lớp · Lỗi dữ liệu (%s)" % current_sample_id
            left_scope_label.text = "Không tải được dữ liệu lớp tĩnh cho mẫu này. Hãy chọn mẫu hợp lệ hoặc kiểm tra đường dẫn báo lỗi."
            _clear_left_list()
            canvas.clear_view("Không thể hiển thị mẫu tĩnh '%s'.\nVui lòng chọn mẫu hợp lệ ở thanh trên." % current_sample_id)
        else:
            restore_layers_btn.disabled = false
            clear_solo_btn.disabled = false
            vp_overlay_btn.disabled = false
            vp_compare_orig_btn.disabled = false
            save_project_btn.disabled = false
            open_project_btn.disabled = false
            _rebuild_static_left_panel()
            _refresh_viewport(prev_mode != "pivot_test")
        mode_badge_label.text = "LỚP TĨNH · M1 (%s)" % current_sample_id.to_upper()
        source_label.text = "Nguồn lớp tĩnh: %s" % m1_dir.path_join(current_sample_id)
    elif mode_id == "pivot_test":
        transport_panel.visible = false
        pivot_test_panel.visible = true
        left_actions_box.visible = true
        vp_overlay_btn.visible = true
        vp_compare_orig_btn.visible = false
        if pivot_card != null:
            pivot_card.visible = false
        if not static_data.get("ok", false):
            _show_error(String(static_data.get("error_path", m1_dir)), String(static_data.get("error_msg", "Không đọc được mẫu tĩnh.")))
            restore_layers_btn.disabled = true
            clear_solo_btn.disabled = true
            vp_overlay_btn.disabled = true
            save_project_btn.disabled = true
            open_project_btn.disabled = true
            _set_pivot_test_controls_enabled(false)
            left_title.text = "Thử điểm xoay · Lỗi dữ liệu (%s)" % current_sample_id
            left_scope_label.text = "Không tải được dữ liệu lớp tĩnh cho mẫu này."
            _clear_left_list()
            canvas.clear_view("Không thể thử điểm xoay trên mẫu '%s'." % current_sample_id)
        else:
            restore_layers_btn.disabled = false
            clear_solo_btn.disabled = false
            vp_overlay_btn.disabled = false
            save_project_btn.disabled = false
            open_project_btn.disabled = false
            _rebuild_static_left_panel()
            var can_rot := pivot_ws.is_editable(current_sample_id, selected_layer_id)
            _set_pivot_test_controls_enabled(can_rot)
            _rebuild_pivot_test_stack()
            _refresh_viewport(prev_mode != "static")
        mode_badge_label.text = "THỬ ĐIỂM XOAY · 1 LỚP QUAY CỨNG (%s)" % current_sample_id.to_upper()
        source_label.text = "Thử quay cứng 1 lớp trên ảnh tĩnh: %s" % m1_dir.path_join(current_sample_id)
    elif mode_id == "paint":
        transport_panel.visible = false
        pivot_test_panel.visible = false
        left_actions_box.visible = true
        vp_overlay_btn.visible = false
        vp_compare_orig_btn.visible = false
        if pivot_card != null:
            pivot_card.visible = false
        if not static_data.get("ok", false) or not paint_ws.has_session(current_sample_id):
            _show_error(String(static_data.get("error_path", m1_dir)), String(static_data.get("error_msg", "Không đọc được mẫu tĩnh nguồn.")))
            save_project_btn.disabled = true
            open_project_btn.disabled = true
            paint_bar_panel.visible = false
            _clear_left_list()
            canvas.clear_view("Không thể mở Vẽ lớp cho mẫu '%s'." % current_sample_id)
        else:
            restore_layers_btn.disabled = false
            clear_solo_btn.disabled = false
            save_project_btn.disabled = false
            open_project_btn.disabled = false
            _suppress_ui_signals = true
            var pvm := 0 if paint_view_mode == "edited" else (1 if paint_view_mode == "compare_orig" else 2)
            paint_view_option.select(pvm)
            paint_hint_btn.button_pressed = paint_show_hint
            _suppress_ui_signals = false
            _rebuild_static_left_panel()
            _refresh_viewport(prev_mode != "static" and prev_mode != "pivot_test")
            _sync_canvas_paint_state()
        mode_badge_label.text = "VẼ & CHỈNH MASK · TỌA ĐỘ 0° (%s)" % current_sample_id.to_upper()
        source_label.text = "Bản vẽ tách riêng (không sửa ảnh chuẩn M1): %s" % paint_dir
    elif mode_id == "four_views":
        transport_panel.visible = false
        pivot_test_panel.visible = false
        left_actions_box.visible = false
        vp_overlay_btn.visible = false
        vp_compare_orig_btn.visible = false
        if pivot_card != null:
            pivot_card.visible = false
        if not static_data.get("ok", false) or not four_views_ws.has_session(current_sample_id):
            _show_error(String(static_data.get("error_path", m1_dir)), String(static_data.get("error_msg", "Không đọc được mẫu tĩnh nguồn.")))
            save_project_btn.disabled = true
            open_project_btn.disabled = true
            fv_slot_panel.visible = false
            _clear_left_list()
            left_title.text = "Bốn góc nhìn · Lỗi dữ liệu (%s)" % current_sample_id
            left_scope_label.text = "Không tải được dữ liệu nguồn cho mẫu này."
            canvas.clear_view("Không thể mở Bốn góc nhìn cho mẫu '%s'." % current_sample_id)
        else:
            save_project_btn.disabled = false
            open_project_btn.disabled = false
            _suppress_ui_signals = true
            var vm_idx := 0 if fv_view_mode == "grid" else (1 if fv_view_mode == "slot" else 2)
            fv_view_option.select(vm_idx)
            _suppress_ui_signals = false
            _rebuild_four_views_left_panel()
            _refresh_fv_slot_bar()
            _refresh_viewport(true)
        mode_badge_label.text = "BỐN GÓC NHÌN CẤP 1 · NGOẠI TUYẾN (%s)" % current_sample_id.to_upper()
        source_label.text = "Bộ tham chiếu 4 góc (không sửa M1/M1-04/M1-05): %s" % four_views_dir
    else:
        left_actions_box.visible = false
        vp_overlay_btn.visible = false
        vp_compare_orig_btn.visible = false
        pivot_test_panel.visible = false
        transport_panel.visible = true
        if pivot_card != null:
            pivot_card.visible = false
        save_project_btn.disabled = not static_data.get("ok", false)
        open_project_btn.disabled = not static_data.get("ok", false)
        if not motion_catalog.get("ok", false):
            _show_error(String(motion_catalog.get("error_path", m1_04_dir)), String(motion_catalog.get("error_msg", "Không đọc được dữ liệu chuyển động M1-04.")))
            _set_transport_enabled(false)
            left_title.text = "Chuyển động M1-04 · Lỗi dữ liệu"
            left_scope_label.text = "Không tải được dữ liệu chuyển động M1-04. Hãy kiểm tra đường dẫn báo lỗi hoặc chuyển về Lớp tĩnh."
            _clear_left_list()
            canvas.clear_view("Không thể phát khung chuyển động M1-04.\nKiểm tra đường dẫn báo lỗi ở thanh trên hoặc chuyển về Lớp tĩnh.")
        else:
            var subjs: Array = motion_catalog.subjects_by_char.get(current_sample_id, [])
            if subjs.is_empty():
                _show_error(m1_04_dir, "Không có đối tượng chuyển động M1-04 cho mẫu '%s'." % current_sample_id)
                _set_transport_enabled(false)
                left_title.text = "Chuyển động M1-04 · Trống"
                left_scope_label.text = "Không có đối tượng chuyển động cho mẫu '%s'." % current_sample_id
                _clear_left_list()
                canvas.clear_view("Không có khung chuyển động cho mẫu '%s'." % current_sample_id)
            else:
                if not motion_catalog.subjects.has(current_subject_id) or String(motion_catalog.subjects[current_subject_id].character) != current_sample_id:
                    current_subject_id = String(subjs[0].id)
                    current_preset_idx = 0
                    current_frame_idx = 0
                _set_transport_enabled(true)
                _rebuild_motion_left_panel()
                _sync_motion_slider()
                _refresh_viewport(true)
        mode_badge_label.text = "PHÁT KHUNG M1-04 (KHÔNG CHẠY AI)"
        source_label.text = "Nguồn chuyển động: %s" % m1_04_dir

    _refresh_right_panel()
    _refresh_status_bar()

func _set_transport_enabled(enabled: bool) -> void:
    play_btn.disabled = not enabled
    pause_btn.disabled = not enabled
    reset_frame_btn.disabled = not enabled
    frame_slider.editable = enabled
    compare_option.disabled = not enabled

func _rebuild_static_left_panel() -> void:
    _clear_left_list()
    var layers: Array = static_data.layers
    left_title.text = "Cây lớp (%d lớp · trên → dưới)" % layers.size()
    left_scope_label.text = String(static_data.scope_note)

    # Display top-to-bottom (highest z-order first)
    for i in range(layers.size() - 1, -1, -1):
        var item: Dictionary = layers[i]
        var lid := String(item.id)
        var row := HBoxContainer.new()
        row.add_theme_constant_override("separation", 4)
        left_list_box.add_child(row)

        var cb := CheckBox.new()
        cb.button_pressed = bool(visible_map.get(lid, true))
        cb.tooltip_text = "Hiện / ẩn lớp " + String(item.label)
        cb.toggled.connect(func(on: bool):
            if _suppress_ui_signals:
                return
            set_layer_visible(lid, on)
        )
        row.add_child(cb)
        layer_checkboxes[lid] = cb

        var sel_btn := Button.new()
        sel_btn.toggle_mode = true
        sel_btn.button_pressed = (lid == selected_layer_id)
        sel_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        sel_btn.alignment = HORIZONTAL_ALIGNMENT_LEFT
        sel_btn.clip_text = true
        sel_btn.text = "%s (z=%d)" % [String(item.label), int(item.z_order)]
        _style_button(sel_btn, lid == selected_layer_id)
        sel_btn.pressed.connect(func(): select_layer(lid))
        row.add_child(sel_btn)
        layer_select_buttons[lid] = sel_btn

        var solo_btn := Button.new()
        solo_btn.toggle_mode = true
        solo_btn.button_pressed = (lid == solo_layer_id)
        solo_btn.text = "Riêng"
        solo_btn.tooltip_text = "Xem riêng lớp " + String(item.label)
        _style_button(solo_btn, lid == solo_layer_id)
        solo_btn.pressed.connect(func(): set_solo_layer("" if solo_layer_id == lid else lid))
        row.add_child(solo_btn)
        layer_solo_buttons[lid] = solo_btn

func _rebuild_motion_left_panel() -> void:
    _clear_left_list()
    var subjs: Array = motion_catalog.subjects_by_char.get(current_sample_id, [])
    left_title.text = "Chuyển động M1-04 (%s)" % current_sample_id
    if current_sample_id == "front":
        left_scope_label.text = "Hai tay front thử riêng rẽ (4 + 4 kịch bản). Chưa hỗ trợ phát đồng thời hai tay."
    else:
        left_scope_label.text = "Crossed chỉ thử tà sau (2 kịch bản). Tay, túi và vũ khí giữ tĩnh."

    var subj_hdr := Label.new()
    subj_hdr.text = "1. Bộ phận:"
    subj_hdr.add_theme_color_override("font_color", COL_MUTED)
    subj_hdr.add_theme_font_size_override("font_size", 12)
    left_list_box.add_child(subj_hdr)

    for s: Dictionary in subjs:
        var sid := String(s.id)
        var btn := Button.new()
        btn.toggle_mode = true
        btn.button_pressed = (sid == current_subject_id)
        btn.alignment = HORIZONTAL_ALIGNMENT_LEFT
        btn.text = "%s (%d kịch bản)" % [String(s.title), (s.presets as Array).size()]
        _style_button(btn, sid == current_subject_id)
        btn.pressed.connect(func(): select_motion_subject(sid))
        left_list_box.add_child(btn)

    var sep := HSeparator.new()
    left_list_box.add_child(sep)

    var pre_hdr := Label.new()
    pre_hdr.text = "2. Kịch bản chuyển động:"
    pre_hdr.add_theme_color_override("font_color", COL_MUTED)
    pre_hdr.add_theme_font_size_override("font_size", 12)
    left_list_box.add_child(pre_hdr)

    var cur_s: Dictionary = motion_catalog.subjects[current_subject_id]
    var presets: Array = cur_s.presets
    for pi in range(presets.size()):
        var p: Dictionary = presets[pi]
        var btn := Button.new()
        btn.toggle_mode = true
        btn.button_pressed = (pi == current_preset_idx)
        btn.alignment = HORIZONTAL_ALIGNMENT_LEFT
        btn.text = "%s (%d khung)" % [String(p.label), int(p.frame_count)]
        _style_button(btn, pi == current_preset_idx)
        var idx_copy := pi
        btn.pressed.connect(func(): select_motion_preset(idx_copy))
        left_list_box.add_child(btn)

func select_layer(layer_id: String) -> void:
    var changed := (selected_layer_id != layer_id)
    selected_layer_id = layer_id
    for lid: String in layer_select_buttons:
        var b: Button = layer_select_buttons[lid]
        b.set_pressed_no_signal(lid == layer_id)
        _style_button(b, lid == layer_id)
    if current_mode == "pivot_test":
        if changed:
            _reset_pivot_test_runtime()
        var can_rot := pivot_ws.is_editable(current_sample_id, selected_layer_id)
        _set_pivot_test_controls_enabled(can_rot)
        _rebuild_pivot_test_stack()
        _refresh_viewport(false)
    elif current_mode == "paint":
        _sync_canvas_paint_state()
        _refresh_viewport(false)
    else:
        _refresh_canvas_overlays()
    _refresh_right_panel()
    _refresh_status_bar()

func set_layer_visible(layer_id: String, is_vis: bool) -> void:
    visible_map[layer_id] = is_vis
    if not solo_layer_id.is_empty():
        solo_layer_id = ""
        for lid: String in layer_solo_buttons:
            var sb: Button = layer_solo_buttons[lid]
            sb.set_pressed_no_signal(false)
            _style_button(sb, false)
    if current_mode == "pivot_test":
        _rebuild_pivot_test_stack()
    _refresh_viewport(false)
    _refresh_right_panel()
    _refresh_status_bar()

func set_solo_layer(layer_id: String) -> void:
    var prev_sel := selected_layer_id
    solo_layer_id = layer_id
    if not layer_id.is_empty():
        selected_layer_id = layer_id
    for lid: String in layer_solo_buttons:
        var sb: Button = layer_solo_buttons[lid]
        sb.set_pressed_no_signal(lid == solo_layer_id)
        _style_button(sb, lid == solo_layer_id)
    for lid: String in layer_select_buttons:
        var b: Button = layer_select_buttons[lid]
        b.set_pressed_no_signal(lid == selected_layer_id)
        _style_button(b, lid == selected_layer_id)
    if current_mode == "pivot_test":
        if selected_layer_id != prev_sel:
            _reset_pivot_test_runtime()
        _set_pivot_test_controls_enabled(pivot_ws.is_editable(current_sample_id, selected_layer_id))
        _rebuild_pivot_test_stack()
    _refresh_viewport(false)
    _refresh_right_panel()
    _refresh_status_bar()

func restore_all_layers() -> void:
    solo_layer_id = ""
    _suppress_ui_signals = true
    for lid: String in visible_map.keys():
        visible_map[lid] = true
        if layer_checkboxes.has(lid):
            (layer_checkboxes[lid] as CheckBox).button_pressed = true
    for lid: String in layer_solo_buttons:
        var sb: Button = layer_solo_buttons[lid]
        sb.button_pressed = false
        _style_button(sb, false)
    _suppress_ui_signals = false
    if current_mode == "pivot_test":
        _rebuild_pivot_test_stack()
    _refresh_viewport(false)
    _refresh_right_panel()
    _refresh_status_bar()

func select_motion_subject(subject_id: String) -> void:
    if not motion_catalog.get("ok", false) or not motion_catalog.subjects.has(subject_id):
        return
    is_playing = false
    current_subject_id = subject_id
    current_preset_idx = 0
    current_frame_idx = 0
    motion_frame_cache.clear()
    _rebuild_motion_left_panel()
    _sync_motion_slider()
    _refresh_viewport(false)
    _refresh_right_panel()
    _refresh_status_bar()

func select_motion_preset(preset_idx: int) -> void:
    if not motion_catalog.get("ok", false) or not motion_catalog.subjects.has(current_subject_id):
        return
    var presets: Array = motion_catalog.subjects[current_subject_id].presets
    current_preset_idx = clampi(preset_idx, 0, presets.size() - 1)
    current_frame_idx = 0
    is_playing = false
    motion_frame_cache.clear()
    _rebuild_motion_left_panel()
    _sync_motion_slider()
    _refresh_viewport(false)
    _refresh_right_panel()
    _refresh_status_bar()

func _sync_motion_slider() -> void:
    var p := _get_current_preset()
    if p.is_empty():
        return
    var nf := int(p.frame_count)
    _suppress_ui_signals = true
    frame_slider.min_value = 0
    frame_slider.max_value = max(0, nf - 1)
    frame_slider.value = clampi(current_frame_idx, 0, max(0, nf - 1))
    _suppress_ui_signals = false

func _get_current_preset() -> Dictionary:
    if not motion_catalog.get("ok", false) or not motion_catalog.subjects.has(current_subject_id):
        return {}
    var presets: Array = motion_catalog.subjects[current_subject_id].presets
    if current_preset_idx < 0 or current_preset_idx >= presets.size():
        return {}
    return presets[current_preset_idx]

func set_playing(playing: bool) -> void:
    is_playing = playing
    _play_accum = 0.0
    _refresh_status_bar()

func reset_motion_to_neutral() -> void:
    is_playing = false
    set_motion_frame(0)

func set_motion_frame(idx: int) -> void:
    var p := _get_current_preset()
    if p.is_empty():
        return
    var nf := int(p.frame_count)
    current_frame_idx = clampi(idx, 0, max(0, nf - 1))
    _suppress_ui_signals = true
    frame_slider.value = current_frame_idx
    _suppress_ui_signals = false
    _refresh_viewport(false)
    _refresh_right_panel()
    _refresh_status_bar()

func _get_motion_pair(preset_info: Dictionary, fidx: int) -> Dictionary:
    var key := "%s_%s_%02d" % [current_subject_id, String(preset_info.id), fidx]
    if motion_frame_cache.has(key):
        return motion_frame_cache[key]
    var res := CharLoader.load_motion_frame_pair(preset_info, fidx)
    if res.ok:
        motion_frame_cache[key] = res
    return res

func _refresh_viewport(reset_camera: bool) -> void:
    if current_asset_type != "character":
        return
    if current_mode == "static":
        if not static_data.get("ok", false):
            return
        var composed := CharLoader.compose_layers(static_data, visible_map, solo_layer_id, true)
        if static_view_mode == "compare_orig":
            var title_r := "Ảnh ghép hiện tại" if solo_layer_id.is_empty() else ("Xem riêng: " + CharLoader.caption_part(solo_layer_id))
            canvas.set_pair_images(static_data.original, "Ảnh gốc (original.png)", composed, title_r, reset_camera)
            _refresh_canvas_overlays()
        else:
            var title_s := "Lớp tĩnh · Ảnh ghép (%s)" % current_sample_id
            if not solo_layer_id.is_empty():
                title_s = "Lớp tĩnh · Xem riêng: %s" % CharLoader.caption_part(solo_layer_id)
            if pivot_ws.has_edits_from_canonical(current_sample_id):
                title_s += " · BẢN CHỈNH ĐIỂM XOAY THỬ"
            canvas.set_single_image(composed, title_s, reset_camera)
            _refresh_canvas_overlays()
    elif current_mode == "pivot_test":
        if not static_data.get("ok", false):
            return
        if pt_layer_stack.is_empty() or String(pt_layer_stack.get("layer_id", "")) != selected_layer_id or String(pt_layer_stack.get("sample_id", "")) != current_sample_id:
            _rebuild_pivot_test_stack()
        var can_rot := pivot_ws.is_editable(current_sample_id, selected_layer_id)
        if not can_rot:
            var composed_plain := CharLoader.compose_layers(static_data, visible_map, solo_layer_id, true)
            pt_last_render = {"image": composed_plain, "out_of_bounds": false, "clipped_boundary_points": 0, "elapsed_ms": 0.0}
            _clear_gap_analysis_state()
            pt_status_label.text = "Lớp '%s' không hỗ trợ thử xoay" % CharLoader.caption_part(selected_layer_id)
            pt_status_label.add_theme_color_override("font_color", COL_GOLD)
            canvas.set_single_image(composed_plain, "Thử điểm xoay · Lớp %s giữ tĩnh" % CharLoader.caption_part(selected_layer_id), reset_camera)
            _refresh_canvas_overlays()
            return
        var active_piv := get_pivot_test_active_pivot()
        pt_last_render = pivot_preview.render_preview_frame(pt_layer_stack, active_piv, pt_angle_deg)
        var src_vi := "Tâm gốc chuẩn" if pt_use_base_pivot else "Tâm đã chỉnh"
        var oob := bool(pt_last_render.out_of_bounds)
        var clip_n := int(pt_last_render.clipped_boundary_points)
        if oob:
            pt_status_label.text = "⚠ VƯỢT BIÊN (%d điểm) · %s (%d,%d) · %+.1f°" % [clip_n, src_vi, active_piv.x, active_piv.y, pt_angle_deg]
            pt_status_label.add_theme_color_override("font_color", Color("ff8fa3"))
        else:
            pt_status_label.text = "%s · %s (%d,%d) · %+.1f° · %.1f ms" % [CharLoader.caption_part(selected_layer_id), src_vi, active_piv.x, active_piv.y, pt_angle_deg, float(pt_last_render.elapsed_ms)]
            pt_status_label.add_theme_color_override("font_color", COL_GOLD if pt_use_base_pivot else COL_MINT)
        var title_pt := "Thử điểm xoay trực tiếp · %s · %s (%d,%d) · %+.1f°" % [CharLoader.caption_part(selected_layer_id), src_vi, active_piv.x, active_piv.y, pt_angle_deg]
        if oob:
            title_pt += " · ⚠ VƯỢT BIÊN"
        canvas.set_single_image(pt_last_render.image as Image, title_pt, reset_camera)
        _update_gap_analysis_for_current_frame()
        _refresh_canvas_overlays()
    elif current_mode == "paint":
        if not static_data.get("ok", false):
            return
        var eff_data := _get_effective_static_data(true)
        var edited_comp := CharLoader.compose_layers(eff_data, visible_map, solo_layer_id, true)
        var orig_comp := CharLoader.compose_layers(static_data, visible_map, solo_layer_id, true)
        var target_lbl := CharLoader.caption_part(selected_layer_id)
        if paint_view_mode == "compare_orig":
            canvas.set_pair_images(orig_comp, "Ảnh chuẩn M1 (0°)", edited_comp, "Bản vẽ & mask chỉnh (%s)" % target_lbl, reset_camera)
            canvas.set_analysis_overlay(false, null, Rect2i(), "")
        elif paint_view_mode == "compare_ref":
            var ref_im: Image = null
            var ref_title := "Tham chiếu 4 góc (trống)"
            if four_views_ws.has_session(current_sample_id):
                var fvs := four_views_ws.get_session(current_sample_id)
                for sid_r: String in FourViewsWorkspace.SLOT_ORDER:
                    var sl_r: Dictionary = fvs.slots[sid_r]
                    if String(sl_r.status) == "assigned" and sl_r.image != null:
                        ref_im = sl_r.image
                        ref_title = "Tham chiếu 4 góc · %s" % FourViewsWorkspace.slot_short(sid_r)
                        break
                if ref_im == null and fvs.origin.get("image", null) != null:
                    ref_im = fvs.origin.image
                    ref_title = "Tham chiếu · Ảnh gốc"
            if ref_im == null:
                ref_im = static_data.original
            canvas.set_pair_images(ref_im, ref_title, edited_comp, "Bản vẽ chỉnh · %s" % target_lbl, reset_camera)
            canvas.set_analysis_overlay(false, null, Rect2i(), "")
        else:
            var t_p := "Vẽ lớp 0° · Đích: %s (%s)" % [target_lbl, selected_layer_id]
            if not solo_layer_id.is_empty():
                t_p += " · XEM RIÊNG"
            canvas.set_single_image(edited_comp, t_p, reset_camera)
            _refresh_paint_canvas_overlay()
        _sync_canvas_paint_state()
        _refresh_canvas_overlays()
    elif current_mode == "four_views":
        if not four_views_ws.has_session(current_sample_id):
            return
        var sess := four_views_ws.get_session(current_sample_id)
        var diag := four_views_ws.get_diagnostics(current_sample_id)
        var sl: Dictionary = sess.slots[fv_selected_slot_id]
        var sl_lbl := FourViewsWorkspace.slot_short(fv_selected_slot_id)
        if fv_view_mode == "grid":
            var grid_im := four_views_ws.build_grid_preview_image(current_sample_id, fv_selected_slot_id)
            var t_grid := "Bốn góc nhìn (%s) · Lưới 2×2: Trước / Sau / Nghiêng trái / Nghiêng phải · %d/4 ô · Đang chọn: %s" % [current_sample_id, int(diag.assigned_count), sl_lbl]
            canvas.set_single_image(grid_im, t_grid, reset_camera)
        elif fv_view_mode == "slot":
            if String(sl.status) == "assigned" and sl.image != null:
                var d: Vector2i = sl.dims
                canvas.set_single_image(sl.image as Image, "Ô %s (%dx%d) · %s" % [FourViewsWorkspace.slot_label(fv_selected_slot_id), d.x, d.y, String(sl.source_path).get_file()], reset_camera)
            elif String(sl.status) == "missing":
                canvas.clear_view("Ô %s đang THIẾU hoặc HỎNG tệp ảnh.\nTệp dự kiến: %s\nBấm 'Liên kết lại' ở thanh dưới để chọn lại ảnh." % [FourViewsWorkspace.slot_label(fv_selected_slot_id), String(sl.rel_path)])
            else:
                canvas.clear_view("Ô %s đang trống.\nBấm 'Nhập / Thay' ở thanh dưới hoặc 'Nhập bảng 2×2' bên trái." % FourViewsWorkspace.slot_label(fv_selected_slot_id))
        else:
            var orig: Dictionary = sess.origin
            var orig_im: Image = orig.get("image", null)
            var od: Vector2i = orig.get("dims", Vector2i.ZERO)
            var r_im: Image = sl.image as Image if (String(sl.status) == "assigned" and sl.image != null) else Image.create_empty(max(64, od.x), max(64, od.y), false, Image.FORMAT_RGBA8)
            if String(sl.status) != "assigned":
                r_im.fill(Color("261c24") if String(sl.status) == "missing" else Color("17202d"))
            var r_title := "Ô %s (%dx%d)" % [sl_lbl, (sl.dims as Vector2i).x, (sl.dims as Vector2i).y] if String(sl.status) == "assigned" else ("Ô %s (%s)" % [sl_lbl, "Thiếu tệp" if String(sl.status) == "missing" else "Trống"])
            if orig_im != null:
                canvas.set_pair_images(orig_im, "Ảnh gốc (%dx%d)" % [od.x, od.y], r_im, r_title, reset_camera)
            else:
                canvas.clear_view("Chưa có ảnh gốc để so sánh.")
        _refresh_canvas_overlays()
    else:
        var p := _get_current_preset()
        if p.is_empty():
            return
        var nf := int(p.frame_count)
        var tau := float(current_frame_idx) / float(max(1, nf - 1))
        frame_info_label.text = "Khung %02d / %02d (τ = %.2f)" % [current_frame_idx, nf - 1, tau]
        var pair := _get_motion_pair(p, current_frame_idx)
        if not pair.ok:
            _show_error(String(pair.error_path), String(pair.error_msg))
            is_playing = false
            canvas.clear_view("Thiếu hoặc hỏng khung ảnh đã dựng.\nXem chi tiết đường dẫn ở thanh báo lỗi.")
            return
        var subj_title := String(motion_catalog.subjects[current_subject_id].title)
        var p_label := String(p.label)
        if motion_compare_mode == "pair":
            canvas.set_pair_images(
                pair.rigid,
                "Cứng (Rigid) · %s" % p_label,
                pair.soft,
                "Mềm (Soft) · Khung %02d/%02d" % [current_frame_idx, nf - 1],
                reset_camera
            )
        elif motion_compare_mode == "rigid":
            canvas.set_single_image(pair.rigid, "Chỉ Cứng (Rigid) · %s · %s · Khung %02d/%02d" % [subj_title, p_label, current_frame_idx, nf - 1], reset_camera)
        else:
            canvas.set_single_image(pair.soft, "Chỉ Mềm (Soft) · %s · %s · Khung %02d/%02d" % [subj_title, p_label, current_frame_idx, nf - 1], reset_camera)
        _refresh_canvas_overlays()

func _refresh_right_panel() -> void:
    if current_asset_type != "character":
        return

    if current_mode == "static":
        if not static_data.get("ok", false):
            right_detail_label.text = "Chưa có dữ liệu lớp hợp lệ cho mẫu '%s'." % current_sample_id
            right_scope_label.text = "Đang ở trạng thái báo lỗi dữ liệu."
        else:
            var sel_item := {}
            for it: Dictionary in static_data.layers:
                if String(it.id) == selected_layer_id:
                    sel_item = it
                    break
            var vis_count := 0
            for lid: String in visible_map:
                if bool(visible_map[lid]):
                    vis_count += 1
            if sel_item.is_empty():
                right_detail_label.text = "Chọn một lớp bên trái hoặc nhấp trực tiếp trên ảnh."
            else:
                var piv_txt := "Chưa gán tâm thử"
                if pivot_ws.is_editable(current_sample_id, String(sel_item.id)):
                    var cur_p := pivot_ws.get_current_pivot(current_sample_id, String(sel_item.id))
                    var base_p := pivot_ws.get_base_pivot(current_sample_id, String(sel_item.id))
                    var dl := cur_p - base_p
                    piv_txt = "(%d, %d) [gốc (%d, %d), lệch %+d,%+d]" % [cur_p.x, cur_p.y, base_p.x, base_p.y, dl.x, dl.y]
                var st_txt := "Đang xem riêng (Solo)" if solo_layer_id == String(sel_item.id) else ("Đang hiện" if bool(visible_map.get(String(sel_item.id), true)) else "Đang ẩn")
                var pick_txt := "Chưa nhấp trên ảnh"
                if not last_pick_info.is_empty():
                    var ppx: Vector2i = last_pick_info.pixel
                    var phit := String(last_pick_info.hit)
                    if phit == "layer":
                        pick_txt = "(%d, %d) → %s (%s)" % [ppx.x, ppx.y, String(last_pick_info.label), String(last_pick_info.layer_id)]
                    elif phit == "residual":
                        pick_txt = "(%d, %d) → Vùng dư (giữ nguyên lớp chọn)" % [ppx.x, ppx.y]
                    else:
                        pick_txt = "(%d, %d) → Nền trong suốt (giữ nguyên lớp chọn)" % [ppx.x, ppx.y]
                right_detail_label.text = (
                    "Lớp: %s (%s)\n" +
                    "Thứ tự ghép (z): %d · %s\n" +
                    "Hiển thị: %d/%d lớp · %d px\n" +
                    "Điểm xoay: %s\n" +
                    "Phục dựng cố định / nối: %d / %d px\n" +
                    "Nhấp gần nhất: %s"
                ) % [
                    String(sel_item.label),
                    String(sel_item.id),
                    int(sel_item.z_order),
                    st_txt,
                    vis_count,
                    (static_data.layers as Array).size(),
                    int(sel_item.pixels),
                    piv_txt,
                    int(sel_item.fixed_px),
                    int(sel_item.extension_px),
                    pick_txt,
                ]
            var qr: Dictionary = static_data.quality_report
            var dims: Vector2i = static_data.dims
            right_scope_label.text = (
                "Mẫu: %s (%dx%d px)\n" +
                "Tổng lớp: %d · Vùng dư: %d px · Phục dựng: %d px\n" +
                "Sai khác RGBA gốc: %d px · Chồng lấn: %d px\n" +
                "%s"
            ) % [
                current_sample_id,
                dims.x,
                dims.y,
                (static_data.layers as Array).size(),
                int(qr.get("residual", 0)),
                int(qr.get("recovered", 0)),
                int(qr.get("rest_difference", 0)),
                int(qr.get("overlap", 0)),
                String(static_data.scope_note),
            ]
        _refresh_pivot_card()
    elif current_mode == "pivot_test":
        if not static_data.get("ok", false):
            right_detail_label.text = "Chưa có dữ liệu tĩnh hợp lệ để thử điểm xoay."
            right_scope_label.text = "Đang ở trạng thái lỗi dữ liệu."
        else:
            var can_rot := pivot_ws.is_editable(current_sample_id, selected_layer_id)
            if not can_rot:
                right_detail_label.text = (
                    "Chế độ: Thử điểm xoay trực tiếp (1 lớp)\n" +
                    "Lớp đang chọn: %s (%s)\n" +
                    "Trạng thái: Lớp giữ tĩnh, không có tâm xoay thử.\n" +
                    ("%s" % ("Mẫu crossed chỉ cho thử điểm xoay lớp Tà sau (rear_hem)." if current_sample_id == "crossed" else "Hãy chọn lớp có tâm xoay ở cây lớp bên trái."))
                ) % [CharLoader.caption_part(selected_layer_id), selected_layer_id]
            else:
                var base_p := pivot_ws.get_base_pivot(current_sample_id, selected_layer_id)
                var cur_p := pivot_ws.get_current_pivot(current_sample_id, selected_layer_id)
                var act_p := get_pivot_test_active_pivot()
                var src_vi := "Tâm gốc chuẩn" if pt_use_base_pivot else "Tâm đã chỉnh (phiên hiện tại)"
                var oob := bool(pt_last_render.get("out_of_bounds", false))
                var clip_n := int(pt_last_render.get("clipped_boundary_points", 0))
                var oob_txt := "⚠ VƯỢT BIÊN ẢNH (%d điểm biên bị cắt)" % clip_n if oob else "Trong biên ảnh (0 điểm vượt biên)"
                var dims: Vector2i = static_data.dims
                right_detail_label.text = (
                    "Chế độ: THỬ ĐIỂM XOAY TRỰC TIẾP (quay cứng 1 lớp)\n" +
                    "Lớp đang thử: %s (%s)\n" +
                    "Nguồn tâm: %s\n" +
                    "Tâm đang xoay: (%d, %d)\n" +
                    "Tâm gốc / Tâm chỉnh: (%d, %d) / (%d, %d)\n" +
                    "Góc xoay: %+.1f° (%s)\n" +
                    "Biên ảnh (%dx%d): %s\n" +
                    "Thời gian dựng CPU: %.2f ms"
                ) % [
                    CharLoader.caption_part(selected_layer_id),
                    selected_layer_id,
                    src_vi,
                    act_p.x, act_p.y,
                    base_p.x, base_p.y, cur_p.x, cur_p.y,
                    pt_angle_deg,
                    "Đang phát qua lại" if pt_is_playing else "Tạm dừng",
                    dims.x, dims.y,
                    oob_txt,
                    float(pt_last_render.get("elapsed_ms", 0.0)),
                ]
            right_scope_label.text = (
                "Phép quay cứng từng lớp trực tiếp trên hệ tọa độ ảnh nguồn.\n" +
                "• Không mô phỏng chuỗi xương hay vải mềm; không tự lấp khe hở.\n" +
                "• Góc thử và phát/dừng KHÔNG thay tọa độ, lịch sử hoàn tác, cờ chưa lưu hay JSON studio-pivot-workspace.v1.\n" +
                "• Phân biệt rõ: đây là bản thử trực tiếp, khác khung dựng sẵn M1-04 và báo cáo chuẩn M1-05."
            )
        _refresh_gap_card()
    else:
        var p := _get_current_preset()
        if p.is_empty():
            right_detail_label.text = "Chưa có dữ liệu chuyển động M1-04 hợp lệ."
        else:
            var s_info: Dictionary = motion_catalog.subjects[current_subject_id]
            var nf := int(p.frame_count)
            var tau := float(current_frame_idx) / float(max(1, nf - 1))
            var cmp_vi: String = String({"pair": "So sánh Cứng ↔ Mềm", "rigid": "Chỉ Cứng (Rigid)", "soft": "Chỉ Mềm (Soft Mesh)"}[motion_compare_mode])
            right_detail_label.text = (
                "Chế độ: Phát khung đã dựng M1-04\n" +
                "Đối tượng: %s (%s)\n" +
                "Kịch bản: %s (%s)\n" +
                "Khung: %02d / %02d (τ = %.2f)\n" +
                "Kiểu xem: %s\n" +
                "Tổng kịch bản M1-04: %d (4 + 4 + 2)"
            ) % [
                String(s_info.title),
                current_subject_id,
                String(p.label),
                String(p.id),
                current_frame_idx,
                nf - 1,
                tau,
                cmp_vi,
                int(motion_catalog.total_presets),
            ]
        var edited_warn := ""
        if pivot_ws.has_edits_from_canonical(current_sample_id):
            edited_warn = "\n⚠ CHÚ Ý: Mẫu '%s' đang có %d điểm xoay đã chỉnh ở Lớp tĩnh. Ảnh M1-04 dưới đây CHỈ là bản dựng của bản chuẩn gốc." % [current_sample_id, pivot_ws.get_modified_count(current_sample_id)]
        right_scope_label.text = (
            "Đọc trực tiếp khung PNG đã kết xuất từ M1-04 (bản chuẩn).\n" +
            "Không chạy lại AI, không chỉnh xương hay xuất rig.\n" +
            ("Front: thử riêng tay trái và tay phải, chưa phát đồng thời hai tay." if current_sample_id == "front" else "Crossed: chỉ thử tà sau (rear_hem), giữ nguyên tay và vũ khí.") +
            edited_warn
        )

    if current_mode == "paint":
        _refresh_paint_card()
    if current_mode == "four_views" and four_views_ws.has_session(current_sample_id):
        var sess := four_views_ws.get_session(current_sample_id)
        var diag := four_views_ws.get_diagnostics(current_sample_id)
        _suppress_ui_signals = true
        var pm_id := String(sess.prompt_mode)
        var pm_sel := 0
        for mi in range(FourViewsWorkspace.PROMPT_MODES.size()):
            if String(FourViewsWorkspace.PROMPT_MODES[mi].id) == pm_id:
                pm_sel = mi
                break
        fv_prompt_mode_option.select(pm_sel)
        if fv_traits_edit.text != String(sess.keep_traits):
            fv_traits_edit.text = String(sess.keep_traits)
        if fv_prompt_edit.text != String(sess.prompt_text):
            fv_prompt_edit.text = String(sess.prompt_text)
        if fv_notes_edit.text != String(sess.notes):
            fv_notes_edit.text = String(sess.notes)
        _suppress_ui_signals = false

        var orig: Dictionary = sess.origin
        var od: Vector2i = orig.get("dims", Vector2i.ZERO)
        var osha := String(orig.get("file_sha256", ""))
        var short_sha := osha.substr(0, 12) if osha.length() >= 12 else osha
        var ver_txt := "Chưa lưu phiên bản" if String(sess.loaded_version_id).is_empty() else String(sess.loaded_version_id)
        if four_views_ws.is_dirty(current_sample_id):
            ver_txt += " (CHƯA LƯU *)"
        var warn_lines: PackedStringArray = PackedStringArray()
        for w_s: String in diag.warnings:
            warn_lines.append("⚠ " + w_s)
        var warn_block := "\n".join(warn_lines) if not warn_lines.is_empty() else "✓ Đủ 4 góc nhìn, không phát hiện ảnh trùng, lệch tỷ lệ hay thiếu tệp."
        fv_diag_label.text = (
            "Tiến độ: %d/4 góc đã nhập · %d/4 đã xem xét\n" +
            "Phiên bản: %s\n" +
            "Ảnh gốc: %dx%d · SHA256: %s…\n" +
            "Quy ước: Nghiêng trái = phía thân trái nhân vật\n" +
            "%s\n" +
            "Ghi chú phạm vi: Ảnh bổ sung chỉ dùng làm tham chiếu; không tự sửa lớp M1, tâm xoay hay kết quả M1-05."
        ) % [int(diag.assigned_count), int(diag.reviewed_count), ver_txt, od.x, od.y, short_sha, warn_block]

    _refresh_m1_05_card()

func _refresh_pivot_card() -> void:
    if pivot_card == null:
        return
    if current_asset_type != "character" or current_mode != "static":
        pivot_card.visible = false
        return
    pivot_card.visible = true
    if not static_data.get("ok", false) or not pivot_ws.has_session(current_sample_id):
        pivot_info_label.text = "Chưa có dữ liệu điểm xoay cho mẫu '%s'." % current_sample_id
        pivot_x_spin.editable = false
        pivot_y_spin.editable = false
        undo_btn.disabled = true
        redo_btn.disabled = true
        reset_pivot_btn.disabled = true
        reset_all_pivots_btn.disabled = true
        return

    var sess := pivot_ws.get_session(current_sample_id)
    var dims: Vector2i = sess.dims
    var mod_n := pivot_ws.get_modified_count(current_sample_id)
    var dirty := pivot_ws.is_dirty(current_sample_id)
    var ver_line := "Phiên bản: Bản chuẩn gốc"
    var loaded_ver := String(sess.loaded_version_id)
    if not loaded_ver.is_empty():
        ver_line = "Bản đã lưu: %s%s" % [loaded_ver, " (CHƯA LƯU *)" if dirty else ""]
    elif dirty:
        ver_line = "Phiên bản: Bản đang chỉnh (CHƯA LƯU *)"

    if pivot_title_label != null:
        pivot_title_label.text = "CHỈNH ĐIỂM XOAY THỬ · %s%s" % [current_sample_id.to_upper(), " *" if dirty else ""]
    pivot_card.add_theme_stylebox_override("panel", _make_style(Color("1c2836") if not dirty else Color("272619"), COL_GOLD if mod_n > 0 else COL_BORDER, 1, 4, 8, 7))

    undo_btn.disabled = not pivot_ws.can_undo(current_sample_id)
    redo_btn.disabled = not pivot_ws.can_redo(current_sample_id)
    reset_all_pivots_btn.disabled = (mod_n == 0)

    if pivot_ws.is_editable(current_sample_id, selected_layer_id):
        var bpt := pivot_ws.get_base_pivot(current_sample_id, selected_layer_id)
        var cpt := pivot_ws.get_current_pivot(current_sample_id, selected_layer_id)
        var dl := cpt - bpt
        _suppress_ui_signals = true
        pivot_x_spin.min_value = 0
        pivot_x_spin.max_value = max(0, dims.x - 1)
        pivot_y_spin.min_value = 0
        pivot_y_spin.max_value = max(0, dims.y - 1)
        pivot_x_spin.value = cpt.x
        pivot_y_spin.value = cpt.y
        _suppress_ui_signals = false
        pivot_x_spin.editable = true
        pivot_y_spin.editable = true
        reset_pivot_btn.disabled = (dl == Vector2i.ZERO)
        pivot_info_label.text = (
            "Đang chỉnh lớp: %s (%s)\n" +
            "Tâm gốc: (%d, %d) · Đang chỉnh: (%d, %d)\n" +
            "Độ lệch: (%+d, %+d) px · Đã sửa: %d/%d điểm\n" +
            "%s\n" +
            "Chỉ thử trên lớp tĩnh; kéo tâm hoặc nhập X/Y nguyên (0..%d, 0..%d)."
        ) % [
            CharLoader.caption_part(selected_layer_id),
            selected_layer_id,
            bpt.x, bpt.y, cpt.x, cpt.y,
            dl.x, dl.y, mod_n, (sess.editable_ids as Array).size(),
            ver_line,
            dims.x - 1, dims.y - 1,
        ]
    else:
        pivot_x_spin.editable = false
        pivot_y_spin.editable = false
        reset_pivot_btn.disabled = true
        var extra := "Mẫu crossed chỉ cho chỉnh điểm xoay lớp Tà sau (rear_hem)." if current_sample_id == "crossed" else "Lớp này chưa có điểm xoay thử."
        pivot_info_label.text = (
            "Lớp đang chọn: %s (%s)\n" +
            "%s\n" +
            "Đã sửa toàn mẫu: %d/%d điểm\n" +
            "%s"
        ) % [
            CharLoader.caption_part(selected_layer_id),
            selected_layer_id,
            extra,
            mod_n, (sess.editable_ids as Array).size(),
            ver_line,
        ]

func _refresh_m1_05_card() -> void:
    var ev := _evaluate_m1_05_state()
    var actual_path := String(ev.source_path)
    var is_custom := (m1_05_json != default_m1_05_json)
    if not bool(ev.ok):
        if right_m105_card != null:
            right_m105_card.add_theme_stylebox_override("panel", _make_style(COL_ERROR_BG, COL_ERROR_BORDER, 2, 4, 8, 7))
        if right_m105_title_label != null:
            right_m105_title_label.text = "KIỂM ĐỊNH M1-05 · BÁO CÁO HỎNG"
            right_m105_title_label.add_theme_color_override("font_color", Color("ff8fa3"))
        var field_arr: PackedStringArray = PackedStringArray()
        for fn: Variant in ev.error_fields:
            field_arr.append(String(fn))
        var field_txt := ", ".join(field_arr) if not field_arr.is_empty() else "<không xác định>"
        right_m105_label.text = (
            "Trạng thái: Báo cáo kiểm định hỏng / không hợp lệ\n" +
            "Tệp đang đọc: %s\n" +
            "Trường lỗi: %s\n" +
            "Chi tiết: %s\n" +
            "Đã ẩn kết luận, số liệu kiểm định và cờ sẵn sàng. Xem lớp tĩnh và chuyển động vẫn hoạt động độc lập."
        ) % [
            actual_path,
            field_txt,
            String(ev.error_msg),
        ]
        reset_m105_btn.visible = true
        return

    var status_code := String(ev.report_status)
    var run_ver := String(ev.run_id)
    var lims: PackedStringArray = PackedStringArray()
    for l_str: String in m1_05_data.limitations:
        lims.append("• " + l_str)

    if status_code == "valid_failed":
        var edit_pref := ""
        if current_asset_type == "character" and pivot_ws.has_edits_from_canonical(current_sample_id):
            edit_pref = "⚠ BẢN ĐIỂM XOAY ĐANG CHỈNH (%d điểm lệch chuẩn) CHƯA ĐƯỢC KIỂM CHỨNG.\nKết quả M1-05 và khung M1-04 bên dưới CHỈ áp dụng cho bản chuẩn gốc.\n---\n" % pivot_ws.get_modified_count(current_sample_id)
        if right_m105_card != null:
            right_m105_card.add_theme_stylebox_override("panel", _make_style(Color("2b2316"), COL_GOLD, 1, 4, 8, 7))
        if right_m105_title_label != null:
            right_m105_title_label.text = "KIỂM ĐỊNH M1-05 · BẢN %s (KHÔNG ĐẠT)" % run_ver
            right_m105_title_label.add_theme_color_override("font_color", COL_GOLD)
        right_m105_label.text = edit_pref + (
            "Nguồn thực tế: %s\n" +
            "Phiên bản: %s\n" +
            "Trạng thái tệp: Báo cáo hợp lệ · Kết quả KHÔNG ĐẠT\n" +
            "Cổng cứng: KHÔNG ĐẠT\n" +
            "PNG khớp từng byte: %d / %d\n" +
            "Hình học dày đặc: %d tư thế · %d lật · %d suy biến\n" +
            "Sẵn sàng thử hẹp / Rig toàn thân: %s / %s\n" +
            "Kết luận: %s"
        ) % [
            actual_path,
            run_ver,
            int(m1_05_data.png_matched),
            int(m1_05_data.png_total),
            int(m1_05_data.dense_poses),
            int(m1_05_data.flipped),
            int(m1_05_data.degenerate),
            "Có" if bool(m1_05_data.ready_narrow) else "Không",
            "Có" if bool(m1_05_data.ready_full_rig) else "Không",
            String(m1_05_data.verdict),
        ]
        reset_m105_btn.visible = is_custom
        return

    var edited_notice := ""
    if current_asset_type == "character" and (pivot_ws.has_edits_from_canonical(current_sample_id) or paint_ws.has_any_edits_in_sample(current_sample_id) or current_mode == "pivot_test" or current_mode == "paint"):
        var mn := pivot_ws.get_modified_count(current_sample_id)
        var pn := paint_ws.get_edited_layer_ids(current_sample_id).size()
        if current_mode == "paint" or pn > 0:
            edited_notice = "⚠ ĐANG CÓ BẢN VẼ & CHỈNH MASK (%d lớp sửa, %d điểm xoay lệch chuẩn) — CHƯA ĐƯỢC KIỂM CHỨNG.\nKết quả M1-05 và khung M1-04 bên dưới CHỈ áp dụng cho ảnh chuẩn gốc.\n---\n" % [pn, mn]
        elif current_mode == "pivot_test":
            edited_notice = "⚠ ĐANG THỬ ĐIỂM XOAY TRỰC TIẾP (%d điểm lệch chuẩn, góc %+.1f°) — CHƯA ĐƯỢC KIỂM CHỨNG.\nKết quả M1-05 và khung M1-04 bên dưới CHỈ áp dụng cho bản chuẩn gốc.\n---\n" % [mn, pt_angle_deg]
        else:
            edited_notice = "⚠ BẢN ĐIỂM XOAY ĐANG CHỈNH (%d điểm lệch chuẩn) CHƯA ĐƯỢC KIỂM CHỨNG.\nKết quả M1-05 và khung M1-04 bên dưới CHỈ áp dụng cho bản chuẩn gốc.\n---\n" % mn

    if right_m105_card != null:
        right_m105_card.add_theme_stylebox_override("panel", _make_style(COL_CARD, COL_GOLD if not edited_notice.is_empty() else COL_BORDER, 1, 4, 8, 7))
    if right_m105_title_label != null:
        var suffix := " · CHỈ BẢN CHUẨN" if not edited_notice.is_empty() else " (ĐẠT)"
        right_m105_title_label.text = "KIỂM ĐỊNH M1-05 · BẢN %s%s" % [run_ver, suffix]
        right_m105_title_label.add_theme_color_override("font_color", COL_GOLD if not edited_notice.is_empty() else COL_MINT)
    right_m105_label.text = edited_notice + (
        "Nguồn thực tế: %s\n" +
        "Phiên bản: %s\n" +
        "Cổng cứng (bản chuẩn): ĐẠT\n" +
        "PNG khớp từng byte: %d / %d\n" +
        "Hình học dày đặc: %d tư thế · %d lật · %d suy biến\n" +
        "Sẵn sàng thử hẹp / Rig toàn thân: %s / %s\n" +
        "Giới hạn kiểm chứng:\n%s"
    ) % [
        actual_path,
        run_ver,
        int(m1_05_data.png_matched),
        int(m1_05_data.png_total),
        int(m1_05_data.dense_poses),
        int(m1_05_data.flipped),
        int(m1_05_data.degenerate),
        "Có" if bool(m1_05_data.ready_narrow) else "Không",
        "Có" if bool(m1_05_data.ready_full_rig) else "Không",
        "\n".join(lims),
    ]
    reset_m105_btn.visible = is_custom

func _refresh_status_bar() -> void:
    if current_asset_type != "character":
        return
    var mode_vi := "Lớp tĩnh (M1)"
    if current_mode == "pivot_test":
        mode_vi = "Thử điểm xoay (%+.1f° · %s)" % [pt_angle_deg, "Đang phát" if pt_is_playing else "Tạm dừng"]
    elif current_mode == "paint":
        mode_vi = "Vẽ & chỉnh mask 0° (%s)" % CharLoader.caption_part(selected_layer_id)
    elif current_mode == "motion":
        mode_vi = "Chuyển động M1-04 (%s)" % ("Đang phát" if is_playing else "Tạm dừng")
    elif current_mode == "four_views":
        var fvd := four_views_ws.get_diagnostics(current_sample_id)
        mode_vi = "Bốn góc nhìn (%d/4 ô · xem %d/4)" % [int(fvd.assigned_count), int(fvd.reviewed_count)]
    var edit_tag := ""
    if pivot_ws.has_session(current_sample_id):
        var mn := pivot_ws.get_modified_count(current_sample_id)
        var dirty := pivot_ws.is_dirty(current_sample_id)
        if dirty:
            edit_tag = " | Tâm xoay: %d điểm (CHƯA LƯU *)" % mn
        elif mn > 0:
            edit_tag = " | Tâm xoay đã lưu (%d điểm)" % mn
    if four_views_ws.has_session(current_sample_id) and four_views_ws.is_dirty(current_sample_id):
        edit_tag += " | 4 góc (CHƯA LƯU *)"
    if paint_ws.has_session(current_sample_id) and paint_ws.is_dirty(current_sample_id):
        edit_tag += " | Vẽ lớp: %d lớp (CHƯA LƯU *)" % paint_ws.get_edited_layer_ids(current_sample_id).size()
    var other_dirty: PackedStringArray = PackedStringArray()
    for dsid: String in pivot_ws.get_dirty_sample_ids():
        if dsid != current_sample_id:
            other_dirty.append("%s(tâm)" % dsid)
    for fsid: String in four_views_ws.get_dirty_sample_ids():
        if fsid != current_sample_id:
            other_dirty.append("%s(4góc)" % fsid)
    for psid: String in paint_ws.get_dirty_sample_ids():
        if psid != current_sample_id:
            other_dirty.append("%s(vẽ)" % psid)
    if not other_dirty.is_empty():
        edit_tag += " | Mẫu khác chưa lưu: %s" % ", ".join(other_dirty)
    status_bar_label.text = "Loại: Character | Mẫu: %s | Chế độ: %s%s | Mở: %.1f ms | Đổi mẫu: %.1f ms" % [
        current_sample_id,
        mode_vi,
        edit_tag,
        last_open_ms,
        last_switch_ms,
    ]

func _process(delta: float) -> void:
    if is_playing and current_asset_type == "character" and current_mode == "motion":
        var p := _get_current_preset()
        if p.is_empty():
            is_playing = false
            return
        var nf := int(p.frame_count)
        if nf <= 1:
            return
        var fps := 8.0 if nf >= 10 else 3.5
        _play_accum += minf(delta, 0.05)
        if _play_accum >= (1.0 / fps):
            _play_accum = 0.0
            set_motion_frame((current_frame_idx + 1) % nf)
    elif pt_is_playing and current_asset_type == "character" and current_mode == "pivot_test":
        if not pivot_ws.is_editable(current_sample_id, selected_layer_id):
            pt_is_playing = false
            return
        pt_play_phase += minf(delta, 0.05) * 2.2
        if pt_play_phase > TAU:
            pt_play_phase -= TAU
        var next_deg := snappedf(sin(pt_play_phase) * 25.0, 0.5)
        if absf(next_deg - pt_angle_deg) >= 0.4:
            set_pivot_test_angle(next_deg)

func _resolve_arg(args: PackedStringArray, flag: String, fallback: String) -> String:
    var idx := args.find(flag)
    if idx >= 0 and idx + 1 < args.size():
        return args[idx + 1]
    return fallback

func _ready() -> void:
    var t_open0 := Time.get_ticks_usec()
    var args := OS.get_cmdline_user_args()
    var default_root := ProjectSettings.globalize_path("res://").simplify_path().get_base_dir()
    repo_root = _resolve_arg(args, "--root", default_root)
    default_m1_dir = repo_root.path_join(CharLoader.DEFAULT_M1_REL)
    default_m1_04_dir = repo_root.path_join(CharLoader.DEFAULT_M1_04_REL)
    default_m1_05_json = repo_root.path_join(CharLoader.DEFAULT_M1_05_REL)
    default_projects_dir = repo_root.path_join(PivotWorkspace.DEFAULT_PROJECTS_REL)
    default_four_views_dir = repo_root.path_join(FourViewsWorkspace.DEFAULT_STORAGE_REL)
    default_gap_export_dir = repo_root.path_join(GapAnalyzer.DEFAULT_EXPORT_REL)
    default_paint_dir = repo_root.path_join(LayerPaintWorkspace.DEFAULT_STORAGE_REL)
    m1_dir = _resolve_arg(args, "--m1-dir", default_m1_dir)
    m1_04_dir = _resolve_arg(args, "--m1-04-dir", default_m1_04_dir)
    m1_05_json = _resolve_arg(args, "--m1-05-json", default_m1_05_json)
    projects_dir = _resolve_arg(args, "--projects-dir", default_projects_dir)
    four_views_dir = _resolve_arg(args, "--four-views-dir", default_four_views_dir)
    gap_export_dir = _resolve_arg(args, "--gap-export-dir", default_gap_export_dir)
    paint_dir = _resolve_arg(args, "--paint-dir", default_paint_dir)
    _is_automated_cli = (
        args.has("--check")
        or args.has("--capture")
        or args.has("--capture-m1-5-02")
        or args.has("--capture-m1-5-03")
        or args.has("--capture-m1-5-04")
        or args.has("--capture-m1-5-05")
        or args.has("--capture-m1-5-06")
        or args.has("--verify-pivot")
        or args.has("--verify-four-views")
        or args.has("--verify-paint")
    )
    if not _is_automated_cli:
        get_tree().set_auto_accept_quit(false)

    _build_ui()
    m1_05_data = CharLoader.load_m1_05_report(m1_05_json)
    motion_catalog = CharLoader.load_motion_catalog(m1_04_dir)
    select_asset_type("character")
    _refresh_m1_05_card()
    last_open_ms = snappedf(float(Time.get_ticks_usec() - t_open0) / 1000.0, 0.01)
    _refresh_status_bar()

    if args.has("--sample"):
        var req_sample := _resolve_arg(args, "--sample", "front")
        if req_sample == "front" or req_sample == "crossed":
            select_sample(req_sample)
    if args.has("--load-project"):
        var load_p := _resolve_arg(args, "--load-project", "")
        if not load_p.is_empty():
            open_workspace_file(load_p)
    if args.has("--load-four-views"):
        var load_fv := _resolve_arg(args, "--load-four-views", "")
        if not load_fv.is_empty():
            select_mode("four_views")
            open_four_views_file(load_fv, false)
    if args.has("--load-paint"):
        var load_pt := _resolve_arg(args, "--load-paint", "")
        if not load_pt.is_empty():
            select_mode("paint")
            open_paint_file(load_pt)

    if args.has("--verify-pivot"):
        var spec := _resolve_arg(args, "--verify-pivot", "")
        var verify_out := _resolve_arg(args, "--verify-out", "")
        await _run_verify_pivot_cli(spec, verify_out)
    elif args.has("--verify-four-views"):
        var fv_spec := _resolve_arg(args, "--verify-four-views", "")
        var fv_out := _resolve_arg(args, "--verify-out", "")
        await _run_verify_four_views_cli(fv_spec, fv_out)
    elif args.has("--verify-paint"):
        var pt_spec := _resolve_arg(args, "--verify-paint", "")
        var pt_out := _resolve_arg(args, "--verify-out", "")
        await _run_verify_paint_cli(pt_spec, pt_out)
    elif args.has("--check"):
        var out_dir := _resolve_arg(args, "--check", "")
        var corrupt_m1 := _resolve_arg(args, "--corrupt-m1", "")
        var corrupt_m1_04 := _resolve_arg(args, "--corrupt-m1-04", "")
        var fv_inputs := _resolve_arg(args, "--fv-test-inputs", "")
        await _run_headless_check(out_dir, corrupt_m1, corrupt_m1_04, fv_inputs)
    elif args.has("--capture-m1-5-06"):
        var cap6_dir := _resolve_arg(args, "--capture-m1-5-06", "")
        await _run_m1_5_06_gui_capture(cap6_dir)
    elif args.has("--capture-m1-5-05"):
        var cap5_dir := _resolve_arg(args, "--capture-m1-5-05", "")
        await _run_m1_5_05_gui_capture(cap5_dir)
    elif args.has("--capture-m1-5-04"):
        var cap4_dir := _resolve_arg(args, "--capture-m1-5-04", "")
        var fv_inputs4 := _resolve_arg(args, "--fv-test-inputs", "")
        await _run_m1_5_04_gui_capture(cap4_dir, fv_inputs4)
    elif args.has("--capture-m1-5-03"):
        var cap3_dir := _resolve_arg(args, "--capture-m1-5-03", "")
        await _run_m1_5_03_gui_capture(cap3_dir)
    elif args.has("--capture-m1-5-02"):
        var cap2_dir := _resolve_arg(args, "--capture-m1-5-02", "")
        await _run_m1_5_02_gui_capture(cap2_dir)
    elif args.has("--capture"):
        var cap_dir := _resolve_arg(args, "--capture", "")
        var corrupt_m1 := _resolve_arg(args, "--corrupt-m1", "")
        await _run_gui_capture(cap_dir, corrupt_m1)

func _make_valid_m1_05_sample_dict() -> Dictionary:
    return {
        "run_id": "20261230-081800",
        "hard_gates_passed": true,
        "godot_repro_audit": {
            "passed": true,
            "byte_exact_matches": 444.0,
            "total_pngs_compared": 444.0,
        },
        "dense_geometry_audit": {
            "passed": true,
            "total_poses_evaluated": 2410.0,
            "expected_total_poses": 2410.0,
            "total_flipped_triangles": 0.0,
            "total_degenerate_triangles": 0.0,
        },
        "m2_recommendation": {
            "verdict": "ĐỦ ĐIỀU KIỆN THỬ NGHIỆM PHẠM VI HẸP (CÓ ĐIỀU KIỆN)",
            "ready_for_controlled_m2_pilot": true,
            "ready_for_full_body_production_rig": false,
        },
    }

func _run_m1_05_regressions() -> Dictionary:
    var reg_failures: Array[String] = []
    var cases_passed := 0
    var cases_total := 0

    # Helper to test invalid cases
    var invalid_specs: Array[Dictionary] = []

    var d_no_total := _make_valid_m1_05_sample_dict()
    (d_no_total.godot_repro_audit as Dictionary).erase("total_pngs_compared")
    invalid_specs.append({"name": "missing_total_pngs", "doc": d_no_total, "expect_field": "godot_repro_audit.total_pngs_compared"})

    var d_no_flips := _make_valid_m1_05_sample_dict()
    (d_no_flips.dense_geometry_audit as Dictionary).erase("total_flipped_triangles")
    invalid_specs.append({"name": "missing_flipped_triangles", "doc": d_no_flips, "expect_field": "dense_geometry_audit.total_flipped_triangles"})

    var d_incomplete := _make_valid_m1_05_sample_dict()
    (d_incomplete.godot_repro_audit as Dictionary).erase("total_pngs_compared")
    (d_incomplete.dense_geometry_audit as Dictionary).erase("total_flipped_triangles")
    invalid_specs.append({"name": "missing_both_total_and_flips", "doc": d_incomplete, "expect_field": "godot_repro_audit.total_pngs_compared"})

    var d_no_degen := _make_valid_m1_05_sample_dict()
    (d_no_degen.dense_geometry_audit as Dictionary).erase("total_degenerate_triangles")
    invalid_specs.append({"name": "missing_degenerate_triangles", "doc": d_no_degen, "expect_field": "dense_geometry_audit.total_degenerate_triangles"})

    var d_empty_run := _make_valid_m1_05_sample_dict()
    d_empty_run["run_id"] = "   "
    invalid_specs.append({"name": "empty_run_id", "doc": d_empty_run, "expect_field": "run_id"})

    var d_no_verdict := _make_valid_m1_05_sample_dict()
    (d_no_verdict.m2_recommendation as Dictionary).erase("verdict")
    invalid_specs.append({"name": "missing_verdict", "doc": d_no_verdict, "expect_field": "m2_recommendation.verdict"})

    var d_str_int := _make_valid_m1_05_sample_dict()
    (d_str_int.godot_repro_audit as Dictionary)["total_pngs_compared"] = "444"
    invalid_specs.append({"name": "wrong_type_string_for_int", "doc": d_str_int, "expect_field": "godot_repro_audit.total_pngs_compared"})

    var d_bool_int := _make_valid_m1_05_sample_dict()
    (d_bool_int.dense_geometry_audit as Dictionary)["total_flipped_triangles"] = true
    invalid_specs.append({"name": "wrong_type_bool_for_int", "doc": d_bool_int, "expect_field": "dense_geometry_audit.total_flipped_triangles"})

    var d_float_int := _make_valid_m1_05_sample_dict()
    (d_float_int.dense_geometry_audit as Dictionary)["total_poses_evaluated"] = 2410.5
    invalid_specs.append({"name": "wrong_type_fractional_float", "doc": d_float_int, "expect_field": "dense_geometry_audit.total_poses_evaluated"})

    var d_str_bool := _make_valid_m1_05_sample_dict()
    d_str_bool["hard_gates_passed"] = "true"
    invalid_specs.append({"name": "wrong_type_string_for_bool", "doc": d_str_bool, "expect_field": "hard_gates_passed"})

    var d_neg_flips := _make_valid_m1_05_sample_dict()
    (d_neg_flips.dense_geometry_audit as Dictionary)["total_flipped_triangles"] = -1.0
    invalid_specs.append({"name": "negative_flipped_triangles", "doc": d_neg_flips, "expect_field": "dense_geometry_audit.total_flipped_triangles"})

    var d_matched_gt_total := _make_valid_m1_05_sample_dict()
    (d_matched_gt_total.godot_repro_audit as Dictionary)["total_pngs_compared"] = 0.0
    invalid_specs.append({"name": "contradiction_matched_gt_total", "doc": d_matched_gt_total, "expect_field": "godot_repro_audit.byte_exact_matches"})

    var d_repro_pass_mismatch := _make_valid_m1_05_sample_dict()
    (d_repro_pass_mismatch.godot_repro_audit as Dictionary)["byte_exact_matches"] = 443.0
    invalid_specs.append({"name": "contradiction_repro_passed_mismatch", "doc": d_repro_pass_mismatch, "expect_field": "godot_repro_audit.passed"})

    var d_geom_pass_flips := _make_valid_m1_05_sample_dict()
    (d_geom_pass_flips.dense_geometry_audit as Dictionary)["total_flipped_triangles"] = 1.0
    invalid_specs.append({"name": "contradiction_geom_passed_with_flips", "doc": d_geom_pass_flips, "expect_field": "dense_geometry_audit.passed"})

    var d_geom_pass_zero_poses := _make_valid_m1_05_sample_dict()
    (d_geom_pass_zero_poses.dense_geometry_audit as Dictionary)["total_poses_evaluated"] = 0.0
    invalid_specs.append({"name": "contradiction_geom_passed_zero_poses", "doc": d_geom_pass_zero_poses, "expect_field": "dense_geometry_audit.passed"})

    var d_hg_true_sub_false := _make_valid_m1_05_sample_dict()
    (d_hg_true_sub_false.dense_geometry_audit as Dictionary)["passed"] = false
    invalid_specs.append({"name": "contradiction_hard_gates_vs_subaudit", "doc": d_hg_true_sub_false, "expect_field": "hard_gates_passed"})

    var d_hg_false_ready_true := _make_valid_m1_05_sample_dict()
    d_hg_false_ready_true["hard_gates_passed"] = false
    (d_hg_false_ready_true.dense_geometry_audit as Dictionary)["passed"] = false
    (d_hg_false_ready_true.m2_recommendation as Dictionary)["ready_for_controlled_m2_pilot"] = true
    invalid_specs.append({"name": "contradiction_failed_gate_but_ready_narrow", "doc": d_hg_false_ready_true, "expect_field": "m2_recommendation.ready_for_controlled_m2_pilot"})

    var d_full_without_narrow := _make_valid_m1_05_sample_dict()
    (d_full_without_narrow.m2_recommendation as Dictionary)["ready_for_controlled_m2_pilot"] = false
    (d_full_without_narrow.m2_recommendation as Dictionary)["ready_for_full_body_production_rig"] = true
    invalid_specs.append({"name": "contradiction_full_rig_without_narrow", "doc": d_full_without_narrow, "expect_field": "m2_recommendation.ready_for_full_body_production_rig"})

    for spec: Dictionary in invalid_specs:
        cases_total += 1
        var cname := String(spec.name)
        var r := CharLoader.validate_m1_05_dict(spec.doc as Dictionary, "synthetic://%s.json" % cname)
        var exp_f := String(spec.expect_field)
        var f_list: Array = r.get("error_fields", [])
        var has_exp := f_list.has(exp_f)
        if not bool(r.get("ok", true)) and String(r.get("report_status", "")) == "invalid" and has_exp:
            cases_passed += 1
        else:
            reg_failures.append("%s failed (ok=%s status=%s fields=%s)" % [cname, str(r.get("ok")), str(r.get("report_status")), str(f_list)])

    # Verify valid-but-failed report is cleanly separated from corrupt report
    cases_total += 1
    var d_valid_failed := _make_valid_m1_05_sample_dict()
    d_valid_failed["run_id"] = "missing-preset"
    d_valid_failed["hard_gates_passed"] = false
    (d_valid_failed.dense_geometry_audit as Dictionary)["passed"] = false
    (d_valid_failed.dense_geometry_audit as Dictionary)["total_poses_evaluated"] = 2169.0
    (d_valid_failed.m2_recommendation as Dictionary)["verdict"] = "KHÔNG ĐẠT — THIẾU KỊCH BẢN"
    (d_valid_failed.m2_recommendation as Dictionary)["ready_for_controlled_m2_pilot"] = false
    (d_valid_failed.m2_recommendation as Dictionary)["ready_for_full_body_production_rig"] = false
    var r_vf := CharLoader.validate_m1_05_dict(d_valid_failed, "synthetic://valid_failed.json")
    if bool(r_vf.get("ok", false)) and String(r_vf.get("report_status", "")) == "valid_failed" and not bool(r_vf.get("hard_gates_passed", true)):
        cases_passed += 1
    else:
        reg_failures.append("valid_failed_separation failed (%s)" % str(r_vf))

    # Verify UI card hides conclusions/flags on corrupt report and recovers via reset_m1_05_to_default()
    cases_total += 1
    var saved_path := m1_05_json
    var saved_data := m1_05_data
    m1_05_json = "synthetic://incomplete.json"
    m1_05_data = CharLoader.validate_m1_05_dict(d_incomplete, m1_05_json)
    _refresh_m1_05_card()
    var card_txt := right_m105_label.text
    var hides_verdict := (
        card_txt.find("Cổng cứng:") < 0
        and card_txt.find("Sẵn sàng thử hẹp") < 0
        and card_txt.find("444 / 0") < 0
        and card_txt.find("-1") < 0
        and card_txt.find("synthetic://incomplete.json") >= 0
        and card_txt.find("godot_repro_audit.total_pngs_compared") >= 0
        and card_txt.find("dense_geometry_audit.total_flipped_triangles") >= 0
        and reset_m105_btn.visible
    )
    reset_m1_05_to_default()
    var recovered := bool(m1_05_data.get("ok", false)) and String(m1_05_data.get("source_path", "")) == default_m1_05_json
    m1_05_json = saved_path
    m1_05_data = saved_data
    _refresh_m1_05_card()
    if hides_verdict and recovered:
        cases_passed += 1
    else:
        reg_failures.append("ui_corrupt_card_and_reset_recovery failed (hides=%s recovered=%s)" % [str(hides_verdict), str(recovered)])

    return {
        "ok": reg_failures.is_empty(),
        "cases_passed": cases_passed,
        "cases_total": cases_total,
        "failures": reg_failures,
    }

# --- AUTOMATED HEADLESS CHECK MODE (--check) ---
func _run_headless_check(out_dir: String, corrupt_m1_dir: String, corrupt_m1_04_dir: String, fv_test_inputs_dir: String = "") -> void:
    var failures: Array[String] = []
    var timings: Dictionary = {"open_ms": last_open_ms}
    var checks: Dictionary = {}

    # 1. Verify M1-05 report using the EXACT SAME validation result as the M1-05 card
    _refresh_m1_05_card()
    var m1_05_eval := _evaluate_m1_05_state()
    var m1_05_loaded_ok: bool = bool(m1_05_eval.ok)
    if m1_05_loaded_ok and m1_05_json == default_m1_05_json:
        m1_05_loaded_ok = (
            String(m1_05_eval.report_status) == "valid_passed"
            and int(m1_05_data.png_matched) == 444
            and int(m1_05_data.png_total) == 444
            and int(m1_05_data.dense_poses) == 2410
            and int(m1_05_data.flipped) == 0
            and int(m1_05_data.degenerate) == 0
        )
    checks["m1_05_loaded"] = m1_05_loaded_ok
    if not m1_05_loaded_ok:
        failures.append("M1-05 report invalid (%s) fields=%s: %s" % [String(m1_05_eval.source_path), str(m1_05_eval.error_fields), String(m1_05_eval.error_msg)])
        var ctxt := right_m105_label.text
        checks["m1_05_card_safe_on_error"] = (
            ctxt.find("Cổng cứng:") < 0
            and ctxt.find("Sẵn sàng thử hẹp") < 0
            and ctxt.find(String(m1_05_eval.source_path)) >= 0
            and reset_m105_btn.visible
        )
        if not bool(checks["m1_05_card_safe_on_error"]):
            failures.append("M1-05 error card did not hide conclusions/flags or show actual source path")

    # Built-in M1-05 validation regression suite (runs purely on copies & restores state)
    var m1_05_reg := _run_m1_05_regressions()
    checks["m1_05_validation_regressions"] = bool(m1_05_reg.ok)
    if not bool(m1_05_reg.ok):
        for rf: String in m1_05_reg.failures:
            failures.append("M1-05 regression: " + rf)

    # 2. Verify front 18 layers, hide/show, solo, restore exact RGBA byte match
    select_asset_type("character")
    select_sample("front")
    select_mode("static")
    await get_tree().process_frame
    var front_ok: bool = bool(static_data.get("ok", false)) and (static_data.layers as Array).size() == 18
    var rest_front_bytes := (static_data.reassembled as Image).get_data() if front_ok else PackedByteArray()
    var t_comp0 := Time.get_ticks_usec()
    var full_front: Image = CharLoader.compose_layers(static_data, visible_map, "", true) if front_ok else null
    timings["compose_front_18_layers_ms"] = snappedf(float(Time.get_ticks_usec() - t_comp0) / 1000.0, 0.01)
    var exact_initial: bool = front_ok and full_front.get_data() == rest_front_bytes

    # Hide one layer & solo one layer, ensure image changes, then restore and re-verify exact RGBA
    set_layer_visible("hair", false)
    var hidden_img := CharLoader.compose_layers(static_data, visible_map, "", true)
    var hide_changed := hidden_img.get_data() != rest_front_bytes
    set_solo_layer("left_upper_arm")
    var solo_img := CharLoader.compose_layers(static_data, visible_map, solo_layer_id, true)
    var solo_changed := solo_img.get_data() != rest_front_bytes
    restore_all_layers()
    var restored_img := CharLoader.compose_layers(static_data, visible_map, solo_layer_id, true)
    var exact_restored := restored_img.get_data() == rest_front_bytes
    vp_compare_orig_btn.button_pressed = true
    await get_tree().process_frame
    vp_compare_orig_btn.button_pressed = false
    await get_tree().process_frame
    checks["front_18_layers_and_restore_rgba_exact"] = front_ok and exact_initial and hide_changed and solo_changed and exact_restored
    if not checks["front_18_layers_and_restore_rgba_exact"]:
        failures.append("Front 18-layer toggle/solo/restore RGBA check failed")

    # 3. Switch front -> crossed -> front and check timing + no stale state + crossed exact RGBA
    select_sample("crossed")
    timings["switch_front_to_crossed_ms"] = last_switch_ms
    await get_tree().process_frame
    var crossed_ok: bool = (
        bool(static_data.get("ok", false))
        and current_sample_id == "crossed"
        and solo_layer_id.is_empty()
        and String(static_data.scope_note).find("rear_hem") >= 0
        and CharLoader.compose_layers(static_data, visible_map, "", true).get_data() == (static_data.reassembled as Image).get_data()
    )
    checks["crossed_scope_and_rgba_exact"] = crossed_ok
    if not crossed_ok:
        failures.append("Crossed sample switch, rear_hem scope, or RGBA check failed")

    select_sample("front")
    timings["switch_crossed_to_front_ms"] = last_switch_ms
    await get_tree().process_frame

    # 4. Motion mode: verify exact 4 + 4 + 2 = 10 presets, Rigid/Soft switch, scrub, reset to neutral
    select_mode("motion")
    await get_tree().process_frame
    var presets_verified := 0
    var motion_ok: bool = bool(motion_catalog.get("ok", false)) and int(motion_catalog.total_presets) == 10
    for sample_pair in [["front", ["front_left_arm", "front_right_arm"]], ["crossed", ["crossed_rear_hem"]]]:
        select_sample(String(sample_pair[0]))
        select_mode("motion")
        for sid: String in sample_pair[1]:
            select_motion_subject(sid)
            var presets: Array = motion_catalog.subjects[sid].presets
            for pi in range(presets.size()):
                select_motion_preset(pi)
                var nf := int(presets[pi].frame_count)
                # Scrub to mid frame, switch Pair / Rigid / Soft, then Reset to neutral
                set_motion_frame(nf / 2)
                for ci in range(3):
                    compare_option.select(ci)
                    compare_option.item_selected.emit(ci)
                    await get_tree().process_frame
                compare_option.select(0)
                compare_option.item_selected.emit(0)
                reset_motion_to_neutral()
                var f0 := _get_motion_pair(presets[pi], 0)
                if current_frame_idx != 0 or not f0.ok or f0.rigid.get_data() != f0.soft.get_data():
                    motion_ok = false
                    failures.append("Motion reset/neutral failed on %s/%s" % [sid, String(presets[pi].id)])
                presets_verified += 1
    checks["motion_10_presets_compare_scrub_reset"] = motion_ok and presets_verified == 10
    if not checks["motion_10_presets_compare_scrub_reset"]:
        failures.append("Motion 10-preset verification failed (verified=%d)" % presets_verified)

    # 5. Verify 3 unsupported asset types ("Chưa hỗ trợ", no human rig applied, clean return to Character)
    var unsup_ok := true
    for tid: String in ["creature", "object", "environment"]:
        select_asset_type(tid)
        await get_tree().process_frame
        if not sample_option.disabled or not mode_motion_btn.disabled or canvas.empty_message.find("CHƯA HỖ TRỢ") < 0:
            unsup_ok = false
            failures.append("Unsupported asset type '%s' did not disable controls or show notice" % tid)
    select_asset_type("character")
    await get_tree().process_frame
    checks["unsupported_3_asset_types_and_recovery"] = unsup_ok and not sample_option.disabled
    if not checks["unsupported_3_asset_types_and_recovery"]:
        failures.append("Returning from unsupported asset types to Character failed")

    # 6. Verify corrupt / missing data handling on copies + recovery to valid sample
    var orig_m1 := m1_dir
    var orig_m1_04 := m1_04_dir
    var corrupt_static_ok := true
    if not corrupt_m1_dir.is_empty():
        m1_dir = corrupt_m1_dir
        select_mode("static")
        select_sample("front")
        await get_tree().process_frame
        corrupt_static_ok = has_active_error and not active_error_path.is_empty() and restore_layers_btn.disabled and not sample_option.disabled
        # Recover back to valid sample
        m1_dir = orig_m1
        select_sample("crossed")
        await get_tree().process_frame
        corrupt_static_ok = corrupt_static_ok and (not has_active_error) and static_data.get("ok", false)
        select_sample("front")
        await get_tree().process_frame
        if not corrupt_static_ok:
            failures.append("Corrupt M1 static copy did not report path, disable layer controls, or recover cleanly")
    checks["corrupt_static_detected_and_recovered"] = corrupt_static_ok

    var corrupt_motion_ok := true
    if not corrupt_m1_04_dir.is_empty():
        m1_04_dir = corrupt_m1_04_dir
        motion_catalog = {}
        select_sample("front")
        select_mode("motion")
        await get_tree().process_frame
        corrupt_motion_ok = has_active_error and not active_error_path.is_empty() and play_btn.disabled and not sample_option.disabled
        # Recover back to valid motion catalog
        m1_04_dir = orig_m1_04
        motion_catalog = {}
        select_sample("front")
        select_mode("motion")
        await get_tree().process_frame
        corrupt_motion_ok = corrupt_motion_ok and (not has_active_error) and motion_catalog.get("ok", false)
        if not corrupt_motion_ok:
            failures.append("Corrupt M1-04 motion copy did not report path, disable transport, or recover cleanly")
    checks["corrupt_motion_detected_and_recovered"] = corrupt_motion_ok

    # 7. M1.5-02 automated pivot workflow checks (isolated inside out_dir/tmp_projects so user runs/studio-projects stays clean!)
    var m2_proj_dir := out_dir.path_join("tmp_projects") if not out_dir.is_empty() else projects_dir
    var m1_5_02_res := await _run_m1_5_02_checks(m2_proj_dir)
    checks["m1_5_02_pivot_workflow"] = bool(m1_5_02_res.ok)
    if not bool(m1_5_02_res.ok):
        for mf: String in m1_5_02_res.failures:
            failures.append("M1.5-02: " + mf)

    # 8. M1.5-03 automated checks: close from 3 unsupported tabs + rigid single-layer pivot preview + independent math + CPU benchmark
    var m1_5_03_res := await _run_m1_5_03_checks(m2_proj_dir, String(m1_5_02_res.get("saved_front_path", "")), String(m1_5_02_res.get("saved_crossed_path", "")))
    checks["m1_5_03_pivot_preview_and_tabs"] = bool(m1_5_03_res.ok)
    if not bool(m1_5_03_res.ok):
        for m3f: String in m1_5_03_res.failures:
            failures.append("M1.5-03: " + m3f)

    # 9. M1.5-04 automated checks: offline prompt generator, 4-view management, 2x2 sheet split/remap, portable save/relink, simultaneous pivot+4v guard
    var m4_fv_dir := out_dir.path_join("tmp_four_views") if not out_dir.is_empty() else four_views_dir
    var m1_5_04_res := await _run_m1_5_04_checks(m4_fv_dir, m2_proj_dir, fv_test_inputs_dir)
    checks["m1_5_04_four_views_workspace"] = bool(m1_5_04_res.ok)
    if not bool(m1_5_04_res.ok):
        for m4f: String in m1_5_04_res.failures:
            failures.append("M1.5-04: " + m4f)

    # 10. M1.5-05 automated checks: prompt draft protection + synthetic ground-truth gap analysis + real characters + PNG/JSON export + CPU benchmark
    var m5_exp_dir := out_dir.path_join("tmp_gap_exports") if not out_dir.is_empty() else gap_export_dir
    var m1_5_05_res := await _run_m1_5_05_checks(m4_fv_dir, m5_exp_dir)
    checks["m1_5_05_gap_analysis_and_prompt_guard"] = bool(m1_5_05_res.ok)
    if not bool(m1_5_05_res.ok):
        for m5f: String in m1_5_05_res.failures:
            failures.append("M1.5-05: " + m5f)

    # 11. M1.5-06 automated checks: layer paint & non-destructive mask, synthetic ground truth, mouse zoom/pan/eyedropper, front/crossed post-edit check, 3-way unsaved guard
    var m6_paint_dir := out_dir.path_join("tmp_layer_paint") if not out_dir.is_empty() else paint_dir
    var m1_5_06_res := await _run_m1_5_06_checks(m6_paint_dir, m2_proj_dir, m4_fv_dir)
    checks["m1_5_06_layer_paint_and_mask"] = bool(m1_5_06_res.ok)
    if not bool(m1_5_06_res.ok):
        for m6f: String in m1_5_06_res.failures:
            failures.append("M1.5-06: " + m6f)

    var passed := failures.is_empty()
    var result_doc := {
        "passed": passed,
        "checks": checks,
        "m1_05_report": m1_05_eval,
        "m1_05_regressions": m1_5_reg_or_default(m1_05_reg),
        "m1_5_02": m1_5_02_res,
        "m1_5_03": m1_5_03_res,
        "m1_5_04": m1_5_04_res,
        "m1_5_05": m1_5_05_res,
        "m1_5_06": m1_5_06_res,
        "presets_verified": presets_verified,
        "timings_ms": timings,
        "failures": failures,
    }
    if not out_dir.is_empty():
        DirAccess.make_dir_recursive_absolute(out_dir)
        var f := FileAccess.open(out_dir.path_join("studio_check.json"), FileAccess.WRITE)
        f.store_string(JSON.stringify(result_doc, "  "))
        f.close()

    if passed:
        print("M1_5_01_STUDIO_CHECK_OK ", JSON.stringify(timings))
        get_tree().quit(0)
    else:
        push_error("M1_5_01_STUDIO_CHECK_FAILED: " + "; ".join(failures))
        get_tree().quit(1)

func _sim_lmb_click(pos: Vector2) -> void:
    var p := InputEventMouseButton.new()
    p.button_index = MOUSE_BUTTON_LEFT
    p.pressed = true
    p.position = pos
    canvas._gui_input(p)
    var r := InputEventMouseButton.new()
    r.button_index = MOUSE_BUTTON_LEFT
    r.pressed = false
    r.position = pos
    canvas._gui_input(r)

func _sim_lmb_drag(from_pos: Vector2, mid_pos: Vector2, to_pos: Vector2) -> void:
    var p := InputEventMouseButton.new()
    p.button_index = MOUSE_BUTTON_LEFT
    p.pressed = true
    p.position = from_pos
    canvas._gui_input(p)
    var m1 := InputEventMouseMotion.new()
    m1.position = mid_pos
    m1.relative = mid_pos - from_pos
    canvas._gui_input(m1)
    var m2 := InputEventMouseMotion.new()
    m2.position = to_pos
    m2.relative = to_pos - mid_pos
    canvas._gui_input(m2)
    var r := InputEventMouseButton.new()
    r.button_index = MOUSE_BUTTON_LEFT
    r.pressed = false
    r.position = to_pos
    canvas._gui_input(r)

func _find_opaque_pixel_for_layer(layer_id: String, require_topmost: bool = true) -> Vector2i:
    var target_im: Image = null
    for it: Dictionary in static_data.layers:
        if String(it.id) == layer_id:
            target_im = it.image
            break
    if target_im == null:
        return Vector2i(-1, -1)
    var w := target_im.get_width()
    var h := target_im.get_height()
    var candidates: Array[Vector2i] = []
    for y in range(0, h, 3):
        for x in range(0, w, 3):
            if target_im.get_pixel(x, y).a > 0.5:
                if not require_topmost:
                    candidates.append(Vector2i(x, y))
                else:
                    var pk := CharLoader.pick_layer_at_pixel(static_data, visible_map, "", Vector2i(x, y))
                    if String(pk.hit) == "layer" and String(pk.layer_id) == layer_id:
                        candidates.append(Vector2i(x, y))
    if candidates.is_empty():
        return Vector2i(-1, -1)
    return candidates[candidates.size() / 2]

func _find_overlap_pixel_pair() -> Dictionary:
    # Find pixel where a higher-z layer and a lower-z layer are both opaque
    var layers: Array = static_data.layers
    var dims: Vector2i = static_data.dims
    for y in range(0, dims.y, 3):
        for x in range(0, dims.x, 3):
            var top_id := ""
            var under_id := ""
            for i in range(layers.size() - 1, -1, -1):
                var it: Dictionary = layers[i]
                if (it.image as Image).get_pixel(x, y).a > 0.5:
                    if top_id.is_empty():
                        top_id = String(it.id)
                    else:
                        under_id = String(it.id)
                        return {"pixel": Vector2i(x, y), "top": top_id, "under": under_id}
    return {}

func _find_residual_only_pixel() -> Vector2i:
    if static_data.residual == null:
        return Vector2i(-1, -1)
    var rim: Image = static_data.residual
    var w := rim.get_width()
    var h := rim.get_height()
    for y in range(h):
        for x in range(w):
            if rim.get_pixel(x, y).a > 0.0:
                var pk := CharLoader.pick_layer_at_pixel(static_data, visible_map, "", Vector2i(x, y))
                if String(pk.hit) == "residual":
                    return Vector2i(x, y)
    return Vector2i(-1, -1)

func _run_m1_5_02_checks(work_proj_dir: String) -> Dictionary:
    var m2_fails: Array[String] = []
    var sub := {}
    var saved_proj_dir := projects_dir
    projects_dir = work_proj_dir
    DirAccess.make_dir_recursive_absolute(work_proj_dir)

    select_asset_type("character")
    select_sample("front")
    select_mode("static")
    vp_compare_orig_btn.button_pressed = false
    vp_overlay_btn.button_pressed = true
    canvas.fit_to_view()
    await get_tree().process_frame
    await get_tree().process_frame

    # 1. Alpha-based picking on real front layers + synthetic z-order occlusion + hide/show + solo + transparent + residual
    var arm_px := _find_opaque_pixel_for_layer("left_upper_arm", true)
    var hair_px := _find_opaque_pixel_for_layer("hair", true)
    var res_px := _find_residual_only_pixel()
    var pick_ok := arm_px.x >= 0 and hair_px.x >= 0 and res_px.x >= 0
    if pick_ok:
        # Click opaque hair pixel -> selects hair
        select_layer("left_upper_arm")
        _sim_lmb_click(canvas.image_pixel_to_screen(hair_px))
        if selected_layer_id != "hair":
            pick_ok = false
            m2_fails.append("Alpha pick did not select hair (got %s)" % selected_layer_id)
        # Hide hair -> clicking same pixel must NOT select hair (hits transparent on 0-overlap partition)
        select_layer("left_upper_arm")
        set_layer_visible("hair", false)
        _sim_lmb_click(canvas.image_pixel_to_screen(hair_px))
        if selected_layer_id != "left_upper_arm" or String(last_pick_info.get("hit", "")) != "transparent":
            pick_ok = false
            m2_fails.append("Hidden hair pixel still selected hair or wrong layer")
        restore_all_layers()
        # Solo left_upper_arm -> clicking hair pixel must NOT select hidden layer
        set_solo_layer("left_upper_arm")
        _sim_lmb_click(canvas.image_pixel_to_screen(hair_px))
        if selected_layer_id != "left_upper_arm" or String(last_pick_info.get("hit", "")) != "transparent":
            pick_ok = false
            m2_fails.append("Solo pick leaked to non-solo layer")
        set_solo_layer("")
        # Click transparent corner (0, 0) -> keeps current selected_layer_id
        select_layer("left_upper_arm")
        _sim_lmb_click(canvas.image_pixel_to_screen(Vector2i(0, 0)))
        if selected_layer_id != "left_upper_arm" or String(last_pick_info.get("hit", "")) != "transparent":
            pick_ok = false
            m2_fails.append("Transparent click did not preserve selection")
        # Click residual pixel -> returns residual and preserves selection
        _sim_lmb_click(canvas.image_pixel_to_screen(res_px))
        if selected_layer_id != "left_upper_arm" or String(last_pick_info.get("hit", "")) != "residual":
            pick_ok = false
            m2_fails.append("Residual click did not classify as residual or altered selection")
        # Click opaque left_upper_arm pixel -> selects left_upper_arm
        select_layer("hair")
        _sim_lmb_click(canvas.image_pixel_to_screen(arm_px))
        if selected_layer_id != "left_upper_arm":
            pick_ok = false
            m2_fails.append("Clicking left_upper_arm opaque pixel did not select left_upper_arm")

        # Synthetic 2-layer z-order overlap check (top z=9 over under z=1 at same pixel)
        var im_under := Image.create_empty(8, 8, false, Image.FORMAT_RGBA8)
        im_under.set_pixel(3, 3, Color(1, 0, 0, 1))
        var im_top := Image.create_empty(8, 8, false, Image.FORMAT_RGBA8)
        im_top.set_pixel(3, 3, Color(0, 1, 0, 1))
        var syn_sample := {
            "dims": Vector2i(8, 8),
            "residual": null,
            "layers": [
                {"id": "under_part", "label": "Under", "z_order": 1, "image": im_under},
                {"id": "top_part", "label": "Top", "z_order": 9, "image": im_top},
            ],
        }
        var p_both := CharLoader.pick_layer_at_pixel(syn_sample, {"under_part": true, "top_part": true}, "", Vector2i(3, 3))
        var p_hide_top := CharLoader.pick_layer_at_pixel(syn_sample, {"under_part": true, "top_part": false}, "", Vector2i(3, 3))
        var p_solo_under := CharLoader.pick_layer_at_pixel(syn_sample, {"under_part": true, "top_part": true}, "under_part", Vector2i(3, 3))
        if String(p_both.layer_id) != "top_part" or String(p_hide_top.layer_id) != "under_part" or String(p_solo_under.layer_id) != "under_part":
            pick_ok = false
            m2_fails.append("Synthetic z-order occlusion pick failed")
    else:
        m2_fails.append("Could not locate test pixels for alpha/residual picking")
    sub["alpha_picking"] = pick_ok

    # 2. Coordinate conversion round-trip across multiple zoom & pan levels
    var coord_ok := true
    var test_pts := [Vector2i(245, 203), Vector2i(0, 0), Vector2i(348, 886), Vector2i(179, 149)]
    var test_views := [
        {"zoom": 0.5, "pan": Vector2.ZERO},
        {"zoom": 1.0, "pan": Vector2(47.0, -31.0)},
        {"zoom": 2.25, "pan": Vector2(-80.0, 65.0)},
    ]
    for tv: Dictionary in test_views:
        canvas.set_zoom_level(float(tv.zoom))
        canvas.pan = tv.pan
        for pt: Vector2i in test_pts:
            var sp := canvas.image_pixel_to_screen(pt)
            var back := canvas.screen_to_image_pixel(sp)
            if not bool(back.in_bounds) or (back.pixel as Vector2i) != pt:
                coord_ok = false
                m2_fails.append("Coord round-trip failed at zoom=%s pan=%s pt=%s got=%s" % [str(tv.zoom), str(tv.pan), str(pt), str(back.pixel)])
    canvas.fit_to_view()
    sub["coord_zoom_pan_roundtrip"] = coord_ok

    # 3. Gesture disambiguation (pan vs click vs pivot drag) + front left_upper_arm (245,203) + undo/redo/reset
    var edit_ok := true
    select_layer("left_upper_arm")
    var base_arm := pivot_ws.get_base_pivot("front", "left_upper_arm")
    if base_arm != Vector2i(245, 203):
        edit_ok = false
        m2_fails.append("Expected front left_upper_arm base pivot (245,203), got %s" % str(base_arm))
    # Pan gesture starting away from pivot handle must pan canvas and NOT change layer or pivot
    var pan_before: Vector2 = canvas.pan
    var pan_start := canvas.image_pixel_to_screen(Vector2i(10, 10))
    _sim_lmb_drag(pan_start, pan_start + Vector2(20, 15), pan_start + Vector2(42, 30))
    if canvas.pan == pan_before or selected_layer_id != "left_upper_arm" or pivot_ws.get_current_pivot("front", "left_upper_arm") != Vector2i(245, 203):
        edit_ok = false
        m2_fails.append("LMB pan gesture did not pan cleanly or altered layer/pivot")
    canvas.fit_to_view()
    # Pivot drag: (245, 203) -> (253, 196) -> (261, 191) = EXACTLY 1 undo step
    var undo_before := (pivot_ws.get_session("front").undo_stack as Array).size()
    _sim_lmb_drag(
        canvas.image_pixel_to_screen(Vector2i(245, 203)),
        canvas.image_pixel_to_screen(Vector2i(253, 196)),
        canvas.image_pixel_to_screen(Vector2i(261, 191))
    )
    var cur_after_drag := pivot_ws.get_current_pivot("front", "left_upper_arm")
    var undo_after_drag := (pivot_ws.get_session("front").undo_stack as Array).size()
    if cur_after_drag != Vector2i(261, 191) or (undo_after_drag - undo_before) != 1:
        edit_ok = false
        m2_fails.append("Pivot drag expected (261,191) in 1 undo step; got %s (steps=%d)" % [str(cur_after_drag), undo_after_drag - undo_before])
    # Numeric input outside layer alpha (10, 10) must be accepted (not forced into alpha!)
    pivot_x_spin.value = 10
    pivot_y_spin.value = 10
    if pivot_ws.get_current_pivot("front", "left_upper_arm") != Vector2i(10, 10):
        edit_ok = false
        m2_fails.append("Numeric input outside layer alpha (10,10) failed")
    # Undo twice (Y then X) -> (261, 191), then undo drag -> (245, 203), redo -> (261, 191)
    perform_undo()
    perform_undo()
    if pivot_ws.get_current_pivot("front", "left_upper_arm") != Vector2i(261, 191):
        edit_ok = false
        m2_fails.append("Undo numeric input did not return to (261,191), got %s" % str(pivot_ws.get_current_pivot("front", "left_upper_arm")))
    perform_undo()
    if pivot_ws.get_current_pivot("front", "left_upper_arm") != Vector2i(245, 203):
        edit_ok = false
        m2_fails.append("Undo drag did not return to (245,203)")
    perform_redo()
    if pivot_ws.get_current_pivot("front", "left_upper_arm") != Vector2i(261, 191):
        edit_ok = false
        m2_fails.append("Redo drag did not restore (261,191)")
    # Reset single + Reset all + Undo back to (261, 191)
    select_layer("hair")
    apply_pivot_numeric_input(Vector2i(185, 145))
    perform_reset_selected_pivot()
    if pivot_ws.get_current_pivot("front", "hair") != Vector2i(179, 149):
        edit_ok = false
        m2_fails.append("Single pivot reset on hair failed")
    apply_pivot_numeric_input(Vector2i(185, 145))
    perform_reset_all_pivots()
    if pivot_ws.get_modified_count("front") != 0:
        edit_ok = false
        m2_fails.append("Reset all pivots on front did not zero modified count")
    perform_undo()
    select_layer("hair")
    perform_reset_selected_pivot()
    select_layer("left_upper_arm")
    sub["front_drag_input_undo_redo_reset"] = edit_ok

    # 4. Disclaimer on edited state + overlay-off RGBA exact match
    var disclaimer_ok := true
    if bool(m1_05_data.get("ok", false)):
        disclaimer_ok = right_m105_label.text.find("CHƯA ĐƯỢC KIỂM CHỨNG") >= 0 and right_m105_label.text.find("CHỈ áp dụng cho bản chuẩn") >= 0
    else:
        disclaimer_ok = right_m105_label.text.find("Cổng cứng") < 0 and right_m105_label.text.find("Sẵn sàng") < 0
    vp_overlay_btn.button_pressed = false
    await get_tree().process_frame
    var rgba_off_ok: bool = (not canvas.show_overlays) and CharLoader.compose_layers(static_data, visible_map, "", true).get_data() == (static_data.reassembled as Image).get_data()
    vp_overlay_btn.button_pressed = true
    if not disclaimer_ok:
        m2_fails.append("M1-05 card missing edited-vs-canonical disclaimer")
    if not rgba_off_ok:
        m2_fails.append("Overlay-off RGBA did not match reassembled.png")
    sub["edited_disclaimer_and_overlay_off_rgba"] = disclaimer_ok and rgba_off_ok

    # 5. Unsaved guard check + Crossed rear_hem (113, 470) + per-sample isolation
    _request_switch_sample_ui("crossed")
    var unsaved_guard_ok := unsaved_dialog.visible and _pending_unsaved_action == "switch_sample"
    unsaved_dialog.hide()
    _on_unsaved_dialog_canceled()
    if not unsaved_guard_ok:
        m2_fails.append("Unsaved changes dialog did not trigger on dirty sample switch")

    select_sample("crossed")
    await get_tree().process_frame
    var crossed_sess := pivot_ws.get_session("crossed")
    var crossed_ok := (
        (crossed_sess.editable_ids as Array) == ["rear_hem"]
        and not pivot_ws.is_editable("crossed", "torso")
        and not pivot_ws.is_editable("crossed", "weapon")
        and pivot_ws.get_base_pivot("crossed", "rear_hem") == Vector2i(113, 470)
    )
    select_layer("rear_hem")
    apply_pivot_numeric_input(Vector2i(125, 458))
    crossed_ok = crossed_ok and pivot_ws.get_current_pivot("crossed", "rear_hem") == Vector2i(125, 458)
    # Switch crossed -> front -> crossed and verify independent state!
    select_sample("front")
    var front_still := pivot_ws.get_current_pivot("front", "left_upper_arm") == Vector2i(261, 191)
    select_sample("crossed")
    var crossed_still := pivot_ws.get_current_pivot("crossed", "rear_hem") == Vector2i(125, 458)
    if not (crossed_ok and front_still and crossed_still):
        m2_fails.append("Crossed rear_hem scope or front<->crossed isolation failed")
    sub["crossed_rear_hem_and_isolation"] = unsaved_guard_ok and crossed_ok and front_still and crossed_still

    # 6. Save versioned projects (non-overwrite) + invalid file rejections (preserving active session)
    var save_crossed := save_current_workspace()
    select_sample("front")
    var save_front_v1 := save_current_workspace()
    var save_front_v2 := save_current_workspace()
    var save_ok := (
        bool(save_crossed.ok)
        and bool(save_front_v1.ok)
        and bool(save_front_v2.ok)
        and String(save_front_v1.path) != String(save_front_v2.path)
        and FileAccess.file_exists(String(save_front_v1.path))
        and FileAccess.file_exists(String(save_front_v2.path))
        and not pivot_ws.is_dirty("front")
    )
    if not save_ok:
        m2_fails.append("Versioned save failed or overwrote prior version")

    # Build 7 invalid project files and verify ALL are rejected while preserving active front (261,191)
    var inv_dir := work_proj_dir.path_join("invalid_cases")
    DirAccess.make_dir_recursive_absolute(inv_dir)
    var base_saved: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(String(save_front_v1.path)))
    var bad_cases := [
        {"name": "wrong_source", "mut": func(d: Dictionary): d["source_id"] = "99999999-000000"},
        {"name": "wrong_sample", "mut": func(d: Dictionary): d["sample_id"] = "crossed"},
        {"name": "wrong_sha", "mut": func(d: Dictionary): d["metadata_sha256"] = "0000deadbeef"},
        {"name": "wrong_type", "mut": func(d: Dictionary): (d.pivots[0] as Dictionary)["pivot"] = ["261", 191]},
        {"name": "missing_layer", "mut": func(d: Dictionary): (d.pivots as Array).pop_back()},
        {"name": "duplicate_layer", "mut": func(d: Dictionary): (d.pivots as Array).append((d.pivots[0] as Dictionary).duplicate(true))},
        {"name": "out_of_bounds", "mut": func(d: Dictionary): (d.pivots[0] as Dictionary)["pivot"] = [400, -5]},
    ]
    var inv_ok := true
    var inv_rejected_count := 0
    for bc: Dictionary in bad_cases:
        var copy_d: Dictionary = base_saved.duplicate(true)
        (bc.mut as Callable).call(copy_d)
        var bp := inv_dir.path_join(String(bc.name) + ".json")
        var bf := FileAccess.open(bp, FileAccess.WRITE)
        bf.store_string(JSON.stringify(copy_d, "  "))
        bf.close()
        var lres := open_workspace_file(bp)
        var kept := pivot_ws.get_current_pivot("front", "left_upper_arm") == Vector2i(261, 191)
        if not bool(lres.ok) and kept:
            inv_rejected_count += 1
        else:
            inv_ok = false
            m2_fails.append("Invalid project '%s' was not rejected or mutated active session" % String(bc.name))
    _clear_error()

    # Reload valid saved_front_v1 after resetting to canonical
    perform_reset_all_pivots()
    var reload_res := open_workspace_file(String(save_front_v1.path))
    var reload_ok := bool(reload_res.ok) and pivot_ws.get_current_pivot("front", "left_upper_arm") == Vector2i(261, 191)
    if not reload_ok:
        m2_fails.append("Reloading valid saved workspace failed")
    sub["save_reload_and_invalid_reject"] = save_ok and inv_ok and reload_ok

    # 7. Full UI-signal dialog & close-guard checks (cancel, wrong_sha, valid open, other-sample dirty, 2 samples dirty, write failure, cancel close, discard close)
    var wrong_sha_path := inv_dir.path_join("wrong_sha.json")
    var dlg_res := await _run_m1_5_02_dialog_guard_checks(work_proj_dir, String(save_front_v1.path), wrong_sha_path)
    sub["ui_dialog_and_close_guards"] = bool(dlg_res.ok)
    if not bool(dlg_res.ok):
        for df: String in dlg_res.failures:
            m2_fails.append("DialogGuard: " + df)

    # Clean reset so subsequent M1.5-01 checks see clean baseline
    perform_reset_all_pivots()
    pivot_ws.sessions.clear()
    projects_dir = saved_proj_dir
    select_sample("front")

    return {
        "ok": m2_fails.is_empty(),
        "subchecks": sub,
        "dialog_guards": dlg_res,
        "invalid_cases_rejected": "%d/%d" % [inv_rejected_count, bad_cases.size()],
        "saved_front_path": String(save_front_v1.get("path", "")),
        "saved_crossed_path": String(save_crossed.get("path", "")),
        "close_saved_front_path": String(dlg_res.get("close_saved_front_path", "")),
        "close_saved_crossed_path": String(dlg_res.get("close_saved_crossed_path", "")),
        "failures": m2_fails,
    }

func _run_m1_5_02_dialog_guard_checks(work_proj_dir: String, valid_front_path: String, wrong_sha_path: String) -> Dictionary:
    var dfails: Array[String] = []
    var dsub := {}
    var close_saved_front := ""
    var close_saved_crossed := ""
    var prev_intercept := _intercept_quit_for_test
    _intercept_quit_for_test = true
    _test_quit_requested = false

    # Fresh clean sessions for deterministic UI-signal testing
    pivot_ws.sessions.clear()
    select_asset_type("character")
    select_sample("front")
    select_mode("static")
    select_layer("left_upper_arm")
    await get_tree().process_frame

    # Case A: Edit front -> Open button -> "Mở tệp không lưu trước" -> Cancel FileDialog -> MUST preserve coords, dirty, undo, UI
    apply_pivot_numeric_input(Vector2i(261, 191))
    open_project_btn.pressed.emit()
    var dlg_shown_a := unsaved_dialog.visible
    unsaved_dialog.custom_action.emit("discard")
    open_file_dialog.hide()
    open_file_dialog.canceled.emit()
    var case_a_ok := (
        dlg_shown_a
        and pivot_ws.get_current_pivot("front", "left_upper_arm") == Vector2i(261, 191)
        and pivot_ws.is_dirty("front")
        and pivot_ws.can_undo("front")
        and int(round(pivot_x_spin.value)) == 261
        and int(round(pivot_y_spin.value)) == 191
        and canvas.current_pivot == Vector2i(261, 191)
    )
    if not case_a_ok:
        dfails.append("cancel_file_chooser lost session state")
    dsub["cancel_file_chooser"] = case_a_ok

    # Case B: Open button -> "Mở tệp không lưu trước" -> Select wrong_sha.json -> MUST report error AND preserve coords, dirty, undo, UI
    open_project_btn.pressed.emit()
    unsaved_dialog.custom_action.emit("discard")
    open_file_dialog.hide()
    open_file_dialog.file_selected.emit(wrong_sha_path)
    var case_b_ok := (
        has_active_error
        and active_error_msg.find("metadata_sha256") >= 0
        and pivot_ws.get_current_pivot("front", "left_upper_arm") == Vector2i(261, 191)
        and pivot_ws.is_dirty("front")
        and pivot_ws.can_undo("front")
        and int(round(pivot_x_spin.value)) == 261
        and canvas.current_pivot == Vector2i(261, 191)
    )
    if not case_b_ok:
        dfails.append("open_wrong_sha_via_ui lost session state or missed error")
    dsub["open_wrong_sha_via_ui"] = case_b_ok
    _clear_error()

    # Case C: Edit to (275, 180) -> Open button -> "Mở tệp không lưu trước" -> Select VALID saved file -> MUST replace session cleanly
    apply_pivot_numeric_input(Vector2i(275, 180))
    open_project_btn.pressed.emit()
    unsaved_dialog.custom_action.emit("discard")
    open_file_dialog.hide()
    open_file_dialog.file_selected.emit(valid_front_path)
    var case_c_ok := (
        not has_active_error
        and pivot_ws.get_current_pivot("front", "left_upper_arm") == Vector2i(261, 191)
        and not pivot_ws.is_dirty("front")
        and int(round(pivot_x_spin.value)) == 261
    )
    if not case_c_ok:
        dfails.append("open_valid_via_ui failed to load (261,191)")
    dsub["open_valid_via_ui"] = case_c_ok

    # Case D: Cancel Close when dirty -> MUST NOT quit, keep dirty & coords
    apply_pivot_numeric_input(Vector2i(263, 189))
    _test_quit_requested = false
    notification(Node.NOTIFICATION_WM_CLOSE_REQUEST)
    var dlg_d := unsaved_dialog.visible and unsaved_dialog.dialog_text.find("front") >= 0
    unsaved_dialog.hide()
    unsaved_dialog.canceled.emit()
    var case_d_ok := (
        dlg_d
        and not _test_quit_requested
        and pivot_ws.is_dirty("front")
        and pivot_ws.get_current_pivot("front", "left_upper_arm") == Vector2i(263, 189)
    )
    if not case_d_ok:
        dfails.append("cancel_close_keeps_dirty failed")
    dsub["cancel_close_keeps_dirty"] = case_d_ok

    # Case E: ONLY OTHER sample dirty (front dirty at 263,189; switch to clean crossed via UI signal) -> Close & Save MUST save front!
    sample_option.item_selected.emit(1)
    var switch_dlg_ok := unsaved_dialog.visible and unsaved_dialog.dialog_text.find("giữ nguyên") >= 0
    unsaved_dialog.custom_action.emit("discard")
    await get_tree().process_frame
    _test_quit_requested = false
    last_saved_batch.clear()
    notification(Node.NOTIFICATION_WM_CLOSE_REQUEST)
    var other_prompt_ok := unsaved_dialog.visible and unsaved_dialog.dialog_text.find("front") >= 0 and unsaved_dialog.dialog_text.find("crossed") < 0
    unsaved_dialog.hide()
    unsaved_dialog.confirmed.emit()
    var case_e_ok := (
        switch_dlg_ok
        and current_sample_id == "crossed"
        and other_prompt_ok
        and _test_quit_requested
        and not pivot_ws.is_dirty("front")
        and not pivot_ws.is_dirty("crossed")
        and last_saved_batch.size() == 1
        and String(last_saved_batch[0].sample_id) == "front"
    )
    if not case_e_ok:
        dfails.append("close_other_sample_only_dirty failed")
    dsub["close_other_sample_only_dirty"] = case_e_ok

    # Case F: Write failure when BOTH front (261,191) and crossed (125,458) are dirty -> MUST NOT quit, show error, keep BOTH dirty!
    select_sample("front")
    select_layer("left_upper_arm")
    apply_pivot_numeric_input(Vector2i(261, 191))
    sample_option.item_selected.emit(1)
    unsaved_dialog.custom_action.emit("discard")
    await get_tree().process_frame
    select_layer("rear_hem")
    apply_pivot_numeric_input(Vector2i(125, 458))

    var blocker_file := work_proj_dir.path_join("not_a_dir_blocker.txt")
    var bf := FileAccess.open(blocker_file, FileAccess.WRITE)
    bf.store_string("blocker")
    bf.close()
    var saved_pdir := projects_dir
    projects_dir = blocker_file
    _test_quit_requested = false
    notification(Node.NOTIFICATION_WM_CLOSE_REQUEST)
    var both_prompt_ok := unsaved_dialog.visible and unsaved_dialog.dialog_text.find("front") >= 0 and unsaved_dialog.dialog_text.find("crossed") >= 0
    unsaved_dialog.hide()
    unsaved_dialog.confirmed.emit()
    var case_f_ok := (
        both_prompt_ok
        and not _test_quit_requested
        and has_active_error
        and pivot_ws.is_dirty("front")
        and pivot_ws.is_dirty("crossed")
        and pivot_ws.get_current_pivot("front", "left_upper_arm") == Vector2i(261, 191)
        and pivot_ws.get_current_pivot("crossed", "rear_hem") == Vector2i(125, 458)
    )
    if not case_f_ok:
        dfails.append("close_write_error_blocks_quit failed")
    dsub["close_write_error_blocks_quit"] = case_f_ok
    projects_dir = saved_pdir
    _clear_error()

    # Case G: Save & Close when BOTH front (261,191) and crossed (125,458) are dirty -> MUST save BOTH and quit!
    var close_dir := work_proj_dir.path_join("close_saved_both")
    projects_dir = close_dir
    _test_quit_requested = false
    last_saved_batch.clear()
    notification(Node.NOTIFICATION_WM_CLOSE_REQUEST)
    unsaved_dialog.hide()
    unsaved_dialog.confirmed.emit()
    for entry: Dictionary in last_saved_batch:
        if String(entry.sample_id) == "front":
            close_saved_front = String(entry.path)
        elif String(entry.sample_id) == "crossed":
            close_saved_crossed = String(entry.path)
    var case_g_ok := (
        _test_quit_requested
        and not pivot_ws.is_dirty("front")
        and not pivot_ws.is_dirty("crossed")
        and last_saved_batch.size() == 2
        and FileAccess.file_exists(close_saved_front)
        and FileAccess.file_exists(close_saved_crossed)
    )
    if not case_g_ok:
        dfails.append("close_saves_both_dirty_samples failed (batch=%s)" % str(last_saved_batch))
    dsub["close_saves_both_dirty_samples"] = case_g_ok
    projects_dir = saved_pdir

    # Case H: Explicit Discard All & Close -> clears dirty across BOTH samples and quits
    select_sample("front")
    select_layer("left_upper_arm")
    apply_pivot_numeric_input(Vector2i(270, 182))
    select_sample("crossed")
    select_layer("rear_hem")
    apply_pivot_numeric_input(Vector2i(130, 450))
    _test_quit_requested = false
    notification(Node.NOTIFICATION_WM_CLOSE_REQUEST)
    unsaved_dialog.hide()
    unsaved_dialog.custom_action.emit("discard")
    var case_h_ok := (
        _test_quit_requested
        and not pivot_ws.is_dirty("front")
        and not pivot_ws.is_dirty("crossed")
        and pivot_ws.get_current_pivot("front", "left_upper_arm") == Vector2i(261, 191)
        and pivot_ws.get_current_pivot("crossed", "rear_hem") == Vector2i(125, 458)
    )
    if not case_h_ok:
        dfails.append("close_discard_all_explicit failed")
    dsub["close_discard_all_explicit"] = case_h_ok

    _intercept_quit_for_test = prev_intercept
    _test_quit_requested = false
    return {
        "ok": dfails.is_empty(),
        "cases": dsub,
        "close_saved_front_path": close_saved_front,
        "close_saved_crossed_path": close_saved_crossed,
        "failures": dfails,
    }

func _run_verify_pivot_cli(spec: String, out_json: String) -> void:
    # spec format: "<sample_id>:<layer_id>:<expected_x>:<expected_y>"
    var parts := spec.split(":")
    var ok := false
    var actual := Vector2i(-1, -1)
    var msg := ""
    if parts.size() != 4:
        msg = "Invalid --verify-pivot spec: " + spec
    else:
        var sid := parts[0]
        var lid := parts[1]
        var ex := int(parts[2])
        var ey := int(parts[3])
        if current_sample_id != sid:
            select_sample(sid)
        if pivot_ws.is_editable(sid, lid):
            actual = pivot_ws.get_current_pivot(sid, lid)
            ok = (actual == Vector2i(ex, ey)) and (not has_active_error)
            msg = "OK" if ok else ("Mismatch expected (%d,%d) got %s" % [ex, ey, str(actual)])
        else:
            msg = "Layer %s not editable on %s" % [lid, sid]
    var doc := {
        "passed": ok,
        "spec": spec,
        "actual": [actual.x, actual.y],
        "loaded_version_id": String(pivot_ws.get_session(current_sample_id).get("loaded_version_id", "")),
        "disclaimer_shown": right_m105_label.text.find("CHƯA ĐƯỢC KIỂM CHỨNG") >= 0,
        "message": msg,
    }
    if not out_json.is_empty():
        DirAccess.make_dir_recursive_absolute(out_json.get_base_dir())
        var f := FileAccess.open(out_json, FileAccess.WRITE)
        f.store_string(JSON.stringify(doc, "  "))
        f.close()
    if ok:
        print("M1_5_02_VERIFY_PIVOT_OK ", JSON.stringify(doc))
        get_tree().quit(0)
    else:
        push_error("M1_5_02_VERIFY_PIVOT_FAILED: " + msg)
        get_tree().quit(1)

func _run_m1_5_02_gui_capture(out_dir: String) -> void:
    DirAccess.make_dir_recursive_absolute(out_dir)
    var shots: Array[Dictionary] = []
    var all_ok := true
    var cap_proj_dir := out_dir.path_join("capture_projects")
    projects_dir = cap_proj_dir
    DirAccess.make_dir_recursive_absolute(cap_proj_dir)

    for res: Vector2i in [Vector2i(1280, 720), Vector2i(1920, 1080)]:
        DisplayServer.window_set_size(res)
        await _wait_rendered_frames(4)
        var tag := "%dx%d" % [res.x, res.y]

        # Fresh baseline for this resolution
        pivot_ws.sessions.clear()
        select_asset_type("character")
        select_sample("front")
        select_mode("static")
        vp_compare_orig_btn.button_pressed = false
        vp_overlay_btn.button_pressed = true
        vp_bg_btn.button_pressed = false
        canvas.fit_to_view()
        await _wait_rendered_frames(3)

        # Click real opaque pixel on left_upper_arm (BEFORE shot)
        var arm_px := _find_opaque_pixel_for_layer("left_upper_arm", true)
        _sim_lmb_click(canvas.image_pixel_to_screen(arm_px))
        await _wait_rendered_frames(3)
        var lay_fb := _check_visible_layout_overlaps()
        var p_fb := out_dir.path_join("%s_front_before_pivot.png" % tag)
        get_viewport().get_texture().get_image().save_png(p_fb)
        shots.append({"file": p_fb, "resolution": tag, "state": "front_before_pivot", "pivot": [245, 203], "layout": lay_fb})
        if not lay_fb.ok:
            all_ok = false

        # Real mouse drag left_upper_arm (245,203) -> (261,191) (AFTER shot)
        _sim_lmb_drag(
            canvas.image_pixel_to_screen(Vector2i(245, 203)),
            canvas.image_pixel_to_screen(Vector2i(253, 196)),
            canvas.image_pixel_to_screen(Vector2i(261, 191))
        )
        await _wait_rendered_frames(3)
        var cur_f := pivot_ws.get_current_pivot("front", "left_upper_arm")
        var lay_fa := _check_visible_layout_overlaps()
        var p_fa := out_dir.path_join("%s_front_after_pivot_drag.png" % tag)
        get_viewport().get_texture().get_image().save_png(p_fa)
        shots.append({"file": p_fa, "resolution": tag, "state": "front_after_pivot_drag", "pivot": [cur_f.x, cur_f.y], "layout": lay_fa})
        if not lay_fa.ok or cur_f != Vector2i(261, 191):
            all_ok = false

        # At 1280x720 also capture overlays OFF shot
        if res.x == 1280:
            vp_overlay_btn.button_pressed = false
            await _wait_rendered_frames(3)
            var lay_fo := _check_visible_layout_overlaps()
            var p_fo := out_dir.path_join("%s_front_overlays_off.png" % tag)
            get_viewport().get_texture().get_image().save_png(p_fo)
            shots.append({"file": p_fo, "resolution": tag, "state": "front_overlays_off", "layout": lay_fo})
            if not lay_fo.ok:
                all_ok = false
            vp_overlay_btn.button_pressed = true

        # Crossed rear_hem BEFORE (113,470) & AFTER (125,458)
        select_sample("crossed")
        select_mode("static")
        select_layer("rear_hem")
        canvas.fit_to_view()
        await _wait_rendered_frames(3)
        var lay_cb := _check_visible_layout_overlaps()
        var p_cb := out_dir.path_join("%s_crossed_before_rear_hem.png" % tag)
        get_viewport().get_texture().get_image().save_png(p_cb)
        shots.append({"file": p_cb, "resolution": tag, "state": "crossed_before_rear_hem", "pivot": [113, 470], "layout": lay_cb})
        if not lay_cb.ok:
            all_ok = false

        _sim_lmb_drag(
            canvas.image_pixel_to_screen(Vector2i(113, 470)),
            canvas.image_pixel_to_screen(Vector2i(119, 464)),
            canvas.image_pixel_to_screen(Vector2i(125, 458))
        )
        save_current_workspace()
        await _wait_rendered_frames(3)
        var cur_c := pivot_ws.get_current_pivot("crossed", "rear_hem")
        var lay_ca := _check_visible_layout_overlaps()
        var p_ca := out_dir.path_join("%s_crossed_after_rear_hem_edit.png" % tag)
        get_viewport().get_texture().get_image().save_png(p_ca)
        shots.append({"file": p_ca, "resolution": tag, "state": "crossed_after_rear_hem_edit", "pivot": [cur_c.x, cur_c.y], "layout": lay_ca})
        if not lay_ca.ok or cur_c != Vector2i(125, 458):
            all_ok = false

    var doc := {"passed": all_ok, "shots": shots}
    var f := FileAccess.open(out_dir.path_join("m1_5_02_capture_report.json"), FileAccess.WRITE)
    f.store_string(JSON.stringify(doc, "  "))
    f.close()
    if all_ok:
        print("M1_5_02_STUDIO_CAPTURE_OK ", shots.size())
        get_tree().quit(0)
    else:
        push_error("M1_5_02_STUDIO_CAPTURE_FAIL")
        get_tree().quit(2)

func _find_interior_test_pixel(layer_img: Image, pivot: Vector2i, min_dist: float = 25.0) -> Vector2i:
    var w := layer_img.get_width()
    var h := layer_img.get_height()
    var best := Vector2i(-1, -1)
    var best_d := -1.0
    for y in range(2, h - 2, 2):
        for x in range(2, w - 2, 2):
            if layer_img.get_pixel(x, y).a < 0.98:
                continue
            # Ensure 3x3 solid interior so nearest-neighbor sampling is unambiguous
            var solid := true
            for dy in range(-1, 2):
                for dx in range(-1, 2):
                    if layer_img.get_pixel(x + dx, y + dy).a < 0.95:
                        solid = false
                        break
                if not solid:
                    break
            if not solid:
                continue
            var d := Vector2(x - pivot.x, y - pivot.y).length()
            if d >= min_dist and d > best_d:
                best_d = d
                best = Vector2i(x, y)
    return best

func _count_diff_outside_mask(im_a: Image, im_b: Image, mask_a: Image, mask_b: Image) -> int:
    var da := im_a.get_data()
    var db := im_b.get_data()
    var ma := mask_a.get_data()
    var mb := mask_b.get_data()
    var n := da.size() / 4
    var diffs := 0
    for i in range(n):
        var o := i * 4
        if ma[o + 3] > 0 or mb[o + 3] > 0:
            continue
        if da[o] != db[o] or da[o + 1] != db[o + 1] or da[o + 2] != db[o + 2] or da[o + 3] != db[o + 3]:
            diffs += 1
    return diffs

func _run_m1_5_03_checks(work_proj_dir: String, saved_front_path: String, saved_crossed_path: String) -> Dictionary:
    var fails: Array[String] = []
    var sub := {}
    var saved_pdir := projects_dir
    var prev_intercept := _intercept_quit_for_test
    _intercept_quit_for_test = true

    # 1. Close & Save from ALL 3 unsupported tabs (creature, object, environment) + write error from creature tab
    var tab_ok := true
    var tab_dir := work_proj_dir.path_join("unsupported_tab_close")
    DirAccess.make_dir_recursive_absolute(tab_dir)
    for unsup_tab: String in ["creature", "object", "environment"]:
        projects_dir = tab_dir.path_join(unsup_tab)
        pivot_ws.sessions.clear()
        select_asset_type("character")
        select_sample("front")
        select_mode("static")
        select_layer("left_upper_arm")
        apply_pivot_numeric_input(Vector2i(261, 191))
        (asset_buttons[unsup_tab] as Button).pressed.emit()
        await get_tree().process_frame
        _test_quit_requested = false
        last_saved_batch.clear()
        notification(Node.NOTIFICATION_WM_CLOSE_REQUEST)
        var prompted := unsaved_dialog.visible
        unsaved_dialog.hide()
        unsaved_dialog.confirmed.emit()
        var saved_ok := prompted and _test_quit_requested and (not pivot_ws.has_any_dirty()) and last_saved_batch.size() == 1
        var asset_ok := false
        if saved_ok:
            var sp := String(last_saved_batch[0].path)
            var parsed: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(sp))
            asset_ok = String(parsed.get("asset_type", "")) == "character" and String(parsed.get("sample_id", "")) == "front"
        if not (saved_ok and asset_ok):
            tab_ok = false
            fails.append("Close-save from unsupported tab '%s' failed (prompt=%s quit=%s dirty=%s asset_ok=%s)" % [unsup_tab, str(prompted), str(_test_quit_requested), str(pivot_ws.has_any_dirty()), str(asset_ok)])

    # Write error when closing from Creature tab -> MUST report error, NOT quit, keep front dirty
    pivot_ws.sessions.clear()
    select_asset_type("character")
    select_sample("front")
    select_layer("left_upper_arm")
    apply_pivot_numeric_input(Vector2i(265, 187))
    (asset_buttons["creature"] as Button).pressed.emit()
    await get_tree().process_frame
    var blocker := tab_dir.path_join("tab_blocker.txt")
    var bf := FileAccess.open(blocker, FileAccess.WRITE)
    bf.store_string("blocker")
    bf.close()
    projects_dir = blocker
    _test_quit_requested = false
    notification(Node.NOTIFICATION_WM_CLOSE_REQUEST)
    unsaved_dialog.hide()
    unsaved_dialog.confirmed.emit()
    var tab_err_ok := (not _test_quit_requested) and has_active_error and (not active_error_msg.is_empty()) and pivot_ws.is_dirty("front")
    if not tab_err_ok:
        tab_ok = false
        fails.append("Write error closing from creature tab did not block quit or report error")
    _clear_error()
    projects_dir = saved_pdir
    _intercept_quit_for_test = prev_intercept
    sub["unsupported_tabs_close_save_and_error"] = tab_ok

    # 2. Front left_upper_arm: (245, 203) vs (261, 191), 0°, -25°, +25°, independent math, pivot stationary, other layers untouched, 0° RGBA exact
    pivot_ws.sessions.clear()
    select_asset_type("character")
    select_sample("front")
    select_mode("static")
    select_layer("left_upper_arm")
    apply_pivot_numeric_input(Vector2i(261, 191))
    var dirty_before_pt := pivot_ws.is_dirty("front")
    var undo_before_pt := (pivot_ws.get_session("front").undo_stack as Array).size()

    select_mode("pivot_test")
    await get_tree().process_frame

    var arm_img: Image = pt_layer_stack.active_img
    var front_math_ok := true
    # 0° + overlays off MUST match static compose byte-for-byte (full, hidden hair, solo arm)
    vp_overlay_btn.button_pressed = false
    set_pivot_test_angle(0.0)
    var static_full := CharLoader.compose_layers(static_data, visible_map, solo_layer_id, true)
    if (pt_last_render.image as Image).get_data() != static_full.get_data() or canvas.show_overlays:
        front_math_ok = false
        fails.append("front 0° full RGBA mismatch")
    set_layer_visible("hair", false)
    var static_hide := CharLoader.compose_layers(static_data, visible_map, solo_layer_id, true)
    if (pt_last_render.image as Image).get_data() != static_hide.get_data():
        front_math_ok = false
        fails.append("front 0° hidden-hair RGBA mismatch")
    set_solo_layer("left_upper_arm")
    var static_solo := CharLoader.compose_layers(static_data, visible_map, solo_layer_id, true)
    if (pt_last_render.image as Image).get_data() != static_solo.get_data():
        front_math_ok = false
        fails.append("front 0° solo-arm RGBA mismatch")
    restore_all_layers()
    vp_overlay_btn.button_pressed = true

    # Independent point verification for front.left_upper_arm at +25° and -25° around edited (261, 191) and base (245, 203)
    var test_pt_arm := _find_interior_test_pixel(arm_img, Vector2i(245, 203), 30.0)
    var src_col_arm := arm_img.get_pixelv(test_pt_arm)
    # Pivot stays stationary: rotate_point_forward(P, P, deg) == P
    var p_stat := PivotPreview.rotate_point_forward(Vector2(261, 191), Vector2(261, 191), 25.0)
    if p_stat.distance_to(Vector2(261, 191)) > 0.0001:
        front_math_ok = false
        fails.append("Pivot did not stay stationary")

    # Edited (261,191) at +25° and -25°
    set_pivot_test_use_base(false)
    set_pivot_test_angle(25.0)
    var rot_ed_pos: Image = pt_last_render.rotated_layer
    var comp_ed_pos: Image = pt_last_render.image
    var exp_pos := PivotPreview.rotate_point_forward(Vector2(test_pt_arm), Vector2(261, 191), 25.0)
    var got_pos := rot_ed_pos.get_pixel(int(round(exp_pos.x)), int(round(exp_pos.y)))
    # Check clockwise direction: since test_pt_arm is below pivot (+Y), +25° clockwise must move it left (exp_pos.x < test_pt_arm.x)
    var dir_pos_ok := exp_pos.x < float(test_pt_arm.x) and got_pos.a > 0.9 and got_pos.is_equal_approx(src_col_arm)

    set_pivot_test_angle(-25.0)
    var rot_ed_neg: Image = pt_last_render.rotated_layer
    var exp_neg := PivotPreview.rotate_point_forward(Vector2(test_pt_arm), Vector2(261, 191), -25.0)
    var got_neg := rot_ed_neg.get_pixel(int(round(exp_neg.x)), int(round(exp_neg.y)))
    var dir_neg_ok := exp_neg.x > float(test_pt_arm.x) and got_neg.a > 0.9 and got_neg.is_equal_approx(src_col_arm)

    # Check other 17 layers completely unchanged outside source+rotated arm mask
    var outside_diff := _count_diff_outside_mask(comp_ed_pos, static_full, arm_img, rot_ed_pos)
    if not dir_pos_ok or not dir_neg_ok or outside_diff != 0:
        front_math_ok = false
        fails.append("front independent math/direction/other-layers check failed (pos=%s neg=%s outside_diff=%d)" % [str(dir_pos_ok), str(dir_neg_ok), outside_diff])

    # A/B compare base (245, 203) vs edited (261, 191) at same angle +25°, same zoom, same pan
    canvas.set_zoom_level(1.45)
    canvas.pan = Vector2(28.0, -19.0)
    var z_keep := canvas.zoom
    var p_keep := canvas.pan
    set_pivot_test_angle(25.0)
    set_pivot_test_use_base(true)
    var comp_base_pos: Image = pt_last_render.image
    var ab_ok := (
        absf(pt_angle_deg - 25.0) < 0.01
        and absf(canvas.zoom - z_keep) < 0.001
        and canvas.pan == p_keep
        and comp_base_pos.get_data() != comp_ed_pos.get_data()
    )
    if not ab_ok:
        front_math_ok = false
        fails.append("A/B base vs edited pivot switch altered camera/angle or produced identical output")
    canvas.fit_to_view()
    sub["front_left_upper_arm_math_and_ab"] = front_math_ok

    # 3. State isolation + reload saved project + reset on layer/sample/mode switch
    set_pivot_test_playing(true)
    var iso_ok := (
        pivot_ws.get_current_pivot("front", "left_upper_arm") == Vector2i(261, 191)
        and pivot_ws.is_dirty("front") == dirty_before_pt
        and (pivot_ws.get_session("front").undo_stack as Array).size() == undo_before_pt
    )
    # Switching layer must stop playback and reset angle to 0°
    select_layer("hair")
    var reset_layer_ok := (not pt_is_playing) and absf(pt_angle_deg) < 0.001
    # Test out-of-bounds warning on right_hand rotated +55°
    select_layer("right_hand")
    set_pivot_test_use_base(true)
    set_pivot_test_angle(55.0)
    var oob_ok := bool(pt_last_render.get("out_of_bounds", false)) and int(pt_last_render.get("clipped_boundary_points", 0)) > 0
    if not oob_ok:
        # Try -55° on left_hand near right edge
        select_layer("left_hand")
        set_pivot_test_angle(-55.0)
        oob_ok = bool(pt_last_render.get("out_of_bounds", false)) and int(pt_last_render.get("clipped_boundary_points", 0)) > 0
    # Reload saved front (261, 191) in pivot_test mode -> render at +25° must match comp_ed_pos byte-for-byte
    select_layer("left_upper_arm")
    perform_reset_all_pivots()
    var reload_front_ok := false
    if not saved_front_path.is_empty() and FileAccess.file_exists(saved_front_path):
        var lr := open_workspace_file(saved_front_path)
        set_pivot_test_use_base(false)
        set_pivot_test_angle(25.0)
        reload_front_ok = bool(lr.ok) and (pt_last_render.image as Image).get_data() == comp_ed_pos.get_data()
    if not (iso_ok and reset_layer_ok and oob_ok and reload_front_ok):
        fails.append("State isolation/reset/oob/reload check failed (iso=%s rst=%s oob=%s rel=%s)" % [str(iso_ok), str(reset_layer_ok), str(oob_ok), str(reload_front_ok)])
    sub["isolation_reset_oob_and_reload"] = iso_ok and reset_layer_ok and oob_ok and reload_front_ok

    # 4. Crossed rear_hem: (113, 470) vs (125, 458) + reload saved crossed + non-editable layer blocked
    select_sample("crossed")
    var reset_sample_ok := (not pt_is_playing) and absf(pt_angle_deg) < 0.001
    select_layer("torso")
    var non_edit_blocked := pt_play_btn.disabled and (not pt_angle_slider.editable)
    select_layer("rear_hem")
    var crossed_math_ok := reset_sample_ok and non_edit_blocked
    if not saved_crossed_path.is_empty() and FileAccess.file_exists(saved_crossed_path):
        var lrc := open_workspace_file(saved_crossed_path)
        var hem_img: Image = pt_layer_stack.active_img
        var test_pt_hem := _find_interior_test_pixel(hem_img, Vector2i(113, 470), 30.0)
        var src_col_hem := hem_img.get_pixelv(test_pt_hem)
        set_pivot_test_use_base(false)
        set_pivot_test_angle(20.0)
        var comp_hem_ed: Image = pt_last_render.image
        var rot_hem_ed: Image = pt_last_render.rotated_layer
        var exp_hem := PivotPreview.rotate_point_forward(Vector2(test_pt_hem), Vector2(125, 458), 20.0)
        var got_hem := rot_hem_ed.get_pixel(int(round(exp_hem.x)), int(round(exp_hem.y)))
        set_pivot_test_use_base(true)
        var comp_hem_base: Image = pt_last_render.image
        set_pivot_test_angle(0.0)
        var static_crossed := CharLoader.compose_layers(static_data, visible_map, solo_layer_id, true)
        var hem_zero_ok := (pt_last_render.image as Image).get_data() == static_crossed.get_data()
        crossed_math_ok = (
            crossed_math_ok
            and bool(lrc.ok)
            and got_hem.a > 0.9
            and got_hem.is_equal_approx(src_col_hem)
            and comp_hem_ed.get_data() != comp_hem_base.get_data()
            and hem_zero_ok
        )
    else:
        crossed_math_ok = false
    if not crossed_math_ok:
        fails.append("crossed.rear_hem preview math/base-vs-edited/0° check failed")
    sub["crossed_rear_hem_math_and_ab"] = crossed_math_ok

    # 5. CPU smoothness benchmark (30 frames front.left_upper_arm + 30 frames crossed.rear_hem)
    var frame_times: Array[float] = []
    for i in range(30):
        var a := -25.0 + float(i) * (50.0 / 29.0)
        var r := pivot_preview.render_preview_frame(pt_layer_stack, Vector2i(125, 458), a)
        frame_times.append(float(r.elapsed_ms))
    select_sample("front")
    select_layer("left_upper_arm")
    for i in range(30):
        var a := -25.0 + float(i) * (50.0 / 29.0)
        var r := pivot_preview.render_preview_frame(pt_layer_stack, Vector2i(261, 191), a)
        frame_times.append(float(r.elapsed_ms))
    frame_times.sort()
    var sum_ms := 0.0
    for t: float in frame_times:
        sum_ms += t
    var mean_ms := snappedf(sum_ms / float(frame_times.size()), 0.01)
    var p50_ms := snappedf(frame_times[frame_times.size() / 2], 0.01)
    var p95_ms := snappedf(frame_times[int(floor(float(frame_times.size() - 1) * 0.95))], 0.01)
    var max_ms := snappedf(frame_times[frame_times.size() - 1], 0.01)
    var est_fps := snappedf(1000.0 / maxf(mean_ms, 0.01), 0.1)

    # Clean restore back to static mode on front
    select_mode("static")
    var reset_mode_ok := (not pt_is_playing) and absf(pt_angle_deg) < 0.001
    if not reset_mode_ok:
        fails.append("Switching mode from pivot_test to static did not reset preview state")
    sub["mode_switch_clears_preview"] = reset_mode_ok
    pivot_ws.sessions.clear()
    select_sample("front")

    return {
        "ok": fails.is_empty(),
        "subchecks": sub,
        "cpu_benchmark": {
            "frames": frame_times.size(),
            "mean_ms": mean_ms,
            "p50_ms": p50_ms,
            "p95_ms": p95_ms,
            "max_ms": max_ms,
            "est_fps": est_fps,
        },
        "failures": fails,
    }

func _run_m1_5_03_gui_capture(out_dir: String) -> void:
    DirAccess.make_dir_recursive_absolute(out_dir)
    var shots: Array[Dictionary] = []
    var all_ok := true

    for res: Vector2i in [Vector2i(1280, 720), Vector2i(1920, 1080)]:
        DisplayServer.window_set_size(res)
        await _wait_rendered_frames(4)
        var tag := "%dx%d" % [res.x, res.y]

        # Prepare front.left_upper_arm edited to (261, 191)
        pivot_ws.sessions.clear()
        select_asset_type("character")
        select_sample("front")
        select_mode("static")
        select_layer("left_upper_arm")
        apply_pivot_numeric_input(Vector2i(261, 191))

        # Enter Thử điểm xoay mode
        select_mode("pivot_test")
        set_pivot_test_gap_overlay_enabled(false)
        vp_overlay_btn.button_pressed = true
        vp_bg_btn.button_pressed = false
        canvas.fit_to_view()
        set_pivot_test_use_base(false)
        set_pivot_test_angle(0.0)
        await _wait_rendered_frames(3)
        var lay0 := _check_visible_layout_overlaps()
        var p0 := out_dir.path_join("%s_front_pivot_0deg.png" % tag)
        get_viewport().get_texture().get_image().save_png(p0)
        shots.append({"file": p0, "resolution": tag, "state": "front_pivot_0deg", "layout": lay0})
        if not lay0.ok: all_ok = false

        # +25° around edited pivot (261, 191)
        set_pivot_test_use_base(false)
        set_pivot_test_angle(25.0)
        await _wait_rendered_frames(3)
        var lay1 := _check_visible_layout_overlaps()
        var p1 := out_dir.path_join("%s_front_pivot_edited_pos25.png" % tag)
        get_viewport().get_texture().get_image().save_png(p1)
        shots.append({"file": p1, "resolution": tag, "state": "front_pivot_edited_pos25", "layout": lay1})
        if not lay1.ok: all_ok = false

        # +25° around canonical base pivot (245, 203) at same angle & camera
        set_pivot_test_use_base(true)
        await _wait_rendered_frames(3)
        var lay2 := _check_visible_layout_overlaps()
        var p2 := out_dir.path_join("%s_front_pivot_base_pos25.png" % tag)
        get_viewport().get_texture().get_image().save_png(p2)
        shots.append({"file": p2, "resolution": tag, "state": "front_pivot_base_pos25", "layout": lay2})
        if not lay2.ok: all_ok = false

        # -25° around edited pivot at 1280x720
        if res.x == 1280:
            set_pivot_test_use_base(false)
            set_pivot_test_angle(-25.0)
            await _wait_rendered_frames(3)
            var lay3 := _check_visible_layout_overlaps()
            var p3 := out_dir.path_join("%s_front_pivot_edited_neg25.png" % tag)
            get_viewport().get_texture().get_image().save_png(p3)
            shots.append({"file": p3, "resolution": tag, "state": "front_pivot_edited_neg25", "layout": lay3})
            if not lay3.ok: all_ok = false

        # Crossed rear_hem: edit to (125, 458), capture 0°, +20° base (113,470) & +20° edited (125,458)
        select_sample("crossed")
        select_mode("static")
        select_layer("rear_hem")
        apply_pivot_numeric_input(Vector2i(125, 458))
        select_mode("pivot_test")
        canvas.fit_to_view()
        set_pivot_test_use_base(false)
        set_pivot_test_angle(20.0)
        await _wait_rendered_frames(3)
        var lay4 := _check_visible_layout_overlaps()
        var p4 := out_dir.path_join("%s_crossed_rear_hem_edited_pos20.png" % tag)
        get_viewport().get_texture().get_image().save_png(p4)
        shots.append({"file": p4, "resolution": tag, "state": "crossed_rear_hem_edited_pos20", "layout": lay4})
        if not lay4.ok: all_ok = false

        if res.x == 1280:
            set_pivot_test_use_base(true)
            await _wait_rendered_frames(3)
            var lay5 := _check_visible_layout_overlaps()
            var p5 := out_dir.path_join("%s_crossed_rear_hem_base_pos20.png" % tag)
            get_viewport().get_texture().get_image().save_png(p5)
            shots.append({"file": p5, "resolution": tag, "state": "crossed_rear_hem_base_pos20", "layout": lay5})
            if not lay5.ok: all_ok = false

    var doc := {"passed": all_ok, "shots": shots}
    var f := FileAccess.open(out_dir.path_join("m1_5_03_capture_report.json"), FileAccess.WRITE)
    f.store_string(JSON.stringify(doc, "  "))
    f.close()
    if all_ok:
        print("M1_5_03_STUDIO_CAPTURE_OK ", shots.size())
        get_tree().quit(0)
    else:
        push_error("M1_5_03_STUDIO_CAPTURE_FAIL")
        get_tree().quit(2)

# --- M1.5-04 FOUR VIEWS AUTOMATED TESTS, PORTABLE RELOAD & GUI CAPTURE ---
func _make_labeled_synthetic_tile(w: int, h: int, bg: Color, accent: Color, stripe_idx: int) -> Image:
    var im := Image.create_empty(w, h, false, Image.FORMAT_RGBA8)
    im.fill(bg)
    im.fill_rect(Rect2i(6, 6, w - 12, 18), accent)
    im.fill_rect(Rect2i(6, h - 18, w - 12, 12), accent)
    for k in range(stripe_idx + 1):
        im.fill_rect(Rect2i(14 + k * 22, 40, 14, h - 76), accent)
    return im

func _ensure_fv_test_inputs(base_dir: String, provided_dir: String) -> Dictionary:
    var d := provided_dir if (not provided_dir.is_empty() and DirAccess.dir_exists_absolute(provided_dir)) else base_dir.path_join("auto_fv_inputs")
    DirAccess.make_dir_recursive_absolute(d)
    var p_front := d.path_join("view_front.png")
    var p_back := d.path_join("view_back.jpg")
    var p_left := d.path_join("view_left.webp")
    var p_right := d.path_join("view_right.png")
    var p_sheet := d.path_join("sheet_2x2.png")
    var p_wide := d.path_join("wide_aspect.png")
    var p_corrupt := d.path_join("corrupt.png")
    var p_txt := d.path_join("unsupported.txt")
    if not FileAccess.file_exists(p_front):
        _make_labeled_synthetic_tile(180, 260, Color("1a334d"), Color("56e3be"), 0).save_png(p_front)
    if not FileAccess.file_exists(p_back):
        _make_labeled_synthetic_tile(180, 260, Color("382147"), Color("ffc76b"), 1).save_jpg(p_back, 0.92)
    if not FileAccess.file_exists(p_left):
        _make_labeled_synthetic_tile(180, 260, Color("1e3c2d"), Color("7ce88c"), 2).save_webp(p_left, false, 0.92)
    if not FileAccess.file_exists(p_right):
        _make_labeled_synthetic_tile(180, 260, Color("472621"), Color("ff8fa3"), 3).save_png(p_right)
    if not FileAccess.file_exists(p_sheet):
        var sh := Image.create_empty(360, 520, false, Image.FORMAT_RGBA8)
        sh.blit_rect(_make_labeled_synthetic_tile(180, 260, Color("1b2f52"), Color("4be0c0"), 0), Rect2i(0, 0, 180, 260), Vector2i(0, 0))
        sh.blit_rect(_make_labeled_synthetic_tile(180, 260, Color("45224f"), Color("ffd073"), 1), Rect2i(0, 0, 180, 260), Vector2i(180, 0))
        sh.blit_rect(_make_labeled_synthetic_tile(180, 260, Color("1f4232"), Color("8ef09a"), 2), Rect2i(0, 0, 180, 260), Vector2i(0, 260))
        sh.blit_rect(_make_labeled_synthetic_tile(180, 260, Color("4f2924"), Color("ff9bb0"), 3), Rect2i(0, 0, 180, 260), Vector2i(180, 260))
        sh.save_png(p_sheet)
    if not FileAccess.file_exists(p_wide):
        _make_labeled_synthetic_tile(420, 160, Color("2e3b24"), Color("e8d25a"), 1).save_png(p_wide)
    if not FileAccess.file_exists(p_corrupt):
        var fc := FileAccess.open(p_corrupt, FileAccess.WRITE)
        fc.store_string("NOT_A_VALID_PNG_PAYLOAD_12345")
        fc.close()
    if not FileAccess.file_exists(p_txt):
        var ft := FileAccess.open(p_txt, FileAccess.WRITE)
        ft.store_string("plain text not an image")
        ft.close()
    return {
        "dir": d,
        "front": p_front,
        "back": p_back,
        "left": p_left,
        "right": p_right,
        "sheet": p_sheet,
        "wide": p_wide,
        "corrupt": p_corrupt,
        "txt": p_txt,
    }

func _run_m1_5_04_checks(work_fv_dir: String, work_proj_dir: String, provided_inputs_dir: String = "") -> Dictionary:
    var fails: Array[String] = []
    var sub := {}
    var saved_fv_dir := four_views_dir
    var saved_pdir := projects_dir
    var prev_intercept := _intercept_quit_for_test
    _intercept_quit_for_test = true

    DirAccess.make_dir_recursive_absolute(work_fv_dir)
    four_views_dir = work_fv_dir
    var inp := _ensure_fv_test_inputs(work_fv_dir, provided_inputs_dir)

    # Fresh clean baseline
    pivot_ws.sessions.clear()
    four_views_ws.sessions.clear()
    select_asset_type("character")
    select_sample("front")

    # 1. Single-image independence & origin handling (never auto-assigns origin as front!)
    select_mode("static")
    var single_static_ok: bool = bool(static_data.get("ok", false)) and (static_data.layers as Array).size() == 18
    select_mode("pivot_test")
    var single_pt_ok: bool = not has_active_error
    select_mode("motion")
    var single_mot_ok: bool = bool(motion_catalog.get("ok", false)) and not has_active_error
    select_mode("four_views")
    var sess0 := four_views_ws.get_session("front")
    var init_empty_ok := (
        int(four_views_ws.get_diagnostics("front").assigned_count) == 0
        and String((sess0.slots["front"] as Dictionary).status) == "empty"
        and not four_views_ws.is_dirty("front")
    )
    var canonical_orig_sha := String(sess0.origin.file_sha256)
    var r_loc_orig := four_views_ws.set_origin_from_file("front", String(inp.back))
    var loc_orig_ok := bool(r_loc_orig.ok) and String(four_views_ws.get_session("front").origin.source_kind) == "local_file"
    four_views_ws.restore_canonical_origin("front")
    var rst_orig_ok := String(four_views_ws.get_session("front").origin.source_kind) == "canonical_m1" and String(four_views_ws.get_session("front").origin.file_sha256) == canonical_orig_sha
    var r_as_front := four_views_ws.assign_origin_as_front("front")
    var explicit_front_ok := bool(r_as_front.ok) and String((four_views_ws.get_session("front").slots["front"] as Dictionary).source_kind) == "origin_ref"
    var sec1_ok := single_static_ok and single_pt_ok and single_mot_ok and init_empty_ok and loc_orig_ok and rst_orig_ok and explicit_front_ok
    sub["single_image_and_origin"] = sec1_ok
    if not sec1_ok:
        fails.append("single_image_and_origin failed")

    # 2. Offline prompts (all 5 modes) + Vietnamese UTF-8 export & read-back + copy
    var prompt_ok := true
    var exported_prompts_dir := work_fv_dir.path_join("exported_prompts")
    DirAccess.make_dir_recursive_absolute(exported_prompts_dir)
    four_views_ws.set_keep_traits("front", "Áo giáp xanh ngọc, đai da nâu đeo túi bên phải, tóc nâu ngắn.", true)
    for pm_entry: Dictionary in FourViewsWorkspace.PROMPT_MODES:
        var pmid := String(pm_entry.id)
        four_views_ws.set_prompt_mode("front", pmid, true)
        var ptxt := String(four_views_ws.get_session("front").prompt_text)
        var has_conv := ptxt.find("phía thân trái của nhân vật") >= 0 and ptxt.find("phía thân phải của nhân vật") >= 0
        var has_attach := ptxt.find("Đính kèm ảnh gốc") >= 0
        var has_trait := ptxt.find("đai da nâu đeo túi bên phải") >= 0
        var has_honesty := ptxt.find("có thể vẫn tạo sai lệch nhỏ") >= 0 and ptxt.find("100%") < 0
        var extra_ok := true
        if pmid == "sheet_2x2":
            extra_ok = ptxt.find("Trên-Trái") >= 0 and ptxt.find("Dưới-Phải") >= 0 and ptxt.find("KHÔNG chữ") >= 0 and ptxt.find("KHÔNG cắt") >= 0
        var exp_path := exported_prompts_dir.path_join("prompt_front_%s.txt" % pmid)
        var exp_res := export_four_views_prompt_txt(exp_path)
        var read_back := FileAccess.get_file_as_string(exp_path) if FileAccess.file_exists(exp_path) else ""
        if not (has_conv and has_attach and has_trait and has_honesty and extra_ok and bool(exp_res.ok) and read_back == ptxt):
            prompt_ok = false
            fails.append("prompt mode %s validation/export failed" % pmid)
    var custom_prompt_text := String(four_views_ws.get_session("front").prompt_text) + "\n- Ghi chú tiếng Việt chỉnh tay: kiểm tra dây đai vai và viền tay áo."
    four_views_ws.set_prompt_text_custom("front", custom_prompt_text)
    var copied_txt := copy_four_views_prompt()
    prompt_ok = prompt_ok and copied_txt == custom_prompt_text
    sub["offline_prompts_and_utf8_export"] = prompt_ok

    # 3. Partial 2-view save, full 4-view mixed format import (PNG/JPG/WebP), duplicate & aspect warnings
    var r_imp_b := four_views_ws.import_slot_image("front", "back", String(inp.back))
    var partial_save := save_current_four_views()
    var partial_ok := bool(r_imp_b.ok) and bool(partial_save.ok) and int(partial_save.assigned_count) == 2 and not four_views_ws.is_dirty("front")
    # Check relative paths in saved JSON
    var partial_doc: Variant = JSON.parse_string(FileAccess.get_file_as_string(String(partial_save.path)))
    if typeof(partial_doc) == TYPE_DICTIONARY:
        var pd: Dictionary = partial_doc
        partial_ok = partial_ok and String(pd.origin.rel_path) == "images/origin.png" and String(pd.schema_version) == FourViewsWorkspace.SCHEMA_VERSION
    else:
        partial_ok = false

    # Duplicate content warning test (assign inp.front to both front & left_side)
    four_views_ws.import_slot_image("front", "front", String(inp.front))
    four_views_ws.import_slot_image("front", "left_side", String(inp.front))
    var dup_diag := four_views_ws.get_diagnostics("front")
    var dup_warn_ok := (dup_diag.duplicate_groups as Array).size() == 1

    # Aspect ratio deviation warning (>20%) test
    four_views_ws.import_slot_image("front", "right_side", String(inp.wide))
    var asp_diag := four_views_ws.get_diagnostics("front")
    var asp_warn_ok := (asp_diag.aspect_warnings as Array).size() >= 1

    # Full 4 distinct views (PNG, JPG, WebP, PNG)
    var r_f := four_views_ws.import_slot_image("front", "front", String(inp.front))
    var r_b := four_views_ws.import_slot_image("front", "back", String(inp.back))
    var r_l := four_views_ws.import_slot_image("front", "left_side", String(inp.left))
    var r_r := four_views_ws.import_slot_image("front", "right_side", String(inp.right))
    var full_diag := four_views_ws.get_diagnostics("front")
    var full_4_ok := bool(r_f.ok) and bool(r_b.ok) and bool(r_l.ok) and bool(r_r.ok) and int(full_diag.assigned_count) == 4 and (full_diag.duplicate_groups as Array).is_empty() and (full_diag.missing_slots as Array).is_empty()
    sub["partial_and_full_4views_diagnostics"] = partial_ok and dup_warn_ok and asp_warn_ok and full_4_ok
    if not bool(sub["partial_and_full_4views_diagnostics"]):
        fails.append("partial_and_full_4views_diagnostics failed (partial=%s dup=%s asp=%s full4=%s)" % [str(partial_ok), str(dup_warn_ok), str(asp_warn_ok), str(full_4_ok)])

    # 4. 2x2 sheet split, preview, duplicate-target rejection, cancel preservation, and remapped apply
    var pre_sheet_front_sha := String((four_views_ws.get_session("front").slots["front"] as Dictionary).content_sha256)
    var sp_res := _open_fv_sheet_preview(String(inp.sheet))
    var sheet_ok := bool(sp_res.ok) and (sp_res.cells as Array).size() == 4
    # Reject duplicate mapping in UI & logic
    fv_sheet_map_options[0].select(0)
    fv_sheet_map_options[1].select(0)
    var dup_map_rejected := (not _validate_fv_sheet_mapping()) and fv_sheet_err_label.visible and fv_sheet_dialog.get_ok_button().disabled
    var dup_apply_res := four_views_ws.apply_sheet_2x2("front", sp_res, ["front", "front", "left_side", "right_side"] as Array[String])
    dup_map_rejected = dup_map_rejected and (not bool(dup_apply_res.ok))
    # Cancel must preserve prior slots
    fv_sheet_dialog.hide()
    _fv_sheet_split_res = {}
    var cancel_preserved := String((four_views_ws.get_session("front").slots["front"] as Dictionary).content_sha256) == pre_sheet_front_sha
    # Apply remapped 2x2 sheet: Q0->back, Q1->front, Q2->right_side, Q3->left_side
    var sp_res2 := FourViewsWorkspace.split_sheet_2x2(String(inp.sheet), 4)
    var q0_sha := String((sp_res2.cells[0] as Dictionary).content_sha256)
    var q1_sha := String((sp_res2.cells[1] as Dictionary).content_sha256)
    var q2_sha := String((sp_res2.cells[2] as Dictionary).content_sha256)
    var q3_sha := String((sp_res2.cells[3] as Dictionary).content_sha256)
    var apply_ok_res := four_views_ws.apply_sheet_2x2("front", sp_res2, ["back", "front", "right_side", "left_side"] as Array[String])
    var sls_after := four_views_ws.get_session("front").slots as Dictionary
    var remap_ok := (
        bool(apply_ok_res.ok)
        and String((sls_after["back"] as Dictionary).content_sha256) == q0_sha
        and String((sls_after["front"] as Dictionary).content_sha256) == q1_sha
        and String((sls_after["right_side"] as Dictionary).content_sha256) == q2_sha
        and String((sls_after["left_side"] as Dictionary).content_sha256) == q3_sha
    )
    sub["sheet_2x2_split_remap_and_cancel"] = sheet_ok and dup_map_rejected and cancel_preserved and remap_ok
    if not bool(sub["sheet_2x2_split_remap_and_cancel"]):
        fails.append("sheet_2x2_split_remap_and_cancel failed")

    # 5. Swap Left<->Right, Replace, Wrong-format/Corrupt preservation, Unlink preserves disk file
    var before_l := String((four_views_ws.get_session("front").slots["left_side"] as Dictionary).content_sha256)
    var before_r := String((four_views_ws.get_session("front").slots["right_side"] as Dictionary).content_sha256)
    four_views_ws.swap_slots("front", "left_side", "right_side")
    var swap_ok := (
        String((four_views_ws.get_session("front").slots["left_side"] as Dictionary).content_sha256) == before_r
        and String((four_views_ws.get_session("front").slots["right_side"] as Dictionary).content_sha256) == before_l
    )
    four_views_ws.set_slot_reviewed("front", "front", true)
    four_views_ws.set_slot_reviewed("front", "left_side", true)
    # Attempt bad format, corrupt png, missing file -> must fail & preserve old slot
    var kept_front_sha := String((four_views_ws.get_session("front").slots["front"] as Dictionary).content_sha256)
    var bad_txt := four_views_ws.import_slot_image("front", "front", String(inp.txt))
    var bad_corrupt := four_views_ws.import_slot_image("front", "front", String(inp.corrupt))
    var bad_missing := four_views_ws.import_slot_image("front", "front", work_fv_dir.path_join("does_not_exist.png"))
    var bad_preserve_ok := (
        (not bool(bad_txt.ok)) and (not bool(bad_corrupt.ok)) and (not bool(bad_missing.ok))
        and String((four_views_ws.get_session("front").slots["front"] as Dictionary).content_sha256) == kept_front_sha
        and bool((four_views_ws.get_session("front").slots["front"] as Dictionary).reviewed)
    )
    # Replace & Unlink (must NOT delete file on disk!)
    four_views_ws.import_slot_image("front", "right_side", String(inp.right))
    four_views_ws.unlink_slot("front", "right_side")
    var unlink_ok := String((four_views_ws.get_session("front").slots["right_side"] as Dictionary).status) == "empty" and FileAccess.file_exists(String(inp.right))
    # Restore right_side + set Vietnamese notes & save portable bundle
    four_views_ws.import_slot_image("front", "right_side", String(inp.right))
    four_views_ws.set_notes("front", "Ghi chú kiểm định M1.5-04: đủ 4 ô có nhãn, đã đổi Trái↔Phải, giữ nguyên ảnh gốc.")
    var portable_save := save_current_four_views()
    sub["swap_replace_unlink_and_error_preserve"] = swap_ok and bad_preserve_ok and unlink_ok and bool(portable_save.ok)
    if not bool(sub["swap_replace_unlink_and_error_preserve"]):
        fails.append("swap_replace_unlink_and_error_preserve failed")

    # 6. Missing linked image detection + relink recovery + structural rejection (preserving active session!)
    var saved_bundle_dir := String(portable_save.version_dir)
    var saved_bundle_json := String(portable_save.path)
    var broken_dir := work_fv_dir.path_join("broken_missing_slot_bundle")
    DirAccess.make_dir_recursive_absolute(broken_dir.path_join("images"))
    var orig_j := FileAccess.get_file_as_string(saved_bundle_json)
    var f_bj := FileAccess.open(broken_dir.path_join("four_views.json"), FileAccess.WRITE)
    f_bj.store_string(orig_j)
    f_bj.close()
    for fname: String in ["origin.png", "slot_front.png", "slot_left_side.png", "slot_right_side.png"]:
        var bbytes := FileAccess.get_file_as_bytes(saved_bundle_dir.path_join("images").path_join(fname))
        var fb := FileAccess.open(broken_dir.path_join("images").path_join(fname), FileAccess.WRITE)
        fb.store_buffer(bbytes)
        fb.close()
    # Notice slot_back.png is intentionally missing!
    var active_notes_before := String(four_views_ws.get_session("front").notes)
    var open_miss_strict := open_four_views_file(broken_dir.path_join("four_views.json"), false)
    var miss_detected_ok := (
        (not bool(open_miss_strict.ok))
        and not bool(open_miss_strict.get("structural_error", true))
        and error_relink_open_btn.visible
        and String(four_views_ws.get_session("front").notes) == active_notes_before
        and String((four_views_ws.get_session("front").slots["back"] as Dictionary).status) == "assigned"
    )
    # Now open in relink mode and relink missing slot
    var open_relink := open_four_views_file(broken_dir.path_join("four_views.json"), true)
    var relink_mode_ok := bool(open_relink.ok) and bool(open_relink.get("partial_relink", false)) and String((four_views_ws.get_session("front").slots["back"] as Dictionary).status) == "missing"
    var r_relink_fix := four_views_ws.import_slot_image("front", "back", String(inp.back))
    var relink_fixed_ok := bool(r_relink_fix.ok) and int(four_views_ws.get_diagnostics("front").assigned_count) == 4 and (four_views_ws.get_diagnostics("front").broken_slots as Array).is_empty()
    # Reload clean bundle & test structural rejections (wrong sample_id, path traversal)
    open_four_views_file(saved_bundle_json, false)
    var bad_struct_path := work_fv_dir.path_join("bad_traversal.json")
    var bad_doc: Dictionary = JSON.parse_string(orig_j)
    bad_doc["origin"]["rel_path"] = "../escape.png"
    var f_bs := FileAccess.open(bad_struct_path, FileAccess.WRITE)
    f_bs.store_string(JSON.stringify(bad_doc, "  "))
    f_bs.close()
    var r_trav := open_four_views_file(bad_struct_path, false)
    var struct_reject_ok := (not bool(r_trav.ok)) and bool(r_trav.get("structural_error", false)) and (not error_relink_open_btn.visible)
    sub["missing_relink_and_structural_reject"] = miss_detected_ok and relink_mode_ok and relink_fixed_ok and struct_reject_ok
    if not bool(sub["missing_relink_and_structural_reject"]):
        fails.append("missing_relink_and_structural_reject failed (miss=%s mode=%s fix=%s struct=%s)" % [str(miss_detected_ok), str(relink_mode_ok), str(relink_fixed_ok), str(struct_reject_ok)])

    # 7. Simultaneous Pivot + Four Views unsaved protection + write error + close from unsupported tab
    var sim_proj_dir := work_proj_dir.path_join("m1_5_04_simultaneous_pivots")
    var sim_fv_dir := work_fv_dir.path_join("m1_5_04_simultaneous_fv")
    DirAccess.make_dir_recursive_absolute(sim_proj_dir)
    DirAccess.make_dir_recursive_absolute(sim_fv_dir)
    projects_dir = sim_proj_dir
    four_views_dir = sim_fv_dir
    _clear_error()
    select_asset_type("character")
    select_sample("front")
    select_mode("static")
    select_layer("left_upper_arm")
    apply_pivot_numeric_input(Vector2i(261, 191))
    select_mode("four_views")
    four_views_ws.set_notes("front", "Sửa đồng thời cùng điểm xoay left_upper_arm (261,191)")
    var both_dirty := pivot_ws.is_dirty("front") and four_views_ws.is_dirty("front")

    # Switch sample dialog must list BOTH pivot & four_views; Cancel keeps BOTH dirty
    _request_switch_sample_ui("crossed")
    var sw_mentions_both := unsaved_dialog.dialog_text.find("điểm xoay") >= 0 and unsaved_dialog.dialog_text.find("bộ 4 góc") >= 0
    _on_unsaved_dialog_canceled()
    unsaved_dialog.hide()
    var sw_cancel_ok := sw_mentions_both and current_sample_id == "front" and pivot_ws.is_dirty("front") and four_views_ws.is_dirty("front")

    # Switch to unsupported Creature tab, test write error on four_views_dir blocks quit & preserves dirty data
    select_asset_type("creature")
    var blocker_file := work_fv_dir.path_join("fv_write_blocker.txt")
    var fb_blk := FileAccess.open(blocker_file, FileAccess.WRITE)
    fb_blk.store_string("block dir")
    fb_blk.close()
    four_views_dir = blocker_file
    _test_quit_requested = false
    _notification(NOTIFICATION_WM_CLOSE_REQUEST)
    var close_mentions_both := unsaved_dialog.dialog_text.find("điểm xoay") >= 0 and unsaved_dialog.dialog_text.find("bộ 4 góc") >= 0
    _on_unsaved_dialog_save_and_continue()
    unsaved_dialog.hide()
    var write_err_blocked_ok := close_mentions_both and (not _test_quit_requested) and has_active_error and four_views_ws.is_dirty("front")

    # Now restore valid four_views_dir, edit pivot again so BOTH are dirty from Creature tab, save all & quit!
    four_views_dir = sim_fv_dir
    select_asset_type("character")
    select_sample("front")
    select_mode("static")
    select_layer("left_upper_arm")
    apply_pivot_numeric_input(Vector2i(263, 189))
    select_asset_type("creature")
    _test_quit_requested = false
    _notification(NOTIFICATION_WM_CLOSE_REQUEST)
    _on_unsaved_dialog_save_and_continue()
    unsaved_dialog.hide()
    var sim_saved_pivot := false
    var sim_saved_fv := false
    for ent: Dictionary in last_saved_batch:
        if String(ent.get("kind", "")) == "pivot" and FileAccess.file_exists(String(ent.path)):
            sim_saved_pivot = true
        if String(ent.get("kind", "")) == "four_views" and FileAccess.file_exists(String(ent.path)):
            sim_saved_fv = true
    var sim_close_ok := _test_quit_requested and sim_saved_pivot and sim_saved_fv and (not _has_any_workspace_dirty())
    sub["simultaneous_pivot_and_fv_guard"] = both_dirty and sw_cancel_ok and write_err_blocked_ok and sim_close_ok
    if not bool(sub["simultaneous_pivot_and_fv_guard"]):
        fails.append("simultaneous_pivot_and_fv_guard failed (both=%s sw=%s werr=%s close=%s)" % [str(both_dirty), str(sw_cancel_ok), str(write_err_blocked_ok), str(sim_close_ok)])

    # Record expected portable reload metadata for cross-process moved-folder test!
    select_asset_type("character")
    select_sample("front")
    select_mode("four_views")
    open_four_views_file(saved_bundle_json, false)
    var exp_sess := four_views_ws.get_session("front")
    var exp_slots := {}
    for sid: String in FourViewsWorkspace.SLOT_ORDER:
        var sl: Dictionary = exp_sess.slots[sid]
        exp_slots[sid] = {
            "status": String(sl.status),
            "reviewed": bool(sl.reviewed),
            "content_sha256": String(sl.content_sha256),
            "file_sha256": String(sl.file_sha256),
        }
    var portable_manifest := {
        "sample_id": "front",
        "version_id": String(portable_save.version_id),
        "bundle_dir": saved_bundle_dir,
        "bundle_json": saved_bundle_json,
        "origin_content_sha256": String(exp_sess.origin.content_sha256),
        "notes": String(exp_sess.notes),
        "prompt_text": String(exp_sess.prompt_text),
        "slots": exp_slots,
    }
    var mf := FileAccess.open(work_fv_dir.path_join("portable_expected.json"), FileAccess.WRITE)
    mf.store_string(JSON.stringify(portable_manifest, "  "))
    mf.close()

    # Restore clean state
    _clear_error()
    pivot_ws.sessions.clear()
    four_views_ws.sessions.clear()
    projects_dir = saved_pdir
    four_views_dir = saved_fv_dir
    _intercept_quit_for_test = prev_intercept
    select_asset_type("character")
    select_sample("front")
    select_mode("static")

    return {
        "ok": fails.is_empty(),
        "subchecks": sub,
        "portable_bundle_dir": saved_bundle_dir,
        "portable_bundle_json": saved_bundle_json,
        "portable_expected_json": work_fv_dir.path_join("portable_expected.json"),
        "exported_prompts_dir": exported_prompts_dir,
        "failures": fails,
    }

func _run_verify_four_views_cli(expected_json_path: String, out_json: String) -> void:
    var ok := false
    var diffs: Array[String] = []
    var exp_parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(expected_json_path)) if FileAccess.file_exists(expected_json_path) else null
    var actual_doc := {}
    if typeof(exp_parsed) != TYPE_DICTIONARY:
        diffs.append("Missing or invalid expected JSON: " + expected_json_path)
    else:
        var exp: Dictionary = exp_parsed
        var sid := String(exp.get("sample_id", "front"))
        if current_sample_id != sid:
            select_sample(sid)
        var sess := four_views_ws.get_session(sid)
        if has_active_error:
            diffs.append("Active error on load: " + active_error_msg)
        if String(sess.get("loaded_version_id", "")) != String(exp.get("version_id", "")):
            diffs.append("version_id mismatch")
        if String(sess.origin.get("content_sha256", "")) != String(exp.get("origin_content_sha256", "")):
            diffs.append("origin content_sha256 mismatch")
        if String(sess.get("notes", "")) != String(exp.get("notes", "")):
            diffs.append("notes mismatch")
        if String(sess.get("prompt_text", "")) != String(exp.get("prompt_text", "")):
            diffs.append("prompt_text mismatch")
        var exp_slots: Dictionary = exp.get("slots", {})
        var act_slots := {}
        for slot_id: String in FourViewsWorkspace.SLOT_ORDER:
            var sl: Dictionary = sess.slots[slot_id]
            var es: Dictionary = exp_slots.get(slot_id, {})
            act_slots[slot_id] = {
                "status": String(sl.status),
                "reviewed": bool(sl.reviewed),
                "content_sha256": String(sl.content_sha256),
                "file_sha256": String(sl.file_sha256),
            }
            if String(sl.status) != String(es.get("status", "")):
                diffs.append("slot %s status mismatch" % slot_id)
            if bool(sl.reviewed) != bool(es.get("reviewed", false)):
                diffs.append("slot %s reviewed mismatch" % slot_id)
            if String(sl.content_sha256) != String(es.get("content_sha256", "")):
                diffs.append("slot %s content_sha256 mismatch" % slot_id)
            if String(sl.file_sha256) != String(es.get("file_sha256", "")):
                diffs.append("slot %s file_sha256 mismatch" % slot_id)
        actual_doc = {
            "sample_id": sid,
            "loaded_version_id": String(sess.get("loaded_version_id", "")),
            "loaded_bundle_path": String(sess.get("loaded_bundle_path", "")),
            "origin_content_sha256": String(sess.origin.get("content_sha256", "")),
            "notes": String(sess.get("notes", "")),
            "prompt_chars": String(sess.get("prompt_text", "")).length(),
            "slots": act_slots,
        }
        ok = diffs.is_empty()
    var res_doc := {"passed": ok, "diffs": diffs, "actual": actual_doc}
    if not out_json.is_empty():
        DirAccess.make_dir_recursive_absolute(out_json.get_base_dir())
        var f := FileAccess.open(out_json, FileAccess.WRITE)
        f.store_string(JSON.stringify(res_doc, "  "))
        f.close()
    if ok:
        print("M1_5_04_VERIFY_FOUR_VIEWS_OK ", JSON.stringify(res_doc))
        get_tree().quit(0)
    else:
        push_error("M1_5_04_VERIFY_FOUR_VIEWS_FAILED: " + "; ".join(diffs))
        get_tree().quit(1)

func _run_m1_5_04_gui_capture(out_dir: String, provided_inputs_dir: String = "") -> void:
    DirAccess.make_dir_recursive_absolute(out_dir)
    var shots: Array[Dictionary] = []
    var all_ok := true
    var cap_fv_dir := out_dir.path_join("capture_four_views")
    four_views_dir = cap_fv_dir
    var inp := _ensure_fv_test_inputs(cap_fv_dir, provided_inputs_dir)

    for res: Vector2i in [Vector2i(1280, 720), Vector2i(1920, 1080)]:
        DisplayServer.window_set_size(res)
        await _wait_rendered_frames(4)
        var tag := "%dx%d" % [res.x, res.y]

        four_views_ws.sessions.clear()
        select_asset_type("character")
        select_sample("front")
        select_mode("four_views")
        four_views_ws.import_slot_image("front", "front", String(inp.front))
        four_views_ws.import_slot_image("front", "back", String(inp.back))
        four_views_ws.import_slot_image("front", "left_side", String(inp.left))
        four_views_ws.import_slot_image("front", "right_side", String(inp.right))
        four_views_ws.set_slot_reviewed("front", "front", true)
        four_views_ws.set_slot_reviewed("front", "left_side", true)
        four_views_ws.set_notes("front", "Bộ 4 góc thử nghiệm có nhãn phân biệt (JPG/PNG/WebP).")
        fv_selected_slot_id = "left_side"
        fv_view_mode = "grid"
        _refresh_four_views_ui(true)
        canvas.fit_to_view()
        await _wait_rendered_frames(3)
        var lay1 := _check_visible_layout_overlaps()
        var p1 := out_dir.path_join("%s_front_fv_grid_4views.png" % tag)
        get_viewport().get_texture().get_image().save_png(p1)
        shots.append({"file": p1, "resolution": tag, "state": "front_fv_grid_4views", "layout": lay1})
        if not lay1.ok: all_ok = false

        # Compare Origin <-> Selected Slot side-by-side
        fv_view_mode = "compare_origin"
        fv_view_option.select(2)
        _refresh_four_views_ui(true)
        canvas.fit_to_view()
        await _wait_rendered_frames(3)
        var lay2 := _check_visible_layout_overlaps()
        var p2 := out_dir.path_join("%s_front_fv_compare_origin.png" % tag)
        get_viewport().get_texture().get_image().save_png(p2)
        shots.append({"file": p2, "resolution": tag, "state": "front_fv_compare_origin", "layout": lay2})
        if not lay2.ok: all_ok = false

        if res.x == 1280:
            # Verify real GUI clipboard copy (normalize Windows CRLF -> LF)
            var copied := copy_four_views_prompt()
            var clip_read := DisplayServer.clipboard_get()
            var clip_ok := (clip_read.replace("\r\n", "\n") == copied.replace("\r\n", "\n")) and (not copied.is_empty())
            if not clip_ok:
                all_ok = false

            # Shot 3: 2x2 Sheet Split & Remap Preview Dialog (embed subwindow so screenshot captures dialog clearly)
            get_viewport().gui_embed_subwindows = true
            fv_view_mode = "grid"
            fv_view_option.select(0)
            _refresh_four_views_ui(true)
            _open_fv_sheet_preview(String(inp.sheet))
            await _wait_rendered_frames(4)
            var p3 := out_dir.path_join("%s_front_fv_sheet_dialog.png" % tag)
            get_viewport().get_texture().get_image().save_png(p3)
            shots.append({"file": p3, "resolution": tag, "state": "front_fv_sheet_dialog", "clipboard_verified": clip_ok, "layout": {"ok": true}})
            fv_sheet_dialog.hide()
            _fv_sheet_split_res = {}

            # Shot 4: Crossed partial state (explicit origin-as-front + missing 3 views warning)
            select_sample("crossed")
            select_mode("four_views")
            four_views_ws.assign_origin_as_front("crossed")
            fv_selected_slot_id = "front"
            fv_view_mode = "grid"
            fv_view_option.select(0)
            _refresh_four_views_ui(true)
            canvas.fit_to_view()
            await _wait_rendered_frames(3)
            var lay4 := _check_visible_layout_overlaps()
            var p4 := out_dir.path_join("%s_crossed_fv_partial.png" % tag)
            get_viewport().get_texture().get_image().save_png(p4)
            shots.append({"file": p4, "resolution": tag, "state": "crossed_fv_partial", "layout": lay4})
            if not lay4.ok: all_ok = false

    var doc := {"passed": all_ok, "shots": shots}
    var f := FileAccess.open(out_dir.path_join("m1_5_04_capture_report.json"), FileAccess.WRITE)
    f.store_string(JSON.stringify(doc, "  "))
    f.close()
    if all_ok:
        print("M1_5_04_STUDIO_CAPTURE_OK ", shots.size())
        get_tree().quit(0)
    else:
        push_error("M1_5_04_STUDIO_CAPTURE_FAIL")
        get_tree().quit(2)

# --- M1.5-05 PROMPT DRAFT GUARD + ROTATION GAP ANALYSIS BENCHMARK & CAPTURE ---
func _count_mask_png_colors(mask_path: String) -> Dictionary:
    var im := Image.new()
    if im.load(mask_path) != OK or im.is_empty():
        return {"ok": false}
    im.convert(Image.FORMAT_RGBA8)
    var b := im.get_data()
    var n: int = b.size() / 4
    var c_gap: int = 0
    var c_rev: int = 0
    var c_bg: int = 0
    var c_oob: int = 0
    var c_other: int = 0
    for i in range(n):
        var o: int = i * 4
        var a: int = b[o + 3]
        if a == 0:
            continue
        var r: int = b[o]
        var g: int = b[o + 1]
        var bl: int = b[o + 2]
        if r == 255 and g == 64 and bl == 96 and a == 255:
            c_gap += 1
        elif r == 255 and g == 199 and bl == 107 and a == 255:
            c_rev += 1
        elif r == 76 and g == 201 and bl == 240 and a == 255:
            c_bg += 1
        elif r == 217 and g == 102 and bl == 255 and a == 255:
            c_oob += 1
        else:
            c_other += 1
    return {
        "ok": true,
        "dims": [im.get_width(), im.get_height()],
        "possible_missing_joint_gap_px": c_gap,
        "needs_review_px": c_rev,
        "newly_exposed_background_px": c_bg,
        "out_of_bounds_edge_px": c_oob,
        "unexpected_px": c_other,
    }

func _run_m1_5_05_checks(work_fv_dir: String, work_gap_dir: String) -> Dictionary:
    var fails: Array[String] = []
    var sub := {}
    var saved_fv_dir := four_views_dir
    var saved_gdir := gap_export_dir
    var prev_intercept := _intercept_quit_for_test
    _intercept_quit_for_test = true
    DirAccess.make_dir_recursive_absolute(work_fv_dir)
    DirAccess.make_dir_recursive_absolute(work_gap_dir)
    four_views_dir = work_fv_dir.path_join("m1_5_05_prompt_drafts")
    DirAccess.make_dir_recursive_absolute(four_views_dir)
    gap_export_dir = work_gap_dir

    # 1. Prompt draft protection (reproducing & fixing Codex prompts.gd + Tạo lại mẫu guard + v1 compatibility)
    four_views_ws.sessions.clear()
    pivot_ws.sessions.clear()
    select_asset_type("character")
    select_sample("front")
    select_mode("four_views")
    var idx0: int = fv_prompt_mode_option.selected
    fv_prompt_edit.insert_text_at_caret("Ghi chú thử 357 ")
    await get_tree().process_frame
    var s_p := four_views_ws.get_session("front")
    var p_edited: bool = String(s_p.prompt_text).contains("357") and four_views_ws.is_dirty("front")
    # Switch away to (idx0 + 1) % 5 and check dirty stays true
    var idx1: int = (idx0 + 1) % 5
    fv_prompt_mode_option.select(idx1)
    fv_prompt_mode_option.item_selected.emit(idx1)
    await get_tree().process_frame
    var dirty_while_away: bool = four_views_ws.is_dirty("front")
    # Edit second mode draft too
    fv_prompt_edit.insert_text_at_caret("Nháp riêng góc trước 888 ")
    await get_tree().process_frame
    # Return to idx0 -> original draft "357" MUST be restored & dirty MUST stay true!
    fv_prompt_mode_option.select(idx0)
    fv_prompt_mode_option.item_selected.emit(idx0)
    await get_tree().process_frame
    var returned_retained: bool = String(s_p.prompt_text).contains("357") and four_views_ws.is_dirty("front")
    # Click Tạo lại mẫu -> dialog opens -> Cancel preserves "357", mode, and dirty!
    fv_regen_btn.pressed.emit()
    await get_tree().process_frame
    var regen_dlg_opened: bool = unsaved_dialog.visible
    _on_unsaved_dialog_canceled()
    unsaved_dialog.hide()
    var cancel_regen_ok: bool = regen_dlg_opened and String(s_p.prompt_text).contains("357") and String(s_p.prompt_mode) == "sheet_2x2" and four_views_ws.is_dirty("front")
    # Save bundle (while on sheet_2x2, with single_front draft 888 also saved), reload in fresh session & verify BOTH drafts survive!
    var sv_drafts := save_current_four_views()
    var sv_drafts_path := String(sv_drafts.get("path", ""))
    var reload_drafts_ok := false
    if bool(sv_drafts.ok) and not sv_drafts_path.is_empty():
        four_views_ws.sessions.clear()
        four_views_ws.init_sample(static_data, "character")
        var op_d := open_four_views_file(sv_drafts_path, false)
        var s_rel := four_views_ws.get_session("front")
        var has_357: bool = String(s_rel.prompt_text).contains("357")
        fv_prompt_mode_option.select(idx1)
        fv_prompt_mode_option.item_selected.emit(idx1)
        await get_tree().process_frame
        var has_888: bool = String(s_rel.prompt_text).contains("888")
        # Return to sheet_2x2 and test intentional replace via Tạo lại mẫu -> Confirm!
        fv_prompt_mode_option.select(idx0)
        fv_prompt_mode_option.item_selected.emit(idx0)
        await get_tree().process_frame
        fv_regen_btn.pressed.emit()
        await get_tree().process_frame
        _on_unsaved_dialog_save_and_continue()
        unsaved_dialog.hide()
        var replaced_ok: bool = (not String(s_rel.prompt_text).contains("357")) and (not bool(s_rel.prompt_custom_edited)) and four_views_ws.is_dirty("front")
        # Also test backward compatibility: strip prompt_drafts from saved JSON -> must still load as valid studio-four-views.v1!
        var legacy_json_path := four_views_dir.path_join("legacy_v1_no_drafts.json")
        var leg_doc: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(sv_drafts_path))
        leg_doc.erase("prompt_drafts")
        # Point relative paths to the saved version_dir by placing legacy json inside that version_dir
        legacy_json_path = String(sv_drafts.version_dir).path_join("legacy_v1_no_drafts.json")
        var fl := FileAccess.open(legacy_json_path, FileAccess.WRITE)
        fl.store_string(JSON.stringify(leg_doc, "  "))
        fl.close()
        var leg_load := open_four_views_file(legacy_json_path, false)
        var leg_ok: bool = bool(leg_load.ok) and String(four_views_ws.get_session("front").prompt_text).contains("357")
        reload_drafts_ok = bool(op_d.ok) and has_357 and has_888 and replaced_ok and leg_ok
    var prompt_guard_ok: bool = p_edited and dirty_while_away and returned_retained and cancel_regen_ok and reload_drafts_ok
    sub["prompt_draft_protection"] = prompt_guard_ok
    if not prompt_guard_ok:
        fails.append("prompt_draft_protection failed (ed=%s away=%s ret=%s canc=%s rel=%s)" % [str(p_edited), str(dirty_while_away), str(returned_retained), str(cancel_regen_ok), str(reload_drafts_ok)])

    # 2. Synthetic ground-truth benchmark (5 independent cases with exact TP/FP/FN metrics)
    var syn_w: int = 120
    var syn_h: int = 140
    var syn_dims := Vector2i(syn_w, syn_h)
    var make_rect_im := func(rc: Rect2i, col: Color) -> Image:
        var im := Image.create_empty(syn_w, syn_h, false, Image.FORMAT_RGBA8)
        im.fill_rect(rc, col)
        return im

    # Case 2A: Joint gap wedge + natural clearance + preexisting transparent (Torso y=20..59, Arm y=60..124, Pivot (60,60), +25°)
    var torso_im: Image = make_rect_im.call(Rect2i(30, 20, 60, 40), Color("4080a0ff"))
    var arm_im: Image = make_rect_im.call(Rect2i(45, 60, 30, 65), Color("56e3beff"))
    var syn_sample_a := {
        "sample_id": "syn_gap",
        "dims": syn_dims,
        "layers": [
            {"id": "torso", "image": torso_im},
            {"id": "arm", "image": arm_im},
        ],
        "residual": null,
    }
    var stack_a := pivot_preview.prepare_layer_stack(syn_sample_a, {"torso": true, "arm": true}, "", "arm")
    var piv_a := Vector2i(60, 60)
    var ang_a := 25.0
    var ren_a := pivot_preview.render_preview_frame(stack_a, piv_a, ang_a)
    var gap_a := GapAnalyzer.analyze(stack_a, ren_a, piv_a, ang_a, {"solo_layer_id": "", "hidden_layers": [], "visible_layers": 2, "total_layers": 2}, "base")

    # Compute independent analytical ground truth for Case 2A:
    # A newly exposed pixel (C0>0 && C1==0) is inside the true joint gap iff it lies in the swept circular sector of the top seam edge [x:45..74, y=60]
    # rotated from 0° to +25° around P=(60,60), i.e. dx=x-60 >= 0, dy=y-60 >= 0, r=hypot(dx,dy) <= 14.5, and atan2(dy,dx) <= deg_to_rad(25°)!
    var mask_a_im := GapAnalyzer.build_export_mask_image(gap_a)
    var mask_a_b := mask_a_im.get_data()
    var rot_a_b := (ren_a.rotated_layer as Image).get_data()
    var arm_b := arm_im.get_data()
    var torso_b := torso_im.get_data()
    var rad_a := deg_to_rad(ang_a)
    var tp_gap: int = 0
    var fp_gap: int = 0
    var fn_gap: int = 0
    var nat_gt_total: int = 0
    var nat_correct: int = 0
    var pre_trans_fp: int = 0
    for y in range(syn_h):
        for x in range(syn_w):
            var o4: int = (y * syn_w + x) * 4
            var a0_on: bool = arm_b[o4 + 3] > 0
            var a1_on: bool = rot_a_b[o4 + 3] > 0
            var o_on: bool = torso_b[o4 + 3] > 0
            var pred_gap: bool = (mask_a_b[o4] == 255 and mask_a_b[o4 + 1] == 64 and mask_a_b[o4 + 2] == 96 and mask_a_b[o4 + 3] == 255)
            var pred_bg: bool = (mask_a_b[o4] == 76 and mask_a_b[o4 + 1] == 201 and mask_a_b[o4 + 2] == 240 and mask_a_b[o4 + 3] == 255)
            var pred_any: bool = mask_a_b[o4 + 3] > 0
            if (not a0_on) and (not o_on) and (not a1_on):
                if pred_any:
                    pre_trans_fp += 1
                continue
            if a0_on and (not a1_on) and (not o_on):
                var dx := float(x - 60)
                var dy := float(y - 60)
                var r_len := Vector2(dx, dy).length()
                var gt_is_gap: bool = (dx >= 0.0 and dy >= 0.0 and r_len <= 15.0 and atan2(dy, dx) <= rad_a + 0.03)
                if gt_is_gap:
                    if pred_gap: tp_gap += 1
                    else: fn_gap += 1
                else:
                    nat_gt_total += 1
                    if pred_gap: fp_gap += 1
                    if pred_bg: nat_correct += 1
    var prec_gap: float = float(tp_gap) / float(maxi(1, tp_gap + fp_gap))
    var rec_gap: float = float(tp_gap) / float(maxi(1, tp_gap + fn_gap))
    var syn_2a_ok: bool = tp_gap >= 30 and prec_gap >= 0.85 and rec_gap >= 0.85 and nat_correct >= int(float(nat_gt_total) * 0.90) and pre_trans_fp == 0

    # Case 2B: Occluded by other layer (Torso + under-shoulder recovery pad tucked behind Arm y=60..75) -> 0 joint gap, occluded_by_other_layer_px > 0!
    var torso_ext_im: Image = make_rect_im.call(Rect2i(30, 20, 60, 40), Color("4080a0ff"))
    torso_ext_im.fill_rect(Rect2i(45, 60, 30, 16), Color("306080ff"))
    var syn_sample_b := {
        "sample_id": "syn_occ",
        "dims": syn_dims,
        "layers": [
            {"id": "torso_ext", "image": torso_ext_im},
            {"id": "arm", "image": arm_im},
        ],
        "residual": null,
    }
    var stack_b := pivot_preview.prepare_layer_stack(syn_sample_b, {"torso_ext": true, "arm": true}, "", "arm")
    var ren_b := pivot_preview.render_preview_frame(stack_b, piv_a, ang_a)
    var gap_b := GapAnalyzer.analyze(stack_b, ren_b, piv_a, ang_a, {"solo_layer_id": "", "hidden_layers": [], "visible_layers": 2, "total_layers": 2}, "base")
    var syn_2b_ok: bool = int(gap_b.counts.possible_missing_joint_gap_px) == 0 and int(gap_b.counts.occluded_by_other_layer_px) >= 40

    # Case 2C: Out-of-bounds limb near left canvas edge (x=2..31, y=40..104, pivot=(16,40), +35°)
    var oob_arm: Image = make_rect_im.call(Rect2i(2, 40, 30, 65), Color("ff8fa3ff"))
    var syn_sample_c := {
        "sample_id": "syn_oob",
        "dims": syn_dims,
        "layers": [{"id": "oob_arm", "image": oob_arm}],
        "residual": null,
    }
    var stack_c := pivot_preview.prepare_layer_stack(syn_sample_c, {"oob_arm": true}, "", "oob_arm")
    var ren_c := pivot_preview.render_preview_frame(stack_c, Vector2i(16, 40), 35.0)
    var gap_c := GapAnalyzer.analyze(stack_c, ren_c, Vector2i(16, 40), 35.0, {"solo_layer_id": "", "hidden_layers": [], "visible_layers": 1, "total_layers": 1}, "base")
    var syn_2c_ok: bool = bool(ren_c.out_of_bounds) and int(gap_c.counts.oob_clipped_opaque_px) > 100 and int(gap_c.counts.out_of_bounds_edge_px) > 0

    # Case 2D: Context limited (hidden torso on Case 2A) -> must NOT report certain joint_gap, must flag needs_review & warning!
    var stack_d := pivot_preview.prepare_layer_stack(syn_sample_a, {"torso": false, "arm": true}, "", "arm")
    var ren_d := pivot_preview.render_preview_frame(stack_d, piv_a, ang_a)
    var gap_d := GapAnalyzer.analyze(stack_d, ren_d, piv_a, ang_a, {"solo_layer_id": "", "hidden_layers": ["torso"], "visible_layers": 1, "total_layers": 2}, "base")
    var syn_2d_ok: bool = bool(gap_d.context_limited) and int(gap_d.counts.possible_missing_joint_gap_px) == 0 and int(gap_d.counts.needs_review_px) > 0 and not String(gap_d.context_warning_vi).is_empty()

    # Case 2E: Zero angle produces 0 exposed/gap/review/oob pixels & 0 regions
    var ren_0 := pivot_preview.render_preview_frame(stack_a, piv_a, 0.0)
    var gap_0 := GapAnalyzer.analyze(stack_a, ren_0, piv_a, 0.0, {"solo_layer_id": "", "hidden_layers": [], "visible_layers": 2, "total_layers": 2}, "base")
    var syn_2e_ok: bool = int(gap_0.counts.total_newly_exposed_px) == 0 and int(gap_0.counts.possible_missing_joint_gap_px) == 0 and int(gap_0.counts.oob_clipped_opaque_px) == 0 and (gap_0.regions as Array).is_empty()

    var syn_metrics := {
        "case_2a_joint_gap_vs_clearance": {
            "ok": syn_2a_ok,
            "tp": tp_gap,
            "fp": fp_gap,
            "fn": fn_gap,
            "precision": snappedf(prec_gap, 0.0001),
            "recall": snappedf(rec_gap, 0.0001),
            "natural_clearance_gt_px": nat_gt_total,
            "natural_clearance_correct_px": nat_correct,
            "preexisting_transparent_fp": pre_trans_fp,
        },
        "case_2b_occluded_by_other_layer": {
            "ok": syn_2b_ok,
            "joint_gap_px": int(gap_b.counts.possible_missing_joint_gap_px),
            "occluded_px": int(gap_b.counts.occluded_by_other_layer_px),
        },
        "case_2c_out_of_bounds": {
            "ok": syn_2c_ok,
            "oob_clipped_opaque_px": int(gap_c.counts.oob_clipped_opaque_px),
            "oob_edge_px": int(gap_c.counts.out_of_bounds_edge_px),
        },
        "case_2d_context_limited": {
            "ok": syn_2d_ok,
            "joint_gap_px": int(gap_d.counts.possible_missing_joint_gap_px),
            "needs_review_px": int(gap_d.counts.needs_review_px),
        },
        "case_2e_zero_angle": {
            "ok": syn_2e_ok,
            "regions": (gap_0.regions as Array).size(),
        },
    }
    sub["synthetic_ground_truth_5_cases"] = syn_2a_ok and syn_2b_ok and syn_2c_ok and syn_2d_ok and syn_2e_ok
    if not bool(sub["synthetic_ground_truth_5_cases"]):
        fails.append("synthetic_ground_truth_5_cases failed: " + JSON.stringify(syn_metrics))

    # 3. Real characters: front.left_upper_arm (±25°, base 245,203 & edited 261,191) and crossed.rear_hem (±20°, base 113,470 & edited 125,458)
    #    + overlay OFF byte-exact RGBA + region zoom + Base vs Edited compare + PNG/JSON export exact match + non-overwrite + zero pivot mutation + CPU benchmark
    var real_stats := {}
    var export_verify_ok := true
    var exported_paths: Array[String] = []

    # 3A. Front left_upper_arm
    pivot_ws.sessions.clear()
    select_asset_type("character")
    select_sample("front")
    select_mode("static")
    select_layer("left_upper_arm")
    apply_pivot_numeric_input(Vector2i(261, 191))
    var undo_n_before: int = (pivot_ws.get_session("front").undo_stack as Array).size()
    select_mode("pivot_test")
    set_pivot_test_gap_overlay_enabled(true)

    # Verify 0° exact zero regions & overlay OFF byte-exact RGBA
    set_pivot_test_angle(0.0)
    var f0_ok: bool = int(pt_last_gap.counts.total_newly_exposed_px) == 0 and (pt_last_gap.regions as Array).is_empty()
    set_pivot_test_gap_overlay_enabled(false)
    set_pivot_test_angle(25.0)
    var img_off_bytes := (pt_last_render.image as Image).get_data()
    set_pivot_test_gap_overlay_enabled(true)
    var img_on_bytes := (pt_last_render.image as Image).get_data()
    var overlay_off_exact: bool = (img_off_bytes == img_on_bytes) and (not img_off_bytes.is_empty())

    for deg_f: float in [-25.0, 25.0]:
        for use_b: bool in [true, false]:
            set_pivot_test_use_base(use_b)
            set_pivot_test_angle(deg_f)
            var key_r := "front_arm_%s_%+.0f" % ["base" if use_b else "edited", deg_f]
            real_stats[key_r] = {
                "pivot": [get_pivot_test_active_pivot().x, get_pivot_test_active_pivot().y],
                "counts": pt_last_gap.counts.duplicate(true),
                "region_count": (pt_last_gap.regions as Array).size(),
                "elapsed_ms": float(pt_last_gap.elapsed_ms),
            }
    # Test compare_gap_base_vs_edited & region zoom & PNG/JSON export + non-overwrite
    set_pivot_test_use_base(false)
    set_pivot_test_angle(25.0)
    var cmp_f := compare_gap_base_vs_edited()
    var zoom_ok := true
    if not (pt_last_gap.regions as Array).is_empty():
        var first_rid := String((pt_last_gap.regions[0] as Dictionary).id)
        select_gap_region(first_rid, true)
        zoom_ok = (pt_selected_region_id == first_rid) and (canvas.zoom >= 1.15)
    var exp_f1 := export_current_gap_evidence(work_gap_dir)
    var exp_f2 := export_current_gap_evidence(work_gap_dir)
    if bool(exp_f1.ok) and bool(exp_f2.ok) and String(exp_f1.out_dir) != String(exp_f2.out_dir):
        exported_paths.append(String(exp_f1.json_path))
        var mcnt := _count_mask_png_colors(String(exp_f1.mask_path))
        var jdoc: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(String(exp_f1.json_path)))
        var jc: Dictionary = jdoc.counts
        var png_json_match: bool = (
            bool(mcnt.ok)
            and int(mcnt.unexpected_px) == 0
            and int(mcnt.possible_missing_joint_gap_px) == int(jc.possible_missing_joint_gap_px)
            and int(mcnt.needs_review_px) == int(jc.needs_review_px)
            and int(mcnt.newly_exposed_background_px) == int(jc.newly_exposed_background_px)
            and int(mcnt.out_of_bounds_edge_px) == int(jc.out_of_bounds_edge_px)
            and (mcnt.dims as Array) == [349, 887]
        )
        var sum_by_cat := {"possible_missing_joint_gap": 0, "needs_review": 0, "newly_exposed_background": 0, "out_of_bounds_edge": 0}
        for reg_e: Dictionary in (jdoc.regions as Array):
            var rc_s := String(reg_e.category)
            sum_by_cat[rc_s] = int(sum_by_cat.get(rc_s, 0)) + int(reg_e.area_px)
        png_json_match = png_json_match and (
            int(sum_by_cat["possible_missing_joint_gap"]) == int(jc.possible_missing_joint_gap_px)
            and int(sum_by_cat["needs_review"]) == int(jc.needs_review_px)
            and int(sum_by_cat["newly_exposed_background"]) == int(jc.newly_exposed_background_px)
            and int(sum_by_cat["out_of_bounds_edge"]) == int(jc.out_of_bounds_edge_px)
        )
        if not png_json_match:
            export_verify_ok = false
            fails.append("front export PNG vs JSON mismatch")
    else:
        export_verify_ok = false
        fails.append("front export or non-overwrite failed")

    # Verify zero mutation of pivot_ws after analysis + compare + export
    var piv_untouched: bool = (
        pivot_ws.get_current_pivot("front", "left_upper_arm") == Vector2i(261, 191)
        and (pivot_ws.get_session("front").undo_stack as Array).size() == undo_n_before
    )

    # 3B. CPU benchmark (30 frames): overlay OFF vs overlay ON on front.left_upper_arm
    var off_times: Array[float] = []
    var on_times: Array[float] = []
    set_pivot_test_gap_overlay_enabled(false)
    for fi in range(30):
        var a_b := -25.0 + 50.0 * (float(fi) / 29.0)
        var t_s0 := Time.get_ticks_usec()
        set_pivot_test_angle(a_b)
        off_times.append(float(Time.get_ticks_usec() - t_s0) / 1000.0)
    set_pivot_test_gap_overlay_enabled(true)
    for fi in range(30):
        var a_b := -25.0 + 50.0 * (float(fi) / 29.0)
        var t_s0 := Time.get_ticks_usec()
        set_pivot_test_angle(a_b)
        on_times.append(float(Time.get_ticks_usec() - t_s0) / 1000.0)
    off_times.sort()
    on_times.sort()
    var sum_off := 0.0
    for v: float in off_times: sum_off += v
    var sum_on := 0.0
    for v: float in on_times: sum_on += v
    var cpu_bench := {
        "frames": 30,
        "overlay_off_mean_ms": snappedf(sum_off / 30.0, 0.01),
        "overlay_off_p95_ms": snappedf(off_times[28], 0.01),
        "overlay_on_mean_ms": snappedf(sum_on / 30.0, 0.01),
        "overlay_on_p95_ms": snappedf(on_times[28], 0.01),
    }

    # 3C. Crossed rear_hem (±20°, base 113,470 & edited 125,458) + export verification + sample-switch clears stale results
    select_sample("crossed")
    select_mode("static")
    select_layer("rear_hem")
    apply_pivot_numeric_input(Vector2i(125, 458))
    select_mode("pivot_test")
    set_pivot_test_gap_overlay_enabled(true)
    for deg_c: float in [-20.0, 20.0]:
        for use_b: bool in [true, false]:
            set_pivot_test_use_base(use_b)
            set_pivot_test_angle(deg_c)
            var key_c := "crossed_hem_%s_%+.0f" % ["base" if use_b else "edited", deg_c]
            real_stats[key_c] = {
                "pivot": [get_pivot_test_active_pivot().x, get_pivot_test_active_pivot().y],
                "counts": pt_last_gap.counts.duplicate(true),
                "region_count": (pt_last_gap.regions as Array).size(),
                "elapsed_ms": float(pt_last_gap.elapsed_ms),
            }
    set_pivot_test_use_base(false)
    set_pivot_test_angle(20.0)
    var exp_c1 := export_current_gap_evidence(work_gap_dir)
    if bool(exp_c1.ok):
        exported_paths.append(String(exp_c1.json_path))
        var mcnt_c := _count_mask_png_colors(String(exp_c1.mask_path))
        var jdoc_c: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(String(exp_c1.json_path)))
        var jc_c: Dictionary = jdoc_c.counts
        var c_match: bool = (
            bool(mcnt_c.ok)
            and int(mcnt_c.unexpected_px) == 0
            and int(mcnt_c.possible_missing_joint_gap_px) == int(jc_c.possible_missing_joint_gap_px)
            and int(mcnt_c.needs_review_px) == int(jc_c.needs_review_px)
            and int(mcnt_c.newly_exposed_background_px) == int(jc_c.newly_exposed_background_px)
            and int(mcnt_c.out_of_bounds_edge_px) == int(jc_c.out_of_bounds_edge_px)
            and (mcnt_c.dims as Array) == [329, 887]
        )
        if not c_match:
            export_verify_ok = false
            fails.append("crossed export PNG vs JSON mismatch")
    else:
        export_verify_ok = false
        fails.append("crossed export failed")

    # Switching mode clears overlay & stale gap results
    select_mode("static")
    var stale_cleared_ok: bool = pt_last_gap.is_empty() and (not canvas.show_analysis_overlay)

    var real_ok: bool = f0_ok and overlay_off_exact and bool(cmp_f.ok) and zoom_ok and export_verify_ok and piv_untouched and stale_cleared_ok
    sub["real_characters_export_and_isolation"] = real_ok
    if not real_ok:
        fails.append("real_characters_export_and_isolation failed (f0=%s off=%s cmp=%s zoom=%s exp=%s piv=%s clr=%s)" % [
            str(f0_ok), str(overlay_off_exact), str(bool(cmp_f.ok)), str(zoom_ok), str(export_verify_ok), str(piv_untouched), str(stale_cleared_ok)
        ])

    # Restore clean baseline
    _clear_error()
    pivot_ws.sessions.clear()
    four_views_ws.sessions.clear()
    four_views_dir = saved_fv_dir
    gap_export_dir = saved_gdir
    _intercept_quit_for_test = prev_intercept
    select_asset_type("character")
    select_sample("front")
    select_mode("static")

    return {
        "ok": fails.is_empty(),
        "subchecks": sub,
        "synthetic_ground_truth": syn_metrics,
        "real_characters": real_stats,
        "cpu_benchmark_30f": cpu_bench,
        "exported_jsons": exported_paths,
        "failures": fails,
    }

func _run_m1_5_05_gui_capture(out_dir: String) -> void:
    DirAccess.make_dir_recursive_absolute(out_dir)
    var shots: Array[Dictionary] = []
    var all_ok := true
    gap_export_dir = out_dir.path_join("capture_gap_exports")

    for res: Vector2i in [Vector2i(1280, 720), Vector2i(1920, 1080)]:
        DisplayServer.window_set_size(res)
        await _wait_rendered_frames(4)
        var tag := "%dx%d" % [res.x, res.y]

        pivot_ws.sessions.clear()
        select_asset_type("character")
        select_sample("front")
        select_mode("static")
        select_layer("left_upper_arm")
        apply_pivot_numeric_input(Vector2i(261, 191))
        select_mode("pivot_test")
        set_pivot_test_gap_overlay_enabled(true)
        set_pivot_test_use_base(false)
        set_pivot_test_angle(25.0)
        compare_gap_base_vs_edited()
        canvas.fit_to_view()
        await _wait_rendered_frames(3)
        var lay1 := _check_visible_layout_overlaps()
        var p1 := out_dir.path_join("%s_front_arm_edited_pos25_overlay.png" % tag)
        get_viewport().get_texture().get_image().save_png(p1)
        shots.append({"file": p1, "resolution": tag, "state": "front_arm_edited_pos25_overlay", "layout": lay1})
        if not lay1.ok: all_ok = false

        # Shot 2: Click top region to zoom & highlight bbox at -25°
        set_pivot_test_angle(-25.0)
        if not (pt_last_gap.get("regions", []) as Array).is_empty():
            select_gap_region(String((pt_last_gap.regions[0] as Dictionary).id), true)
        await _wait_rendered_frames(3)
        var lay2 := _check_visible_layout_overlaps()
        var p2 := out_dir.path_join("%s_front_arm_edited_neg25_region_zoom.png" % tag)
        get_viewport().get_texture().get_image().save_png(p2)
        shots.append({"file": p2, "resolution": tag, "state": "front_arm_edited_neg25_region_zoom", "layout": lay2})
        if not lay2.ok: all_ok = false

        # Shot 3: Crossed rear_hem at +20° with overlay ON
        select_sample("crossed")
        select_mode("static")
        select_layer("rear_hem")
        apply_pivot_numeric_input(Vector2i(125, 458))
        select_mode("pivot_test")
        set_pivot_test_gap_overlay_enabled(true)
        set_pivot_test_use_base(false)
        set_pivot_test_angle(20.0)
        compare_gap_base_vs_edited()
        canvas.fit_to_view()
        await _wait_rendered_frames(3)
        var lay3 := _check_visible_layout_overlaps()
        var p3 := out_dir.path_join("%s_crossed_hem_edited_pos20_overlay.png" % tag)
        get_viewport().get_texture().get_image().save_png(p3)
        shots.append({"file": p3, "resolution": tag, "state": "crossed_hem_edited_pos20_overlay", "layout": lay3})
        if not lay3.ok: all_ok = false

        if res.x == 1280:
            # Shot 4: Hidden torso context warning on front.left_upper_arm
            select_sample("front")
            select_mode("pivot_test")
            select_layer("left_upper_arm")
            set_pivot_test_gap_overlay_enabled(true)
            set_layer_visible("torso", false)
            set_pivot_test_angle(25.0)
            canvas.fit_to_view()
            await _wait_rendered_frames(3)
            var lay4 := _check_visible_layout_overlaps()
            var p4 := out_dir.path_join("%s_front_arm_hidden_torso_context.png" % tag)
            get_viewport().get_texture().get_image().save_png(p4)
            shots.append({"file": p4, "resolution": tag, "state": "front_arm_hidden_torso_context", "layout": lay4})
            if not lay4.ok: all_ok = false
            restore_all_layers()

            # Shot 5: Overlay OFF confirming clean M1.5-03 rendering
            set_pivot_test_gap_overlay_enabled(false)
            set_pivot_test_angle(25.0)
            canvas.fit_to_view()
            await _wait_rendered_frames(3)
            var lay5 := _check_visible_layout_overlaps()
            var p5 := out_dir.path_join("%s_front_arm_overlay_off.png" % tag)
            get_viewport().get_texture().get_image().save_png(p5)
            shots.append({"file": p5, "resolution": tag, "state": "front_arm_overlay_off", "layout": lay5})
            if not lay5.ok: all_ok = false

    var doc := {"passed": all_ok, "shots": shots}
    var f := FileAccess.open(out_dir.path_join("m1_5_05_capture_report.json"), FileAccess.WRITE)
    f.store_string(JSON.stringify(doc, "  "))
    f.close()
    if all_ok:
        print("M1_5_05_STUDIO_CAPTURE_OK ", shots.size())
        get_tree().quit(0)
    else:
        push_error("M1_5_05_STUDIO_CAPTURE_FAIL")
        get_tree().quit(2)

func m1_5_reg_or_default(d: Dictionary) -> Dictionary:
    return d

# --- M1.5-06 LAYER PAINT & MASK AUTOMATED CHECKS, PORTABLE VERIFY & GUI CAPTURE ---
func _sim_paint_drag_screen(from_pos: Vector2, mid_pos: Vector2, to_pos: Vector2) -> void:
    var p := InputEventMouseButton.new()
    p.button_index = MOUSE_BUTTON_LEFT
    p.pressed = true
    p.position = from_pos
    canvas._gui_input(p)
    var m1 := InputEventMouseMotion.new()
    m1.position = mid_pos
    m1.relative = mid_pos - from_pos
    canvas._gui_input(m1)
    var m2 := InputEventMouseMotion.new()
    m2.position = to_pos
    m2.relative = to_pos - mid_pos
    canvas._gui_input(m2)
    var r := InputEventMouseButton.new()
    r.button_index = MOUSE_BUTTON_LEFT
    r.pressed = false
    r.position = to_pos
    canvas._gui_input(r)

func _sim_rmb_pan_screen(from_pos: Vector2, to_pos: Vector2) -> void:
    var p := InputEventMouseButton.new()
    p.button_index = MOUSE_BUTTON_RIGHT
    p.pressed = true
    p.position = from_pos
    canvas._gui_input(p)
    var m := InputEventMouseMotion.new()
    m.position = to_pos
    m.relative = to_pos - from_pos
    canvas._gui_input(m)
    var r := InputEventMouseButton.new()
    r.button_index = MOUSE_BUTTON_RIGHT
    r.pressed = false
    r.position = to_pos
    canvas._gui_input(r)

func _run_m1_5_06_checks(work_paint_dir: String, work_proj_dir: String, work_fv_dir: String) -> Dictionary:
    var fails: Array[String] = []
    var sub := {}
    var saved_pdir := projects_dir
    var saved_fv_dir := four_views_dir
    var saved_pt_dir := paint_dir
    var prev_intercept := _intercept_quit_for_test
    _intercept_quit_for_test = true
    DirAccess.make_dir_recursive_absolute(work_paint_dir)
    paint_dir = work_paint_dir

    # 1. Synthetic ground-truth suite (outside alpha, mask hide/reveal, eraser vs mask, semi-transparent, border, z-order under upper layer, cancel/undo/redo/reset)
    var sw: int = 64
    var sh: int = 64
    var sdims := Vector2i(sw, sh)
    var lower_im := Image.create_empty(sw, sh, false, Image.FORMAT_RGBA8)
    lower_im.fill_rect(Rect2i(10, 10, 24, 24), Color8(40, 120, 180, 255))
    var upper_im := Image.create_empty(sw, sh, false, Image.FORMAT_RGBA8)
    upper_im.fill_rect(Rect2i(22, 14, 20, 20), Color8(220, 160, 60, 255))
    var syn_ws := LayerPaintWorkspace.new()
    var syn_data := {
        "sample_id": "syn_paint",
        "source_id": "syn_src",
        "metadata_sha256": "0000000000000000000000000000000000000000000000000000000000000001",
        "dims": sdims,
        "layers": [
            {"id": "lower", "label": "Lớp dưới", "image": lower_im},
            {"id": "upper", "label": "Lớp trên", "image": upper_im},
        ],
        "residual": null,
    }
    syn_ws.init_sample(syn_data, "character")
    var lower_orig_sha := LayerPaintWorkspace._sha256_bytes(lower_im.get_data())
    var upper_orig_sha := LayerPaintWorkspace._sha256_bytes(upper_im.get_data())

    # 1A. Paint outside old alpha on 'lower' at (50, 50), radius 3, opaque red -> verify exact pixel & 0 changes outside bbox & 'upper' unchanged
    syn_ws.begin_stroke("syn_paint", "lower", "brush", Vector2i(50, 50), Color8(200, 50, 80, 255), 3, 1.0)
    syn_ws.end_stroke("syn_paint")
    var eff_1a := syn_ws.get_effective_layer_image("syn_paint", "lower")
    var p_50 := eff_1a.get_pixel(50, 50)
    var outside_clean := true
    var orig_lb := lower_im.get_data()
    var eff_lb := eff_1a.get_data()
    for y in range(sh):
        for x in range(sw):
            if x >= 47 and x <= 53 and y >= 47 and y <= 53:
                continue
            var o4: int = (y * sw + x) * 4
            if orig_lb[o4] != eff_lb[o4] or orig_lb[o4 + 1] != eff_lb[o4 + 1] or orig_lb[o4 + 2] != eff_lb[o4 + 2] or orig_lb[o4 + 3] != eff_lb[o4 + 3]:
                outside_clean = false
                break
        if not outside_clean:
            break
    var ok_1a: bool = (
        p_50.r8 == 200 and p_50.g8 == 50 and p_50.b8 == 80 and p_50.a8 == 255
        and outside_clean
        and LayerPaintWorkspace._sha256_bytes(syn_ws.get_effective_layer_image("syn_paint", "upper").get_data()) == upper_orig_sha
    )

    # 1B. Semi-transparent paint (opacity 0.5) over canonical pixel (15, 15) on 'lower' -> exact Porter-Duff blend
    syn_ws.begin_stroke("syn_paint", "lower", "brush", Vector2i(15, 15), Color8(240, 20, 20, 255), 2, 0.5)
    syn_ws.end_stroke("syn_paint")
    var p_15 := syn_ws.get_effective_layer_image("syn_paint", "lower").get_pixel(15, 15)
    var ok_1b: bool = abs(p_15.r8 - 140) <= 2 and abs(p_15.g8 - 70) <= 2 and abs(p_15.b8 - 100) <= 2 and p_15.a8 == 255

    # 1C. Eraser removes ONLY added paint at (15, 15), preserving canonical source (40, 120, 180, 255) bit-for-bit!
    syn_ws.begin_stroke("syn_paint", "lower", "eraser", Vector2i(15, 15), Color.WHITE, 3, 1.0)
    syn_ws.end_stroke("syn_paint")
    var p_15_er := syn_ws.get_effective_layer_image("syn_paint", "lower").get_pixel(15, 15)
    var ok_1c: bool = (p_15_er.r8 == 40 and p_15_er.g8 == 120 and p_15_er.b8 == 180 and p_15_er.a8 == 255)

    # 1D. Non-destructive mask hide & reveal at (15, 15): hide -> a=0, reveal -> exact canonical RGBA restored!
    syn_ws.begin_stroke("syn_paint", "lower", "mask_hide", Vector2i(15, 15), Color.WHITE, 2, 1.0)
    syn_ws.end_stroke("syn_paint")
    var a_hidden: int = syn_ws.get_effective_layer_image("syn_paint", "lower").get_pixel(15, 15).a8
    syn_ws.begin_stroke("syn_paint", "lower", "mask_reveal", Vector2i(15, 15), Color.WHITE, 3, 1.0)
    syn_ws.end_stroke("syn_paint")
    var p_15_rev := syn_ws.get_effective_layer_image("syn_paint", "lower").get_pixel(15, 15)
    var ok_1d: bool = (a_hidden == 0) and (p_15_rev.r8 == 40 and p_15_rev.g8 == 120 and p_15_rev.b8 == 180 and p_15_rev.a8 == 255)

    # 1E. Canvas border painting (0, 0) & (63, 63) + Z-order check (painting on 'lower' at (25, 20) stays UNDER opaque 'upper'!)
    syn_ws.begin_stroke("syn_paint", "lower", "brush", Vector2i(0, 0), Color8(10, 250, 90, 255), 3, 1.0)
    syn_ws.end_stroke("syn_paint")
    syn_ws.begin_stroke("syn_paint", "lower", "brush", Vector2i(25, 20), Color8(255, 0, 255, 255), 2, 1.0)
    syn_ws.end_stroke("syn_paint")
    var p_corner := syn_ws.get_effective_layer_image("syn_paint", "lower").get_pixel(0, 0)
    var syn_comp_data := syn_data.duplicate(false)
    syn_comp_data["layers"] = [
        {"id": "lower", "image": syn_ws.get_effective_layer_image("syn_paint", "lower"), "has_paint_edits": true},
        {"id": "upper", "image": syn_ws.get_effective_layer_image("syn_paint", "upper"), "has_paint_edits": false},
    ]
    var comp_z := CharLoader.compose_layers(syn_comp_data, {"lower": true, "upper": true}, "", false)
    var pz_under := comp_z.get_pixel(25, 20) # must still be upper's color (220,160,60,255), NOT magenta!
    var ok_1e: bool = (p_corner.r8 == 10 and p_corner.g8 == 250 and p_corner.b8 == 90 and p_corner.a8 == 255) and (pz_under.r8 == 220 and pz_under.g8 == 160 and pz_under.b8 == 60 and pz_under.a8 == 255)

    # 1F. Cancel active stroke + Undo ALL -> exact canonical SHA-256 + Redo + Reset layer!
    var pre_cancel_sha := LayerPaintWorkspace._sha256_bytes(syn_ws.get_effective_layer_image("syn_paint", "lower").get_data())
    syn_ws.begin_stroke("syn_paint", "lower", "brush", Vector2i(40, 40), Color8(255, 255, 0, 255), 4, 1.0)
    syn_ws.cancel_stroke("syn_paint")
    var cancel_ok: bool = LayerPaintWorkspace._sha256_bytes(syn_ws.get_effective_layer_image("syn_paint", "lower").get_data()) == pre_cancel_sha
    while syn_ws.can_undo("syn_paint"):
        syn_ws.undo("syn_paint")
    var undo_all_exact: bool = (
        LayerPaintWorkspace._sha256_bytes(syn_ws.get_effective_layer_image("syn_paint", "lower").get_data()) == lower_orig_sha
        and not syn_ws.has_any_edits_in_sample("syn_paint")
    )
    syn_ws.redo("syn_paint")
    var redo_ok: bool = syn_ws.has_any_edits_in_sample("syn_paint") and syn_ws.get_effective_layer_image("syn_paint", "lower").get_pixel(50, 50).a8 == 255
    syn_ws.reset_layer("syn_paint", "lower")
    var reset_ok: bool = (not syn_ws.has_any_edits_in_sample("syn_paint")) and syn_ws.can_undo("syn_paint")
    var syn_all_ok: bool = ok_1a and ok_1b and ok_1c and ok_1d and ok_1e and cancel_ok and undo_all_exact and redo_ok and reset_ok
    sub["synthetic_ground_truth_paint_mask"] = syn_all_ok
    if not syn_all_ok:
        fails.append("synthetic_ground_truth_paint_mask failed (1a=%s 1b=%s 1c=%s 1d=%s 1e=%s canc=%s undo=%s redo=%s rst=%s)" % [
            str(ok_1a), str(ok_1b), str(ok_1c), str(ok_1d), str(ok_1e), str(cancel_ok), str(undo_all_exact), str(redo_ok), str(reset_ok)
        ])

    # 2. Real character workflow: front.left_upper_arm (-25°) -> open paint with gap hint -> eyedropper ignores hint -> zoom/pan mouse stroke on 'torso' -> verify gap reduction & toggle OFF byte-exact!
    pivot_ws.sessions.clear()
    four_views_ws.sessions.clear()
    paint_ws.sessions.clear()
    select_asset_type("character")
    select_sample("front")
    select_mode("static")
    select_layer("left_upper_arm")
    apply_pivot_numeric_input(Vector2i(261, 191))
    select_mode("pivot_test")
    set_pivot_test_gap_overlay_enabled(true)
    set_pivot_test_use_base(false)
    set_pivot_test_angle(-25.0)
    var front_before_gap_px: int = int(pt_last_gap.counts.possible_missing_joint_gap_px)
    var front_before_img_bytes := (pt_last_render.image as Image).get_data()
    var gap_reg_bbox := Rect2i()
    for rg: Dictionary in (pt_last_gap.regions as Array):
        if String(rg.category) == "possible_missing_joint_gap":
            var bb: Array = rg.bbox
            gap_reg_bbox = Rect2i(int(bb[0]), int(bb[1]), int(bb[2]), int(bb[3]))
            break

    open_paint_from_gap_analysis()
    # Select 'torso' as target layer (distinct from rotating layer 'left_upper_arm'!)
    select_layer("torso")
    canvas.set_zoom_level(2.2)
    canvas.pan = Vector2(24.0, -32.0)
    canvas.queue_redraw()
    await get_tree().process_frame

    # Eyedropper test: pick directly on a torso pixel inside/near hint overlay -> MUST NOT sample overlay red #ff4060!
    select_paint_tool("eyedropper")
    var torso_sample_px := _find_opaque_pixel_for_layer("torso", true)
    var clean_sample_col := CharLoader.compose_layers(static_data, visible_map, solo_layer_id, true).get_pixel(torso_sample_px.x, torso_sample_px.y)
    _on_canvas_eyedropper_picked(torso_sample_px)
    var eyedropper_ok: bool = (
        abs(paint_brush_color.r8 - clean_sample_col.r8) <= 1
        and abs(paint_brush_color.g8 - clean_sample_col.g8) <= 1
        and abs(paint_brush_color.b8 - clean_sample_col.b8) <= 1
        and not (paint_brush_color.r8 == 255 and paint_brush_color.g8 == 64 and paint_brush_color.b8 == 96)
        and paint_tool_id == "brush"
    )

    # Panning with RMB MUST NOT paint any pixels!
    var pan_before_px: int = int(paint_ws.get_layer_state("front", "torso").painted_px)
    _sim_rmb_pan_screen(canvas.image_pixel_to_screen(Vector2i(220, 220)), canvas.image_pixel_to_screen(Vector2i(240, 235)))
    var pan_no_paint_ok: bool = int(paint_ws.get_layer_state("front", "torso").painted_px) == pan_before_px

    # Continuous mouse drag stroke under zoom/pan directly onto torso covering the joint gap area!
    paint_brush_radius = 12
    paint_brush_opacity = 1.0
    _sync_canvas_paint_state()
    var p_start := Vector2i(gap_reg_bbox.position.x + gap_reg_bbox.size.x / 2, gap_reg_bbox.position.y + 8)
    var p_mid := Vector2i(gap_reg_bbox.position.x + gap_reg_bbox.size.x / 2, gap_reg_bbox.position.y + gap_reg_bbox.size.y / 2)
    var p_end := Vector2i(gap_reg_bbox.position.x + gap_reg_bbox.size.x / 2, gap_reg_bbox.end.y - 6)
    var t_str0 := Time.get_ticks_usec()
    _sim_paint_drag_screen(canvas.image_pixel_to_screen(p_start), canvas.image_pixel_to_screen(p_mid), canvas.image_pixel_to_screen(p_end))
    var stroke_ms := snappedf(float(Time.get_ticks_usec() - t_str0) / 1000.0, 0.01)
    var torso_painted_px: int = int(paint_ws.get_layer_state("front", "torso").painted_px)
    var arm_untouched_ok: bool = not bool(paint_ws.get_layer_state("front", "left_upper_arm").has_edits)

    # Return to pivot_test at same rotating layer/angle -> verify gap decreased, and toggle OFF matches canonical RGBA byte-for-byte!
    open_pivot_test_from_paint()
    var cmp_front := compare_gap_before_vs_after_paint()
    var front_after_gap_px: int = int((cmp_front.after as Dictionary).counts.possible_missing_joint_gap_px)
    var front_gap_reduced_ok: bool = bool(cmp_front.ok) and front_after_gap_px < front_before_gap_px and torso_painted_px > 50 and arm_untouched_ok
    set_pivot_test_use_paint_edits(false)
    var toggle_off_exact: bool = (pt_last_render.image as Image).get_data() == front_before_img_bytes
    set_pivot_test_use_paint_edits(true)

    # Save portable front paint version & verify non-overwrite v002
    var sv_f1 := save_current_paint()
    var sv_f2 := save_current_paint()
    var save_non_overwrite_ok: bool = bool(sv_f1.ok) and bool(sv_f2.ok) and String(sv_f1.version_dir) != String(sv_f2.version_dir)

    # Record portable expected manifest for brand-new Godot process reload check!
    var torso_ls := paint_ws.get_layer_state("front", "torso")
    var paint_expected := {
        "sample_id": "front",
        "version_id": String(sv_f1.version_id),
        "bundle_dir": String(sv_f1.version_dir),
        "bundle_json": String(sv_f1.path),
        "edited_layers": {
            "torso": {
                "painted_px": int(torso_ls.painted_px),
                "masked_px": int(torso_ls.masked_px),
                "effective_rgba_sha256": LayerPaintWorkspace._sha256_bytes((torso_ls.effective_img as Image).get_data()),
            }
        }
    }
    var pf := FileAccess.open(work_paint_dir.path_join("paint_expected.json"), FileAccess.WRITE)
    pf.store_string(JSON.stringify(paint_expected, "  "))
    pf.close()

    # Corrupt/tampered paint file rejection (must preserve active session!)
    var bad_p_path := work_paint_dir.path_join("bad_tampered_paint.json")
    var bad_pdoc: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(String(sv_f1.path)))
    (bad_pdoc.edited_layers[0] as Dictionary)["paint_sha256"] = "0000deadbeef"
    var fbp := FileAccess.open(bad_p_path, FileAccess.WRITE)
    fbp.store_string(JSON.stringify(bad_pdoc, "  "))
    fbp.close()
    var rej_bad := open_paint_file(bad_p_path)
    var reject_preserve_ok: bool = (not bool(rej_bad.ok)) and int(paint_ws.get_layer_state("front", "torso").painted_px) == torso_painted_px

    # Undo paint stroke -> verify gap count restores back to exact front_before_gap_px!
    perform_paint_undo()
    var undo_refresh_ok: bool = int(pt_last_gap.counts.possible_missing_joint_gap_px) == front_before_gap_px
    perform_paint_redo()

    sub["front_mouse_zoom_eyedropper_and_post_edit"] = eyedropper_ok and pan_no_paint_ok and front_gap_reduced_ok and toggle_off_exact and save_non_overwrite_ok and reject_preserve_ok and undo_refresh_ok
    if not bool(sub["front_mouse_zoom_eyedropper_and_post_edit"]):
        fails.append("front_mouse_zoom_eyedropper_and_post_edit failed (eye=%s pan=%s red=%s off=%s sv=%s rej=%s undo=%s)" % [
            str(eyedropper_ok), str(pan_no_paint_ok), str(front_gap_reduced_ok), str(toggle_off_exact), str(save_non_overwrite_ok), str(reject_preserve_ok), str(undo_refresh_ok)
        ])

    # 3. Crossed rear_hem (+20°) post-edit check
    select_sample("crossed")
    select_mode("static")
    select_layer("rear_hem")
    apply_pivot_numeric_input(Vector2i(125, 458))
    select_mode("pivot_test")
    set_pivot_test_gap_overlay_enabled(true)
    set_pivot_test_use_base(false)
    set_pivot_test_angle(20.0)
    var c_before_gap: int = int(pt_last_gap.counts.possible_missing_joint_gap_px)
    open_paint_from_gap_analysis()
    select_layer("rear_hem")
    paint_ws.begin_stroke("crossed", "rear_hem", "brush", Vector2i(124, 480), Color8(120, 42, 46, 255), 14, 1.0)
    paint_ws.continue_stroke("crossed", Vector2i(118, 520))
    paint_ws.end_stroke("crossed")
    open_pivot_test_from_paint()
    var cmp_crossed := compare_gap_before_vs_after_paint()
    var c_after_gap: int = int((cmp_crossed.after as Dictionary).counts.possible_missing_joint_gap_px)
    var crossed_paint_ok: bool = bool(cmp_crossed.ok) and int(paint_ws.get_layer_state("crossed", "rear_hem").painted_px) > 100
    sub["crossed_rear_hem_paint_and_check"] = crossed_paint_ok
    if not crossed_paint_ok:
        fails.append("crossed_rear_hem_paint_and_check failed")

    # 4. Simultaneous 3-way unsaved guard (Pivot + Four Views/Prompt + Paint) from unsupported Creature tab + write error!
    var tri_proj := work_proj_dir.path_join("m1_5_06_tri_pivots")
    var tri_fv := work_fv_dir.path_join("m1_5_06_tri_fv")
    var tri_pt := work_paint_dir.path_join("m1_5_06_tri_paint")
    DirAccess.make_dir_recursive_absolute(tri_proj)
    DirAccess.make_dir_recursive_absolute(tri_fv)
    DirAccess.make_dir_recursive_absolute(tri_pt)
    projects_dir = tri_proj
    four_views_dir = tri_fv
    paint_dir = tri_pt
    _clear_error()
    select_asset_type("character")
    select_sample("front")
    select_mode("static")
    select_layer("left_upper_arm")
    apply_pivot_numeric_input(Vector2i(264, 188))
    select_mode("four_views")
    four_views_ws.set_prompt_text_custom("front", String(four_views_ws.get_session("front").prompt_text) + "\n- Nháp 3 chiều M1.5-06")
    select_mode("paint")
    select_layer("torso")
    paint_ws.begin_stroke("front", "torso", "brush", Vector2i(200, 250), Color8(60, 140, 130, 255), 5, 1.0)
    paint_ws.end_stroke("front")
    var all_3_dirty: bool = pivot_ws.is_dirty("front") and four_views_ws.is_dirty("front") and paint_ws.is_dirty("front")

    # Switch to Creature tab -> test write error on paint_dir blocks quit & preserves dirty paint!
    select_asset_type("creature")
    var pt_blocker := work_paint_dir.path_join("paint_write_blocker.txt")
    var fblk := FileAccess.open(pt_blocker, FileAccess.WRITE)
    fblk.store_string("block dir")
    fblk.close()
    paint_dir = pt_blocker
    _test_quit_requested = false
    _notification(NOTIFICATION_WM_CLOSE_REQUEST)
    var dlg_mentions_3: bool = (
        unsaved_dialog.dialog_text.find("điểm xoay") >= 0
        and unsaved_dialog.dialog_text.find("bộ 4 góc") >= 0
        and unsaved_dialog.dialog_text.find("vẽ & chỉnh mask") >= 0
    )
    _on_unsaved_dialog_save_and_continue()
    unsaved_dialog.hide()
    var write_err_3_ok: bool = dlg_mentions_3 and (not _test_quit_requested) and has_active_error and paint_ws.is_dirty("front")

    # Restore valid paint_dir, re-dirty pivot & four_views so ALL 3 save together from Creature tab!
    paint_dir = tri_pt
    select_asset_type("character")
    select_sample("front")
    select_mode("static")
    select_layer("left_upper_arm")
    apply_pivot_numeric_input(Vector2i(265, 187))
    select_mode("four_views")
    four_views_ws.set_notes("front", "Lưu cùng 3 loại dữ liệu từ tab Creature")
    select_asset_type("creature")
    _test_quit_requested = false
    _notification(NOTIFICATION_WM_CLOSE_REQUEST)
    _on_unsaved_dialog_save_and_continue()
    unsaved_dialog.hide()
    var got_p := false
    var got_f := false
    var got_pt := false
    for ent: Dictionary in last_saved_batch:
        var k := String(ent.get("kind", ""))
        if k == "pivot" and FileAccess.file_exists(String(ent.path)): got_p = true
        if k == "four_views" and FileAccess.file_exists(String(ent.path)): got_f = true
        if k == "layer_paint" and FileAccess.file_exists(String(ent.path)): got_pt = true
    var tri_close_ok: bool = all_3_dirty and write_err_3_ok and _test_quit_requested and got_p and got_f and got_pt and (not _has_any_workspace_dirty())
    sub["simultaneous_3way_unsaved_guard"] = tri_close_ok
    if not tri_close_ok:
        fails.append("simultaneous_3way_unsaved_guard failed (all3=%s werr=%s quit=%s p=%s f=%s pt=%s)" % [
            str(all_3_dirty), str(write_err_3_ok), str(_test_quit_requested), str(got_p), str(got_f), str(got_pt)
        ])

    # Restore clean baseline
    _clear_error()
    pivot_ws.sessions.clear()
    four_views_ws.sessions.clear()
    paint_ws.sessions.clear()
    projects_dir = saved_pdir
    four_views_dir = saved_fv_dir
    paint_dir = saved_pt_dir
    _intercept_quit_for_test = prev_intercept
    select_asset_type("character")
    select_sample("front")
    select_mode("static")

    return {
        "ok": fails.is_empty(),
        "subchecks": sub,
        "front_before_gap_px": front_before_gap_px,
        "front_after_gap_px": front_after_gap_px,
        "front_torso_painted_px": torso_painted_px,
        "crossed_before_gap_px": c_before_gap,
        "crossed_after_gap_px": c_after_gap,
        "mouse_stroke_cpu_ms": stroke_ms,
        "portable_paint_dir": String(sv_f1.get("version_dir", "")),
        "portable_paint_json": String(sv_f1.get("path", "")),
        "portable_expected_json": work_paint_dir.path_join("paint_expected.json"),
        "failures": fails,
    }

func _run_verify_paint_cli(expected_json_path: String, out_json: String) -> void:
    var ok := false
    var diffs: Array[String] = []
    var exp_parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(expected_json_path)) if FileAccess.file_exists(expected_json_path) else null
    var actual_doc := {}
    if typeof(exp_parsed) != TYPE_DICTIONARY:
        diffs.append("Missing/invalid expected paint JSON: " + expected_json_path)
    else:
        var exp: Dictionary = exp_parsed
        var sid := String(exp.get("sample_id", "front"))
        if current_sample_id != sid:
            select_sample(sid)
        var sess := paint_ws.get_session(sid)
        if has_active_error:
            diffs.append("Active error on load: " + active_error_msg)
        if String(sess.get("loaded_version_id", "")) != String(exp.get("version_id", "")):
            diffs.append("version_id mismatch")
        var exp_layers: Dictionary = exp.get("edited_layers", {})
        var act_layers := {}
        for lid_v: Variant in exp_layers.keys():
            var lid := String(lid_v)
            var el: Dictionary = exp_layers[lid]
            var ls := paint_ws.get_layer_state(sid, lid)
            var act_sha := LayerPaintWorkspace._sha256_bytes((ls.effective_img as Image).get_data()) if not ls.is_empty() else ""
            act_layers[lid] = {
                "painted_px": int(ls.get("painted_px", -1)),
                "masked_px": int(ls.get("masked_px", -1)),
                "effective_rgba_sha256": act_sha,
            }
            if int(ls.get("painted_px", -1)) != int(el.get("painted_px", -2)):
                diffs.append("%s painted_px mismatch" % lid)
            if int(ls.get("masked_px", -1)) != int(el.get("masked_px", -2)):
                diffs.append("%s masked_px mismatch" % lid)
            if act_sha != String(el.get("effective_rgba_sha256", "")):
                diffs.append("%s effective_rgba_sha256 mismatch" % lid)
        actual_doc = {
            "sample_id": sid,
            "loaded_version_id": String(sess.get("loaded_version_id", "")),
            "loaded_path": String(sess.get("loaded_path", "")),
            "edited_layers": act_layers,
        }
        ok = diffs.is_empty()
    var res_doc := {"passed": ok, "diffs": diffs, "actual": actual_doc}
    if not out_json.is_empty():
        DirAccess.make_dir_recursive_absolute(out_json.get_base_dir())
        var f := FileAccess.open(out_json, FileAccess.WRITE)
        f.store_string(JSON.stringify(res_doc, "  "))
        f.close()
    if ok:
        print("M1_5_06_VERIFY_PAINT_OK ", JSON.stringify(res_doc))
        get_tree().quit(0)
    else:
        push_error("M1_5_06_VERIFY_PAINT_FAILED: " + "; ".join(diffs))
        get_tree().quit(1)

func _run_m1_5_06_gui_capture(out_dir: String) -> void:
    DirAccess.make_dir_recursive_absolute(out_dir)
    var shots: Array[Dictionary] = []
    var all_ok := true
    paint_dir = out_dir.path_join("capture_paint")

    for res: Vector2i in [Vector2i(1280, 720), Vector2i(1920, 1080)]:
        DisplayServer.window_set_size(res)
        await _wait_rendered_frames(4)
        var tag := "%dx%d" % [res.x, res.y]

        pivot_ws.sessions.clear()
        paint_ws.sessions.clear()
        select_asset_type("character")
        select_sample("front")
        select_mode("static")
        select_layer("left_upper_arm")
        apply_pivot_numeric_input(Vector2i(261, 191))
        select_mode("pivot_test")
        set_pivot_test_gap_overlay_enabled(true)
        set_pivot_test_use_base(false)
        set_pivot_test_angle(-25.0)
        var gbb := Rect2i(230, 200, 30, 70)
        for rg: Dictionary in (pt_last_gap.regions as Array):
            if String(rg.category) == "possible_missing_joint_gap":
                var bb: Array = rg.bbox
                gbb = Rect2i(int(bb[0]), int(bb[1]), int(bb[2]), int(bb[3]))
                break

        # Shot 1: Paint mode on 'torso' (under left_upper_arm) with gap hint ON + real mouse stroke
        open_paint_from_gap_analysis()
        select_layer("torso")
        var samp_px := _find_opaque_pixel_for_layer("torso", true)
        _on_canvas_eyedropper_picked(samp_px)
        paint_brush_radius = 12
        paint_brush_opacity = 1.0
        _sync_canvas_paint_state()
        canvas.focus_on_rect(gbb.grow(24))
        await _wait_rendered_frames(3)
        var p_s := Vector2i(gbb.position.x + gbb.size.x / 2, gbb.position.y + 8)
        var p_m := Vector2i(gbb.position.x + gbb.size.x / 2, gbb.position.y + gbb.size.y / 2)
        var p_e := Vector2i(gbb.position.x + gbb.size.x / 2, gbb.end.y - 6)
        _sim_paint_drag_screen(canvas.image_pixel_to_screen(p_s), canvas.image_pixel_to_screen(p_m), canvas.image_pixel_to_screen(p_e))
        await _wait_rendered_frames(3)
        var lay1 := _check_visible_layout_overlaps()
        var f1 := out_dir.path_join("%s_front_paint_torso_with_hint.png" % tag)
        get_viewport().get_texture().get_image().save_png(f1)
        shots.append({"file": f1, "resolution": tag, "state": "front_paint_torso_with_hint", "layout": lay1})
        if not lay1.ok: all_ok = false

        # Shot 2: Return to Thử điểm xoay (-25°) with Before ↔ After comparison
        open_pivot_test_from_paint()
        canvas.fit_to_view()
        await _wait_rendered_frames(3)
        var lay2 := _check_visible_layout_overlaps()
        var f2 := out_dir.path_join("%s_front_after_paint_neg25.png" % tag)
        get_viewport().get_texture().get_image().save_png(f2)
        shots.append({"file": f2, "resolution": tag, "state": "front_after_paint_neg25", "layout": lay2})
        if not lay2.ok: all_ok = false

        if res.x == 1280:
            # Shot 3: Side-by-side Gốc ↔ Chỉnh in Paint mode
            select_mode("paint")
            paint_view_mode = "compare_orig"
            paint_view_option.select(1)
            _refresh_viewport(true)
            await _wait_rendered_frames(3)
            var lay3 := _check_visible_layout_overlaps()
            var f3 := out_dir.path_join("%s_front_paint_compare_orig.png" % tag)
            get_viewport().get_texture().get_image().save_png(f3)
            shots.append({"file": f3, "resolution": tag, "state": "front_paint_compare_orig", "layout": lay3})
            if not lay3.ok: all_ok = false
            paint_view_mode = "edited"
            paint_view_option.select(0)

            # Shot 4: Crossed rear_hem (+20°) after painting extension
            select_sample("crossed")
            select_mode("static")
            select_layer("rear_hem")
            apply_pivot_numeric_input(Vector2i(125, 458))
            select_mode("pivot_test")
            set_pivot_test_gap_overlay_enabled(true)
            set_pivot_test_use_base(false)
            set_pivot_test_angle(20.0)
            open_paint_from_gap_analysis()
            select_layer("rear_hem")
            paint_ws.begin_stroke("crossed", "rear_hem", "brush", Vector2i(124, 480), Color8(120, 42, 46, 255), 14, 1.0)
            paint_ws.continue_stroke("crossed", Vector2i(118, 520))
            paint_ws.end_stroke("crossed")
            open_pivot_test_from_paint()
            canvas.fit_to_view()
            await _wait_rendered_frames(3)
            var lay4 := _check_visible_layout_overlaps()
            var f4 := out_dir.path_join("%s_crossed_after_paint_pos20.png" % tag)
            get_viewport().get_texture().get_image().save_png(f4)
            shots.append({"file": f4, "resolution": tag, "state": "crossed_after_paint_pos20", "layout": lay4})
            if not lay4.ok: all_ok = false

    var doc := {"passed": all_ok, "shots": shots}
    var f := FileAccess.open(out_dir.path_join("m1_5_06_capture_report.json"), FileAccess.WRITE)
    f.store_string(JSON.stringify(doc, "  "))
    f.close()
    if all_ok:
        print("M1_5_06_STUDIO_CAPTURE_OK ", shots.size())
        get_tree().quit(0)
    else:
        push_error("M1_5_06_STUDIO_CAPTURE_FAIL")
        get_tree().quit(2)

# --- REAL GUI SCREENSHOT & LAYOUT VERIFICATION MODE (--capture) ---
func _check_visible_layout_overlaps() -> Dictionary:
    var interactive: Array[Control] = []
    _collect_visible_buttons(self, interactive)
    var overlaps: Array[String] = []
    var zero_sized: Array[String] = []
    var vp_rect := Rect2(Vector2.ZERO, size)
    var out_of_bounds: Array[String] = []

    for ctl in interactive:
        var r := ctl.get_global_rect()
        if r.size.x < 8.0 or r.size.y < 8.0:
            zero_sized.append(ctl.name)
        if r.position.x < -1.0 or r.position.y < -1.0 or r.end.x > vp_rect.end.x + 2.0 or r.end.y > vp_rect.end.y + 2.0:
            # Ignore controls scrolled inside a ScrollContainer (clipped by ScrollContainer)
            if not _inside_scroll(ctl):
                out_of_bounds.append("%s(%s)" % [ctl.name, str(r)])

    for i in range(interactive.size()):
        for j in range(i + 1, interactive.size()):
            var a := interactive[i]
            var b := interactive[j]
            if a.get_parent() != b.get_parent():
                continue
            var ra := a.get_global_rect().grow(-1.0)
            var rb := b.get_global_rect().grow(-1.0)
            if ra.intersects(rb):
                overlaps.append("%s vs %s" % [a.name, b.name])

    return {
        "controls_checked": interactive.size(),
        "sibling_overlaps": overlaps,
        "zero_sized": zero_sized,
        "out_of_bounds": out_of_bounds,
        "ok": overlaps.is_empty() and zero_sized.is_empty() and out_of_bounds.is_empty(),
    }

func _inside_scroll(node: Node) -> bool:
    var p := node.get_parent()
    while p != null:
        if p is ScrollContainer:
            return true
        p = p.get_parent()
    return false

func _collect_visible_buttons(node: Node, out: Array[Control]) -> void:
    if node is Control:
        var c := node as Control
        if not c.visible:
            return
        if c is BaseButton or c is HSlider or c is PanelContainer:
            out.append(c)
    for ch in node.get_children():
        _collect_visible_buttons(ch, out)

func _wait_rendered_frames(count: int = 3) -> void:
    for _i in range(count):
        await get_tree().process_frame

func _run_gui_capture(out_dir: String, corrupt_m1_dir: String) -> void:
    DirAccess.make_dir_recursive_absolute(out_dir)
    var shots: Array[Dictionary] = []
    var all_ok := true

    var resolutions := [Vector2i(1280, 720), Vector2i(1920, 1080)]
    for res: Vector2i in resolutions:
        DisplayServer.window_set_size(res)
        await _wait_rendered_frames(4)
        var tag := "%dx%d" % [res.x, res.y]

        # Shot 1: Front static layers (18 layers)
        select_asset_type("character")
        select_sample("front")
        select_mode("static")
        vp_compare_orig_btn.button_pressed = false
        vp_bg_btn.button_pressed = false
        canvas.fit_to_view()
        await _wait_rendered_frames(3)
        var lay1 := _check_visible_layout_overlaps()
        var p1 := out_dir.path_join("%s_front_static.png" % tag)
        get_viewport().get_texture().get_image().save_png(p1)
        shots.append({"file": p1, "resolution": tag, "state": "front_static", "layout": lay1})
        if not lay1.ok:
            all_ok = false

        # Shot 2: Front motion Cứng ↔ Mềm (full_chain frame 3)
        select_mode("motion")
        select_motion_subject("front_left_arm")
        select_motion_preset(3)
        set_motion_frame(3)
        compare_option.select(0)
        compare_option.item_selected.emit(0)
        canvas.fit_to_view()
        await _wait_rendered_frames(3)
        var lay2 := _check_visible_layout_overlaps()
        var p2 := out_dir.path_join("%s_front_motion_pair.png" % tag)
        get_viewport().get_texture().get_image().save_png(p2)
        shots.append({"file": p2, "resolution": tag, "state": "front_motion_pair", "layout": lay2})
        if not lay2.ok:
            all_ok = false

        # Shot 3: Crossed motion Cứng ↔ Mềm (rear_hem damped_sway frame 3, light bg on 1920x1080)
        select_sample("crossed")
        select_mode("motion")
        select_motion_subject("crossed_rear_hem")
        select_motion_preset(0)
        set_motion_frame(3)
        vp_bg_btn.button_pressed = (res.x == 1920)
        canvas.fit_to_view()
        await _wait_rendered_frames(3)
        var lay3 := _check_visible_layout_overlaps()
        var p3 := out_dir.path_join("%s_crossed_motion.png" % tag)
        get_viewport().get_texture().get_image().save_png(p3)
        shots.append({"file": p3, "resolution": tag, "state": "crossed_motion", "layout": lay3})
        if not lay3.ok:
            all_ok = false
        vp_bg_btn.button_pressed = false

        # Shot 4 (at 1280x720): Crossed static layers + Creature unsupported + Corrupt error banner
        if res.x == 1280:
            select_mode("static")
            canvas.fit_to_view()
            await _wait_rendered_frames(3)
            var lay4 := _check_visible_layout_overlaps()
            var p4 := out_dir.path_join("%s_crossed_static.png" % tag)
            get_viewport().get_texture().get_image().save_png(p4)
            shots.append({"file": p4, "resolution": tag, "state": "crossed_static", "layout": lay4})
            if not lay4.ok:
                all_ok = false

            select_asset_type("creature")
            await _wait_rendered_frames(3)
            var lay5 := _check_visible_layout_overlaps()
            var p5 := out_dir.path_join("%s_creature_unsupported.png" % tag)
            get_viewport().get_texture().get_image().save_png(p5)
            shots.append({"file": p5, "resolution": tag, "state": "creature_unsupported", "layout": lay5})
            if not lay5.ok:
                all_ok = false

            if not corrupt_m1_dir.is_empty():
                var saved_m1 := m1_dir
                m1_dir = corrupt_m1_dir
                select_asset_type("character")
                select_sample("front")
                select_mode("static")
                await _wait_rendered_frames(3)
                var lay6 := _check_visible_layout_overlaps()
                var p6 := out_dir.path_join("%s_corrupt_error_banner.png" % tag)
                get_viewport().get_texture().get_image().save_png(p6)
                shots.append({"file": p6, "resolution": tag, "state": "corrupt_error_banner", "layout": lay6})
                m1_dir = saved_m1
                if not lay6.ok:
                    all_ok = false

    var cap_doc := {
        "passed": all_ok,
        "m1_05_report": _evaluate_m1_05_state(),
        "m1_05_card_title": right_m105_title_label.text if right_m105_title_label != null else "",
        "m1_05_card_text": right_m105_label.text,
        "shots": shots,
    }
    var f := FileAccess.open(out_dir.path_join("capture_report.json"), FileAccess.WRITE)
    f.store_string(JSON.stringify(cap_doc, "  "))
    f.close()
    if all_ok:
        print("M1_5_01_STUDIO_CAPTURE_OK ", shots.size())
        get_tree().quit(0)
    else:
        push_error("M1_5_01_STUDIO_CAPTURE_LAYOUT_FAIL")
        get_tree().quit(2)
