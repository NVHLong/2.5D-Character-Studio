extends Control

# M2-03 · Isolated Godot 4.7.2 AnimationPlayer + AnimationLibrary continuous motion scene on M2-02 `front` rig.
# Features:
#   - Real AnimationPlayer + reloadable AnimationLibrary (.tres) driving unified 21 local Bone2D tracks.
#   - 1:1 expanded SubViewport (680x935, offset=(158, 24)) with zero downscaling.
#   - Interactive viewer UI: Play/Pause, Scrub, Loop, Clip selector, Transition triggers, Speed,
#     Manual Reset 0 deg, Variant selector, Optional Thigh Fringe filter (OFF by default), Light/Dark bg, Bones/Mesh.
#   - Automated GPU verification modes (zero leaks):
#       --run-anim-suite <out_dir>
#       --run-m202-regression <out_dir>
#       --verify-ref-margin <out_dir>
#       --check-ui

const MINT := Color("60e5c1")
const GOLD := Color("ffc97a")
const RED_BOX := Color("eb4b4b")
const LIGHT_BG := Color("f5f7fa")
const DARK_BG := Color("1a1e28")

var bundle_dir: String = ""
var mode: String = "viewer" # viewer | run_anim_suite | run_m202_regression | verify_ref_margin | check_ui
var out_dir: String = ""

var rig_spec: Dictionary = {}
var vp_spec: Dictionary = {}
var meshes_doc: Dictionary = {}
var anim_doc: Dictionary = {}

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

var current_variant: String = "B_axilla_C_rear_hem"
var current_clip: String = "idle"
var fringe_filter_enabled: bool = false
var dark_background: bool = true
var show_bones_overlay: bool = true
var show_mesh_overlay: bool = false
var show_crop_box: bool = true
var loop_enabled: bool = true
var is_playing: bool = false
var speed_scale_val: float = 1.0
var library_reloaded_ok: bool = false

# UI controls (instantiated ONLY in viewer / check_ui -> 0 leaks in batch mode!)
var pane: VBoxContainer = null
var clip_menu: OptionButton = null
var variant_menu: OptionButton = null
var speed_menu: OptionButton = null
var play_btn: Button = null
var loop_btn: CheckButton = null
var scrub_slider: HSlider = null
var trans_arm_btn: Button = null
var trans_weight_btn: Button = null
var reset_btn: Button = null
var show_bones_btn: CheckButton = null
var show_mesh_btn: CheckButton = null
var show_crop_btn: CheckButton = null
var bg_toggle_btn: CheckButton = null
var fringe_btn: CheckButton = null
var info_label: Label = null

func _ready() -> void:
	var args := OS.get_cmdline_user_args()
	if args.size() < 1:
		push_error("Usage: res://m2_03_anim_front.tscn -- <bundle_dir> [--run-anim-suite <out> | --run-m202-regression <out> | --verify-ref-margin <out> | --check-ui]")
		get_tree().quit(4)
		return

	bundle_dir = args[0]
	for i in range(1, args.size()):
		if args[i] == "--run-anim-suite" and i + 1 < args.size():
			mode = "run_anim_suite"
			out_dir = args[i + 1]
		elif args[i] == "--run-m202-regression" and i + 1 < args.size():
			mode = "run_m202_regression"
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

	if mode == "run_anim_suite":
		call_deferred("_run_anim_suite")
		return
	if mode == "run_m202_regression":
		call_deferred("_run_m202_regression")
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

	# Save genuine reloadable Godot AnimationLibrary resource (.tres) to bundle and reload it!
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

	# Optional reference polygon for rest_ref_reassembled.png in regression mode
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
			poly.skeleton = NodePath("")
			(bones_by_id[String(ms.attach_bone)] as Bone2D).add_child(poly)

		mesh_nodes[mid] = poly

	# Real AnimationPlayer driving Skeleton2D local Bone2D tracks!
	anim_player = AnimationPlayer.new()
	anim_player.name = "AnimationPlayer"
	rig_origin.add_child(anim_player)
	anim_player.root_node = anim_player.get_path_to(skeleton_2d)
	anim_player.callback_mode_process = AnimationPlayer.ANIMATION_CALLBACK_MODE_PROCESS_MANUAL if mode in ["run_anim_suite", "run_m202_regression", "verify_ref_margin"] else AnimationPlayer.ANIMATION_CALLBACK_MODE_PROCESS_IDLE
	var lib := _build_and_reload_animation_library()
	anim_player.add_animation_library(&"", lib)

func _apply_variant(vid: String) -> void:
	current_variant = vid
	for mid_v in mesh_nodes.keys():
		var mid := String(mid_v)
		(mesh_nodes[mid] as Polygon2D).visible = (mesh_specs[mid].variants as Array).has(vid)

func _set_only_meshes(allowed_ids: Array) -> void:
	for mid_v in mesh_nodes.keys():
		var mid := String(mid_v)
		(mesh_nodes[mid] as Polygon2D).visible = allowed_ids.has(mid)

func _set_fringe_filter(enabled: bool) -> void:
	fringe_filter_enabled = enabled
	for mid in ["left_thigh", "right_thigh"]:
		var poly: Polygon2D = mesh_nodes[mid]
		if enabled and optional_fringe_tex.has(mid):
			poly.texture = optional_fringe_tex[mid]
		else:
			poly.texture = default_thigh_tex[mid]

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

func _snapshot_bones_canonical() -> Dictionary:
	var out: Dictionary = {}
	for bid_v in bones_by_id.keys():
		var bid := String(bid_v)
		var b: Bone2D = bones_by_id[bid]
		var cxf := _bone_canonical_xform(b)
		out[bid] = {
			"pos": cxf.origin,
			"rot_deg": b.global_rotation_degrees,
			"local_rot_deg": b.rotation_degrees,
			"xform_mat": [
				snappedf(cxf.x.x, 0.00001), snappedf(cxf.y.x, 0.00001), snappedf(cxf.origin.x, 0.0001),
				snappedf(cxf.x.y, 0.00001), snappedf(cxf.y.y, 0.00001), snappedf(cxf.origin.y, 0.0001),
			],
		}
	return out

