extends Control

# M2-01 · Isolated real Skeleton2D + Bone2D + Polygon2D rig scene for canonical `front` in Godot 4.7.2.
# Supports:
#   1. Interactive viewer:
#        Godot --path godot res://m2_rig_front.tscn -- <bundle_dir>
#   2. Automated real-GPU export & verification across all 3 variants x 24 poses:
#        Godot --path godot --windowed --resolution 240x240 --position -3000,-3000 \
#              res://m2_rig_front.tscn -- <bundle_dir> --export-check <out_dir>
#   3. Automated UI sanity check:
#        Godot --path godot --windowed --resolution 1100x900 --position -3000,-3000 \
#              res://m2_rig_front.tscn -- <bundle_dir> --check-ui

const MINT := Color("60e5c1")
const GOLD := Color("ffc97a")
const LIGHT_BG := Color("f5f7fa")
const DARK_BG := Color("1a1e28")

var bundle_dir: String = ""
var export_out_dir: String = ""
var export_check_mode: bool = false
var ui_check_mode: bool = false

var rig_spec: Dictionary = {}
var meshes_doc: Dictionary = {}
var poses_doc: Dictionary = {}
var dims: Vector2i = Vector2i(349, 887)

var rig_vp: SubViewport = null
var skeleton_2d: Skeleton2D = null
var skinned_root: Node2D = null
var ref_poly: Polygon2D = null

var bones_by_id: Dictionary = {}
var bone_rest_local_pos: Dictionary = {}
var bone_rest_global_pos: Dictionary = {}
var bone_rest_global_xform: Dictionary = {}
var bone_spec_by_id: Dictionary = {}

var mesh_nodes: Dictionary = {}
var mesh_specs: Dictionary = {}
var current_variant: String = "B_full"
var current_pose_idx: int = 0
var dark_background: bool = true
var show_bones_overlay: bool = true
var show_mesh_overlay: bool = false
var play_cycle: bool = false
var cycle_phase: float = 0.0

# Interactive UI controls (instantiated only in viewer/UI mode to avoid orphan leaks in --export-check)
var pane: VBoxContainer = null
var variant_menu: OptionButton = null
var pose_menu: OptionButton = null
var play_btn: CheckButton = null
var show_bones_btn: CheckButton = null
var show_mesh_btn: CheckButton = null
var bg_toggle_btn: CheckButton = null
var reset_btn: Button = null
var info_label: Label = null
var sliders: Dictionary = {}

func _ready() -> void:
	var args := OS.get_cmdline_user_args()
	if args.size() < 1:
		push_error("Usage: res://m2_rig_front.tscn -- <bundle_dir> [--export-check <out_dir> | --check-ui]")
		get_tree().quit(4)
		return

	bundle_dir = args[0]
	for i in range(1, args.size()):
		if args[i] == "--export-check" and i + 1 < args.size():
			export_check_mode = true
			export_out_dir = args[i + 1]
		elif args[i] == "--check-ui":
			ui_check_mode = true

	rig_spec = JSON.parse_string(FileAccess.get_file_as_string(bundle_dir.path_join("rig_spec.json")))
	meshes_doc = JSON.parse_string(FileAccess.get_file_as_string(bundle_dir.path_join("meshes.json")))
	poses_doc = JSON.parse_string(FileAccess.get_file_as_string(bundle_dir.path_join("poses.json")))
	dims = Vector2i(int(rig_spec.canvas_px[0]), int(rig_spec.canvas_px[1]))

	_build_live_rig_viewport()

	if export_check_mode:
		call_deferred("_run_export_check")
		return

	_build_viewer_ui()
	_apply_variant(current_variant)
	_apply_pose_dict(poses_doc.poses[0])

	if ui_check_mode:
		call_deferred("_run_ui_check")

