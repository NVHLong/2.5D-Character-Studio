class_name StudioCharacterLoader
extends RefCounted

# Bo doc du lieu chi-doc cho Character (M1 lop tinh, M1-04 khung chuyen dong, M1-05 ket qua kiem dinh).
# Khong tu quet AI, khong sua du lieu nguon, bao loi ro duong dan khi thieu/hong/sai cau truc.

const DEFAULT_M1_REL := "runs/m1/20261229-175700-78967"
const DEFAULT_M1_04_REL := "runs/m1-04/20261229-231009"
const DEFAULT_M1_05_REL := "runs/m1-05/20261230-081800/m1_05_validation.json"

const REQUIRED_PRESETS := {
    "front_left_arm": ["shoulder_only", "elbow_only", "wrist_only", "full_chain"],
    "front_right_arm": ["shoulder_only", "elbow_only", "wrist_only", "full_chain"],
    "crossed_rear_hem": ["damped_sway", "steady_wave"],
}

const PART_NAMES_VI := {
    "hair": "Tóc",
    "face": "Mặt",
    "neck": "Cổ",
    "torso": "Thân trên",
    "belt": "Thắt lưng",
    "hem": "Tà trước",
    "rear_hem": "Tà sau",
    "upper_arm": "Bắp tay",
    "forearm": "Cẳng tay",
    "hand": "Bàn tay",
    "thigh": "Đùi",
    "shin": "Cẳng chân",
    "boot": "Ủng",
    "bag": "Túi",
    "weapon": "Vũ khí",
    "sleeve": "Tay áo",
    "fingers": "Ngón tay",
}

static func caption_part(k: String) -> String:
    var side := ""
    var base := k
    if k.begins_with("left_"):
        side = " trái"
        base = k.trim_prefix("left_")
    elif k.begins_with("right_"):
        side = " phải"
        base = k.trim_prefix("right_")
    return String(PART_NAMES_VI.get(base, k)) + side

static func _read_json_safe(path: String) -> Dictionary:
    if not FileAccess.file_exists(path):
        return {"ok": false, "error_path": path, "error_msg": "Không tìm thấy tệp JSON bắt buộc."}
    var text := FileAccess.get_file_as_string(path)
    if text.strip_edges().is_empty():
        return {"ok": false, "error_path": path, "error_msg": "Tệp JSON rỗng hoặc không đọc được."}
    var parsed: Variant = JSON.parse_string(text)
    if typeof(parsed) != TYPE_DICTIONARY:
        return {"ok": false, "error_path": path, "error_msg": "JSON hỏng hoặc sai cấu trúc (không phải đối tượng)."}
    return {"ok": true, "data": parsed}

static func _load_png_safe(path: String) -> Dictionary:
    if not FileAccess.file_exists(path):
        return {"ok": false, "error_path": path, "error_msg": "Không tìm thấy tệp ảnh PNG."}
    var im := Image.new()
    var err := im.load(path)
    if err != OK or im.is_empty():
        return {"ok": false, "error_path": path, "error_msg": "Ảnh PNG hỏng hoặc không giải mã được (mã %d)." % err}
    im.convert(Image.FORMAT_RGBA8)
    return {"ok": true, "image": im}