func _serialize_bone_xforms(snap: Dictionary) -> Dictionary:
	var out: Dictionary = {}
	for bid_v in snap.keys():
		var bid := String(bid_v)
		out[bid] = snap[bid].xform_mat
	return out

func _max_bone_pos_diff_with_name(snap_a: Dictionary, snap_b: Dictionary) -> Dictionary:
	var m := 0.0
	var worst_b := ""
	for bid_v in snap_a.keys():
		var bid := String(bid_v)
		var d: float = (snap_a[bid].pos as Vector2).distance_to(snap_b[bid].pos as Vector2)
		if d > m:
			m = d
			worst_b = bid
	return {"max_px": m, "worst_bone": worst_b}

func _max_bone_pos_diff(snap_a: Dictionary, snap_b: Dictionary) -> float:
	return float(_max_bone_pos_diff_with_name(snap_a, snap_b).max_px)

func _current_foot_slip_px() -> float:
	var dl := _bone_canonical_xform(bones_by_id["left_boot"]).origin.distance_to(bone_rest_global_pos["left_boot"])
	var dr := _bone_canonical_xform(bones_by_id["right_boot"]).origin.distance_to(bone_rest_global_pos["right_boot"])
	return maxf(dl, dr)

func _check_live_mesh_health() -> Dictionary:
	var bone_delta: Dictionary = {}
	for bid_v in bones_by_id.keys():
		var bid := String(bid_v)
		bone_delta[bid] = _bone_canonical_xform(bones_by_id[bid]) * (bone_rest_global_xform[bid] as Transform2D).affine_inverse()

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
	return {
		"flipped": tot_flip,
		"degenerate": tot_deg,
		"unbound": tot_unb,
		"double_transform": tot_dbl,
	}

func _evaluate_pose_live_for_regression(pose: Dictionary) -> Dictionary:
	var mh := _check_live_mesh_health()
	var child_ok := true
	for cid_v in pose.get("expect_follow_children", []):
		var cid := String(cid_v)
		var cxf := _bone_canonical_xform(bones_by_id[cid])
		if cxf.origin.distance_to(bone_rest_global_pos[cid]) < 0.25 and absf((bones_by_id[cid] as Bone2D).global_rotation_degrees) < 0.25:
			child_ok = false
	var still_ok := true
	for sid_v in pose.get("expect_still_bones", []):
		var sid := String(sid_v)
		var cxf := _bone_canonical_xform(bones_by_id[sid])
		if cxf.origin.distance_to(bone_rest_global_pos[sid]) > 0.005 or absf((bones_by_id[sid] as Bone2D).global_rotation_degrees) > 0.005:
			still_ok = false
	return {
		"child_follows_parent_ok": child_ok,
		"opposite_side_still_ok": still_ok,
		"mesh_totals": {
			"flipped_triangles": int(mh.flipped),
			"degenerate_triangles": int(mh.degenerate),
			"unbound_vertices": int(mh.unbound),
			"double_transform_meshes": int(mh.double_transform),
		},
	}

func _capture_png(path: String) -> void:
	await get_tree().process_frame
	await get_tree().process_frame
	await RenderingServer.frame_post_draw
	var im := rig_vp.get_texture().get_image()
	im.convert(Image.FORMAT_RGBA8)
	im.save_png(path)

func _check_signed_4pt_smooth(vels: Array) -> bool:
	if vels.size() < 4:
		return false
	for i in range(vels.size() - 1):
		var v0 := float(vels[i])
		var v1 := float(vels[i + 1])
		# Reject sudden magnitude spikes (e.g. +10.05 -> +41.41) or abrupt non-zero sign flips
		var base_mag := maxf(absf(v0), 3.0)
		if absf(v1 - v0) > base_mag * 1.45 + 9.0:
			return false
		if v0 * v1 < 0.0 and minf(absf(v0), absf(v1)) > 6.0:
			return false
	return true