func _build_live_rig_viewport() -> void:
	rig_vp = SubViewport.new()
	rig_vp.name = "RigViewport"
	rig_vp.size = dims
	rig_vp.transparent_bg = true
	rig_vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	rig_vp.canvas_item_default_texture_filter = Viewport.DEFAULT_CANVAS_ITEM_TEXTURE_FILTER_NEAREST
	add_child(rig_vp)

	# 1. Real Skeleton2D + 22 Bone2D hierarchy
	skeleton_2d = Skeleton2D.new()
	skeleton_2d.name = "Skeleton2D"
	rig_vp.add_child(skeleton_2d)

	for b: Dictionary in rig_spec.bones:
		var bid := String(b.id)
		bone_spec_by_id[bid] = b
		var bone := Bone2D.new()
		bone.name = bid
		var lp := Vector2(float(b.rest_local_position[0]), float(b.rest_local_position[1]))
		bone.position = lp
		bone.rotation = float(b.rest_local_rotation_rad)
		bone.rest = bone.transform
		bone.set_autocalculate_length_and_angle(false)
		bone.set_length(float(b.bone_length_px))
		bone.set_bone_angle(float(b.bone_angle_rad))
		if b.parent == null:
			skeleton_2d.add_child(bone)
		else:
			var parent_bone: Bone2D = bones_by_id[String(b.parent)]
			parent_bone.add_child(bone)
		bones_by_id[bid] = bone
		bone_rest_local_pos[bid] = lp
		var gp := Vector2(float(b.rest_global_position[0]), float(b.rest_global_position[1]))
		bone_rest_global_pos[bid] = gp
		bone_rest_global_xform[bid] = Transform2D(0.0, gp)

	# 2. Sibling Node2D for skeleton-weighted Polygon2D meshes (strictly NOT under Bone2D -> 0 double transform!)
	skinned_root = Node2D.new()
	skinned_root.name = "SkinnedMeshes"
	rig_vp.add_child(skinned_root)

	# 3. Single-quad reference Polygon2D for reassembled.png (hidden except when capturing reference render)
	var reas_im := Image.load_from_file(bundle_dir.path_join("reassembled.png"))
	reas_im.convert(Image.FORMAT_RGBA8)
	ref_poly = Polygon2D.new()
	ref_poly.name = "RestReferenceReassembled"
	ref_poly.visible = false
	ref_poly.z_as_relative = false
	ref_poly.z_index = 200
	ref_poly.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	ref_poly.texture = ImageTexture.create_from_image(reas_im)
	ref_poly.polygon = PackedVector2Array([Vector2(0, 0), Vector2(dims.x, 0), Vector2(dims.x, dims.y), Vector2(0, dims.y)])
	ref_poly.uv = ref_poly.polygon
	ref_poly.polygons = [PackedInt32Array([0, 1, 2]), PackedInt32Array([0, 2, 3])]
	rig_vp.add_child(ref_poly)

	# 4. Instantiate all 19 named layers + residual + owner-bound recovery patches
	var mdict: Dictionary = meshes_doc.meshes
	for mid_v in mdict.keys():
		var mid := String(mid_v)
		var ms: Dictionary = mdict[mid]
		mesh_specs[mid] = ms
		var im := Image.load_from_file(bundle_dir.path_join(String(ms.texture)))
		im.convert(Image.FORMAT_RGBA8)
		var poly := Polygon2D.new()
		poly.name = "Poly_" + mid
		poly.z_as_relative = false
		poly.z_index = int(ms.z_index)
		poly.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
		poly.texture = ImageTexture.create_from_image(im)

		var v_local := PackedVector2Array()
		var uv_arr := PackedVector2Array()
		var vl: Array = ms.vertices_local
		var ul: Array = ms.uv_px
		v_local.resize(vl.size())
		uv_arr.resize(ul.size())
		for i in range(vl.size()):
			v_local[i] = Vector2(float(vl[i][0]), float(vl[i][1]))
			uv_arr[i] = Vector2(float(ul[i][0]), float(ul[i][1]))
		poly.polygon = v_local
		poly.uv = uv_arr

		var polys_arr: Array = []
		for t in ms.triangles:
			polys_arr.append(PackedInt32Array([int(t[0]), int(t[1]), int(t[2])]))
		poly.polygons = polys_arr

		if bool(ms.skeleton_bound):
			skinned_root.add_child(poly)
			poly.skeleton = poly.get_path_to(skeleton_2d)
			poly.clear_bones()
			var bw: Dictionary = ms.bone_weights
			for b_key_v in bw.keys():
				var b_key := String(b_key_v)
				var b_path := String(bone_spec_by_id[b_key].skeleton_node_path)
				var w_raw: Array = bw[b_key]
				var w_pf := PackedFloat32Array()
				w_pf.resize(w_raw.size())
				for wi in range(w_raw.size()):
					w_pf[wi] = float(w_raw[wi])
				poly.add_bone(NodePath(b_path), w_pf)
		else:
			# Rigid bone attachment: child of owner Bone2D with EMPTY skeleton path -> 0 double transform!
			var owner_bone: Bone2D = bones_by_id[String(ms.attach_bone)]
			poly.skeleton = NodePath("")
			owner_bone.add_child(poly)

		mesh_nodes[mid] = poly

