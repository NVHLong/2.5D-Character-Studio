extends Control

# M2-03B · Universal Part Reconstruction & Multi-Region Boot Verification Scene (Godot 4.7.2).
# Keeps 680x935 expanded SubViewport (offset=(158, 24), 1:1) & 808x1063 reference check.
# Key capabilities:
#   - Toggleable M2-03B real-surface patches (under hem_front for thighs; inside boots for shins).
#   - Multi-region weighted boot meshes (cuff follows shin, sole stays rigid on ground) +
#     negative rigid-boot toggle proving rigid-boot lock fails cuff tracking (> 2 px).
#   - Real deformed-mesh vertex probes (NEVER bone origins!) for heel, toe, sole, boot cuff, and shin cuff ref.
#   - Modes:
#       --run-g4-suite <out_dir>
#       --run-fix1-regression <out_dir>
#       --verify-ref-margin <out_dir>
#       --check-ui

const MINT := Color("60e5c1")
const GOLD := Color("ffc97a")
const RED_BOX := Color("eb4b4b")
const LIGHT_BG := Color("f5f7fa")
const DARK_BG := Color("1a1e28")

var bundle_dir: String = ""
var mode: String = "viewer"
var out_dir: String = ""

var rig_spec: Dictionary = {}
var vp_spec: Dictionary = {}
var meshes_doc: Dictionary = {}
var anim_doc: Dictionary = {}
var g4_spec: Dictionary = {}

var canon_dims: Vector2i = Vector2i(349, 887)
var exp_dims: Vector2i = Vector2i(680, 935)
var rig_offset: Vector2 = Vector2(158, 24)
var ref_extra_margin: int = 64

var rig_vp: SubViewport = null
var rig_origin: Node2D = null
var skeleton_2d: Skeleton2D = null
var skinned_root: Node2D = null
var anim_player: AnimationPlayer = null
var ref_poly: Polygon2D = null

var bones_by_id: Dictionary = {}
var bone_rest_local_pos: Dictionary = {}
var bone_rest_global_pos: Dictionary = {}
var bone_rest_global_xform: Dictionary = {}
var bone_spec_by_id: Dictionary = {}

var mesh_nodes: Dictionary = {}
var mesh_specs: Dictionary = {}
var default_thigh_tex: Dictionary = {}
var optional_fringe_tex: Dictionary = {}
var m203b_patch_ids_B: Array = [
	"patch_left_thigh_under_hem",
	"patch_right_thigh_under_hem",
	"patch_left_shin_in_boot",
	"patch_right_shin_in_boot",
]
var m203b_patch_ids_C: Array = [
	"patch_left_thigh_under_hem_C",
	"patch_right_thigh_under_hem_C",
	"patch_left_shin_in_boot",
	"patch_right_shin_in_boot",
]
var m203b_repair_mode: String = "B" # "A" (off) | "B" (intra_layer) | "C" (shape_prior)

var current_variant: String = "B_axilla_C_rear_hem"
var current_clip: String = "idle"
var m203b_repairs_enabled: bool = true
var rigid_boot_override: bool = false
var fringe_filter_enabled: bool = false
var dark_background: bool = true
var show_bones_overlay: bool = true
var show_crop_box: bool = true
var is_playing: bool = false
var library_reloaded_ok: bool = false

# UI controls (allocated ONLY in viewer / check_ui -> zero orphan leaks in batch modes!)
var pane: VBoxContainer = null
var clip_menu: OptionButton = null
var repairs_btn: CheckButton = null
var hide_hem_btn: CheckButton = null
var hide_boots_btn: CheckButton = null
var bg_toggle_btn: CheckButton = null
var reset_btn: Button = null
var info_label: Label = null

func _ready() -> void:
	var args := OS.get_cmdline_user_args()
	if args.size() < 1:
		push_error("Usage: res://m2_03b_universal_front.tscn -- <bundle_dir> [--run-g4-suite <out> | --run-fix1-regression <out> | --verify-ref-margin <out> | --check-ui]")
		get_tree().quit(4)
		return

	bundle_dir = args[0]
	for i in range(1, args.size()):
		if args[i] == "--run-g4-suite" and i + 1 < args.size():
			mode = "run_g4_suite"
			out_dir = args[i + 1]
		elif args[i] == "--run-fix1-regression" and i + 1 < args.size():
			mode = "run_fix1_regression"
			out_dir = args[i + 1]
		elif args[i] == "--verify-ref-margin" and i + 1 < args.size():
			mode = "verify_ref_margin"
			out_dir = args[i + 1]
		elif args[i] == "--check-ui":
			mode = "check_ui"

	rig_spec = JSON.parse_string(FileAccess.get_file_as_string(bundle_dir.path_join("rig_spec.json")))
	vp_spec = rig_spec.viewport_spec
	meshes_doc = JSON.parse_string(FileAccess.get_file_as_string(bundle_dir.path_join("meshes.json")))
	anim_doc = JSON.parse_string(FileAccess.get_file_as_string(bundle_dir.path_join("anim_clips.json")))
	g4_spec = JSON.parse_string(FileAccess.get_file_as_string(bundle_dir.path_join("g4_boot_and_hem_spec.json")))

	canon_dims = Vector2i(int(vp_spec.canonical_canvas_px[0]), int(vp_spec.canonical_canvas_px[1]))
	exp_dims = Vector2i(int(vp_spec.expanded_canvas_px[0]), int(vp_spec.expanded_canvas_px[1]))
	rig_offset = Vector2(float(vp_spec.rig_origin_offset_px[0]), float(vp_spec.rig_origin_offset_px[1]))
	ref_extra_margin = int(vp_spec.get("reference_extra_margin_px", 64))

	if mode == "verify_ref_margin":
		var ref_dims := Vector2i(exp_dims.x + 2 * ref_extra_margin, exp_dims.y + 2 * ref_extra_margin)
		_build_rig_and_anim_player(ref_dims, rig_offset + Vector2(ref_extra_margin, ref_extra_margin))
		call_deferred("_run_verify_ref_margin", ref_dims)
		return

	_build_rig_and_anim_player(exp_dims, rig_offset)

	if mode == "run_g4_suite":
		call_deferred("_run_g4_suite")
		return
	if mode == "run_fix1_regression":
		call_deferred("_run_fix1_regression")
		return

	_build_viewer_ui()
	_apply_variant(current_variant)
	_manual_reset()

	if mode == "check_ui":
		call_deferred("_run_ui_check")