func _run_10_loops_for_clip(cname: String, fps: int, capture_loop_frames: bool, clip_out: String) -> Dictionary:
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
	var max_slip := 0.0
	var tot_flip := 0
	var tot_deg := 0
	var tot_unb := 0
	var tot_dbl := 0

	# 5 consecutive steps [N-2, N-1, N, N+1, N+2] -> 4 signed velocities around loop 1 -> loop 2 seam!
	var seam_angles: Array = []
	var seam_angles_rshin: Array = []
	var loop_frames_dir := clip_out.path_join("loop_frames")
	var loop_xforms: Dictionary = {}
	if capture_loop_frames:
		DirAccess.make_dir_recursive_absolute(loop_frames_dir)

	var capture_stride := maxi(1, steps_per_loop / 24)
	var cap_idx := 0

	for step in range(total_steps + 1):
		if step > 0:
			# Continuous advance — NO manual bone resets between any of the 10 loops!
			anim_player.advance(dt)
		var snap := _snapshot_bones_canonical()
		var slip := _current_foot_slip_px()
		if slip > max_slip:
			max_slip = slip

		if step < steps_per_loop:
			loop1_snaps.append(snap)
			if capture_loop_frames and (step % capture_stride == 0):
				var fname := "frame_%02d.png" % cap_idx
				await _capture_png(loop_frames_dir.path_join(fname))
				loop_xforms[fname] = {
					"t_sec": snappedf(float(step) * dt, 0.0001),
					"bones": _serialize_bone_xforms(snap),
				}
				cap_idx += 1
		elif step == steps_per_loop and capture_loop_frames:
			var fname := "frame_%02d.png" % cap_idx
			await _capture_png(loop_frames_dir.path_join(fname))
			loop_xforms[fname] = {
				"t_sec": snappedf(float(step) * dt, 0.0001),
				"bones": _serialize_bone_xforms(snap),
			}

		if step == mid_step:
			loop1_mid_snap = snap
			if fps == 60:
				await _capture_png(clip_out.path_join("loop01_mid.png"))
				await _capture_png(clip_out.path_join("fps60_mid.png"))
			else:
				await _capture_png(clip_out.path_join("fps30_mid.png"))

		if step >= steps_per_loop * 9 and step < steps_per_loop * 10:
			var phase_i := step - steps_per_loop * 9
			var d := _max_bone_pos_diff(loop1_snaps[phase_i], snap)
			if d > max_drift:
				max_drift = d

		if step == steps_per_loop * 9 + mid_step and fps == 60:
			await _capture_png(clip_out.path_join("loop10_mid.png"))

		if step in [steps_per_loop - 2, steps_per_loop - 1, steps_per_loop, steps_per_loop + 1, steps_per_loop + 2]:
			seam_angles.append(float(snap[primary_bone].local_rot_deg))
			seam_angles_rshin.append(float(snap["right_shin"].local_rot_deg))

		if step % 10 == 0 or step == mid_step or step == steps_per_loop:
			var mh := _check_live_mesh_health()
			tot_flip += int(mh.flipped)
			tot_deg += int(mh.degenerate)
			tot_unb += int(mh.unbound)
			tot_dbl += int(mh.double_transform)

	if capture_loop_frames:
		var xf := FileAccess.open(loop_frames_dir.path_join("loop_frames_transforms.json"), FileAccess.WRITE)
		xf.store_string(JSON.stringify(loop_xforms, "  "))
		xf.close()

	var v_signed: Array = []
	var v_signed_rshin: Array = []
	if seam_angles.size() == 5:
		for i in range(4):
			v_signed.append(snappedf((float(seam_angles[i + 1]) - float(seam_angles[i])) / dt, 0.01))
			v_signed_rshin.append(snappedf((float(seam_angles_rshin[i + 1]) - float(seam_angles_rshin[i])) / dt, 0.01))

	var smooth_ok := _check_signed_4pt_smooth(v_signed)
	if cname == "weight_shift":
		smooth_ok = smooth_ok and _check_signed_4pt_smooth(v_signed_rshin)

	return {
		"fps": fps,
		"loops_completed": 10,
		"total_steps": total_steps,
		"max_loop1_vs_loop10_bone_drift_px": snappedf(max_drift, 0.0001),
		"max_foot_slip_px": snappedf(max_slip, 0.0001),
		"seam_primary_bone": primary_bone,
		"seam_vel_signed_4pt_deg_s": v_signed,
		"seam_vel_right_shin_4pt_deg_s": v_signed_rshin if cname == "weight_shift" else [],
		"seam_vel_before_deg_s": v_signed[0] if v_signed.size() == 4 else 0.0,
		"seam_vel_across_deg_s": v_signed[1] if v_signed.size() == 4 else 0.0,
		"seam_vel_after_deg_s": v_signed[2] if v_signed.size() == 4 else 0.0,
		"seam_vel_after2_deg_s": v_signed[3] if v_signed.size() == 4 else 0.0,
		"loop_seam_velocity_smooth_ok": smooth_ok,
		"total_flipped_triangles": tot_flip,
		"total_degenerate_triangles": tot_deg,
		"total_unbound_vertices": tot_unb,
		"total_double_transform_meshes": tot_dbl,
		"_mid_snap": loop1_mid_snap,
	}