func _apply_variant(vid: String) -> void:
	current_variant = vid
	for mid_v in mesh_nodes.keys():
		var mid := String(mid_v)
		var poly: Polygon2D = mesh_nodes[mid]
		var allowed: Array = mesh_specs[mid].variants
		poly.visible = allowed.has(vid)

func _reset_all_bones() -> void:
	for bid_v in bones_by_id.keys():
		var bid := String(bid_v)
		var bone: Bone2D = bones_by_id[bid]
		bone.position = bone_rest_local_pos[bid]
		bone.rotation_degrees = 0.0

func _apply_pose_dict(pose: Dictionary) -> void:
	_reset_all_bones()
	var rots: Dictionary = pose.get("bone_rot_deg", {})
	for bid_v in rots.keys():
		var bid := String(bid_v)
		if bones_by_id.has(bid):
			var bone: Bone2D = bones_by_id[bid]
			bone.rotation_degrees = float(rots[bid])
	var offs: Dictionary = pose.get("bone_offset_px", {})
	for bid_v in offs.keys():
		var bid := String(bid_v)
		if bones_by_id.has(bid):
			var bone: Bone2D = bones_by_id[bid]
			var d: Array = offs[bid]
			bone.position = bone_rest_local_pos[bid] + Vector2(float(d[0]), float(d[1]))
	queue_redraw()