static func load_static_sample(m1_root: String, sample_id: String) -> Dictionary:
    var t0 := Time.get_ticks_usec()
    var sample_dir := m1_root.path_join(sample_id)
    if not DirAccess.dir_exists_absolute(sample_dir):
        return {
            "ok": false,
            "sample_id": sample_id,
            "error_path": sample_dir,
            "error_msg": "Không tìm thấy thư mục mẫu tĩnh.",
        }

    var meta_res := _read_json_safe(sample_dir.path_join("metadata.json"))
    if not meta_res.ok:
        meta_res["sample_id"] = sample_id
        return meta_res
    var meta: Dictionary = meta_res.data

    var qr_res := _read_json_safe(sample_dir.path_join("quality_report.json"))
    if not qr_res.ok:
        qr_res["sample_id"] = sample_id
        return qr_res
    var qr: Dictionary = qr_res.data

    if not meta.has("order") or typeof(meta.order) != TYPE_DICTIONARY or meta.order.is_empty():
        return {
            "ok": false,
            "sample_id": sample_id,
            "error_path": sample_dir.path_join("metadata.json"),
            "error_msg": "Thiếu hoặc sai cấu trúc trường 'order' trong metadata.json.",
        }

    var orig_res := _load_png_safe(sample_dir.path_join("original.png"))
    if not orig_res.ok:
        orig_res["sample_id"] = sample_id
        return orig_res
    var reas_res := _load_png_safe(sample_dir.path_join("reassembled.png"))
    if not reas_res.ok:
        reas_res["sample_id"] = sample_id
        return reas_res

    var orig_img: Image = orig_res.image
    var reas_img: Image = reas_res.image
    var dims := reas_img.get_size()

    # Load optional residual.png (for exact RGBA reassembly)
    var residual_img: Image = null
    var residual_path := sample_dir.path_join("layers").path_join("residual.png")
    if FileAccess.file_exists(residual_path):
        var res_r := _load_png_safe(residual_path)
        if not res_r.ok:
            res_r["sample_id"] = sample_id
            return res_r
        residual_img = res_r.image

    var order_dict: Dictionary = meta.order
    var parts_meta: Dictionary = meta.get("parts", {})
    var src_layers_meta: Dictionary = meta.get("source_layers", {})

    # Sort layers strictly by z-order ascending (bottom -> top)
    var keys := order_dict.keys()
    keys.sort_custom(func(a: Variant, b: Variant) -> bool:
        var za := int(order_dict[a])
        var zb := int(order_dict[b])
        if za == zb:
            return String(a) < String(b)
        return za < zb
    )

    var layers: Array[Dictionary] = []
    for k_v: Variant in keys:
        var k := String(k_v)
        var l_path := sample_dir.path_join("layers").path_join(k + ".png")
        var l_res := _load_png_safe(l_path)
        if not l_res.ok:
            l_res["sample_id"] = sample_id
            return l_res
        var lim: Image = l_res.image
        if lim.get_size() != dims:
            return {
                "ok": false,
                "sample_id": sample_id,
                "error_path": l_path,
                "error_msg": "Kích thước lớp %s (%s) không khớp canvas chuẩn (%s)." % [k, str(lim.get_size()), str(dims)],
            }
        var p_info: Dictionary = parts_meta.get(k, {})
        var s_info: Dictionary = src_layers_meta.get(k, {})
        var pixels := int(p_info.get("pixels", s_info.get("pixels", 0)))
        var has_pivot: bool = p_info.has("pivot") and typeof(p_info.pivot) == TYPE_ARRAY and (p_info.pivot as Array).size() == 2
        var pivot_arr: Array = p_info.pivot if has_pivot else []
        layers.append({
            "id": k,
            "label": caption_part(k),
            "z_order": int(order_dict[k]),
            "image": lim,
            "pixels": pixels,
            "has_pivot": has_pivot,
            "pivot": pivot_arr,
            "fixed_px": int(p_info.get("fixed", 0)),
            "extension_px": int(p_info.get("extension", 0)),
            "tested_in_m1": parts_meta.has(k),
            "path": l_path,
        })

    if sample_id == "front" and layers.size() != 18:
        return {
            "ok": false,
            "sample_id": sample_id,
            "error_path": sample_dir.path_join("layers"),
            "error_msg": "Mẫu front yêu cầu đủ 18 lớp nhưng chỉ đọc được %d lớp." % layers.size(),
        }

    var scope_note := (
        "Phạm vi front: đủ 18 lớp ngữ nghĩa (ẩn/hiện, xem riêng, khôi phục khớp RGBA gốc). Hai tay thử chuyển động riêng ở M1-04, chưa rig toàn thân."
        if sample_id == "front"
        else "Phạm vi crossed: 22 lớp tĩnh nhưng CHỈ thử nghiệm chuyển động riêng lớp tà sau (rear_hem). 21 lớp khác giữ tĩnh; thiếu nhãn bàn tay và 2 cổ tay bị che khuất."
    )

    var elapsed_ms := float(Time.get_ticks_usec() - t0) / 1000.0
    var meta_path := sample_dir.path_join("metadata.json")
    var meta_sha256 := FileAccess.get_sha256(meta_path)
    var source_id := m1_root.simplify_path().get_file()
    return {
        "ok": true,
        "sample_id": sample_id,
        "source_id": source_id,
        "source_dir": sample_dir,
        "metadata_path": meta_path,
        "metadata_sha256": meta_sha256,
        "dims": dims,
        "original": orig_img,
        "reassembled": reas_img,
        "residual": residual_img,
        "layers": layers,
        "metadata": meta,
        "quality_report": qr,
        "scope_note": scope_note,
        "load_ms": snappedf(elapsed_ms, 0.01),
    }