func _build_animation_from_spec(cspec: Dictionary) -> Animation:
	var anim := Animation.new()
	anim.length = float(cspec.duration_sec)
	anim.loop_mode = Animation.LOOP_LINEAR if String(cspec.loop_mode) == "LOOP_LINEAR" else Animation.LOOP_NONE
	for tr_v in cspec.tracks:
		var tr: Dictionary = tr_v
		var tidx := anim.add_track(Animation.TYPE_VALUE)
		anim.track_set_path(tidx, NodePath(String(tr.node_path)))
		anim.value_track_set_update_mode(tidx, Animation.UPDATE_CONTINUOUS)
		anim.track_set_interpolation_type(tidx, Animation.INTERPOLATION_LINEAR)
		anim.track_set_interpolation_loop_wrap(tidx, true)
		var times: Array = tr.times
		var vals: Array = tr.values
		var is_pos := String(tr.property) == "position"
		for i in range(times.size()):
			var t_val := float(times[i])
			if is_pos:
				var p: Array = vals[i]
				anim.track_insert_key(tidx, t_val, Vector2(float(p[0]), float(p[1])))
			else:
				anim.track_insert_key(tidx, t_val, float(vals[i]))
	return anim

func _build_and_reload_animation_library() -> AnimationLibrary:
	var lib := AnimationLibrary.new()
	var clips_d: Dictionary = anim_doc.clips
	for cname_v in anim_doc.clip_order:
		var cname := String(cname_v)
		lib.add_animation(StringName(cname), _build_animation_from_spec(clips_d[cname]))

	var lib_path := bundle_dir.path_join(String(anim_doc.library_resource))
	var save_err := ResourceSaver.save(lib, lib_path)
	if save_err != OK:
		push_error("Failed to save AnimationLibrary .tres: " + str(save_err))
		library_reloaded_ok = false
		return lib

	var reloaded = ResourceLoader.load(lib_path, "", ResourceLoader.CACHE_MODE_IGNORE)
	if reloaded is AnimationLibrary:
		var rlib: AnimationLibrary = reloaded
		var all_present := true
		for cname_v in anim_doc.clip_order:
			if not rlib.has_animation(StringName(String(cname_v))):
				all_present = false
		library_reloaded_ok = all_present
		return rlib
	library_reloaded_ok = false
	return lib

func _bind_poly_weights(poly: Polygon2D, bw: Dictionary) -> void:
	poly.clear_bones()
	for b_key_v in bw.keys():
		var b_key := String(b_key_v)
		var b_path := String(bone_spec_by_id[b_key].skeleton_node_path)
		var w_raw: Array = bw[b_key]
		var w_pf := PackedFloat32Array()
		w_pf.resize(w_raw.size())
		for wi in range(w_raw.size()):
			w_pf[wi] = float(w_raw[wi])
		poly.add_bone(NodePath(b_path), w_pf)

func _build_rig_and_anim_player(vp_dims: Vector2i, origin_offset: Vector2) -> void:
	rig_vp = SubViewport.new()
	rig_vp.name = "RigViewport"
	rig_vp.size = vp_dims
	rig_vp.transparent_bg = true
	rig_vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	rig_vp.canvas_item_default_texture_filter = Viewport.DEFAULT_CANVAS_ITEM_TEXTURE_FILTER_NEAREST
	add_child(rig_vp)

	rig_origin = Node2D.new()
	rig_origin.name = "RigOrigin"
	rig_origin.position = origin_offset
	rig_origin.scale = Vector2.ONE
	rig_vp.add_child(rig_origin)

	skeleton_2d = Skeleton2D.new()
	skeleton_2d.name = "Skeleton2D"
	rig_origin.add_child(skeleton_2d)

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
			(bones_by_id[String(b.parent)] as Bone2D).add_child(bone)
		bones_by_id[bid] = bone
		bone_rest_local_pos[bid] = lp
		var gp := Vector2(float(b.rest_global_position[0]), float(b.rest_global_position[1]))
		bone_rest_global_pos[bid] = gp
		bone_rest_global_xform[bid] = Transform2D(0.0, gp)

	skinned_root = Node2D.new()
	skinned_root.name = "SkinnedMeshes"
	rig_origin.add_child(skinned_root)

	var reas_p := bundle_dir.path_join("reassembled.png")
	if FileAccess.file_exists(reas_p):
		var rim := Image.load_from_file(reas_p)
		rim.convert(Image.FORMAT_RGBA8)
		var rtex := ImageTexture.create_from_image(rim)
		ref_poly = Polygon2D.new()
		ref_poly.name = "RefReassembled"
		ref_poly.texture = rtex
		ref_poly.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
		var rw := float(canon_dims.x)
		var rh := float(canon_dims.y)
		var pts := PackedVector2Array([Vector2(0, 0), Vector2(rw, 0), Vector2(rw, rh), Vector2(0, rh)])
		ref_poly.polygon = pts
		ref_poly.uv = pts
		ref_poly.visible = false
		rig_origin.add_child(ref_poly)

	var mdict: Dictionary = meshes_doc.meshes
	for mid_v in mdict.keys():
		var mid := String(mid_v)
		var ms: Dictionary = mdict[mid]
		mesh_specs[mid] = ms
		var im := Image.load_from_file(bundle_dir.path_join(String(ms.texture)))
		im.convert(Image.FORMAT_RGBA8)
		var tex := ImageTexture.create_from_image(im)
		var poly := Polygon2D.new()
		poly.name = "Poly_" + mid
		poly.z_as_relative = false
		poly.z_index = int(ms.z_index)
		poly.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
		poly.texture = tex

		if mid == "left_thigh" or mid == "right_thigh":
			default_thigh_tex[mid] = tex
			var opt_p := bundle_dir.path_join("layers_fringe_optional").path_join(mid + ".png")
			if FileAccess.file_exists(opt_p):
				var oim := Image.load_from_file(opt_p)
				oim.convert(Image.FORMAT_RGBA8)
				optional_fringe_tex[mid] = ImageTexture.create_from_image(oim)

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
			_bind_poly_weights(poly, ms.bone_weights)
		else:
			poly.skeleton = NodePath("")
			(bones_by_id[String(ms.attach_bone)] as Bone2D).add_child(poly)

		mesh_nodes[mid] = poly

	anim_player = AnimationPlayer.new()
	anim_player.name = "AnimationPlayer"
	rig_origin.add_child(anim_player)
	anim_player.root_node = anim_player.get_path_to(skeleton_2d)
	anim_player.callback_mode_process = AnimationPlayer.ANIMATION_CALLBACK_MODE_PROCESS_MANUAL if mode != "viewer" else AnimationPlayer.ANIMATION_CALLBACK_MODE_PROCESS_IDLE
	var lib := _build_and_reload_animation_library()
	anim_player.add_animation_library(&"", lib)