func _run_transition_at_fps(clip_mid: String, fps: int, t_out: String, capture_strip: bool) -> Dictionary:
	DirAccess.make_dir_recursive_absolute(t_out)
	var dt := 1.0 / float(fps)
	var blend_sec := 0.25
	var f_enter := int(round(0.60 * float(fps)))   # exact t = 0.60s (18 @30fps, 36 @60fps)
	var f_return := int(round(2.60 * float(fps)))  # exact t = 2.60s (78 @30fps, 156 @60fps)
	var total_frames := int(round(3.60 * float(fps))) # exact 3.60s (108 @30fps, 216 @60fps)

	_manual_reset()
	anim_player.play(&"idle")
	anim_player.seek(0.0, true)

	var prev_snap := _snapshot_bones_canonical()
	var max_step := 0.0
	var worst_step_idx := 1
	var worst_bone_name := ""
	var max_rhand_step := 0.0
	var max_lhand_step := 0.0
	var max_return_window_step := 0.0
	var worst_return_step_idx := f_return + 1
	var worst_return_bone := ""
	var max_slip := 0.0
	var tot_flip := 0
	var tot_deg := 0
	var tot_unb := 0
	var tot_dbl := 0
	var cap_idx := 0
	var strip_stride := maxi(1, int(round(float(fps) / 10.0)))
	var step_trace: Array = []

	for f in range(total_frames + 1):
		if f > 0:
			anim_player.advance(dt)
		var snap := _snapshot_bones_canonical()
		var t_sec := float(f) * dt
		var step_info := _max_bone_pos_diff_with_name(prev_snap, snap)
		var st := float(step_info.max_px) if f > 0 else 0.0
		var wb := String(step_info.worst_bone) if f > 0 else ""
		var rh_st: float = (prev_snap["right_hand"].pos as Vector2).distance_to(snap["right_hand"].pos as Vector2) if f > 0 else 0.0
		var lh_st: float = (prev_snap["left_hand"].pos as Vector2).distance_to(snap["left_hand"].pos as Vector2) if f > 0 else 0.0
		var sl := _current_foot_slip_px()

		if f > 0:
			if st > max_step:
				max_step = st
				worst_step_idx = f
				worst_bone_name = wb
			if rh_st > max_rhand_step:
				max_rhand_step = rh_st
			if lh_st > max_lhand_step:
				max_lhand_step = lh_st
			if f >= f_return and f <= f_return + int(round(0.40 * float(fps))):
				if st > max_return_window_step:
					max_return_window_step = st
					worst_return_step_idx = f
					worst_return_bone = wb
		if sl > max_slip:
			max_slip = sl

		step_trace.append({
			"step": f,
			"t_sec": snappedf(t_sec, 0.0001),
			"current_anim": String(anim_player.current_animation),
			"max_bone_step_px": snappedf(st, 0.001),
			"worst_bone": wb,
			"right_hand_step_px": snappedf(rh_st, 0.001),
			"left_hand_step_px": snappedf(lh_st, 0.001),
			"right_hand_pos": [snappedf((snap["right_hand"].pos as Vector2).x, 0.01), snappedf((snap["right_hand"].pos as Vector2).y, 0.01)],
			"foot_slip_px": snappedf(sl, 0.001),
		})
		prev_snap = snap

		if capture_strip and (f % strip_stride == 0):
			await _capture_png(t_out.path_join("frame_%02d.png" % cap_idx))
			cap_idx += 1
		if f % strip_stride == 0 or (f >= f_enter - 2 and f <= f_enter + 10) or (f >= f_return - 2 and f <= f_return + 10):
			var mh := _check_live_mesh_health()
			tot_flip += int(mh.flipped)
			tot_deg += int(mh.degenerate)
			tot_unb += int(mh.unbound)
			tot_dbl += int(mh.double_transform)

		# Trigger crossfade AFTER snapshotting step f so exact clock t=0.60s & t=2.60s match across 30/60fps!
		if f == f_enter:
			anim_player.play(StringName(clip_mid), blend_sec)
		elif f == f_return:
			anim_player.play(&"idle", blend_sec)

	# Deterministic replay to capture exact worst step (k-1, k, k+1) AND return-to-idle worst step (r-1, r, r+1)!
	var want_by_step: Dictionary = {}
	for f_idx_v in [
		[maxi(0, worst_step_idx - 1), "worst_prev.png"],
		[worst_step_idx, "worst_step.png"],
		[mini(total_frames, worst_step_idx + 1), "worst_next.png"],
		[maxi(0, worst_return_step_idx - 1), "return_worst_prev.png"],
		[worst_return_step_idx, "return_worst_step.png"],
		[mini(total_frames, worst_return_step_idx + 1), "return_worst_next.png"],
	]:
		var sidx := int(f_idx_v[0])
		var fn := String(f_idx_v[1])
		if not want_by_step.has(sidx):
			want_by_step[sidx] = []
		(want_by_step[sidx] as Array).append(fn)

	_manual_reset()
	anim_player.play(&"idle")
	anim_player.seek(0.0, true)
	for f in range(total_frames + 1):
		if f > 0:
			anim_player.advance(dt)
		if want_by_step.has(f):
			for fn_v in want_by_step[f]:
				await _capture_png(t_out.path_join(String(fn_v)))
		if f == f_enter:
			anim_player.play(StringName(clip_mid), blend_sec)
		elif f == f_return:
			anim_player.play(&"idle", blend_sec)

	var tf := FileAccess.open(t_out.path_join("transition_step_trace.json"), FileAccess.WRITE)
	tf.store_string(JSON.stringify(step_trace, "  "))
	tf.close()

	return {
		"fps": fps,
		"blend_sec": blend_sec,
		"enter_step": f_enter,
		"return_step": f_return,
		"total_frames": total_frames,
		"captured_strip_pngs": cap_idx,
		"max_bone_step_px": snappedf(max_step, 0.001),
		"worst_step_index": worst_step_idx,
		"worst_step_t_sec": snappedf(float(worst_step_idx) * dt, 0.0001),
		"worst_bone": worst_bone_name,
		"max_right_hand_step_px": snappedf(max_rhand_step, 0.001),
		"max_left_hand_step_px": snappedf(max_lhand_step, 0.001),
		"return_window_max_step_px": snappedf(max_return_window_step, 0.001),
		"return_window_worst_step_index": worst_return_step_idx,
		"return_window_worst_t_sec": snappedf(float(worst_return_step_idx) * dt, 0.0001),
		"return_window_worst_bone": worst_return_bone,
		"max_foot_slip_px": snappedf(max_slip, 0.001),
		"total_flipped_triangles": tot_flip,
		"total_degenerate_triangles": tot_deg,
		"total_unbound_vertices": tot_unb,
		"total_double_transform_meshes": tot_dbl,
		"step_trace_count": step_trace.size(),
		"step_trace_file": "transition_step_trace.json",
	}

func _run_transition_dual_fps(clip_mid: String, t_base: String) -> Dictionary:
	var r30 := await _run_transition_at_fps(clip_mid, 30, t_base.path_join("fps_30"), true)
	var r60 := await _run_transition_at_fps(clip_mid, 60, t_base.path_join("fps_60"), true)
	return {
		"blend_sec": 0.25,
		"total_frames": int(r30.total_frames),
		"max_bone_step_px": float(r30.max_bone_step_px),
		"max_foot_slip_px": maxf(float(r30.max_foot_slip_px), float(r60.max_foot_slip_px)),
		"total_flipped_triangles": int(r30.total_flipped_triangles) + int(r60.total_flipped_triangles),
		"total_degenerate_triangles": int(r30.total_degenerate_triangles) + int(r60.total_degenerate_triangles),
		"total_unbound_vertices": int(r30.total_unbound_vertices) + int(r60.total_unbound_vertices),
		"total_double_transform_meshes": int(r30.total_double_transform_meshes) + int(r60.total_double_transform_meshes),
		"fps_30": r30,
		"fps_60": r60,
	}

