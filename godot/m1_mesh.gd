extends Control

const MINT := Color("60e5c1")
const GOLD := Color("ffc97a")
const MESH_COLOR := Color(0.35, 0.92, 0.78, 0.72)
const ANCHOR_COLOR := Color(1.0, 0.78, 0.30, 0.95)
const BONE_COLOR := Color(1.0, 0.48, 0.42, 0.90)

var bundle_root: String = ""
var render_out_root: String = ""
var manifest: Dictionary = {}
var subject_order: Array = []
var current_subject_id: String = ""
var current_preset_idx: int = 0

# Loaded subject assets
var subj_data: Dictionary = {}
var dims: Vector2i = Vector2i.ZERO
var imgs: Dictionary = {}
var raw_bytes: Dictionary = {}
var rest_verts: PackedVector2Array = PackedVector2Array()
var tris: PackedInt32Array = PackedInt32Array()
var tri_rest_areas: PackedFloat32Array = PackedFloat32Array()
var arm_weights: Array = [] # Array of Array[4 floats]
var u_cloth: PackedFloat32Array = PackedFloat32Array()

# Live render state
var left_tex: ImageTexture = null
var right_tex: ImageTexture = null
var last_def_verts: PackedVector2Array = PackedVector2Array()
var last_pivots: Array = []
var last_geom_stats: Dictionary = {}
var heading: String = ""
var tau_val: float = 0.0
var checking: bool = false
var ui_checking: bool = false

# UI controls
var pane := VBoxContainer.new()
var subject_menu := OptionButton.new()
var preset_menu := OptionButton.new()
var play_btn := CheckButton.new()
var show_mesh_btn := CheckButton.new()
var show_anchors_btn := CheckButton.new()
var reset_btn := Button.new()
var time_slider := HSlider.new()
var info_label := Label.new()

func _load_png(subj_id: String, name: String) -> Image:
    var p := bundle_root.path_join(subj_id).path_join(name + ".png")
    var im := Image.load_from_file(p)
    im.convert(Image.FORMAT_RGBA8)
    return im

func _load_subject(subj_id: String) -> void:
    current_subject_id = subj_id
    subj_data = manifest.subjects[subj_id]
    dims = Vector2i(int(subj_data.canvas[0]), int(subj_data.canvas[1]))
    imgs.clear()
    raw_bytes.clear()

    var base_names: Array = ["reassembled", "below", "above", "fixed"]
    if subj_data.kind == "arm_chain":
        base_names.append_array([
            "upper_arm", "forearm", "hand",
            "ext_upper_arm", "ext_forearm", "ext_hand",
            "ext_shoulder", "arm_surface"
        ])
    else:
        base_names.append_array(["rear_hem", "extension", "rear_hem_full"])

    for k: String in base_names:
        var im := _load_png(subj_id, k)
        imgs[k] = im
        raw_bytes[k] = im.get_data()

    # Load mesh vertices, triangles, rest areas, weights / cloth u
    var mesh_dict: Dictionary = subj_data.mesh
    var v_list: Array = mesh_dict.vertices
    rest_verts = PackedVector2Array()
    rest_verts.resize(v_list.size())
    for i in range(v_list.size()):
        rest_verts[i] = Vector2(float(v_list[i][0]), float(v_list[i][1]))

    var t_list: Array = mesh_dict.triangles
    tris = PackedInt32Array()
    tris.resize(t_list.size() * 3)
    tri_rest_areas = PackedFloat32Array()
    tri_rest_areas.resize(t_list.size())
    for ti in range(t_list.size()):
        var i0 := int(t_list[ti][0])
        var i1 := int(t_list[ti][1])
        var i2 := int(t_list[ti][2])
        tris[ti * 3] = i0
        tris[ti * 3 + 1] = i1
        tris[ti * 3 + 2] = i2
        var a := rest_verts[i0]
        var b := rest_verts[i1]
        var c := rest_verts[i2]
        tri_rest_areas[ti] = 0.5 * ((b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x))

    arm_weights = []
    u_cloth = PackedFloat32Array()
    if subj_data.kind == "arm_chain":
        arm_weights = mesh_dict.weights.duplicate()
    else:
        var ul: Array = mesh_dict.u_cloth
        u_cloth.resize(ul.size())
        for i in range(ul.size()):
            u_cloth[i] = float(ul[i])

    preset_menu.clear()
    var presets: Array = subj_data.presets
    for p: Dictionary in presets:
        preset_menu.add_item(String(p.label))
    current_preset_idx = clampi(current_preset_idx, 0, presets.size() - 1)
    preset_menu.select(current_preset_idx)