func _evaluate_live_mesh_and_bones(pose: Dictionary) -> Dictionary:
	# Compute live world bone skinning matrices from actual Bone2D.global_transform
	var bone_delta: Dictionary = {}
	var bones_trace: Dictionary = {}
	for bid_v in bones_by_id.keys():
		var bid := String(bid_v)
		var b: Bone2D = bones_by_id[bid]
		var gxf := b.global_transform
		var rxf: Transform2D = bone_rest_global_xform[bid]
		bone_delta[bid] = gxf * rxf.affine_inverse()
		bones_trace[bid] = {
			"local_pos": [snappedf(b.position.x, 0.001), snappedf(b.position.y, 0.001)],
			"local_rot_deg": snappedf(b.rotation_degrees, 0.001),
			"global_pos": [snappedf(b.global_position.x, 0.001), snappedf(b.global_position.y, 0.001)],
			"global_rot_deg": snappedf(b.global_rotation_degrees, 0.001),
		}

	# Check child follows parent
	var child_ok := true
	var follow_children: Array = pose.get("expect_follow_children", [])
	for cid_v in follow_children:
		var cid := String(cid_v)
		var cb: Bone2D = bones_by_id[cid]
		var moved_pos := cb.global_position.distance_to(bone_rest_global_pos[cid])
		var moved_rot := absf(cb.global_rotation_degrees)
		if moved_pos < 0.25 and moved_rot < 0.25:
			child_ok = false

	# Check opposite/unrelated bones stay still
	var still_ok := true
	var still_bones: Array = pose.get("expect_still_bones", [])
	for sid_v in still_bones:
		var sid := String(sid_v)
		var sb: Bone2D = bones_by_id[sid]
		if sb.global_position.distance_to(bone_rest_global_pos[sid]) > 0.005 or absf(sb.global_rotation_degrees) > 0.005:
			still_ok = false

	# Evaluate every visible mesh's deformed vertices, triangle orientation, weight sums, double transforms
	var tot_flip := 0
	var tot_deg := 0
	var tot_unb := 0
	var tot_dbl := 0
	var min_area_r := 1e9
	var max_area_r := -1e9

	for mid_v in mesh_nodes.keys():
		var mid := String(mid_v)
		var poly: Polygon2D = mesh_nodes[mid]
		if not poly.visible:
			continue
		var ms: Dictionary = mesh_specs[mid]
		var is_child_bone := poly.get_parent() is Bone2D
		var has_skel := poly.skeleton != NodePath("")
		if is_child_bone and has_skel:
			tot_dbl += 1

		var rest_uv: Array = ms.uv_px
		var n_v := rest_uv.size()
		if n_v == 0:
			continue
		var def_v := PackedVector2Array()
		def_v.resize(n_v)
		var bw: Dictionary = ms.bone_weights

		if bool(ms.skeleton_bound):
			var bkeys: Array = bw.keys()
			for i in range(n_v):
				var rp := Vector2(float(rest_uv[i][0]), float(rest_uv[i][1]))
				var acc := Vector2.ZERO
				var wsum := 0.0
				for bk_v in bkeys:
					var bk := String(bk_v)
					var w_val := float(bw[bk][i])
					if w_val > 0.0:
						var dm: Transform2D = bone_delta[bk]
						acc += (dm * rp) * w_val
						wsum += w_val
				if wsum <= 1e-4 or absf(wsum - 1.0) > 1e-3:
					tot_unb += 1
				def_v[i] = acc
		else:
			var owner_b: Bone2D = bones_by_id[String(ms.attach_bone)]
			var gxf := owner_b.global_transform
			var vl: Array = ms.vertices_local
			for i in range(n_v):
				def_v[i] = gxf * Vector2(float(vl[i][0]), float(vl[i][1]))

		for t in ms.triangles:
			var i0 := int(t[0])
			var i1 := int(t[1])
			var i2 := int(t[2])
			var ra := Vector2(float(rest_uv[i0][0]), float(rest_uv[i0][1]))
			var rb := Vector2(float(rest_uv[i1][0]), float(rest_uv[i1][1]))
			var rc := Vector2(float(rest_uv[i2][0]), float(rest_uv[i2][1]))
			var r_area := 0.5 * ((rb.x - ra.x) * (rc.y - ra.y) - (rb.y - ra.y) * (rc.x - ra.x))
			var a := def_v[i0]
			var b := def_v[i1]
			var c := def_v[i2]
			var area := 0.5 * ((b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x))
			if area < -1e-6:
				tot_flip += 1
			elif absf(area) <= 1e-6:
				tot_deg += 1
			var ratio := area / maxf(r_area, 1e-9)
			if ratio < min_area_r:
				min_area_r = ratio
			if ratio > max_area_r:
				max_area_r = ratio

	return {
		"child_follows_parent_ok": child_ok,
		"opposite_side_still_ok": still_ok,
		"mesh_totals": {
			"flipped_triangles": tot_flip,
			"degenerate_triangles": tot_deg,
			"unbound_vertices": tot_unb,
			"double_transform_meshes": tot_dbl,
			"min_area_ratio": snappedf(min_area_r, 0.0001),
			"max_area_ratio": snappedf(max_area_r, 0.0001),
		},
		"bones": bones_trace,
	}