static func pick_layer_at_pixel(sample_data: Dictionary, visible_map: Dictionary, solo_id: String, px: Vector2i) -> Dictionary:
    var dims: Vector2i = sample_data.dims
    if px.x < 0 or px.y < 0 or px.x >= dims.x or px.y >= dims.y:
        return {"hit": "out_of_bounds", "layer_id": "", "label": "", "pixel": px}
    var layers: Array = sample_data.layers
    # Iterate top -> bottom (highest z_order first, exact reverse of compose_layers)
    for i in range(layers.size() - 1, -1, -1):
        var item: Dictionary = layers[i]
        var lid := String(item.id)
        var show_it: bool = (lid == solo_id) if not solo_id.is_empty() else bool(visible_map.get(lid, true))
        if not show_it:
            continue
        var im: Image = item.image
        var a := im.get_pixel(px.x, px.y).a
        if a > 0.0:
            return {
                "hit": "layer",
                "layer_id": lid,
                "label": String(item.label),
                "z_order": int(item.z_order),
                "alpha": a,
                "pixel": px,
            }
    # Check residual only if residual is actually visible (no solo & all layers visible)
    if solo_id.is_empty() and sample_data.residual != null:
        var all_vis := true
        for item: Dictionary in layers:
            if not bool(visible_map.get(String(item.id), true)):
                all_vis = false
                break
        if all_vis:
            var rim: Image = sample_data.residual
            if rim.get_pixel(px.x, px.y).a > 0.0:
                return {"hit": "residual", "layer_id": "", "label": "Vùng dư (residual)", "pixel": px}
    return {"hit": "transparent", "layer_id": "", "label": "Nền trong suốt", "pixel": px}

static func build_layer_outline_image(layer_img: Image, outline_col: Color = Color(0.34, 0.92, 0.78, 0.96)) -> Image:
    var w := layer_img.get_width()
    var h := layer_img.get_height()
    var out := Image.create_empty(w, h, false, Image.FORMAT_RGBA8)
    var data := layer_img.get_data()
    var stride := w * 4
    for y in range(h):
        var row_off := y * stride
        for x in range(w):
            var a := data[row_off + x * 4 + 3]
            if a == 0:
                continue
            var is_edge := (
                x == 0 or x == w - 1 or y == 0 or y == h - 1
                or data[row_off + (x - 1) * 4 + 3] == 0
                or data[row_off + (x + 1) * 4 + 3] == 0
                or data[(y - 1) * stride + x * 4 + 3] == 0
                or data[(y + 1) * stride + x * 4 + 3] == 0
            )
            if is_edge:
                out.set_pixel(x, y, outline_col)
    return out

static func compose_layers(sample_data: Dictionary, visible_map: Dictionary, solo_id: String, include_residual: bool = true) -> Image:
    var dims: Vector2i = sample_data.dims
    var rect := Rect2i(Vector2i.ZERO, dims)
    var canvas := Image.create_empty(dims.x, dims.y, false, Image.FORMAT_RGBA8)
    var layers: Array = sample_data.layers
    for item: Dictionary in layers:
        var lid: String = item.id
        var show_it := (lid == solo_id) if not solo_id.is_empty() else bool(visible_map.get(lid, true))
        if show_it:
            var im: Image = item.image
            if bool(item.get("has_paint_edits", false)):
                canvas.blend_rect(im, rect, Vector2i.ZERO)
            else:
                canvas.blit_rect_mask(im, im, rect, Vector2i.ZERO)
    # Include residual when rendering full character (no solo) so restored image matches reassembled.png byte-for-byte
    if include_residual and solo_id.is_empty() and sample_data.residual != null:
        var all_vis := true
        for item: Dictionary in layers:
            if not bool(visible_map.get(String(item.id), true)):
                all_vis = false
                break
        if all_vis:
            var rim: Image = sample_data.residual
            canvas.blit_rect_mask(rim, rim, rect, Vector2i.ZERO)
    return canvas