func _eval_arm_angles(preset: Dictionary, tau: float) -> Array:
    if tau <= 1e-9 or absf(tau - 1.0) <= 1e-9:
        return [0.0, 0.0, 0.0]
    var two_pi_t := 2.0 * PI * tau
    var a0 := float(preset.amp_shoulder) * sin(two_pi_t)
    var win := sin(PI * tau) if bool(preset.get("windowed_child", false)) else 1.0
    var a1 := float(preset.amp_elbow) * sin(two_pi_t - float(preset.phase_elbow)) * win
    var a2 := float(preset.amp_wrist) * sin(two_pi_t - float(preset.phase_wrist)) * win
    return [a0, a1, a2]

func _eval_cloth_angle(preset: Dictionary, u: float, tau: float) -> float:
    if tau <= 1e-9 or absf(tau - 1.0) <= 1e-9:
        return 0.0
    var env := pow(maxf(0.0, sin(PI * tau)), float(preset.env_exp))
    var decay := exp(-float(preset.damping) * tau)
    var uu := clampf(u, 0.0, 1.0)
    return float(preset.theta_max_deg) * pow(uu, float(preset.u_exp)) * env * decay * sin(2.0 * PI * tau - float(preset.phi_lag_rad) * uu)

func _rot_transform(pivot: Vector2, deg: float) -> Transform2D:
    var t := Transform2D(deg_to_rad(deg), Vector2.ZERO)
    t.origin = pivot - t * pivot
    return t

# Deterministic CPU rigid transform (shared by viewer and headless check)
func _transform_rigid_cpu(src_key: String, xform: Transform2D) -> Image:
    var src_img: Image = imgs[src_key]
    var w := dims.x
    var h := dims.y
    var used := src_img.get_used_rect()
    var out_bytes := PackedByteArray()
    out_bytes.resize(w * h * 4)
    if not used.has_area():
        return Image.create_from_data(w, h, false, Image.FORMAT_RGBA8, out_bytes)
    var src_b: PackedByteArray = raw_bytes[src_key]
    var inv := xform.affine_inverse()
    var full_rect := Rect2i(Vector2i.ZERO, dims)
    var box := Rect2i(xform * Rect2(used)).grow(2).intersection(full_rect)
    var y0 := box.position.y
    var y1 := box.end.y
    var x0 := box.position.x
    var x1 := box.end.x
    var ix_x := inv.x.x
    var ix_y := inv.x.y
    var iy_x := inv.y.x
    var iy_y := inv.y.y
    var io_x := inv.origin.x
    var io_y := inv.origin.y
    for y in range(y0, y1):
        var base_sx := iy_x * float(y) + io_x
        var base_sy := iy_y * float(y) + io_y
        var row_o := y * w
        for x in range(x0, x1):
            var sx := int(round(ix_x * float(x) + base_sx))
            var sy := int(round(ix_y * float(x) + base_sy))
            if sx >= 0 and sx < w and sy >= 0 and sy < h:
                var so := (sy * w + sx) * 4
                if src_b[so + 3] > 0:
                    var doff := (row_o + x) * 4
                    out_bytes[doff] = src_b[so]
                    out_bytes[doff + 1] = src_b[so + 1]
                    out_bytes[doff + 2] = src_b[so + 2]
                    out_bytes[doff + 3] = src_b[so + 3]
    return Image.create_from_data(w, h, false, Image.FORMAT_RGBA8, out_bytes)