func _run_export_check() -> void:
	if DisplayServer.get_name() == "headless":
		push_error("M2-01 --export-check requires real GPU SubViewport rendering (run without --headless).")
		get_tree().quit(2)
		return

	DirAccess.make_dir_recursive_absolute(export_out_dir)

	# 1. Capture single-quad SubViewport reference render of reassembled.png
	for mid_v in mesh_nodes.keys():
		(mesh_nodes[String(mid_v)] as Polygon2D).visible = false
	ref_poly.visible = true
	await get_tree().process_frame
	await get_tree().process_frame
	await RenderingServer.frame_post_draw
	var ref_im := rig_vp.get_texture().get_image()
	ref_im.convert(Image.FORMAT_RGBA8)
	ref_im.save_png(export_out_dir.path_join("rest_ref_reassembled.png"))
	ref_poly.visible = false

	# 2. Run ALL 3 fixed variants x ALL 24 live poses
	var total_saved := 0
	var variants: Array = meshes_doc.variants
	var poses: Array = poses_doc.poses

	for vid_v in variants:
		var vid := String(vid_v)
		var vdir := export_out_dir.path_join(vid)
		DirAccess.make_dir_recursive_absolute(vdir)
		_apply_variant(vid)

		var trace_poses: Dictionary = {}
		var errors: Array = []
		var max_return_drift := 0.0

		for p_v in poses:
			var pose: Dictionary = p_v
			var pid := String(pose.id)
			_apply_pose_dict(pose)
			await get_tree().process_frame
			await get_tree().process_frame
			await RenderingServer.frame_post_draw

			var im := rig_vp.get_texture().get_image()
			im.convert(Image.FORMAT_RGBA8)
			var save_err := im.save_png(vdir.path_join(pid + ".png"))
			if save_err != OK:
				errors.append("save_failed:" + vid + ":" + pid)
			total_saved += 1

			var res := _evaluate_live_mesh_and_bones(pose)
			trace_poses[pid] = res
			if not bool(res.child_follows_parent_ok):
				errors.append("child_did_not_follow:" + vid + ":" + pid)
			if not bool(res.opposite_side_still_ok):
				errors.append("opposite_moved:" + vid + ":" + pid)
			if int(res.mesh_totals.double_transform_meshes) > 0:
				errors.append("double_transform:" + vid + ":" + pid)
			if int(res.mesh_totals.unbound_vertices) > 0:
				errors.append("unbound_vertices:" + vid + ":" + pid)
			if pid == "rest_0_after_cycle":
				for bid_v in bones_by_id.keys():
					var bid := String(bid_v)
					var d := (bones_by_id[bid] as Bone2D).global_position.distance_to(bone_rest_global_pos[bid])
					if d > max_return_drift:
						max_return_drift = d

		var trace_doc := {
			"schema_version": String(rig_spec.schema_version),
			"variant_id": vid,
			"display": DisplayServer.get_name(),
			"renderer": RenderingServer.get_video_adapter_name(),
			"pose_count": poses.size(),
			"max_return_to_rest_bone_drift_px": snappedf(max_return_drift, 0.0001),
			"all_ok": errors.is_empty(),
			"errors": errors,
			"poses": trace_poses,
		}
		var f := FileAccess.open(export_out_dir.path_join("godot_rig_trace_" + vid + ".json"), FileAccess.WRITE)
		f.store_string(JSON.stringify(trace_doc, "  "))
		f.close()
		if not errors.is_empty():
			push_error("Variant %s had errors: %s" % [vid, str(errors)])
			get_tree().quit(3)
			return

	print("M2_01_RIG_OK ", total_saved)
	get_tree().quit(0)

# ---------------------------------------------------------------------------
# Interactive Viewer UI
# ---------------------------------------------------------------------------

func _label_for(txt: String, col: Color, sz: int) -> Label:
	var lb := Label.new()
	lb.text = txt
	lb.add_theme_color_override("font_color", col)
	lb.add_theme_font_size_override("font_size", sz)
	pane.add_child(lb)
	return lb