func _capture_group_occlusion_and_protected(tag: String, gdir: String) -> Dictionary:
	DirAccess.make_dir_recursive_absolute(gdir)
	var snap := _snapshot_bones_canonical()
	_apply_variant("B_axilla_C_rear_hem")
	await _capture_png(gdir.path_join(tag + "_full.png"))

	var groups := {
		"left_arm": ["left_shoulder", "left_upper_arm", "left_forearm", "left_hand", "patch_left_upper_arm", "patch_left_upper_arm_elbow", "patch_left_hand_wrist"],
		"right_arm": ["right_shoulder", "right_upper_arm", "right_forearm", "right_hand", "patch_right_upper_arm", "patch_right_upper_arm_elbow", "patch_right_hand_wrist"],
		"torso_core": ["torso"],
		"left_leg": ["left_thigh", "left_shin", "left_boot", "patch_left_shin_knee"],
		"right_leg": ["right_thigh", "right_shin", "right_boot", "patch_right_shin_knee"],
		"face_only": ["face"],
		"head_and_hair": ["head", "face", "hair"],
	}
	for gk_v in groups.keys():
		var gk := String(gk_v)
		_set_only_meshes(groups[gk])
		await _capture_png(gdir.path_join(tag + "_" + gk + ".png"))
	_apply_variant("B_axilla_C_rear_hem")
	return _serialize_bone_xforms(snap)

func _validate_negative_specs() -> Dictionary:
	var neg_doc: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(bundle_dir.path_join("negative_anim_clips.json")))
	var cases_out: Dictionary = {}
	for case_k_v in neg_doc.keys():
		var case_k := String(case_k_v)
		var spec: Dictionary = neg_doc[case_k]
		var caught := false
		var reason := "none"
		for cname_v in spec.clips.keys():
			var cname := String(cname_v)
			var c: Dictionary = spec.clips[cname]
			if float(c.duration_sec) <= 0.0 or (c.tracks as Array).is_empty():
				caught = true
				reason = "empty_clip:" + cname
				break
			var present := {}
			for tr_v in c.tracks:
				var tr: Dictionary = tr_v
				var np := String(tr.node_path)
				var bpath := np.split(":")[0]
				if skeleton_2d.get_node_or_null(NodePath(bpath)) == null:
					caught = true
					reason = "invalid_bone_path:" + bpath
					break
				present[String(tr.bone_id)] = true
				var vals: Array = tr.values
				if vals.size() >= 2 and String(c.loop_mode) == "LOOP_LINEAR":
					if vals[0] is Array:
						var p0: Array = vals[0]
						var p1: Array = vals[vals.size() - 1]
						if Vector2(float(p0[0]), float(p0[1])).distance_to(Vector2(float(p1[0]), float(p1[1]))) > 0.5:
							caught = true
							reason = "loop_jump_pos:" + cname
							break
					else:
						if absf(rad_to_deg(float(vals[vals.size() - 1]) - float(vals[0]))) > 0.5:
							caught = true
							reason = "loop_jump_rot:" + cname
							break
			if caught:
				break
			if cname == "arm_raise" and not present.has("left_hand"):
				caught = true
				reason = "missing_required_track:arm_raise:left_hand"
				break
		cases_out[case_k] = {"caught": caught, "reason": reason}
	return {"cases": cases_out}