# Deterministic CPU barycentric triangle-mesh rasterizer (shared by viewer and headless check)
func _rasterize_mesh_cpu(src_key: String, def_verts: PackedVector2Array) -> Image:
    var w := dims.x
    var h := dims.y
    var out_bytes := PackedByteArray()
    out_bytes.resize(w * h * 4)
    var src_img: Image = imgs[src_key]
    var src_used := src_img.get_used_rect()
    if not src_used.has_area():
        return Image.create_from_data(w, h, false, Image.FORMAT_RGBA8, out_bytes)
    var su_x0 := float(src_used.position.x - 1)
    var su_y0 := float(src_used.position.y - 1)
    var su_x1 := float(src_used.end.x + 1)
    var su_y1 := float(src_used.end.y + 1)
    var src_b: PackedByteArray = raw_bytes[src_key]
    var n_tris := tris.size() / 3
    for ti in range(n_tris):
        var i0 := tris[ti * 3]
        var i1 := tris[ti * 3 + 1]
        var i2 := tris[ti * 3 + 2]
        var ra := rest_verts[i0]
        var rb := rest_verts[i1]
        var rc := rest_verts[i2]
        if maxf(ra.x, maxf(rb.x, rc.x)) < su_x0 or minf(ra.x, minf(rb.x, rc.x)) > su_x1:
            continue
        if maxf(ra.y, maxf(rb.y, rc.y)) < su_y0 or minf(ra.y, minf(rb.y, rc.y)) > su_y1:
            continue
        var a := def_verts[i0]
        var b := def_verts[i1]
        var c := def_verts[i2]
        var denom := (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x)
        if denom <= 1e-6:
            continue
        var inv_d := 1.0 / denom
        var min_x := maxi(0, int(floor(minf(a.x, minf(b.x, c.x)))))
        var max_x := mini(w - 1, int(ceil(maxf(a.x, maxf(b.x, c.x)))))
        var min_y := maxi(0, int(floor(minf(a.y, minf(b.y, c.y)))))
        var max_y := mini(h - 1, int(ceil(maxf(a.y, maxf(b.y, c.y)))))
        var dl1_dx := (c.y - a.y) * inv_d
        var dl1_dy := -(c.x - a.x) * inv_d
        var dl2_dx := -(b.y - a.y) * inv_d
        var dl2_dy := (b.x - a.x) * inv_d
        var rba_x := rb.x - ra.x
        var rba_y := rb.y - ra.y
        var rca_x := rc.x - ra.x
        var rca_y := rc.y - ra.y
        var start_px := float(min_x) - a.x
        for y in range(min_y, max_y + 1):
            var py := float(y) - a.y
            var l1 := start_px * dl1_dx + py * dl1_dy
            var l2 := start_px * dl2_dx + py * dl2_dy
            var row_o := y * w
            for x in range(min_x, max_x + 1):
                if l1 >= -1e-5 and l2 >= -1e-5 and (l1 + l2) <= 1.00001:
                    var sx := int(round(ra.x + l1 * rba_x + l2 * rca_x))
                    var sy := int(round(ra.y + l1 * rba_y + l2 * rca_y))
                    if sx >= 0 and sx < w and sy >= 0 and sy < h:
                        var so := (sy * w + sx) * 4
                        if src_b[so + 3] > 0:
                            var doff := (row_o + x) * 4
                            out_bytes[doff] = src_b[so]
                            out_bytes[doff + 1] = src_b[so + 1]
                            out_bytes[doff + 2] = src_b[so + 2]
                            out_bytes[doff + 3] = src_b[so + 3]
                l1 += dl1_dx
                l2 += dl2_dx
    return Image.create_from_data(w, h, false, Image.FORMAT_RGBA8, out_bytes)

func _compute_geom_stats(def_verts: PackedVector2Array) -> Dictionary:
    var n_tris := tris.size() / 3
    var flipped := 0
    var degen := 0
    var min_r := 1e9
    var max_r := -1e9
    for ti in range(n_tris):
        var a := def_verts[tris[ti * 3]]
        var b := def_verts[tris[ti * 3 + 1]]
        var c := def_verts[tris[ti * 3 + 2]]
        var area := 0.5 * ((b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x))
        if area < -1e-6:
            flipped += 1
        elif absf(area) <= 1e-6:
            degen += 1
        var ratio := area / maxf(tri_rest_areas[ti], 1e-9)
        if ratio < min_r:
            min_r = ratio
        if ratio > max_r:
            max_r = ratio
    return {
        "triangle_count": n_tris,
        "flipped_triangles": flipped,
        "degenerate_triangles": degen,
        "min_area_ratio": snappedf(min_r, 0.0001),
        "max_area_ratio": snappedf(max_r, 0.0001),
    }

func _deform_arm_verts(p0: Vector2, p1: Vector2, p2: Vector2, angles: Array) -> Dictionary:
    var t0 := _rot_transform(p0, float(angles[0]))
    var q1 := t0 * p1
    var t1 := _rot_transform(q1, float(angles[1])) * t0
    var q2 := t1 * p2
    var t2 := _rot_transform(q2, float(angles[2])) * t1

    var def_v := PackedVector2Array()
    def_v.resize(rest_verts.size())
    for i in range(rest_verts.size()):
        var v := rest_verts[i]
        var w: Array = arm_weights[i]
        var w_r := float(w[0])
        var w_0 := float(w[1])
        var w_1 := float(w[2])
        var w_2 := float(w[3])
        def_v[i] = v * w_r + (t0 * v) * w_0 + (t1 * v) * w_1 + (t2 * v) * w_2
    return {
        "def_verts": def_v,
        "t0": t0,
        "t1": t1,
        "t2": t2,
        "pivots": [p0, q1, q2],
    }

