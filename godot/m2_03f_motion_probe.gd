extends SceneTree

# M2-03F v1 · Headless Godot Runtime 48-Frame Motion & Mesh-Health Probe (front_fix1).
# Runs offline in `--headless` mode on an isolated staged bundle copy without modifying
# Studio, rigs, textures, or prior runs.
#
# CLI usage:
#   Godot_v4.7.2-stable_win64_console.exe --headless --path godot --script res://m2_03f_motion_probe.gd -- <bundle_dir> <poses_json> <out_trace_json>

const VARIANT_ID := "B_axilla_C_rear_hem"
const EXCLUDED_MODE_C_THIGH_PATCHES: Array[String] = [
	"patch_left_thigh_under_hem_C",
	"patch_right_thigh_under_hem_C",
]


func _initialize() -> void:
	call_deferred("_run")


func _fail(msg: String, code: int = 2) -> void:
	printerr("[M2-03F GODOT ERROR] " + msg)
	quit(code)


func _read_json_file(path: String) -> Variant:
	if not FileAccess.file_exists(path):
		return null
	var txt := FileAccess.get_file_as_string(path)
	return JSON.parse_string(txt)


func _run() -> void:
	var args := OS.get_cmdline_user_args()
	if args.size() < 3:
		_fail("Usage: -- <bundle_dir> <poses_json> <out_trace_json>", 4)
		return

	var bundle_dir := String(args[0])
	var poses_json_path := String(args[1])
	var out_trace_path := String(args[2])

	var rig_spec_v = _read_json_file(bundle_dir.path_join("rig_spec.json"))
	var meshes_doc_v = _read_json_file(bundle_dir.path_join("meshes.json"))
	var poses_doc_v = _read_json_file(poses_json_path)

	if not (rig_spec_v is Dictionary) or not (meshes_doc_v is Dictionary) or not (poses_doc_v is Dictionary):
		_fail("Failed to load rig_spec.json, meshes.json, or poses json.", 5)
		return

	var rig_spec: Dictionary = rig_spec_v
	var meshes_doc: Dictionary = meshes_doc_v
	var poses_doc: Dictionary = poses_doc_v

	var vp_spec: Dictionary = rig_spec.get("viewport_spec", {})
	var off_arr: Array = vp_spec.get("rig_origin_offset_px", [158.0, 24.0])
	var rig_offset := Vector2(float(off_arr[0]), float(off_arr[1]))

	var rig_origin := Node2D.new()
	rig_origin.name = "RigOrigin"
	rig_origin.position = rig_offset
	rig_origin.scale = Vector2.ONE
	root.add_child(rig_origin)

	var skeleton_2d := Skeleton2D.new()
	skeleton_2d.name = "Skeleton2D"
	rig_origin.add_child(skeleton_2d)

	var bones_by_id: Dictionary = {}
	var bone_path_to_id: Dictionary = {}
	var bone_rest_local_pos: Dictionary = {}
	var bone_rest_local_rot: Dictionary = {}
	var bone_spec_by_id: Dictionary = {}

	var bones_arr: Array = rig_spec.get("bones", [])
	if bones_arr.is_empty():
		rig_origin.queue_free()
		_fail("rig_spec.json contains no bones.", 6)
		return

	for b_v in bones_arr:
		var b: Dictionary = b_v
		var bid := String(b["id"])
		bone_spec_by_id[bid] = b
		var bone := Bone2D.new()
		bone.name = bid
		var lp := Vector2(float(b["rest_local_position"][0]), float(b["rest_local_position"][1]))
		var lr := float(b.get("rest_local_rotation_rad", 0.0))
		bone.position = lp
		bone.rotation = lr
		bone.rest = bone.transform
		bone.set_autocalculate_length_and_angle(false)
		bone.set_length(float(b.get("bone_length_px", 16.0)))
		bone.set_bone_angle(float(b.get("bone_angle_rad", 0.0)))
		if b["parent"] == null:
			skeleton_2d.add_child(bone)
		else:
			var parent_id := String(b["parent"])
			if not bones_by_id.has(parent_id):
				rig_origin.queue_free()
				_fail("Missing parent bone '" + parent_id + "' for '" + bid + "'", 7)
				return
			(bones_by_id[parent_id] as Bone2D).add_child(bone)
		bones_by_id[bid] = bone
		bone_path_to_id[String(b["skeleton_node_path"])] = bid
		bone_rest_local_pos[bid] = lp
		bone_rest_local_rot[bid] = lr

	var skinned_root := Node2D.new()
	skinned_root.name = "SkinnedMeshes"
	rig_origin.add_child(skinned_root)

	var meshes_map: Dictionary = meshes_doc.get("meshes", {})
	var mesh_ids: Array[String] = []
	for mid_v in meshes_map.keys():
		var mid := String(mid_v)
		var ms: Dictionary = meshes_map[mid]
		var vars: Array = ms.get("variants", [])
		if not vars.has(VARIANT_ID):
			continue
		if EXCLUDED_MODE_C_THIGH_PATCHES.has(mid):
			continue
		mesh_ids.append(mid)
	mesh_ids.sort()

	var mesh_nodes: Dictionary = {}
	var mesh_triangles: Dictionary = {}

	for mid in mesh_ids:
		var ms: Dictionary = meshes_map[mid]
		var poly := Polygon2D.new()
		poly.name = "Poly_" + mid
		var vl: Array = ms["vertices_local"]
		var ul: Array = ms["uv_px"]
		if vl.is_empty() or vl.size() != ul.size():
			rig_origin.queue_free()
			_fail("Invalid vertex count for mesh: " + mid, 8)
			return
		var v_local := PackedVector2Array()
		var uv_arr := PackedVector2Array()
		v_local.resize(vl.size())
		uv_arr.resize(ul.size())
		for vi in range(vl.size()):
			v_local[vi] = Vector2(float(vl[vi][0]), float(vl[vi][1]))
			uv_arr[vi] = Vector2(float(ul[vi][0]), float(ul[vi][1]))
		poly.polygon = v_local
		poly.uv = uv_arr

		var tris: Array = ms["triangles"]
		mesh_triangles[mid] = tris
		var polys_arr: Array = []
		for t_v in tris:
			var t: Array = t_v
			polys_arr.append(PackedInt32Array([int(t[0]), int(t[1]), int(t[2])]))
		poly.polygons = polys_arr

		if bool(ms["skeleton_bound"]):
			skinned_root.add_child(poly)
			poly.skeleton = poly.get_path_to(skeleton_2d)
			poly.clear_bones()
			var bw: Dictionary = ms["bone_weights"]
			var bw_keys := bw.keys()
			bw_keys.sort()
			for bk_v in bw_keys:
				var bk := String(bk_v)
				var b_path := String(bone_spec_by_id[bk]["skeleton_node_path"])
				var w_raw: Array = bw[bk]
				var w_pf := PackedFloat32Array()
				w_pf.resize(w_raw.size())
				for wi in range(w_raw.size()):
					w_pf[wi] = float(w_raw[wi])
				poly.add_bone(NodePath(b_path), w_pf)
		else:
			poly.skeleton = NodePath("")
			var attach_id := String(ms["attach_bone"])
			(bones_by_id[attach_id] as Bone2D).add_child(poly)

		mesh_nodes[mid] = poly

	await process_frame

	var rig_inv_rest := rig_origin.global_transform.affine_inverse()
	var rest_global_xform: Dictionary = {}
	for bid_v in bones_by_id.keys():
		var bid := String(bid_v)
		rest_global_xform[bid] = rig_inv_rest * (bones_by_id[bid] as Bone2D).global_transform

	var poses: Array = poses_doc.get("poses", [])
	if poses.is_empty():
		rig_origin.queue_free()
		_fail("Poses JSON contains no poses.", 9)
		return

	var frames_out: Array = []
	for step_idx in range(poses.size()):
		var pose: Dictionary = poses[step_idx]
		var pose_id := String(pose["id"])

		for bid_v in bones_by_id.keys():
			var bid := String(bid_v)
			var b: Bone2D = bones_by_id[bid]
			b.position = bone_rest_local_pos[bid]
			b.rotation = bone_rest_local_rot[bid]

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

		await process_frame

		var rig_inv := rig_origin.global_transform.affine_inverse()
		var bone_delta: Dictionary = {}
		var bone_glob_pos: Dictionary = {}
		for bid_v in bones_by_id.keys():
			var bid := String(bid_v)
			var cur_canon: Transform2D = rig_inv * (bones_by_id[bid] as Bone2D).global_transform
			bone_delta[bid] = cur_canon * (rest_global_xform[bid] as Transform2D).affine_inverse()
			bone_glob_pos[bid] = [cur_canon.origin.x, cur_canon.origin.y]

		var tot_flip := 0
		var tot_deg := 0
		var tot_unb := 0
		var tot_dbl := 0
		var meshes_step_out: Dictionary = {}

		for mid in mesh_ids:
			var poly: Polygon2D = mesh_nodes[mid]
			if (poly.get_parent() is Bone2D) and (poly.skeleton != NodePath("")):
				tot_dbl += 1
			var verts: PackedVector2Array = poly.polygon
			var n_v := verts.size()
			var def_v := PackedVector2Array()
			def_v.resize(n_v)
			var coords_out: Array = []
			coords_out.resize(n_v)

			if poly.skeleton != NodePath(""):
				var bc := poly.get_bone_count()
				var b_ids: Array[String] = []
				var b_weights: Array[PackedFloat32Array] = []
				for bi in range(bc):
					var bp := String(poly.get_bone_path(bi))
					b_ids.append(String(bone_path_to_id[bp]))
					b_weights.append(poly.get_bone_weights(bi))
				for vi in range(n_v):
					var rp: Vector2 = verts[vi]
					var acc := Vector2.ZERO
					var wsum := 0.0
					for bi in range(bc):
						var wv: float = b_weights[bi][vi]
						if wv > 0.0:
							acc += ((bone_delta[b_ids[bi]] as Transform2D) * rp) * wv
							wsum += wv
					if wsum <= 1e-4 or absf(wsum - 1.0) > 1e-3:
						tot_unb += 1
					if not (is_finite(acc.x) and is_finite(acc.y)):
						rig_origin.queue_free()
						_fail("Non-finite vertex at step " + str(step_idx) + " mesh " + mid, 10)
						return
					def_v[vi] = acc
					coords_out[vi] = [acc.x, acc.y]
			else:
				var poly_canon: Transform2D = rig_inv * poly.global_transform
				for vi in range(n_v):
					var dp: Vector2 = poly_canon * verts[vi]
					if not (is_finite(dp.x) and is_finite(dp.y)):
						rig_origin.queue_free()
						_fail("Non-finite rigid vertex at step " + str(step_idx) + " mesh " + mid, 11)
						return
					def_v[vi] = dp
					coords_out[vi] = [dp.x, dp.y]

			for t_v in mesh_triangles[mid]:
				var t: Array = t_v
				var a: Vector2 = def_v[int(t[0])]
				var b_pt: Vector2 = def_v[int(t[1])]
				var c: Vector2 = def_v[int(t[2])]
				var area := 0.5 * ((b_pt.x - a.x) * (c.y - a.y) - (b_pt.y - a.y) * (c.x - a.x))
				if area < -1e-6:
					tot_flip += 1
				elif absf(area) <= 1e-6:
					tot_deg += 1

			meshes_step_out[mid] = coords_out

		frames_out.append({
			"step": step_idx,
			"pose_id": pose_id,
			"mesh_health": {
				"flipped": tot_flip,
				"degenerate": tot_deg,
				"unbound": tot_unb,
				"double_transform": tot_dbl,
			},
			"bone_global_positions": bone_glob_pos,
			"meshes": meshes_step_out,
		})

	var payload := {
		"probe_version": "m2_03f_godot_probe_v1",
		"godot_version": Engine.get_version_info().get("string", "unknown"),
		"display_driver": DisplayServer.get_name(),
		"variant": VARIANT_ID,
		"measurement_method": "godot_headless_runtime_bone2d_global_transform_and_polygon2d_live_weights",
		"mesh_ids": mesh_ids,
		"pose_count": poses.size(),
		"frames": frames_out,
	}

	var parent_dir := out_trace_path.get_base_dir()
	if not parent_dir.is_empty():
		DirAccess.make_dir_recursive_absolute(parent_dir)
	var f := FileAccess.open(out_trace_path, FileAccess.WRITE)
	if f == null:
		rig_origin.queue_free()
		_fail("Failed to open output trace for writing: " + out_trace_path, 12)
		return
	f.store_string(JSON.stringify(payload))
	f.close()

	print("M2_03F_GODOT_OK poses=" + str(poses.size()) + " meshes=" + str(mesh_ids.size()) + " driver=" + DisplayServer.get_name())
	rig_origin.queue_free()
	quit(0)