static func load_motion_catalog(m1_04_root: String) -> Dictionary:
    var t0 := Time.get_ticks_usec()
    var manifest_path := m1_04_root.path_join("bundle").path_join("manifest.json")
    var mf_res := _read_json_safe(manifest_path)
    if not mf_res.ok:
        return mf_res
    var mf: Dictionary = mf_res.data
    if not mf.has("subjects") or typeof(mf.subjects) != TYPE_DICTIONARY:
        return {
            "ok": false,
            "error_path": manifest_path,
            "error_msg": "manifest.json thiếu hoặc sai cấu trúc 'subjects'.",
        }

    var renders_main := m1_04_root.path_join("renders").path_join("main")
    if not DirAccess.dir_exists_absolute(renders_main):
        return {
            "ok": false,
            "error_path": renders_main,
            "error_msg": "Không tìm thấy thư mục khung đã dựng renders/main.",
        }

    var subjects_by_char := {"front": [], "crossed": []}
    var subjects_map := {}
    var total_presets := 0

    for sid: String in ["front_left_arm", "front_right_arm", "crossed_rear_hem"]:
        if not mf.subjects.has(sid) or typeof(mf.subjects[sid]) != TYPE_DICTIONARY:
            return {
                "ok": false,
                "error_path": manifest_path,
                "error_msg": "Thiếu đối tượng chuyển động bắt buộc '%s' trong manifest.json." % sid,
            }
        var s_raw: Dictionary = mf.subjects[sid]
        var p_list: Variant = s_raw.get("presets", null)
        if typeof(p_list) != TYPE_ARRAY:
            return {
                "ok": false,
                "error_path": manifest_path,
                "error_msg": "Trường presets của '%s' sai cấu trúc." % sid,
            }
        var req_ids: Array = REQUIRED_PRESETS[sid]
        var found_ids := {}
        var presets_out: Array[Dictionary] = []
        for p_v: Variant in p_list:
            if typeof(p_v) != TYPE_DICTIONARY or not p_v.has("id"):
                return {
                    "ok": false,
                    "error_path": manifest_path,
                    "error_msg": "Kịch bản trong '%s' thiếu trường 'id'." % sid,
                }
            var pid := String(p_v.id)
            if found_ids.has(pid):
                return {
                    "ok": false,
                    "error_path": manifest_path,
                    "error_msg": "Trùng kịch bản '%s.%s' trong manifest.json." % [sid, pid],
                }
            if not req_ids.has(pid):
                return {
                    "ok": false,
                    "error_path": manifest_path,
                    "error_msg": "Kịch bản lạ/đổi tên '%s.%s' trong manifest.json." % [sid, pid],
                }
            found_ids[pid] = true
            var nf := int(p_v.get("check_frames", 0))
            if nf < 2:
                return {
                    "ok": false,
                    "error_path": manifest_path,
                    "error_msg": "Số khung của '%s.%s' không hợp lệ (%d)." % [sid, pid, nf],
                }
            var p_dir := renders_main.path_join(sid).path_join(pid)
            var f0_r := p_dir.path_join("rigid_00.png")
            var f0_s := p_dir.path_join("soft_00.png")
            if not FileAccess.file_exists(f0_r) or not FileAccess.file_exists(f0_s):
                return {
                    "ok": false,
                    "error_path": p_dir,
                    "error_msg": "Thiếu khung đã dựng rigid_00.png / soft_00.png cho '%s.%s'." % [sid, pid],
                }
            presets_out.append({
                "id": pid,
                "label": String(p_v.get("label", pid)),
                "frame_count": nf,
                "render_dir": p_dir,
            })
            total_presets += 1

        for req_pid: String in req_ids:
            if not found_ids.has(req_pid):
                return {
                    "ok": false,
                    "error_path": manifest_path,
                    "error_msg": "Thiếu kịch bản bắt buộc '%s.%s' trong manifest.json." % [sid, req_pid],
                }

        var ch := String(s_raw.get("character", "front" if sid.begins_with("front_") else "crossed"))
        var entry := {
            "id": sid,
            "character": ch,
            "title": String(s_raw.get("title", sid)),
            "kind": String(s_raw.get("kind", "")),
            "presets": presets_out,
        }
        subjects_map[sid] = entry
        if subjects_by_char.has(ch):
            subjects_by_char[ch].append(entry)

    var elapsed_ms := float(Time.get_ticks_usec() - t0) / 1000.0
    return {
        "ok": true,
        "source_dir": m1_04_root,
        "total_presets": total_presets,
        "subjects_by_char": subjects_by_char,
        "subjects": subjects_map,
        "load_ms": snappedf(elapsed_ms, 0.01),
    }