func _deform_cloth_verts(p_anc: Vector2, preset: Dictionary, tau: float) -> PackedVector2Array:
    var def_v := PackedVector2Array()
    def_v.resize(rest_verts.size())
    for i in range(rest_verts.size()):
        var v := rest_verts[i]
        var ang := _eval_cloth_angle(preset, u_cloth[i], tau)
        var rad := deg_to_rad(ang)
        var cs := cos(rad)
        var sn := sin(rad)
        var dx := v.x - p_anc.x
        var dy := v.y - p_anc.y
        def_v[i] = Vector2(p_anc.x + cs * dx - sn * dy, p_anc.y + sn * dx + cs * dy)
    return def_v

# Exact Porter-Duff Over restricted to src.get_used_rect(): bit-exact when dst_a == 0 or src_a == 255,
# smooth alpha blending when semi-transparent moving edges pass over opaque static layers (below).
func _blend_over_used_rect(dst_img: Image, src_img: Image) -> void:
    var box := src_img.get_used_rect()
    if not box.has_area():
        return
    var w := dims.x
    var dst_b := dst_img.get_data()
    var src_b := src_img.get_data()
    var x0 := maxi(0, box.position.x)
    var y0 := maxi(0, box.position.y)
    var x1 := mini(dims.x, box.end.x)
    var y1 := mini(dims.y, box.end.y)
    for y in range(y0, y1):
        var row_o := y * w
        for x in range(x0, x1):
            var o := (row_o + x) * 4
            var sa := src_b[o + 3]
            if sa == 0:
                continue
            var da := dst_b[o + 3]
            if sa == 255 or da == 0:
                dst_b[o] = src_b[o]
                dst_b[o + 1] = src_b[o + 1]
                dst_b[o + 2] = src_b[o + 2]
                dst_b[o + 3] = sa
            else:
                var inv_sa := 255 - sa
                var out_a := mini(255, sa + ((da * inv_sa + 127) / 255))
                if out_a > 0:
                    var denom := out_a * 255
                    var half := denom / 2
                    var dr_w := da * inv_sa
                    dst_b[o] = mini(255, (src_b[o] * sa * 255 + dst_b[o] * dr_w + half) / denom)
                    dst_b[o + 1] = mini(255, (src_b[o + 1] * sa * 255 + dst_b[o + 1] * dr_w + half) / denom)
                    dst_b[o + 2] = mini(255, (src_b[o + 2] * sa * 255 + dst_b[o + 2] * dr_w + half) / denom)
                    dst_b[o + 3] = out_a
    dst_img.set_data(dims.x, dims.y, false, Image.FORMAT_RGBA8, dst_b)