func _apply_variant(vid: String) -> void:
	current_variant = vid
	for mid_v in mesh_nodes.keys():
		var mid := String(mid_v)
		var show_v := (mesh_specs[mid].variants as Array).has(vid)
		var is_b: bool = m203b_patch_ids_B.has(mid)
		var is_c: bool = m203b_patch_ids_C.has(mid)
		if is_b or is_c:
			if m203b_repair_mode == "A" or not m203b_repairs_enabled:
				show_v = false
			elif m203b_repair_mode == "B":
				show_v = show_v and is_b
			elif m203b_repair_mode == "C":
				show_v = show_v and is_c
		(mesh_nodes[mid] as Polygon2D).visible = show_v

func _set_m203b_repair_mode(rmode: String) -> void:
	m203b_repair_mode = rmode
	m203b_repairs_enabled = (rmode != "A")
	_apply_variant(current_variant)

func _set_m203b_repairs(enabled: bool) -> void:
	_set_m203b_repair_mode("B" if enabled else "A")

func _set_rigid_boot_override(enabled: bool) -> void:
	rigid_boot_override = enabled
	for side: String in ["left", "right"]:
		var mid: String = side + "_boot"
		var poly: Polygon2D = mesh_nodes[mid]
		var ms: Dictionary = mesh_specs[mid]
		if enabled:
			var n_v: int = (ms.uv_px as Array).size()
			var ones: Array = []
			ones.resize(n_v)
			ones.fill(1.0)
			var zeros: Array = []
			zeros.resize(n_v)
			zeros.fill(0.0)
			_bind_poly_weights(poly, {mid: ones, side + "_shin": zeros})
		else:
			_bind_poly_weights(poly, ms.bone_weights)

func _set_fringe_filter(enabled: bool) -> void:
	fringe_filter_enabled = enabled
	for mid in ["left_thigh", "right_thigh"]:
		var poly: Polygon2D = mesh_nodes[mid]
		if enabled and optional_fringe_tex.has(mid):
			poly.texture = optional_fringe_tex[mid]
		else:
			poly.texture = default_thigh_tex[mid]

func _set_only_meshes(allowed_ids: Array) -> void:
	for mid_v in mesh_nodes.keys():
		var mid := String(mid_v)
		(mesh_nodes[mid] as Polygon2D).visible = allowed_ids.has(mid)

func _manual_reset() -> void:
	if anim_player != null:
		anim_player.stop()
	is_playing = false
	for bid_v in bones_by_id.keys():
		var bid := String(bid_v)
		var b: Bone2D = bones_by_id[bid]
		b.position = bone_rest_local_pos[bid]
		b.rotation = 0.0
	queue_redraw()

func _apply_pose_dict(pose: Dictionary) -> void:
	_manual_reset()
	var rots: Dictionary = pose.get("bone_rot_deg", {})
	for bid_v in rots.keys():
		var bid := String(bid_v)
		if bones_by_id.has(bid):
			(bones_by_id[bid] as Bone2D).rotation_degrees = float(rots[bid])
	var offs: Dictionary = pose.get("bone_offset_px", {})
	for bid_v in offs.keys():
		var bid := String(bid_v)
		if bones_by_id.has(bid):
			var d: Array = offs[bid]
			(bones_by_id[bid] as Bone2D).position = bone_rest_local_pos[bid] + Vector2(float(d[0]), float(d[1]))
	queue_redraw()

func _bone_canonical_xform(b: Bone2D) -> Transform2D:
	return rig_origin.global_transform.affine_inverse() * b.global_transform

func _compute_bone_deltas() -> Dictionary:
	var bone_delta: Dictionary = {}
	for bid_v in bones_by_id.keys():
		var bid := String(bid_v)
		bone_delta[bid] = _bone_canonical_xform(bones_by_id[bid]) * (bone_rest_global_xform[bid] as Transform2D).affine_inverse()
	return bone_delta

func _deform_mesh_vertex(mid: String, v_idx: int, bone_delta: Dictionary) -> Vector2:
	# Evaluate EXACT deformed mesh vertex position in canonical space (NEVER bone origin!).
	var ms: Dictionary = mesh_specs[mid]
	var rest_uv: Array = ms.uv_px
	var rp := Vector2(float(rest_uv[v_idx][0]), float(rest_uv[v_idx][1]))
	if bool(ms.skeleton_bound):
		var bw: Dictionary = ms.bone_weights
		if rigid_boot_override and (mid == "left_boot" or mid == "right_boot"):
			return (bone_delta[mid] as Transform2D) * rp
		var acc := Vector2.ZERO
		for bk_v in bw.keys():
			var bk := String(bk_v)
			var wv := float(bw[bk][v_idx])
			if wv > 0.0:
				acc += ((bone_delta[bk] as Transform2D) * rp) * wv
		return acc
	var cxf := _bone_canonical_xform(bones_by_id[String(ms.attach_bone)])
	var vl: Array = ms.vertices_local
	return cxf * Vector2(float(vl[v_idx][0]), float(vl[v_idx][1]))