func _build_viewer_ui() -> void:
	pane = VBoxContainer.new()
	variant_menu = OptionButton.new()
	pose_menu = OptionButton.new()
	play_btn = CheckButton.new()
	show_bones_btn = CheckButton.new()
	show_mesh_btn = CheckButton.new()
	bg_toggle_btn = CheckButton.new()
	reset_btn = Button.new()
	info_label = Label.new()
	RenderingServer.set_default_clear_color(Color("101620"))
	add_child(pane)
	pane.position = Vector2(20, 20)
	pane.custom_minimum_size.x = 290
	pane.add_theme_constant_override("separation", 8)

	_label_for("M2-01 · SKELETON2D FRONT", MINT, 19)
	_label_for("Biến thể cấu hình cố định:", Color("c9d7e8"), 13)
	for v_v in meshes_doc.variants:
		variant_menu.add_item(String(v_v))
	variant_menu.select(1) # B_full
	variant_menu.item_selected.connect(func(i: int):
		_apply_variant(String(meshes_doc.variants[i]))
		_refresh_info()
	)
	pane.add_child(variant_menu)

	_label_for("Tư thế kiểm thử (24 pose):", Color("c9d7e8"), 13)
	for p_v in poses_doc.poses:
		pose_menu.add_item(String(p_v.label_vi))
	pose_menu.item_selected.connect(func(i: int):
		play_cycle = false
		play_btn.button_pressed = false
		current_pose_idx = i
		_apply_pose_dict(poses_doc.poses[i])
		_sync_sliders_from_bones()
		_refresh_info()
	)
	pane.add_child(pose_menu)

	play_btn.text = "Chạy thử chu kỳ hai tay + tà"
	play_btn.toggled.connect(func(on: bool): play_cycle = on)
	pane.add_child(play_btn)

	var slider_defs := [
		["left_upper_arm", "Vai trái (°)", -35.0, 35.0],
		["left_forearm", "Khuỷu trái (°)", -40.0, 40.0],
		["right_upper_arm", "Vai phải (°)", -35.0, 35.0],
		["right_forearm", "Khuỷu phải (°)", -40.0, 40.0],
		["left_thigh", "Đùi trái (°)", -25.0, 25.0],
		["rear_hem", "Tà sau (°)", -18.0, 18.0],
	]
	for sd in slider_defs:
		var bid := String(sd[0])
		_label_for(String(sd[1]), Color("b8c6d8"), 12)
		var sl := HSlider.new()
		sl.min_value = float(sd[2])
		sl.max_value = float(sd[3])
		sl.step = 1.0
		sl.value = 0.0
		sl.value_changed.connect(func(val: float):
			play_cycle = false
			play_btn.button_pressed = false
			(bones_by_id[bid] as Bone2D).rotation_degrees = val
			_refresh_info()
			queue_redraw()
		)
		pane.add_child(sl)
		sliders[bid] = sl

	show_bones_btn.text = "Hiện cây xương Skeleton2D"
	show_bones_btn.button_pressed = true
	show_bones_btn.toggled.connect(func(on: bool):
		show_bones_overlay = on
		queue_redraw()
	)
	pane.add_child(show_bones_btn)

	show_mesh_btn.text = "Hiện lưới tam giác Polygon2D"
	show_mesh_btn.button_pressed = false
	show_mesh_btn.toggled.connect(func(on: bool):
		show_mesh_overlay = on
		queue_redraw()
	)
	pane.add_child(show_mesh_btn)

	bg_toggle_btn.text = "Nền tối (#1A1E28) / Nền sáng"
	bg_toggle_btn.button_pressed = true
	bg_toggle_btn.toggled.connect(func(on: bool):
		dark_background = on
		queue_redraw()
	)
	pane.add_child(bg_toggle_btn)

	reset_btn.text = "Trở về tư thế nghỉ 0°"
	reset_btn.pressed.connect(func():
		play_cycle = false
		play_btn.button_pressed = false
		pose_menu.select(0)
		_reset_all_bones()
		_sync_sliders_from_bones()
		_refresh_info()
		queue_redraw()
	)
	pane.add_child(reset_btn)

	info_label.add_theme_color_override("font_color", Color("e6eef8"))
	info_label.add_theme_font_size_override("font_size", 13)
	pane.add_child(info_label)
	_refresh_info()

func _sync_sliders_from_bones() -> void:
	for bid_v in sliders.keys():
		var bid := String(bid_v)
		(sliders[bid] as HSlider).set_value_no_signal((bones_by_id[bid] as Bone2D).rotation_degrees)

func _refresh_info() -> void:
	var st := _evaluate_live_mesh_and_bones({"expect_follow_children": [], "expect_still_bones": []})
	var mt: Dictionary = st.mesh_totals
	info_label.text = "Biến thể: %s\n22 Bone2D · Lật: %d · Suy biến: %d\nMất trọng số: %d · Biến đổi kép: %d" % [
		current_variant,
		int(mt.flipped_triangles),
		int(mt.degenerate_triangles),
		int(mt.unbound_vertices),
		int(mt.double_transform_meshes),
	]

func _process(delta: float) -> void:
	if not export_check_mode and play_cycle:
		cycle_phase = fmod(cycle_phase + minf(delta, 0.05) * 1.6, TAU)
		var s := sin(cycle_phase)
		(bones_by_id["left_upper_arm"] as Bone2D).rotation_degrees = -20.0 * s
		(bones_by_id["left_forearm"] as Bone2D).rotation_degrees = -16.0 * s
		(bones_by_id["right_upper_arm"] as Bone2D).rotation_degrees = 20.0 * s
		(bones_by_id["right_forearm"] as Bone2D).rotation_degrees = 16.0 * s
		(bones_by_id["rear_hem"] as Bone2D).rotation_degrees = -10.0 * s
		_sync_sliders_from_bones()
		_refresh_info()
		queue_redraw()