# Renders [rigid_img, soft_img, def_verts, pivots, geom_stats, meta_params]
# Static layers (below, above) use native bit-exact blit_rect_mask; moving layers over below use
# _blend_over_used_rect so semi-transparent moving edges blend smoothly with 0 static rounding drift.
func render_pair(preset: Dictionary, tau: float) -> Dictionary:
    var rect := Rect2i(Vector2i.ZERO, dims)
    var is_neutral := (tau <= 1e-9 or absf(tau - 1.0) <= 1e-9)

    if subj_data.kind == "arm_chain":
        var p0 := Vector2(float(subj_data.pivots.shoulder[0]), float(subj_data.pivots.shoulder[1]))
        var p1 := Vector2(float(subj_data.pivots.elbow[0]), float(subj_data.pivots.elbow[1]))
        var p2 := Vector2(float(subj_data.pivots.wrist[0]), float(subj_data.pivots.wrist[1]))
        var angles := _eval_arm_angles(preset, tau)

        if is_neutral:
            var c_r := Image.create_empty(dims.x, dims.y, false, Image.FORMAT_RGBA8)
            for k: String in ["below", "arm_surface", "above"]:
                c_r.blit_rect_mask(imgs[k], imgs[k], rect, Vector2i.ZERO)
            var c_s := c_r.duplicate()
            var gs := _compute_geom_stats(rest_verts)
            return {
                "rigid": c_r,
                "soft": c_s,
                "def_verts": rest_verts,
                "pivots": [p0, p1, p2],
                "geom": gs,
                "params": {"angles_deg": angles, "tau": tau},
            }

        var d := _deform_arm_verts(p0, p1, p2, angles)
        var t0: Transform2D = d.t0
        var t1: Transform2D = d.t1
        var t2: Transform2D = d.t2
        var def_v: PackedVector2Array = d.def_verts
        var gs := _compute_geom_stats(def_v)

        # Rigid chain render (same layers, colors, masks, pivots, target angles, draw order)
        var c_rigid := Image.create_empty(dims.x, dims.y, false, Image.FORMAT_RGBA8)
        for im_ext: Image in [
            _transform_rigid_cpu("ext_upper_arm", t0),
            _transform_rigid_cpu("ext_forearm", t1),
            _transform_rigid_cpu("ext_hand", t2),
            imgs.fixed,
            imgs.below,
        ]:
            c_rigid.blit_rect_mask(im_ext, im_ext, rect, Vector2i.ZERO)
        for im_mov: Image in [
            _transform_rigid_cpu("upper_arm", t0),
            _transform_rigid_cpu("forearm", t1),
            _transform_rigid_cpu("hand", t2),
        ]:
            _blend_over_used_rect(c_rigid, im_mov)
        c_rigid.blit_rect_mask(imgs.above, imgs.above, rect, Vector2i.ZERO)

        # Soft mesh render (same layers, colors, masks, pivots, target angles, draw order)
        var c_soft := Image.create_empty(dims.x, dims.y, false, Image.FORMAT_RGBA8)
        for im_s: Image in [
            _rasterize_mesh_cpu("ext_shoulder", def_v),
            imgs.fixed,
            imgs.below,
        ]:
            c_soft.blit_rect_mask(im_s, im_s, rect, Vector2i.ZERO)
        _blend_over_used_rect(c_soft, _rasterize_mesh_cpu("arm_surface", def_v))
        c_soft.blit_rect_mask(imgs.above, imgs.above, rect, Vector2i.ZERO)

        return {
            "rigid": c_rigid,
            "soft": c_soft,
            "def_verts": def_v,
            "pivots": d.pivots,
            "geom": gs,
            "params": {"angles_deg": angles, "tau": tau},
        }
    else:
        var p_anc := Vector2(float(subj_data.pivots.anchor[0]), float(subj_data.pivots.anchor[1]))
        var tip_ang := _eval_cloth_angle(preset, 1.0, tau)

        if is_neutral:
            var c_r := Image.create_empty(dims.x, dims.y, false, Image.FORMAT_RGBA8)
            for k: String in ["rear_hem_full", "above"]:
                c_r.blit_rect_mask(imgs[k], imgs[k], rect, Vector2i.ZERO)
            var c_s := c_r.duplicate()
            var gs := _compute_geom_stats(rest_verts)
            return {
                "rigid": c_r,
                "soft": c_s,
                "def_verts": rest_verts,
                "pivots": [p_anc],
                "geom": gs,
                "params": {"tip_angle_deg": tip_ang, "tau": tau},
            }

        var def_v := _deform_cloth_verts(p_anc, preset, tau)
        var gs := _compute_geom_stats(def_v)

        # Rigid rotation matched to exact same tip amplitude around existing pivot
        var t_r := _rot_transform(p_anc, tip_ang)
        var c_rigid := Image.create_empty(dims.x, dims.y, false, Image.FORMAT_RGBA8)
        var rh_r := _transform_rigid_cpu("rear_hem_full", t_r)
        c_rigid.blit_rect_mask(rh_r, rh_r, rect, Vector2i.ZERO)
        c_rigid.blit_rect_mask(imgs.above, imgs.above, rect, Vector2i.ZERO)

        # Soft delayed/damped cloth mesh strictly behind above.png
        var c_soft := Image.create_empty(dims.x, dims.y, false, Image.FORMAT_RGBA8)
        var rh_s := _rasterize_mesh_cpu("rear_hem_full", def_v)
        c_soft.blit_rect_mask(rh_s, rh_s, rect, Vector2i.ZERO)
        c_soft.blit_rect_mask(imgs.above, imgs.above, rect, Vector2i.ZERO)

        return {
            "rigid": c_rigid,
            "soft": c_soft,
            "def_verts": def_v,
            "pivots": [p_anc],
            "geom": gs,
            "params": {"tip_angle_deg": tip_ang, "tau": tau},
        }