func _run_anim_suite() -> void:
	if DisplayServer.get_name() == "headless":
		push_error("M2-03 --run-anim-suite requires real GPU SubViewport.")
		get_tree().quit(2)
		return
	DirAccess.make_dir_recursive_absolute(out_dir)
	_apply_variant("B_axilla_C_rear_hem")
	_set_fringe_filter(false)

	var clips_report: Dictionary = {}
	for cname_v in anim_doc.clip_order:
		var cname := String(cname_v)
		var cdir := out_dir.path_join("clips").path_join(cname)
		DirAccess.make_dir_recursive_absolute(cdir)

		var r30 := await _run_10_loops_for_clip(cname, 30, false, cdir)
		var r60 := await _run_10_loops_for_clip(cname, 60, true, cdir)
		var diff_30_60 := _max_bone_pos_diff(r30._mid_snap, r60._mid_snap)

		# Play-from-start vs Seek-to-same-time at t = 0.7 * duration
		var dur: float = anim_player.get_animation(StringName(cname)).length
		var target_t := snappedf(dur * 0.7, 1.0 / 30.0)
		var steps_t := int(round(target_t * 30.0))
		_manual_reset()
		anim_player.play(StringName(cname))
		anim_player.seek(0.0, true)
		for _s in range(steps_t):
			anim_player.advance(1.0 / 30.0)
		var snap_play := _snapshot_bones_canonical()
		await _capture_png(cdir.path_join("play_target.png"))

		_manual_reset()
		anim_player.play(StringName(cname))
		anim_player.seek(float(steps_t) / 30.0, true)
		var snap_seek := _snapshot_bones_canonical()
		await _capture_png(cdir.path_join("seek_target.png"))
		var play_vs_seek := _max_bone_pos_diff(snap_play, snap_seek)

		# Equivalent mid-loop render on B_full
		_apply_variant("B_full")
		anim_player.play(StringName(cname))
		anim_player.seek(dur * 0.5, true)
		await _capture_png(cdir.path_join("bfull_mid.png"))
		_apply_variant("B_axilla_C_rear_hem")

		r30.erase("_mid_snap")
		r60.erase("_mid_snap")
		clips_report[cname] = {
			"duration_sec": dur,
			"fps_30": r30,
			"fps_60": r60,
			"play_vs_seek_max_bone_diff_px": snappedf(play_vs_seek, 0.0001),
			"fps30_vs_fps60_max_bone_diff_px": snappedf(diff_30_60, 0.0001),
		}

	# Transitions at BOTH 30 fps AND 60 fps with per-step traces and worst-step (k-1, k, k+1) PNGs!
	var tr_arm := await _run_transition_dual_fps("arm_raise", out_dir.path_join("transitions/idle_arm_idle"))
	var tr_wt := await _run_transition_dual_fps("weight_shift", out_dir.path_join("transitions/idle_weight_idle"))

	# Manual reset check
	_manual_reset()
	await _capture_png(out_dir.path_join("manual_reset_0.png"))

	# Group occlusion (cross-layer penetration) & bone-following protected interior audit at rest + animation peaks!
	var gdir := out_dir.path_join("group_occlusion")
	var g_xforms: Dictionary = {}
	_manual_reset()
	g_xforms["rest_0"] = await _capture_group_occlusion_and_protected("rest_0", gdir)
	anim_player.play(&"idle")
	anim_player.seek(1.2, true)
	g_xforms["idle_mid"] = await _capture_group_occlusion_and_protected("idle_mid", gdir)
	anim_player.play(&"arm_raise")
	anim_player.seek(1.0, true)
	g_xforms["arm_raise_peak"] = await _capture_group_occlusion_and_protected("arm_raise_peak", gdir)
	anim_player.play(&"weight_shift")
	anim_player.seek(0.6, true)
	g_xforms["weight_shift_left"] = await _capture_group_occlusion_and_protected("weight_shift_left", gdir)
	anim_player.play(&"weight_shift")
	anim_player.seek(1.8, true)
	g_xforms["weight_shift_right"] = await _capture_group_occlusion_and_protected("weight_shift_right", gdir)
	var gf := FileAccess.open(gdir.path_join("group_xforms.json"), FileAccess.WRITE)
	gf.store_string(JSON.stringify(g_xforms, "  "))
	gf.close()

	# Fringe vs Stationary Residual audit renders
	var fdir := out_dir.path_join("fringe_audit")
	DirAccess.make_dir_recursive_absolute(fdir)
	_manual_reset()
	_set_only_meshes(["residual"])
	await _capture_png(fdir.path_join("residual_only.png"))
	_apply_variant("B_axilla_C_rear_hem")

	anim_player.play(&"weight_shift")
	anim_player.seek(0.6, true)
	_set_fringe_filter(false)
	await _capture_png(fdir.path_join("weight_shift_peak_default.png"))
	_set_fringe_filter(true)
	await _capture_png(fdir.path_join("weight_shift_peak_fringe_on.png"))

	_manual_reset()
	(bones_by_id["left_thigh"] as Bone2D).rotation_degrees = -20.0
	_set_fringe_filter(false)
	await _capture_png(fdir.path_join("thigh_abduct_default.png"))
	_set_fringe_filter(true)
	await _capture_png(fdir.path_join("thigh_abduct_fringe_on.png"))

	_manual_reset()
	_set_fringe_filter(true)
	await _capture_png(fdir.path_join("rest_0_fringe_on.png"))
	_set_fringe_filter(false)

	# Negative fault-detection checks
	var neg_rep := _validate_negative_specs()
	var nf := FileAccess.open(out_dir.path_join("negative_checks_report.json"), FileAccess.WRITE)
	nf.store_string(JSON.stringify(neg_rep, "  "))
	nf.close()

	var final_rep := {
		"schema_version": String(anim_doc.schema_version),
		"renderer": RenderingServer.get_video_adapter_name(),
		"library_reloaded_from_disk_ok": library_reloaded_ok,
		"clips": clips_report,
		"transitions": {"idle_arm_idle": tr_arm, "idle_weight_idle": tr_wt},
	}
	var rf := FileAccess.open(out_dir.path_join("anim_runtime_report.json"), FileAccess.WRITE)
	rf.store_string(JSON.stringify(final_rep, "  "))
	rf.close()

	print("M2_03_ANIM_OK")
	get_tree().quit(0)

func _run_m202_regression() -> void:
	if DisplayServer.get_name() == "headless":
		push_error("M2-03 --run-m202-regression requires real GPU SubViewport.")
		get_tree().quit(2)
		return
	DirAccess.make_dir_recursive_absolute(out_dir)
	var poses_dir := out_dir.path_join("poses_39")
	var sweep_dir := out_dir.path_join("sweep_25")
	DirAccess.make_dir_recursive_absolute(poses_dir)
	DirAccess.make_dir_recursive_absolute(sweep_dir)

	# Save SubViewport reference render of reassembled.png
	if ref_poly != null:
		for mid_v in mesh_nodes.keys():
			(mesh_nodes[String(mid_v)] as Polygon2D).visible = false
		ref_poly.visible = true
		await _capture_png(out_dir.path_join("rest_ref_reassembled.png"))
		ref_poly.visible = false

	_apply_variant("B_axilla_C_rear_hem")
	_set_fringe_filter(false)

	var poses_doc: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(bundle_dir.path_join("poses.json")))
	var sweep_doc: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(bundle_dir.path_join("codex_sweep_poses.json")))

	var total_saved := 0
	for set_spec in [
		{"name": "poses_39", "list": poses_doc.poses, "dir": poses_dir, "trace": "regression_poses_39_trace.json"},
		{"name": "sweep_25", "list": sweep_doc.poses, "dir": sweep_dir, "trace": "regression_sweep_25_trace.json"},
	]:
		var plist: Array = set_spec.list
		var sdir := String(set_spec.dir)
		var traces: Dictionary = {}
		var errors: Array = []
		var max_ret_drift := 0.0
		for p_v in plist:
			var pose: Dictionary = p_v
			var pid := String(pose.id)
			_apply_pose_dict(pose)
			await _capture_png(sdir.path_join(pid + ".png"))
			total_saved += 1
			var res := _evaluate_pose_live_for_regression(pose)
			traces[pid] = res
			if not bool(res.child_follows_parent_ok):
				errors.append("child_did_not_follow:" + pid)
			if not bool(res.opposite_side_still_ok):
				errors.append("opposite_moved:" + pid)
			if int(res.mesh_totals.flipped_triangles) > 0 or int(res.mesh_totals.degenerate_triangles) > 0:
				errors.append("mesh_triangle_violation:" + pid)
			if int(res.mesh_totals.unbound_vertices) > 0 or int(res.mesh_totals.double_transform_meshes) > 0:
				errors.append("mesh_binding_violation:" + pid)
			if pid == "rest_0_after_cycle":
				for bid_v in bones_by_id.keys():
					var bid := String(bid_v)
					var d := _bone_canonical_xform(bones_by_id[bid]).origin.distance_to(bone_rest_global_pos[bid])
					if d > max_ret_drift:
						max_ret_drift = d

		var tdoc := {
			"variant_id": "B_axilla_C_rear_hem",
			"renderer": RenderingServer.get_video_adapter_name(),
			"pose_count": plist.size(),
			"max_return_to_rest_bone_drift_px": snappedf(max_ret_drift, 0.0001),
			"all_ok": errors.is_empty(),
			"errors": errors,
			"poses": traces,
		}
		var f := FileAccess.open(out_dir.path_join(String(set_spec.trace)), FileAccess.WRITE)
		f.store_string(JSON.stringify(tdoc, "  "))
		f.close()

	print("M2_03_REGRESSION_OK ", total_saved)
	get_tree().quit(0)