func _draw() -> void:
	if export_check_mode or rig_vp == null:
		return
	var panel_x := 332.0
	var avail_w := maxf(size.x - panel_x - 24.0, 260.0)
	var avail_h := maxf(size.y - 48.0, 260.0)
	var sc := minf(avail_w / float(dims.x), avail_h / float(dims.y))
	var draw_sz := Vector2(dims) * sc
	var origin := Vector2(panel_x + (avail_w - draw_sz.x) * 0.5, 24.0 + (avail_h - draw_sz.y) * 0.5)
	draw_rect(Rect2(origin - Vector2(8, 8), draw_sz + Vector2(16, 16)), DARK_BG if dark_background else LIGHT_BG)
	draw_texture_rect(rig_vp.get_texture(), Rect2(origin, draw_sz), false)

	if show_mesh_overlay:
		var bone_delta: Dictionary = {}
		for bid_v in bones_by_id.keys():
			var bid := String(bid_v)
			var b: Bone2D = bones_by_id[bid]
			bone_delta[bid] = b.global_transform * (bone_rest_global_xform[bid] as Transform2D).affine_inverse()
		for mid_v in mesh_nodes.keys():
			var mid := String(mid_v)
			var poly: Polygon2D = mesh_nodes[mid]
			if not poly.visible or bool(mesh_specs[mid].is_patch):
				continue
			var ms: Dictionary = mesh_specs[mid]
			var uv_l: Array = ms.uv_px
			var n_v := uv_l.size()
			var pts := PackedVector2Array()
			pts.resize(n_v)
			if bool(ms.skeleton_bound):
				var bw: Dictionary = ms.bone_weights
				var bkeys: Array = bw.keys()
				for i in range(n_v):
					var rp := Vector2(float(uv_l[i][0]), float(uv_l[i][1]))
					var acc := Vector2.ZERO
					for bk_v in bkeys:
						var bk := String(bk_v)
						var wv := float(bw[bk][i])
						if wv > 0.0:
							acc += ((bone_delta[bk] as Transform2D) * rp) * wv
					pts[i] = origin + acc * sc
			else:
				var gxf := (bones_by_id[String(ms.attach_bone)] as Bone2D).global_transform
				var vl: Array = ms.vertices_local
				for i in range(n_v):
					pts[i] = origin + (gxf * Vector2(float(vl[i][0]), float(vl[i][1]))) * sc
			var mcol := Color(0.25, 0.9, 0.72, 0.55) if bool(ms.skeleton_bound) else Color(0.95, 0.72, 0.28, 0.55)
			for t in ms.triangles:
				var a := pts[int(t[0])]
				var b_p := pts[int(t[1])]
				var c := pts[int(t[2])]
				draw_line(a, b_p, mcol, 1.0)
				draw_line(b_p, c, mcol, 1.0)
				draw_line(c, a, mcol, 1.0)

	if show_bones_overlay:
		for b_v in rig_spec.bones:
			var b: Dictionary = b_v
			var bid := String(b.id)
			var bone: Bone2D = bones_by_id[bid]
			var p0 := origin + bone.global_position * sc
			var tail_local := Vector2(cos(float(b.bone_angle_rad)), sin(float(b.bone_angle_rad))) * float(b.bone_length_px)
			var p1 := origin + (bone.global_transform * tail_local) * sc
			var col := Color("f0554b") if String(b.body_side) == "left" else (Color("4ba5f5") if String(b.body_side) == "right" else GOLD)
			draw_line(p0, p1, col, 2.5)
			draw_circle(p0, 4.5, MINT if String(b.visibility_status) == "observed" else GOLD)

func _run_ui_check() -> void:
	for vi in range(variant_menu.item_count):
		variant_menu.select(vi)
		variant_menu.item_selected.emit(vi)
		await get_tree().process_frame
	for pi in [0, 3, 7, 15, 20, 22, 23]:
		pose_menu.select(pi)
		pose_menu.item_selected.emit(pi)
		await get_tree().process_frame
	bg_toggle_btn.button_pressed = not bg_toggle_btn.button_pressed
	show_mesh_btn.button_pressed = true
	await get_tree().process_frame
	reset_btn.pressed.emit()
	await get_tree().process_frame
	for bid_v in bones_by_id.keys():
		var bid := String(bid_v)
		if (bones_by_id[bid] as Bone2D).global_position.distance_to(bone_rest_global_pos[bid]) > 0.01:
			push_error("UI reset failed on bone " + bid)
			get_tree().quit(5)
			return
	print("M2_01_UI_OK")
	get_tree().quit(0)