func _run_headless_check() -> void:
    DirAccess.make_dir_recursive_absolute(render_out_root)
    var frame_records: Dictionary = {}
    var rigid_ms_total := 0.0
    var soft_ms_total := 0.0
    var dyn_count := 0
    var total_exported := 0

    for subj_id: String in subject_order:
        _load_subject(subj_id)
        var rest_ref: Image = imgs.reassembled
        var rest_bytes := rest_ref.get_data()
        for preset: Dictionary in subj_data.presets:
            var pid: String = preset.id
            var n_frames := int(preset.check_frames)
            var out_sub := render_out_root.path_join(subj_id).path_join(pid)
            DirAccess.make_dir_recursive_absolute(out_sub)

            for idx in range(n_frames):
                var tau := float(idx) / float(n_frames - 1) if n_frames > 1 else 0.0
                var is_neutral := (idx == 0 or idx == n_frames - 1)
                var t_start := Time.get_ticks_usec()
                var res := render_pair(preset, tau)
                var dt_ms := float(Time.get_ticks_usec() - t_start) / 1000.0
                if not is_neutral:
                    dyn_count += 1
                    soft_ms_total += dt_ms

                var im_r: Image = res.rigid
                var im_s: Image = res.soft
                var gs: Dictionary = res.geom
                if int(gs.flipped_triangles) > 0 or int(gs.degenerate_triangles) > 0:
                    push_error("Flipped/degenerate triangle at %s/%s/%02d" % [subj_id, pid, idx])
                    get_tree().quit(3)
                    return

                if is_neutral:
                    if im_r.get_data() != rest_bytes or im_s.get_data() != rest_bytes:
                        push_error("Neutral RGBA mismatch at %s/%s/%02d" % [subj_id, pid, idx])
                        get_tree().quit(1)
                        return

                var p_r := out_sub.path_join("rigid_%02d.png" % idx)
                var p_s := out_sub.path_join("soft_%02d.png" % idx)
                if im_r.save_png(p_r) != OK or im_s.save_png(p_s) != OK:
                    push_error("Failed saving PNG at %s/%s/%02d" % [subj_id, pid, idx])
                    get_tree().quit(2)
                    return

                total_exported += 2
                frame_records["%s/%s/%02d" % [subj_id, pid, idx]] = {
                    "tau": snappedf(tau, 0.0001),
                    "params": res.params,
                    "flipped_triangles": gs.flipped_triangles,
                    "degenerate_triangles": gs.degenerate_triangles,
                    "min_area_ratio": gs.min_area_ratio,
                    "max_area_ratio": gs.max_area_ratio,
                    "pair_render_ms": snappedf(dt_ms, 0.01),
                }

    # Benchmark rigid-only vs soft-only average render time on 1 dynamic pose per subject
    for subj_id: String in subject_order:
        _load_subject(subj_id)
        var preset: Dictionary = subj_data.presets[subj_data.presets.size() - 1]
        var tau := 0.25
        var t0 := Time.get_ticks_usec()
        if subj_data.kind == "arm_chain":
            var p0 := Vector2(float(subj_data.pivots.shoulder[0]), float(subj_data.pivots.shoulder[1]))
            var p1 := Vector2(float(subj_data.pivots.elbow[0]), float(subj_data.pivots.elbow[1]))
            var p2 := Vector2(float(subj_data.pivots.wrist[0]), float(subj_data.pivots.wrist[1]))
            var ang := _eval_arm_angles(preset, tau)
            var d := _deform_arm_verts(p0, p1, p2, ang)
            _transform_rigid_cpu("upper_arm", d.t0)
            _transform_rigid_cpu("forearm", d.t1)
            _transform_rigid_cpu("hand", d.t2)
            rigid_ms_total += float(Time.get_ticks_usec() - t0) / 1000.0
        else:
            var p_anc := Vector2(float(subj_data.pivots.anchor[0]), float(subj_data.pivots.anchor[1]))
            var t_r := _rot_transform(p_anc, _eval_cloth_angle(preset, 1.0, tau))
            _transform_rigid_cpu("rear_hem_full", t_r)
            rigid_ms_total += float(Time.get_ticks_usec() - t0) / 1000.0

    var params_doc := {
        "bundle_root": bundle_root,
        "total_exported_pngs": total_exported,
        "timing_ms": {
            "mean_pair_render_ms": snappedf(soft_ms_total / maxf(float(dyn_count), 1.0), 0.01),
            "sample_rigid_transform_ms": snappedf(rigid_ms_total / maxf(float(subject_order.size()), 1.0), 0.01),
        },
        "frames": frame_records,
    }
    var f := FileAccess.open(render_out_root.path_join("render_params.json"), FileAccess.WRITE)
    f.store_string(JSON.stringify(params_doc, "  "))
    f.close()

    print("M1_MESH_CHECK_OK ", total_exported)
    get_tree().quit(0)