func _measure_boot_mesh_landmarks() -> Dictionary:
	# Measure deformed mesh vertex landmarks for heel, toe, sole_mid, boot cuff, and shin cuff ref on BOTH sides!
	var bd := _compute_bone_deltas()
	var out: Dictionary = {}
	var lms: Dictionary = g4_spec.boot_landmarks
	for side: String in ["left", "right"]:
		var lm: Dictionary = lms[side]
		var boot_m: String = side + "_boot"
		var shin_m: String = side + "_shin"
		var heel_p := _deform_mesh_vertex(boot_m, int(lm.heel_vertex_idx), bd)
		var toe_p := _deform_mesh_vertex(boot_m, int(lm.toe_vertex_idx), bd)
		var sole_p := _deform_mesh_vertex(boot_m, int(lm.sole_mid_vertex_idx), bd)
		var cuff_p := _deform_mesh_vertex(boot_m, int(lm.cuff_vertex_idx), bd)
		var shin_ref_p := _deform_mesh_vertex(shin_m, int(lm.shin_cuff_ref_vertex_idx), bd)

		var heel_r := Vector2(float(lm.heel_rest_xy[0]), float(lm.heel_rest_xy[1]))
		var toe_r := Vector2(float(lm.toe_rest_xy[0]), float(lm.toe_rest_xy[1]))
		var sole_r := Vector2(float(lm.sole_mid_rest_xy[0]), float(lm.sole_mid_rest_xy[1]))
		var cuff_r := Vector2(float(lm.cuff_rest_xy[0]), float(lm.cuff_rest_xy[1]))
		var shin_ref_r := Vector2(float(lm.shin_cuff_ref_rest_xy[0]), float(lm.shin_cuff_ref_rest_xy[1]))

		# Rest offset calibrated: expected cuff offset relative to shin ref at rest
		var rest_cuff_offset := cuff_r - shin_ref_r
		# Rotate rest offset by shin's delta rotation to compare exact rigid-body-calibrated cuff tracking!
		var shin_rot := (bones_by_id[shin_m] as Bone2D).global_rotation
		var expected_cuff := shin_ref_p + rest_cuff_offset.rotated(shin_rot)
		var cuff_err := cuff_p.distance_to(expected_cuff)

		# Target displacement of shin cuff relative to sole (must be >= 4 px in flex phase!)
		var rest_cuff_rel_sole := shin_ref_r - sole_r
		var cur_cuff_rel_sole := shin_ref_p - sole_p
		var cuff_rel_sole_disp := cur_cuff_rel_sole.distance_to(rest_cuff_rel_sole)

		# Visible OPAQUE cuff vertices (alpha >= 128 within top 16 px of boot, matching Codex opaque.gd!)
		var op_idxs: Array = lm.get("opaque_cuff_vertex_indices", [])
		var op_max_err := 0.0
		var op_max_disp := 0.0
		var shin_delta: Transform2D = bd[shin_m]
		var boot_uv: Array = mesh_specs[boot_m].uv_px
		for vi_v in op_idxs:
			var vi := int(vi_v)
			var rp := Vector2(float(boot_uv[vi][0]), float(boot_uv[vi][1]))
			var dp := _deform_mesh_vertex(boot_m, vi, bd)
			var exp_p := shin_delta * rp
			op_max_err = maxf(op_max_err, dp.distance_to(exp_p))
			op_max_disp = maxf(op_max_disp, dp.distance_to(rp))

		out[side] = {
			"heel_xy": [snappedf(heel_p.x, 0.001), snappedf(heel_p.y, 0.001)],
			"toe_xy": [snappedf(toe_p.x, 0.001), snappedf(toe_p.y, 0.001)],
			"sole_mid_xy": [snappedf(sole_p.x, 0.001), snappedf(sole_p.y, 0.001)],
			"cuff_xy": [snappedf(cuff_p.x, 0.001), snappedf(cuff_p.y, 0.001)],
			"shin_ref_xy": [snappedf(shin_ref_p.x, 0.001), snappedf(shin_ref_p.y, 0.001)],
			"heel_slip_px": snappedf(heel_p.distance_to(heel_r), 0.001),
			"toe_slip_px": snappedf(toe_p.distance_to(toe_r), 0.001),
			"sole_mid_slip_px": snappedf(sole_p.distance_to(sole_r), 0.001),
			"sole_max_slip_px": snappedf(maxf(maxf(heel_p.distance_to(heel_r), toe_p.distance_to(toe_r)), sole_p.distance_to(sole_r)), 0.001),
			"heel_lift_up_px": snappedf(heel_r.y - heel_p.y, 0.001),
			"cuff_tracking_err_px": snappedf(cuff_err, 0.001),
			"cuff_rel_sole_disp_px": snappedf(cuff_rel_sole_disp, 0.001),
			"opaque_cuff_vertex_count": op_idxs.size(),
			"opaque_cuff_max_err_px": snappedf(op_max_err, 0.001),
			"opaque_cuff_max_disp_px": snappedf(op_max_disp, 0.001),
		}
	return out

func _current_sole_slip_px() -> float:
	var lm := _measure_boot_mesh_landmarks()
	return maxf(float(lm.left.sole_max_slip_px), float(lm.right.sole_max_slip_px))

func _check_live_mesh_health() -> Dictionary:
	var bone_delta := _compute_bone_deltas()
	var tot_flip := 0
	var tot_deg := 0
	var tot_unb := 0
	var tot_dbl := 0
	for mid_v in mesh_nodes.keys():
		var mid := String(mid_v)
		var poly: Polygon2D = mesh_nodes[mid]
		if not poly.visible:
			continue
		var ms: Dictionary = mesh_specs[mid]
		if (poly.get_parent() is Bone2D) and (poly.skeleton != NodePath("")):
			tot_dbl += 1
		var rest_uv: Array = ms.uv_px
		var n_v := rest_uv.size()
		if n_v == 0:
			continue
		var def_v := PackedVector2Array()
		def_v.resize(n_v)
		var bw: Dictionary = ms.bone_weights
		if bool(ms.skeleton_bound):
			if rigid_boot_override and (mid == "left_boot" or mid == "right_boot"):
				for i in range(n_v):
					def_v[i] = (bone_delta[mid] as Transform2D) * Vector2(float(rest_uv[i][0]), float(rest_uv[i][1]))
			else:
				var bkeys: Array = bw.keys()
				for i in range(n_v):
					var rp := Vector2(float(rest_uv[i][0]), float(rest_uv[i][1]))
					var acc := Vector2.ZERO
					var wsum := 0.0
					for bk_v in bkeys:
						var bk := String(bk_v)
						var wv := float(bw[bk][i])
						if wv > 0.0:
							acc += ((bone_delta[bk] as Transform2D) * rp) * wv
							wsum += wv
					if wsum <= 1e-4 or absf(wsum - 1.0) > 1e-3:
						tot_unb += 1
					def_v[i] = acc
		else:
			var cxf := _bone_canonical_xform(bones_by_id[String(ms.attach_bone)])
			var vl: Array = ms.vertices_local
			for i in range(n_v):
				def_v[i] = cxf * Vector2(float(vl[i][0]), float(vl[i][1]))
		for t in ms.triangles:
			var a := def_v[int(t[0])]
			var b := def_v[int(t[1])]
			var c := def_v[int(t[2])]
			var area := 0.5 * ((b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x))
			if area < -1e-6:
				tot_flip += 1
			elif absf(area) <= 1e-6:
				tot_deg += 1
	return {"flipped": tot_flip, "degenerate": tot_deg, "unbound": tot_unb, "double_transform": tot_dbl}