static func load_motion_frame_pair(preset_info: Dictionary, frame_idx: int) -> Dictionary:
    var p_dir: String = preset_info.render_dir
    var r_path := p_dir.path_join("rigid_%02d.png" % frame_idx)
    var s_path := p_dir.path_join("soft_%02d.png" % frame_idx)
    var r_res := _load_png_safe(r_path)
    if not r_res.ok:
        return r_res
    var s_res := _load_png_safe(s_path)
    if not s_res.ok:
        return s_res
    return {"ok": true, "rigid": r_res.image, "soft": s_res.image, "rigid_path": r_path, "soft_path": s_path}

static func _add_err(fields: Array[String], msgs: Array[String], field_name: String, msg: String) -> void:
    if not fields.has(field_name):
        fields.append(field_name)
    msgs.append("%s: %s" % [field_name, msg])

static func _req_nonempty_str(obj: Dictionary, key: String, full_name: String, fields: Array[String], msgs: Array[String]) -> Dictionary:
    if not obj.has(key):
        _add_err(fields, msgs, full_name, "thiếu trường bắt buộc")
        return {"ok": false}
    var v: Variant = obj[key]
    if typeof(v) != TYPE_STRING:
        _add_err(fields, msgs, full_name, "sai kiểu (cần chuỗi, nhận %s)" % type_string(typeof(v)))
        return {"ok": false}
    var s := String(v).strip_edges()
    if s.is_empty():
        _add_err(fields, msgs, full_name, "chuỗi rỗng")
        return {"ok": false}
    return {"ok": true, "value": s}

static func _req_bool(obj: Dictionary, key: String, full_name: String, fields: Array[String], msgs: Array[String]) -> Dictionary:
    if not obj.has(key):
        _add_err(fields, msgs, full_name, "thiếu trường bắt buộc")
        return {"ok": false}
    var v: Variant = obj[key]
    if typeof(v) != TYPE_BOOL:
        _add_err(fields, msgs, full_name, "sai kiểu (cần bool, nhận %s)" % type_string(typeof(v)))
        return {"ok": false}
    return {"ok": true, "value": bool(v)}

static func _req_nonneg_int(obj: Dictionary, key: String, full_name: String, fields: Array[String], msgs: Array[String]) -> Dictionary:
    if not obj.has(key):
        _add_err(fields, msgs, full_name, "thiếu trường bắt buộc")
        return {"ok": false}
    var v: Variant = obj[key]
    var t := typeof(v)
    if t == TYPE_INT:
        var iv := int(v)
        if iv < 0:
            _add_err(fields, msgs, full_name, "số đếm âm (%d)" % iv)
            return {"ok": false}
        return {"ok": true, "value": iv}
    if t == TYPE_FLOAT:
        var fv := float(v)
        if is_nan(fv) or is_inf(fv):
            _add_err(fields, msgs, full_name, "giá trị số không hợp lệ (NaN/Inf)")
            return {"ok": false}
        if fv != floor(fv):
            _add_err(fields, msgs, full_name, "phải là số nguyên không âm (nhận số thực %s)" % str(fv))
            return {"ok": false}
        if fv < 0.0:
            _add_err(fields, msgs, full_name, "số đếm âm (%d)" % int(fv))
            return {"ok": false}
        return {"ok": true, "value": int(fv)}
    _add_err(fields, msgs, full_name, "sai kiểu (cần số nguyên không âm, nhận %s)" % type_string(t))
    return {"ok": false}