func _label_for(s: String, col: Color, sz: int) -> Label:
    var l := Label.new()
    l.text = s
    l.add_theme_color_override("font_color", col)
    l.add_theme_font_size_override("font_size", sz)
    pane.add_child(l)
    return l

func _refresh_view() -> void:
    if subj_data.is_empty():
        return
    var preset: Dictionary = subj_data.presets[current_preset_idx]
    var res := render_pair(preset, tau_val)
    left_tex = ImageTexture.create_from_image(res.rigid)
    right_tex = ImageTexture.create_from_image(res.soft)
    last_def_verts = res.def_verts
    last_pivots = res.pivots
    last_geom_stats = res.geom
    heading = "%s  /  %s  /  t = %.2f" % [String(subj_data.title), String(preset.label), tau_val]
    var extra := ""
    if subj_data.kind == "arm_chain":
        var ang: Array = res.params.angles_deg
        extra = "Vai %.1f° · Khuỷu %.1f° · Cổ tay %.1f°" % [float(ang[0]), float(ang[1]), float(ang[2])]
    else:
        extra = "Biên độ gấu %.1f° (cùng cứng/mềm)" % float(res.params.tip_angle_deg)
    info_label.text = "%s\nLưới: %d đỉnh · %d tam giác\nTỷ lệ diện tích: [%.3f, %.3f]\nLật: %d · Suy biến: %d" % [
        extra,
        rest_verts.size(),
        int(last_geom_stats.triangle_count),
        float(last_geom_stats.min_area_ratio),
        float(last_geom_stats.max_area_ratio),
        int(last_geom_stats.flipped_triangles),
        int(last_geom_stats.degenerate_triangles),
    ]
    queue_redraw()

func _ready() -> void:
    var args := OS.get_cmdline_user_args()
    if args.size() < 1:
        push_error("Usage: res://m1_mesh.tscn -- <bundle_dir> [render_out_dir] [--check|--check-ui]")
        get_tree().quit(4)
        return
    bundle_root = args[0]
    if args.size() >= 2 and not args[1].begins_with("--"):
        render_out_root = args[1]
    manifest = JSON.parse_string(FileAccess.get_file_as_string(bundle_root.path_join("manifest.json")))
    subject_order = manifest.subject_order
    checking = args.has("--check")
    ui_checking = args.has("--check-ui")

    if checking:
        for ctl in [pane, subject_menu, preset_menu, play_btn, show_mesh_btn, show_anchors_btn, reset_btn, time_slider, info_label]:
            add_child(ctl)
        _run_headless_check()
        return

    RenderingServer.set_default_clear_color(Color("101620"))
    add_child(pane)
    pane.position = Vector2(22, 28)
    pane.custom_minimum_size.x = 268
    pane.add_theme_constant_override("separation", 11)
    _label_for("M1-04  /  LƯỚI BIẾN DẠNG", MINT, 20)

    for sid: String in subject_order:
        subject_menu.add_item(String(manifest.subjects[sid].title))
    subject_menu.custom_minimum_size.y = 36
    preset_menu.custom_minimum_size.y = 36
    pane.add_child(subject_menu)
    pane.add_child(preset_menu)

    subject_menu.item_selected.connect(func(i: int):
        current_preset_idx = 0
        _load_subject(String(subject_order[i]))
        _refresh_view()
    )
    preset_menu.item_selected.connect(func(i: int):
        current_preset_idx = i
        _refresh_view()
    )

    play_btn.text = "Phát / Dừng chu kỳ"
    play_btn.button_pressed = not ui_checking
    pane.add_child(play_btn)

    _label_for("Thời gian chu kỳ (t ∈ [0, 1])", Color("c9d7e8"), 14)
    time_slider.min_value = 0.0
    time_slider.max_value = 1.0
    time_slider.step = 0.01
    time_slider.value = 0.0
    pane.add_child(time_slider)
    time_slider.drag_started.connect(func(): play_btn.button_pressed = false)
    time_slider.value_changed.connect(func(v: float):
        tau_val = v
        _refresh_view()
    )

    show_mesh_btn.text = "Hiện lưới tam giác"
    show_mesh_btn.button_pressed = true
    show_mesh_btn.toggled.connect(func(_on: bool): queue_redraw())
    pane.add_child(show_mesh_btn)

    show_anchors_btn.text = "Hiện điểm neo & khớp"
    show_anchors_btn.button_pressed = true
    show_anchors_btn.toggled.connect(func(_on: bool): queue_redraw())
    pane.add_child(show_anchors_btn)

    reset_btn.text = "Trở về tư thế gốc"
    reset_btn.pressed.connect(func():
        play_btn.button_pressed = false
        tau_val = 0.0
        time_slider.value = 0.0
        _refresh_view()
    )
    pane.add_child(reset_btn)

    info_label.add_theme_color_override("font_color", Color("e6eef8"))
    info_label.add_theme_font_size_override("font_size", 14)
    pane.add_child(info_label)
    _label_for("Trái: Cứng (Rigid)\nPhải: Mềm (Soft Mesh)", GOLD, 15)

    _load_subject(String(subject_order[0]))
    _refresh_view()

    if ui_checking:
        await _run_ui_check()