func _run_verify_ref_margin(ref_dims: Vector2i) -> void:
	DirAccess.make_dir_recursive_absolute(out_dir)
	_apply_variant("B_axilla_C_rear_hem")
	var items := [
		{"id": "idle_mid", "clip": "idle", "t": 1.2},
		{"id": "arm_raise_peak", "clip": "arm_raise", "t": 1.0},
		{"id": "weight_shift_left", "clip": "weight_shift", "t": 0.6},
		{"id": "weight_shift_right", "clip": "weight_shift", "t": 1.8},
	]
	for it in items:
		_manual_reset()
		anim_player.play(StringName(String(it.clip)))
		anim_player.seek(float(it.t), true)
		await _capture_png(out_dir.path_join(String(it.id) + ".png"))
	var rep := {"ref_canvas_px": [ref_dims.x, ref_dims.y], "expanded_canvas_px": [exp_dims.x, exp_dims.y], "items": items}
	var f := FileAccess.open(out_dir.path_join("ref_margin_report.json"), FileAccess.WRITE)
	f.store_string(JSON.stringify(rep, "  "))
	f.close()
	print("M2_03_REF_MARGIN_OK ", items.size())
	get_tree().quit(0)

# ---------------------------------------------------------------------------
# Interactive Viewer UI (Play/Pause, Scrub, Loop, Clip, Transitions, Speed, Reset, Fringe toggle)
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
	clip_menu = OptionButton.new()
	variant_menu = OptionButton.new()
	speed_menu = OptionButton.new()
	play_btn = Button.new()
	loop_btn = CheckButton.new()
	scrub_slider = HSlider.new()
	trans_arm_btn = Button.new()
	trans_weight_btn = Button.new()
	reset_btn = Button.new()
	show_bones_btn = CheckButton.new()
	show_mesh_btn = CheckButton.new()
	show_crop_btn = CheckButton.new()
	bg_toggle_btn = CheckButton.new()
	fringe_btn = CheckButton.new()
	info_label = Label.new()

	RenderingServer.set_default_clear_color(Color("101620"))
	add_child(pane)
	pane.position = Vector2(18, 18)
	pane.custom_minimum_size.x = 310
	pane.add_theme_constant_override("separation", 7)

	_label_for("M2-03 · ANIMATIONPLAYER FRONT", MINT, 18)
	_label_for("Chọn clip (AnimationLibrary):", Color("c9d7e8"), 13)
	for cn_v in anim_doc.clip_order:
		clip_menu.add_item(String(anim_doc.clips[String(cn_v)].label_vi))
	clip_menu.item_selected.connect(func(i: int):
		current_clip = String(anim_doc.clip_order[i])
		var dur: float = anim_player.get_animation(StringName(current_clip)).length
		scrub_slider.max_value = dur
		if is_playing:
			anim_player.play(StringName(current_clip), 0.25)
		else:
			anim_player.play(StringName(current_clip))
			anim_player.pause()
			anim_player.seek(0.0, true)
			scrub_slider.set_value_no_signal(0.0)
		_refresh_info()
	)
	pane.add_child(clip_menu)

	play_btn.text = "Phát / Tạm dừng"
	play_btn.pressed.connect(func():
		if is_playing:
			anim_player.pause()
			is_playing = false
		else:
			anim_player.speed_scale = speed_scale_val
			anim_player.play(StringName(current_clip))
			is_playing = true
		_refresh_info()
	)
	pane.add_child(play_btn)

	_label_for("Tua thời gian (giây):", Color("b8c6d8"), 12)
	scrub_slider.min_value = 0.0
	scrub_slider.max_value = 2.4
	scrub_slider.step = 0.01
	scrub_slider.value = 0.0
	scrub_slider.value_changed.connect(func(v: float):
		is_playing = false
		anim_player.play(StringName(current_clip))
		anim_player.pause()
		anim_player.seek(v, true)
		_refresh_info()
		queue_redraw()
	)
	pane.add_child(scrub_slider)

	loop_btn.text = "Lặp liên tục (LOOP_LINEAR)"
	loop_btn.button_pressed = true
	loop_btn.toggled.connect(func(on: bool):
		loop_enabled = on
		for cn_v in anim_doc.clip_order:
			var a := anim_player.get_animation(StringName(String(cn_v)))
			a.loop_mode = Animation.LOOP_LINEAR if on else Animation.LOOP_NONE
	)
	pane.add_child(loop_btn)

	_label_for("Tốc độ phát:", Color("c9d7e8"), 12)
	for sp in ["0.5×", "1.0×", "1.5×", "2.0×"]:
		speed_menu.add_item(sp)
	speed_menu.select(1)
	speed_menu.item_selected.connect(func(i: int):
		var vals := [0.5, 1.0, 1.5, 2.0]
		speed_scale_val = vals[i]
		anim_player.speed_scale = speed_scale_val
	)
	pane.add_child(speed_menu)

	trans_arm_btn.text = "Chuyển mượt → arm_raise (blend 0.25s)"
	trans_arm_btn.pressed.connect(func():
		current_clip = "arm_raise"
		clip_menu.select(1)
		anim_player.play(&"arm_raise", 0.25)
		is_playing = true
	)
	pane.add_child(trans_arm_btn)

	trans_weight_btn.text = "Chuyển mượt → weight_shift (blend 0.25s)"
	trans_weight_btn.pressed.connect(func():
		current_clip = "weight_shift"
		clip_menu.select(2)
		anim_player.play(&"weight_shift", 0.25)
		is_playing = true
	)
	pane.add_child(trans_weight_btn)

	_label_for("Biến thể cố định:", Color("c9d7e8"), 12)
	for v_v in meshes_doc.variants:
		variant_menu.add_item(String(v_v))
	variant_menu.select(2)
	variant_menu.item_selected.connect(func(i: int): _apply_variant(String(meshes_doc.variants[i])))
	pane.add_child(variant_menu)

	show_bones_btn.text = "Hiện cây xương Skeleton2D"
	show_bones_btn.button_pressed = true
	show_bones_btn.toggled.connect(func(on: bool): show_bones_overlay = on; queue_redraw())
	pane.add_child(show_bones_btn)

	show_mesh_btn.text = "Hiện lưới tam giác Polygon2D"
	show_mesh_btn.button_pressed = false
	show_mesh_btn.toggled.connect(func(on: bool): show_mesh_overlay = on; queue_redraw())
	pane.add_child(show_mesh_btn)

	show_crop_btn.text = "Hiện khung chuẩn 349×887 (viền đỏ)"
	show_crop_btn.button_pressed = true
	show_crop_btn.toggled.connect(func(on: bool): show_crop_box = on; queue_redraw())
	pane.add_child(show_crop_btn)

	bg_toggle_btn.text = "Nền tối (#1A1E28) / Nền sáng"
	bg_toggle_btn.button_pressed = true
	bg_toggle_btn.toggled.connect(func(on: bool): dark_background = on; queue_redraw())
	pane.add_child(bg_toggle_btn)

	fringe_btn.text = "Lọc viền sáng trong đùi (nhánh tùy chọn)"
	fringe_btn.button_pressed = false
	fringe_btn.toggled.connect(func(on: bool): _set_fringe_filter(on); queue_redraw())
	pane.add_child(fringe_btn)

	reset_btn.text = "Đặt lại thủ công (khớp nghỉ 0° M2-02)"
	reset_btn.pressed.connect(func():
		_manual_reset()
		scrub_slider.set_value_no_signal(0.0)
		_refresh_info()
	)
	pane.add_child(reset_btn)

	info_label.add_theme_color_override("font_color", Color("e6eef8"))
	info_label.add_theme_font_size_override("font_size", 12)
	pane.add_child(info_label)
	_refresh_info()