func _capture_png(path: String) -> void:
	await get_tree().process_frame
	await get_tree().process_frame
	await RenderingServer.frame_post_draw
	var im := rig_vp.get_texture().get_image()
	im.convert(Image.FORMAT_RGBA8)
	im.save_png(path)

func _run_3phase_contact_sequence(seq_dir: String, is_rigid_neg: bool) -> Dictionary:
	DirAccess.make_dir_recursive_absolute(seq_dir)
	_set_rigid_boot_override(is_rigid_neg)
	_set_m203b_repairs(true)

	var steps: Array = g4_spec.three_phase_steps
	var trace: Array = []
	var worst_cuff_idx := 0
	var worst_cuff_err := -1.0
	var tot_flip := 0
	var tot_deg := 0
	var tot_unb := 0
	var tot_dbl := 0

	for idx in range(steps.size()):
		var st: Dictionary = steps[idx]
		_apply_pose_dict(st)
		var lm := _measure_boot_mesh_landmarks()
		var mh := _check_live_mesh_health()
		tot_flip += int(mh.flipped)
		tot_deg += int(mh.degenerate)
		tot_unb += int(mh.unbound)
		tot_dbl += int(mh.double_transform)

		var c_err := maxf(float(lm.left.cuff_tracking_err_px), float(lm.right.cuff_tracking_err_px))
		var phase_name := String(st.phase)
		if phase_name == "stance_load" and c_err > worst_cuff_err:
			worst_cuff_err = c_err
			worst_cuff_idx = idx

		trace.append({
			"step": idx,
			"id": String(st.id),
			"phase": phase_name,
			"left": lm.left,
			"right": lm.right,
			"mesh_health": mh,
		})
		if not is_rigid_neg and bool(st.get("capture", false)):
			await _capture_png(seq_dir.path_join("step_%02d_%s.png" % [idx, String(st.id)]))

	# Capture exact worst cuff-tracking frame AND its two adjacent frames (k-1, k, k+1)!
	if not is_rigid_neg:
		for pair in [
			[maxi(0, worst_cuff_idx - 1), "cuff_worst_prev.png"],
			[worst_cuff_idx, "cuff_worst_step.png"],
			[mini(steps.size() - 1, worst_cuff_idx + 1), "cuff_worst_next.png"],
		]:
			_apply_pose_dict(steps[int(pair[0])])
			await _capture_png(seq_dir.path_join(String(pair[1])))
	else:
		# Also save the worst frame of rigid-boot negative for visual comparison!
		_apply_pose_dict(steps[worst_cuff_idx])
		await _capture_png(seq_dir.path_join("rigid_boot_worst_step.png"))

	_set_rigid_boot_override(false)
	var tf := FileAccess.open(seq_dir.path_join("three_phase_trace.json"), FileAccess.WRITE)
	tf.store_string(JSON.stringify(trace, "  "))
	tf.close()

	return {
		"rigid_boot_mode": is_rigid_neg,
		"step_count": steps.size(),
		"worst_stance_cuff_step_index": worst_cuff_idx,
		"worst_stance_cuff_err_px": snappedf(worst_cuff_err, 0.001),
		"total_flipped_triangles": tot_flip,
		"total_degenerate_triangles": tot_deg,
		"total_unbound_vertices": tot_unb,
		"total_double_transform_meshes": tot_dbl,
		"trace_file": "three_phase_trace.json",
	}

func _run_g4_suite() -> void:
	if DisplayServer.get_name() == "headless":
		push_error("M2-03B --run-g4-suite requires real GPU SubViewport.")
		get_tree().quit(2)
		return
	DirAccess.make_dir_recursive_absolute(out_dir)
	_apply_variant("B_axilla_C_rear_hem")
	_set_fringe_filter(false)
	_set_rigid_boot_override(false)

	# 1. Capture A (baseline fix1), B (intra_layer), AND C (shape_prior) on ALL hidden-layer & movement reveal poses!
	var views_dir := out_dir.path_join("views_A_vs_B_vs_C")
	DirAccess.make_dir_recursive_absolute(views_dir)
	var g4_poses: Array = g4_spec.g4_inspection_poses
	for mode_spec in [
		{"tag": "A_baseline", "rmode": "A"},
		{"tag": "B_candidate", "rmode": "B"},
		{"tag": "C_candidate", "rmode": "C"},
	]:
		var mtag := String(mode_spec.tag)
		var mdir := views_dir.path_join(mtag)
		DirAccess.make_dir_recursive_absolute(mdir)
		_set_m203b_repair_mode(String(mode_spec.rmode))
		for p_v in g4_poses:
			var p: Dictionary = p_v
			var pid := String(p.id)
			_apply_variant("B_axilla_C_rear_hem")
			_apply_pose_dict(p)
			for hide_id_v in p.get("hide_meshes", []):
				var hid := String(hide_id_v)
				if mesh_nodes.has(hid):
					(mesh_nodes[hid] as Polygon2D).visible = false
			await _capture_png(mdir.path_join(pid + ".png"))
	_set_m203b_repair_mode("B")

	# 2. Run 4-phase stance / heel-lift / release sequence with weighted boot (PASS) AND rigid boot (MUST FAIL)!
	var weighted_rep := await _run_3phase_contact_sequence(out_dir.path_join("three_phase_weighted"), false)
	var rigid_neg_rep := await _run_3phase_contact_sequence(out_dir.path_join("three_phase_rigid_negative"), true)

	var g4_summary := {
		"renderer": RenderingServer.get_video_adapter_name(),
		"weighted_boot_sequence": weighted_rep,
		"rigid_boot_negative_sequence": rigid_neg_rep,
		"inspection_pose_count": g4_poses.size(),
	}
	var sf := FileAccess.open(out_dir.path_join("g4_runtime_report.json"), FileAccess.WRITE)
	sf.store_string(JSON.stringify(g4_summary, "  "))
	sf.close()
	print("M2_03B_G4_OK")
	get_tree().quit(0)