func _run_ui_check() -> void:
    play_btn.button_pressed = false
    for si in range(subject_order.size()):
        subject_menu.select(si)
        subject_menu.item_selected.emit(si)
        await get_tree().process_frame
        for pi in range(preset_menu.item_count):
            preset_menu.select(pi)
            preset_menu.item_selected.emit(pi)
            for tv: float in [0.0, 0.25, 0.75, 1.0]:
                time_slider.value = tv
                await get_tree().process_frame
        show_mesh_btn.button_pressed = not show_mesh_btn.button_pressed
        show_anchors_btn.button_pressed = not show_anchors_btn.button_pressed
        await get_tree().process_frame
        reset_btn.pressed.emit()
        await get_tree().process_frame
        if absf(tau_val) > 1e-6:
            push_error("Reset failed to return to neutral")
            get_tree().quit(5)
            return
    print("M1_MESH_UI_OK")
    get_tree().quit(0)

func _process(delta: float) -> void:
    if not checking and not ui_checking and play_btn.button_pressed:
        tau_val = fmod(tau_val + minf(delta, 0.05) * 0.35, 1.0)
        time_slider.set_value_no_signal(tau_val)
        _refresh_view()

func _draw() -> void:
    if left_tex == null or right_tex == null:
        return
    var font := ThemeDB.fallback_font
    var panel_x := 312.0
    var w := maxf((size.x - panel_x - 24.0) * 0.5, 220.0)
    var scale_px := minf((w - 18.0) / float(dims.x), maxf(size.y - 140.0, 200.0) / float(dims.y))
    draw_string(font, Vector2(panel_x, 46), heading, HORIZONTAL_ALIGNMENT_LEFT, -1, 20, Color.WHITE)
    var titles := ["Cứng (Rigid)", "Mềm (Soft Mesh)"]
    for i in range(2):
        var x := panel_x + float(i) * w
        draw_string(font, Vector2(x, 82), titles[i], HORIZONTAL_ALIGNMENT_CENTER, w - 10.0, 17, GOLD if i == 0 else MINT)
        draw_rect(Rect2(x, 96, w - 10.0, maxf(size.y - 118.0, 200.0)), Color("222e40"))
        var img_pos := Vector2(x + (w - 10.0 - float(dims.x) * scale_px) * 0.5, 106.0)
        var dst_rect := Rect2(img_pos, Vector2(dims) * scale_px)
        draw_texture_rect(left_tex if i == 0 else right_tex, dst_rect, false)

        if i == 1 and show_mesh_btn.button_pressed and last_def_verts.size() > 0:
            var n_tris := tris.size() / 3
            for ti in range(n_tris):
                var a := img_pos + last_def_verts[tris[ti * 3]] * scale_px
                var b := img_pos + last_def_verts[tris[ti * 3 + 1]] * scale_px
                var c := img_pos + last_def_verts[tris[ti * 3 + 2]] * scale_px
                draw_line(a, b, MESH_COLOR, 1.0)
                draw_line(b, c, MESH_COLOR, 1.0)
                draw_line(c, a, MESH_COLOR, 1.0)

        if show_anchors_btn.button_pressed and last_pivots.size() > 0:
            for pi in range(last_pivots.size() - 1):
                var p_a := img_pos + Vector2(last_pivots[pi]) * scale_px
                var p_b := img_pos + Vector2(last_pivots[pi + 1]) * scale_px
                draw_line(p_a, p_b, BONE_COLOR, 2.0)
            for p in last_pivots:
                var sp := img_pos + Vector2(p) * scale_px
                draw_circle(sp, 5.0, ANCHOR_COLOR)
                draw_arc(sp, 6.0, 0.0, TAU, 16, Color.BLACK, 1.5)