static func _req_dict(obj: Dictionary, key: String, full_name: String, fields: Array[String], msgs: Array[String]) -> Dictionary:
    if not obj.has(key):
        _add_err(fields, msgs, full_name, "thiếu trường bắt buộc")
        return {"ok": false}
    var v: Variant = obj[key]
    if typeof(v) != TYPE_DICTIONARY:
        _add_err(fields, msgs, full_name, "sai kiểu (cần đối tượng JSON, nhận %s)" % type_string(typeof(v)))
        return {"ok": false}
    return {"ok": true, "value": v as Dictionary}

static func validate_m1_05_dict(doc: Dictionary, json_path: String) -> Dictionary:
    var err_fields: Array[String] = []
    var err_msgs: Array[String] = []

    var run_id_r := _req_nonempty_str(doc, "run_id", "run_id", err_fields, err_msgs)
    var hg_r := _req_bool(doc, "hard_gates_passed", "hard_gates_passed", err_fields, err_msgs)
    var gr_dict_r := _req_dict(doc, "godot_repro_audit", "godot_repro_audit", err_fields, err_msgs)
    var dg_dict_r := _req_dict(doc, "dense_geometry_audit", "dense_geometry_audit", err_fields, err_msgs)
    var rec_dict_r := _req_dict(doc, "m2_recommendation", "m2_recommendation", err_fields, err_msgs)

    var gr_passed_r := {"ok": false}
    var png_matched_r := {"ok": false}
    var png_total_r := {"ok": false}
    if gr_dict_r.ok:
        var gr: Dictionary = gr_dict_r.value
        gr_passed_r = _req_bool(gr, "passed", "godot_repro_audit.passed", err_fields, err_msgs)
        png_matched_r = _req_nonneg_int(gr, "byte_exact_matches", "godot_repro_audit.byte_exact_matches", err_fields, err_msgs)
        png_total_r = _req_nonneg_int(gr, "total_pngs_compared", "godot_repro_audit.total_pngs_compared", err_fields, err_msgs)

    var dg_passed_r := {"ok": false}
    var poses_r := {"ok": false}
    var flips_r := {"ok": false}
    var degens_r := {"ok": false}
    var has_exp_poses := false
    var exp_poses_r := {"ok": false}
    if dg_dict_r.ok:
        var dg: Dictionary = dg_dict_r.value
        dg_passed_r = _req_bool(dg, "passed", "dense_geometry_audit.passed", err_fields, err_msgs)
        poses_r = _req_nonneg_int(dg, "total_poses_evaluated", "dense_geometry_audit.total_poses_evaluated", err_fields, err_msgs)
        flips_r = _req_nonneg_int(dg, "total_flipped_triangles", "dense_geometry_audit.total_flipped_triangles", err_fields, err_msgs)
        degens_r = _req_nonneg_int(dg, "total_degenerate_triangles", "dense_geometry_audit.total_degenerate_triangles", err_fields, err_msgs)
        if dg.has("expected_total_poses"):
            has_exp_poses = true
            exp_poses_r = _req_nonneg_int(dg, "expected_total_poses", "dense_geometry_audit.expected_total_poses", err_fields, err_msgs)

    var verdict_r := {"ok": false}
    var ready_narrow_r := {"ok": false}
    var ready_full_r := {"ok": false}
    if rec_dict_r.ok:
        var rec: Dictionary = rec_dict_r.value
        verdict_r = _req_nonempty_str(rec, "verdict", "m2_recommendation.verdict", err_fields, err_msgs)
        ready_narrow_r = _req_bool(rec, "ready_for_controlled_m2_pilot", "m2_recommendation.ready_for_controlled_m2_pilot", err_fields, err_msgs)
        ready_full_r = _req_bool(rec, "ready_for_full_body_production_rig", "m2_recommendation.ready_for_full_body_production_rig", err_fields, err_msgs)

    # Kiem tra tinh nhat quan so lieu (khong thay du lieu thieu bang 0 hay -1)
    if png_matched_r.ok and png_total_r.ok:
        var pm := int(png_matched_r.value)
        var pt := int(png_total_r.value)
        if pm > pt:
            _add_err(err_fields, err_msgs, "godot_repro_audit.byte_exact_matches", "mâu thuẫn: số PNG khớp (%d) lớn hơn tổng PNG so sánh (%d)" % [pm, pt])
        if gr_passed_r.ok and bool(gr_passed_r.value) and (pt == 0 or pm != pt):
            _add_err(err_fields, err_msgs, "godot_repro_audit.passed", "mâu thuẫn: passed=true nhưng số PNG là %d/%d" % [pm, pt])

    if dg_passed_r.ok and poses_r.ok and flips_r.ok and degens_r.ok:
        var dgp := bool(dg_passed_r.value)
        var np := int(poses_r.value)
        var nf := int(flips_r.value)
        var nd := int(degens_r.value)
        if dgp and (np == 0 or nf > 0 or nd > 0):
            _add_err(err_fields, err_msgs, "dense_geometry_audit.passed", "mâu thuẫn: passed=true nhưng đo %d tư thế, %d lật, %d suy biến" % [np, nf, nd])
        if dgp and has_exp_poses and exp_poses_r.ok and np < int(exp_poses_r.value):
            _add_err(err_fields, err_msgs, "dense_geometry_audit.total_poses_evaluated", "mâu thuẫn: passed=true nhưng chỉ đo %d/%d tư thế kỳ vọng" % [np, int(exp_poses_r.value)])

    if hg_r.ok and gr_passed_r.ok and dg_passed_r.ok:
        if bool(hg_r.value) and (not bool(gr_passed_r.value) or not bool(dg_passed_r.value)):
            _add_err(err_fields, err_msgs, "hard_gates_passed", "mâu thuẫn: hard_gates_passed=true nhưng mục con có passed=false")

    if hg_r.ok and ready_narrow_r.ok and ready_full_r.ok:
        var hgp := bool(hg_r.value)
        var rn := bool(ready_narrow_r.value)
        var rf := bool(ready_full_r.value)
        if (not hgp) and rn:
            _add_err(err_fields, err_msgs, "m2_recommendation.ready_for_controlled_m2_pilot", "mâu thuẫn: sẵn sàng thử hẹp là true khi hard_gates_passed=false")
        if (not hgp) and rf:
            _add_err(err_fields, err_msgs, "m2_recommendation.ready_for_full_body_production_rig", "mâu thuẫn: sẵn sàng rig toàn thân là true khi hard_gates_passed=false")
        if rf and not rn:
            _add_err(err_fields, err_msgs, "m2_recommendation.ready_for_full_body_production_rig", "mâu thuẫn: sẵn sàng rig toàn thân là true nhưng thử hẹp là false")

    if not err_msgs.is_empty():
        return {
            "ok": false,
            "report_status": "invalid",
            "source_path": json_path,
            "error_path": json_path,
            "error_fields": err_fields,
            "error_msg": "; ".join(err_msgs),
        }

    var hard_gates := bool(hg_r.value)
    return {
        "ok": true,
        "report_status": "valid_passed" if hard_gates else "valid_failed",
        "source_path": json_path,
        "run_id": String(run_id_r.value),
        "hard_gates_passed": hard_gates,
        "repro_passed": bool(gr_passed_r.value),
        "dense_passed": bool(dg_passed_r.value),
        "png_matched": int(png_matched_r.value),
        "png_total": int(png_total_r.value),
        "dense_poses": int(poses_r.value),
        "flipped": int(flips_r.value),
        "degenerate": int(degens_r.value),
        "verdict": String(verdict_r.value),
        "ready_narrow": bool(ready_narrow_r.value),
        "ready_full_rig": bool(ready_full_r.value),
        "limitations": [
            "Hai tay front thử riêng rẽ, chưa phát đồng thời hai tay.",
            "crossed chỉ thử tà sau (rear_hem); thiếu bàn tay, 2 cổ tay bị che.",
            "Còn răng cưa nearest-neighbor, co cục bộ vùng nách và giới hạn CPU.",
            "Chưa rig toàn thân, chưa mở M2, giữ phản chiếu làm mặc định.",
        ],
    }

static func load_m1_05_report(json_path: String) -> Dictionary:
    var res := _read_json_safe(json_path)
    if not res.ok:
        return {
            "ok": false,
            "report_status": "invalid",
            "source_path": json_path,
            "error_path": String(res.get("error_path", json_path)),
            "error_fields": ["<json_file>"],
            "error_msg": String(res.get("error_msg", "Không đọc được tệp JSON M1-05.")),
        }
    return validate_m1_05_dict(res.data as Dictionary, json_path)