# ---------------------------------------------------------------------------
# Full fix1 Regression Suite on M2-03B Candidate (clips, transitions, 39+25)
# ---------------------------------------------------------------------------

func _snapshot_bones_canonical() -> Dictionary:
	var out: Dictionary = {}
	for bid_v in bones_by_id.keys():
		var bid := String(bid_v)
		var b: Bone2D = bones_by_id[bid]
		var cxf := _bone_canonical_xform(b)
		out[bid] = {"pos": cxf.origin, "local_rot_deg": b.rotation_degrees}
	return out

func _max_bone_pos_diff_with_name(snap_a: Dictionary, snap_b: Dictionary) -> Dictionary:
	var m := 0.0
	var wb := ""
	for bid_v in snap_a.keys():
		var bid := String(bid_v)
		var d: float = (snap_a[bid].pos as Vector2).distance_to(snap_b[bid].pos as Vector2)
		if d > m:
			m = d
			wb = bid
	return {"max_px": m, "worst_bone": wb}

func _check_signed_4pt_smooth(vels: Array) -> bool:
	if vels.size() < 4:
		return false
	for i in range(vels.size() - 1):
		var v0 := float(vels[i])
		var v1 := float(vels[i + 1])
		if absf(v1 - v0) > maxf(absf(v0), 3.0) * 1.45 + 9.0:
			return false
		if v0 * v1 < 0.0 and minf(absf(v0), absf(v1)) > 6.0:
			return false
	return true

func _run_10_loops_clip(cname: String, fps: int, clip_out: String) -> Dictionary:
	var dur: float = anim_player.get_animation(StringName(cname)).length
	var dt := 1.0 / float(fps)
	var steps_per_loop := int(round(dur * float(fps)))
	var total_steps := steps_per_loop * 10
	var mid_step := steps_per_loop / 2
	var primary_bone := "torso" if cname == "idle" else ("left_upper_arm" if cname == "arm_raise" else "left_shin")

	_manual_reset()
	anim_player.play(StringName(cname))
	anim_player.seek(0.0, true)

	var loop1_snaps: Array = []
	var loop1_mid_snap: Dictionary = {}
	var max_drift := 0.0
	var max_sole_slip := 0.0
	var max_cuff_err := 0.0
	var tot_flip := 0
	var tot_deg := 0
	var tot_unb := 0
	var tot_dbl := 0
	var seam_angles: Array = []
	var seam_rshin: Array = []

	for step in range(total_steps + 1):
		if step > 0:
			anim_player.advance(dt)
		var snap := _snapshot_bones_canonical()
		var lm := _measure_boot_mesh_landmarks()
		var sl := maxf(float(lm.left.sole_max_slip_px), float(lm.right.sole_max_slip_px))
		var ce := maxf(float(lm.left.cuff_tracking_err_px), float(lm.right.cuff_tracking_err_px))
		if sl > max_sole_slip:
			max_sole_slip = sl
		if ce > max_cuff_err:
			max_cuff_err = ce

		if step < steps_per_loop:
			loop1_snaps.append(snap)
		if step == mid_step:
			loop1_mid_snap = snap
			if fps == 60:
				await _capture_png(clip_out.path_join("loop01_mid.png"))
				await _capture_png(clip_out.path_join("fps60_mid.png"))
			else:
				await _capture_png(clip_out.path_join("fps30_mid.png"))
		if step >= steps_per_loop * 9 and step < steps_per_loop * 10:
			var d := float(_max_bone_pos_diff_with_name(loop1_snaps[step - steps_per_loop * 9], snap).max_px)
			if d > max_drift:
				max_drift = d
		if step == steps_per_loop * 9 + mid_step and fps == 60:
			await _capture_png(clip_out.path_join("loop10_mid.png"))
		if step in [steps_per_loop - 2, steps_per_loop - 1, steps_per_loop, steps_per_loop + 1, steps_per_loop + 2]:
			seam_angles.append(float(snap[primary_bone].local_rot_deg))
			seam_rshin.append(float(snap["right_shin"].local_rot_deg))
		if step % 15 == 0 or step == mid_step or step == steps_per_loop:
			var mh := _check_live_mesh_health()
			tot_flip += int(mh.flipped)
			tot_deg += int(mh.degenerate)
			tot_unb += int(mh.unbound)
			tot_dbl += int(mh.double_transform)

	var v_signed: Array = []
	var v_rshin: Array = []
	if seam_angles.size() == 5:
		for i in range(4):
			v_signed.append(snappedf((float(seam_angles[i + 1]) - float(seam_angles[i])) / dt, 0.01))
			v_rshin.append(snappedf((float(seam_rshin[i + 1]) - float(seam_rshin[i])) / dt, 0.01))
	var smooth_ok := _check_signed_4pt_smooth(v_signed) and (cname != "weight_shift" or _check_signed_4pt_smooth(v_rshin))

	return {
		"fps": fps,
		"loops_completed": 10,
		"max_loop1_vs_loop10_bone_drift_px": snappedf(max_drift, 0.0001),
		"max_foot_slip_px": snappedf(max_sole_slip, 0.001),
		"max_cuff_tracking_err_px": snappedf(max_cuff_err, 0.001),
		"seam_vel_signed_4pt_deg_s": v_signed,
		"seam_vel_right_shin_4pt_deg_s": v_rshin if cname == "weight_shift" else [],
		"loop_seam_velocity_smooth_ok": smooth_ok,
		"total_flipped_triangles": tot_flip,
		"total_degenerate_triangles": tot_deg,
		"total_unbound_vertices": tot_unb,
		"total_double_transform_meshes": tot_dbl,
		"_mid_snap": loop1_mid_snap,
	}