func _refresh_info() -> void:
	if info_label == null:
		return
	var slip := _current_foot_slip_px()
	var t_cur := anim_player.current_animation_position if anim_player != null and anim_player.current_animation != "" else 0.0
	info_label.text = "Clip: %s · t=%.2fs · %s\nBiến thể: %s · Lọc viền: %s\nTrượt chân: %.2f px · Lib reload: %s" % [
		current_clip, t_cur, "Đang phát" if is_playing else "Tạm dừng",
		current_variant, "BẬT" if fringe_filter_enabled else "TẮT",
		slip, str(library_reloaded_ok),
	]

func _process(_delta: float) -> void:
	if mode == "viewer" and is_playing and anim_player != null:
		scrub_slider.set_value_no_signal(anim_player.current_animation_position)
		_refresh_info()
		queue_redraw()

func _draw() -> void:
	if mode in ["run_anim_suite", "run_m202_regression", "verify_ref_margin"] or rig_vp == null:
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
	if show_bones_overlay:
		for b_v in rig_spec.bones:
			var b: Dictionary = b_v
			var bone: Bone2D = bones_by_id[String(b.id)]
			var p0 := origin + bone.global_position * sc
			var tail_local := Vector2(cos(float(b.bone_angle_rad)), sin(float(b.bone_angle_rad))) * float(b.bone_length_px)
			var p1 := origin + (bone.global_transform * tail_local) * sc
			var col := Color("f0554b") if String(b.body_side) == "left" else (Color("4ba5f5") if String(b.body_side) == "right" else GOLD)
			draw_line(p0, p1, col, 2.2)
			draw_circle(p0, 4.0, MINT if String(b.visibility_status) == "observed" else GOLD)

func _run_ui_check() -> void:
	for ci in range(clip_menu.item_count):
		clip_menu.select(ci)
		clip_menu.item_selected.emit(ci)
		await get_tree().process_frame
	play_btn.pressed.emit()
	await get_tree().process_frame
	speed_menu.select(2)
	speed_menu.item_selected.emit(2)
	await get_tree().process_frame
	scrub_slider.value = 0.8
	await get_tree().process_frame
	trans_arm_btn.pressed.emit()
	await get_tree().process_frame
	trans_weight_btn.pressed.emit()
	await get_tree().process_frame
	loop_btn.button_pressed = false
	loop_btn.button_pressed = true
	fringe_btn.button_pressed = true
	await get_tree().process_frame
	fringe_btn.button_pressed = false
	bg_toggle_btn.button_pressed = false
	show_bones_btn.button_pressed = false
	await get_tree().process_frame
	reset_btn.pressed.emit()
	await get_tree().process_frame
	for bid_v in bones_by_id.keys():
		var bid := String(bid_v)
		if _bone_canonical_xform(bones_by_id[bid]).origin.distance_to(bone_rest_global_pos[bid]) > 0.01:
			push_error("M2-03 UI reset failed on bone " + bid)
			get_tree().quit(5)
			return
	print("M2_03_UI_OK")
	get_tree().quit(0)