func _run_transition_fps(clip_mid: String, fps: int) -> Dictionary:
	var dt := 1.0 / float(fps)
	var blend_sec := 0.25
	var f_enter := int(round(0.60 * float(fps)))
	var f_return := int(round(2.60 * float(fps)))
	var total_frames := int(round(3.60 * float(fps)))

	_manual_reset()
	anim_player.play(&"idle")
	anim_player.seek(0.0, true)
	var prev_snap := _snapshot_bones_canonical()
	var max_step := 0.0
	var max_ret := 0.0
	var max_slip := 0.0
	var tot_flip := 0
	var tot_deg := 0
	var tot_unb := 0
	var tot_dbl := 0

	for f in range(total_frames + 1):
		if f > 0:
			anim_player.advance(dt)
		var snap := _snapshot_bones_canonical()
		if f > 0:
			var st := float(_max_bone_pos_diff_with_name(prev_snap, snap).max_px)
			if st > max_step:
				max_step = st
			if f >= f_return and f <= f_return + int(round(0.40 * float(fps))) and st > max_ret:
				max_ret = st
		prev_snap = snap
		var sl := _current_sole_slip_px()
		if sl > max_slip:
			max_slip = sl
		if f % 6 == 0 or (f >= f_return - 2 and f <= f_return + 8):
			var mh := _check_live_mesh_health()
			tot_flip += int(mh.flipped)
			tot_deg += int(mh.degenerate)
			tot_unb += int(mh.unbound)
			tot_dbl += int(mh.double_transform)
		if f == f_enter:
			anim_player.play(StringName(clip_mid), blend_sec)
		elif f == f_return:
			anim_player.play(&"idle", blend_sec)

	return {
		"fps": fps,
		"total_frames": total_frames,
		"max_bone_step_px": snappedf(max_step, 0.001),
		"return_window_max_step_px": snappedf(max_ret, 0.001),
		"max_foot_slip_px": snappedf(max_slip, 0.001),
		"total_flipped_triangles": tot_flip,
		"total_degenerate_triangles": tot_deg,
		"total_unbound_vertices": tot_unb,
		"total_double_transform_meshes": tot_dbl,
	}

func _run_fix1_regression() -> void:
	if DisplayServer.get_name() == "headless":
		push_error("M2-03B --run-fix1-regression requires real GPU SubViewport.")
		get_tree().quit(2)
		return
	DirAccess.make_dir_recursive_absolute(out_dir)
	_apply_variant("B_axilla_C_rear_hem")
	_set_m203b_repairs(true)
	_set_fringe_filter(false)
	_set_rigid_boot_override(false)

	# 1. 3 clips x 10 loops x 30/60fps
	var clips_rep: Dictionary = {}
	for cname_v in anim_doc.clip_order:
		var cname := String(cname_v)
		var cdir := out_dir.path_join("clips").path_join(cname)
		DirAccess.make_dir_recursive_absolute(cdir)
		var r30 := await _run_10_loops_clip(cname, 30, cdir)
		var r60 := await _run_10_loops_clip(cname, 60, cdir)
		var d30_60 := float(_max_bone_pos_diff_with_name(r30._mid_snap, r60._mid_snap).max_px)
		r30.erase("_mid_snap")
		r60.erase("_mid_snap")
		clips_rep[cname] = {"fps_30": r30, "fps_60": r60, "fps30_vs_fps60_max_bone_diff_px": snappedf(d30_60, 0.0001)}

	# 2. 2 transitions x 30/60fps
	var trans_rep := {
		"idle_arm_idle": {"fps_30": _run_transition_fps("arm_raise", 30), "fps_60": _run_transition_fps("arm_raise", 60)},
		"idle_weight_idle": {"fps_30": _run_transition_fps("weight_shift", 30), "fps_60": _run_transition_fps("weight_shift", 60)},
	}

	# 3. Manual reset with repairs ON and OFF
	_manual_reset()
	_set_m203b_repairs(false)
	await _capture_png(out_dir.path_join("manual_reset_A_off.png"))
	_set_m203b_repairs(true)
	await _capture_png(out_dir.path_join("manual_reset_B_on.png"))

	# 4. 39 M2-02 poses + 25 Codex sweep frames on M2-03B candidate
	var poses_dir := out_dir.path_join("poses_39")
	var sweep_dir := out_dir.path_join("sweep_25")
	DirAccess.make_dir_recursive_absolute(poses_dir)
	DirAccess.make_dir_recursive_absolute(sweep_dir)
	var poses_doc: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(bundle_dir.path_join("poses.json")))
	var sweep_doc: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(bundle_dir.path_join("codex_sweep_poses.json")))

	var p39_flip := 0
	var p39_deg := 0
	for p_v in poses_doc.poses:
		var p: Dictionary = p_v
		_apply_pose_dict(p)
		await _capture_png(poses_dir.path_join(String(p.id) + ".png"))
		var mh := _check_live_mesh_health()
		p39_flip += int(mh.flipped)
		p39_deg += int(mh.degenerate)

	var sw_flip := 0
	var sw_deg := 0
	for p_v in sweep_doc.poses:
		var p: Dictionary = p_v
		_apply_pose_dict(p)
		await _capture_png(sweep_dir.path_join(String(p.id) + ".png"))
		var mh := _check_live_mesh_health()
		sw_flip += int(mh.flipped)
		sw_deg += int(mh.degenerate)

	var out_rep := {
		"renderer": RenderingServer.get_video_adapter_name(),
		"library_reloaded_from_disk_ok": library_reloaded_ok,
		"clips": clips_rep,
		"transitions": trans_rep,
		"poses_39": {"count": (poses_doc.poses as Array).size(), "flipped": p39_flip, "degenerate": p39_deg},
		"sweep_25": {"count": (sweep_doc.poses as Array).size(), "flipped": sw_flip, "degenerate": sw_deg},
	}
	var f := FileAccess.open(out_dir.path_join("fix1_regression_report.json"), FileAccess.WRITE)
	f.store_string(JSON.stringify(out_rep, "  "))
	f.close()
	print("M2_03B_FIX1_REG_OK")
	get_tree().quit(0)

func _run_verify_ref_margin(ref_dims: Vector2i) -> void:
	DirAccess.make_dir_recursive_absolute(out_dir)
	_apply_variant("B_axilla_C_rear_hem")
	_set_m203b_repairs(true)
	var items := [
		{"id": "arm_raise_peak", "kind": "clip", "clip": "arm_raise", "t": 1.0},
		{"id": "weight_shift_left", "kind": "clip", "clip": "weight_shift", "t": 0.6},
		{"id": "stance_load_peak", "kind": "pose", "pose_idx": int(g4_spec.ref_pose_indices.stance_load_peak)},
		{"id": "heel_lift_peak", "kind": "pose", "pose_idx": int(g4_spec.ref_pose_indices.heel_lift_peak)},
		{"id": "release_lift_peak", "kind": "pose", "pose_idx": int(g4_spec.ref_pose_indices.release_lift_peak)},
	]
	for it in items:
		_manual_reset()
		if String(it.kind) == "clip":
			anim_player.play(StringName(String(it.clip)))
			anim_player.seek(float(it.t), true)
		else:
			_apply_pose_dict(g4_spec.three_phase_steps[int(it.pose_idx)])
		await _capture_png(out_dir.path_join(String(it.id) + ".png"))
	var rep := {"ref_canvas_px": [ref_dims.x, ref_dims.y], "expanded_canvas_px": [exp_dims.x, exp_dims.y], "items": items}
	var f := FileAccess.open(out_dir.path_join("ref_margin_report.json"), FileAccess.WRITE)
	f.store_string(JSON.stringify(rep, "  "))
	f.close()
	print("M2_03B_REF_MARGIN_OK ", items.size())
	get_tree().quit(0)

# ---------------------------------------------------------------------------
# Minimal Viewer UI + Automated UI Check
# ---------------------------------------------------------------------------

func _build_viewer_ui() -> void:
	pane = VBoxContainer.new()
	clip_menu = OptionButton.new()
	repairs_btn = CheckButton.new()
	hide_hem_btn = CheckButton.new()
	hide_boots_btn = CheckButton.new()
	bg_toggle_btn = CheckButton.new()
	reset_btn = Button.new()
	info_label = Label.new()

	RenderingServer.set_default_clear_color(Color("101620"))
	add_child(pane)
	pane.position = Vector2(18, 18)
	pane.custom_minimum_size.x = 310
	pane.add_theme_constant_override("separation", 8)

	var title := Label.new()
	title.text = "M2-03B · UNIVERSAL PART RECONSTRUCTION"
	title.add_theme_color_override("font_color", MINT)
	pane.add_child(title)

	for cn_v in anim_doc.clip_order:
		clip_menu.add_item(String(anim_doc.clips[String(cn_v)].label_vi))
	clip_menu.item_selected.connect(func(i: int):
		current_clip = String(anim_doc.clip_order[i])
		anim_player.play(StringName(current_clip))
		is_playing = true
	)
	pane.add_child(clip_menu)

	repairs_btn.text = "Bật lớp phục dựng M2-03B (đùi dưới tà & ống chân)"
	repairs_btn.button_pressed = true
	repairs_btn.toggled.connect(func(on: bool): _set_m203b_repairs(on))
	pane.add_child(repairs_btn)

	hide_hem_btn.text = "Ẩn tà trước (soi đùi dưới tà)"
	hide_hem_btn.toggled.connect(func(on: bool): (mesh_nodes["hem_front"] as Polygon2D).visible = not on)
	pane.add_child(hide_hem_btn)

	hide_boots_btn.text = "Ẩn hai ủng (soi ống chân trong ủng)"
	hide_boots_btn.toggled.connect(func(on: bool):
		(mesh_nodes["left_boot"] as Polygon2D).visible = not on
		(mesh_nodes["right_boot"] as Polygon2D).visible = not on
	)
	pane.add_child(hide_boots_btn)

	bg_toggle_btn.text = "Nền tối / sáng"
	bg_toggle_btn.button_pressed = true
	bg_toggle_btn.toggled.connect(func(on: bool): dark_background = on; queue_redraw())
	pane.add_child(bg_toggle_btn)

	reset_btn.text = "Đặt lại nghỉ 0°"
	reset_btn.pressed.connect(func(): _manual_reset())
	pane.add_child(reset_btn)

	info_label.text = "M2-03B sẵn sàng · 680×935 (1:1)"
	pane.add_child(info_label)

func _draw() -> void:
	if mode != "viewer" and mode != "check_ui":
		return
	if rig_vp == null:
		return
	var panel_x := 344.0
	var avail_w := maxf(size.x - panel_x - 24.0, 260.0)
	var avail_h := maxf(size.y - 40.0, 260.0)
	var sc := minf(avail_w / float(exp_dims.x), avail_h / float(exp_dims.y))
	var draw_sz := Vector2(exp_dims) * sc
	var origin := Vector2(panel_x + (avail_w - draw_sz.x) * 0.5, 20.0 + (avail_h - draw_sz.y) * 0.5)
	draw_rect(Rect2(origin - Vector2(6, 6), draw_sz + Vector2(12, 12)), DARK_BG if dark_background else LIGHT_BG)
	draw_texture_rect(rig_vp.get_texture(), Rect2(origin, draw_sz), false)
	if show_crop_box:
		draw_rect(Rect2(origin + rig_offset * sc, Vector2(canon_dims) * sc), RED_BOX, false, 2.0)

func _run_ui_check() -> void:
	for ci in range(clip_menu.item_count):
		clip_menu.select(ci)
		clip_menu.item_selected.emit(ci)
		await get_tree().process_frame
	repairs_btn.button_pressed = false
	await get_tree().process_frame
	repairs_btn.button_pressed = true
	hide_hem_btn.button_pressed = true
	await get_tree().process_frame
	hide_hem_btn.button_pressed = false
	hide_boots_btn.button_pressed = true
	await get_tree().process_frame
	hide_boots_btn.button_pressed = false
	bg_toggle_btn.button_pressed = false
	await get_tree().process_frame
	reset_btn.pressed.emit()
	await get_tree().process_frame
	print("M2_03B_UI_OK")
	get_tree().quit(0)
