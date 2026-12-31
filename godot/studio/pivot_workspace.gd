class_name StudioPivotWorkspace
extends RefCounted

# Quan ly phien chinh diem xoay thu (M1.5-02):
# - Giu trang thai doc lap cho tung mau (front: 18 lop; crossed: duy nhat rear_hem)
# - Hoan tac / lam lai (moi lan keo la 1 buoc nguyen tu), dat lai tung diem / ca mau
# - Luu ban moi phien ban hoa trong runs/studio-projects/<id>/workspace.json (khong ghi de)
# - Xac thuc chat truoc khi mo lai (nguon, mau, sha256 metadata, kich thuoc, lop thieu/trung, toa do)

const SCHEMA_VERSION := "studio-pivot-workspace.v1"
const DEFAULT_PROJECTS_REL := "runs/studio-projects"

var sessions: Dictionary = {} # sample_id -> Dictionary

static func _clone_pivots(src: Dictionary) -> Dictionary:
    var out := {}
    for k: Variant in src.keys():
        out[String(k)] = src[k]
    return out

func init_sample(static_data: Dictionary, asset_type: String = "character") -> Dictionary:
    var sample_id := String(static_data.get("sample_id", ""))
    var source_id := String(static_data.get("source_id", ""))
    var meta_sha := String(static_data.get("metadata_sha256", ""))
    var dims: Vector2i = static_data.get("dims", Vector2i.ZERO)

    # Reuse existing sample session if same source & metadata hash (preserves per-sample work!)
    if sessions.has(sample_id):
        var ex: Dictionary = sessions[sample_id]
        if String(ex.source_id) == source_id and String(ex.metadata_sha256) == meta_sha and ex.dims == dims:
            return ex

    var editable_ids: Array[String] = []
    var base_pivots := {}
    var layers: Array = static_data.get("layers", [])
    for item: Dictionary in layers:
        var lid := String(item.id)
        if bool(item.get("has_pivot", false)) and bool(item.get("tested_in_m1", false)):
            var pv: Array = item.pivot
            editable_ids.append(lid)
            base_pivots[lid] = Vector2i(int(pv[0]), int(pv[1]))
    editable_ids.sort()

    var sess := {
        "asset_type": asset_type,
        "sample_id": sample_id,
        "source_id": source_id,
        "metadata_sha256": meta_sha,
        "dims": dims,
        "editable_ids": editable_ids,
        "base_pivots": _clone_pivots(base_pivots),
        "current_pivots": _clone_pivots(base_pivots),
        "saved_pivots": _clone_pivots(base_pivots),
        "undo_stack": [] as Array[Dictionary],
        "redo_stack": [] as Array[Dictionary],
        "loaded_project_path": "",
        "loaded_version_id": "",
        "_drag_active": false,
        "_drag_layer_id": "",
        "_drag_start_pt": Vector2i.ZERO,
    }
    sessions[sample_id] = sess
    return sess

func has_session(sample_id: String) -> bool:
    return sessions.has(sample_id)

func get_session(sample_id: String) -> Dictionary:
    return sessions.get(sample_id, {})

func is_editable(sample_id: String, layer_id: String) -> bool:
    if not sessions.has(sample_id):
        return false
    var sess: Dictionary = sessions[sample_id]
    return (sess.base_pivots as Dictionary).has(layer_id)

func get_base_pivot(sample_id: String, layer_id: String) -> Vector2i:
    var sess: Dictionary = sessions[sample_id]
    return (sess.base_pivots as Dictionary)[layer_id]

func get_current_pivot(sample_id: String, layer_id: String) -> Vector2i:
    var sess: Dictionary = sessions[sample_id]
    return (sess.current_pivots as Dictionary)[layer_id]

func get_delta(sample_id: String, layer_id: String) -> Vector2i:
    return get_current_pivot(sample_id, layer_id) - get_base_pivot(sample_id, layer_id)

func clamp_to_canvas(sample_id: String, pt: Vector2i) -> Vector2i:
    var dims: Vector2i = (sessions[sample_id] as Dictionary).dims
    return Vector2i(clampi(pt.x, 0, max(0, dims.x - 1)), clampi(pt.y, 0, max(0, dims.y - 1)))

func set_pivot(sample_id: String, layer_id: String, new_pt: Vector2i, desc: String = "") -> bool:
    if not is_editable(sample_id, layer_id):
        return false
    var sess: Dictionary = sessions[sample_id]
    var clamped := clamp_to_canvas(sample_id, new_pt)
    var cur: Dictionary = sess.current_pivots
    var old_pt: Vector2i = cur[layer_id]
    if old_pt == clamped:
        return false
    var before := _clone_pivots(cur)
    cur[layer_id] = clamped
    var after := _clone_pivots(cur)
    (sess.undo_stack as Array).append({
        "desc": desc if not desc.is_empty() else ("Chỉnh tâm %s → (%d, %d)" % [layer_id, clamped.x, clamped.y]),
        "before": before,
        "after": after,
    })
    sess.redo_stack = [] as Array[Dictionary]
    return true

func begin_drag(sample_id: String, layer_id: String) -> bool:
    if not is_editable(sample_id, layer_id):
        return false
    var sess: Dictionary = sessions[sample_id]
    sess._drag_active = true
    sess._drag_layer_id = layer_id
    sess._drag_start_pt = (sess.current_pivots as Dictionary)[layer_id]
    return true

func preview_drag(sample_id: String, pt: Vector2i) -> Vector2i:
    var sess: Dictionary = sessions[sample_id]
    if not bool(sess._drag_active):
        return Vector2i.ZERO
    var lid := String(sess._drag_layer_id)
    var clamped := clamp_to_canvas(sample_id, pt)
    (sess.current_pivots as Dictionary)[lid] = clamped
    return clamped

func commit_drag(sample_id: String, final_pt: Vector2i) -> bool:
    var sess: Dictionary = sessions[sample_id]
    if not bool(sess._drag_active):
        return false
    var lid := String(sess._drag_layer_id)
    var start_pt: Vector2i = sess._drag_start_pt
    var clamped := clamp_to_canvas(sample_id, final_pt)
    sess._drag_active = false
    sess._drag_layer_id = ""
    var cur: Dictionary = sess.current_pivots
    cur[lid] = clamped
    if clamped == start_pt:
        return false
    var before := _clone_pivots(cur)
    before[lid] = start_pt
    var after := _clone_pivots(cur)
    (sess.undo_stack as Array).append({
        "desc": "Kéo tâm %s → (%d, %d)" % [lid, clamped.x, clamped.y],
        "before": before,
        "after": after,
    })
    sess.redo_stack = [] as Array[Dictionary]
    return true

func cancel_drag(sample_id: String) -> void:
    if not sessions.has(sample_id):
        return
    var sess: Dictionary = sessions[sample_id]
    if bool(sess._drag_active):
        var lid := String(sess._drag_layer_id)
        (sess.current_pivots as Dictionary)[lid] = sess._drag_start_pt
        sess._drag_active = false
        sess._drag_layer_id = ""

func reset_pivot(sample_id: String, layer_id: String) -> bool:
    if not is_editable(sample_id, layer_id):
        return false
    var base_pt := get_base_pivot(sample_id, layer_id)
    return set_pivot(sample_id, layer_id, base_pt, "Đặt lại tâm %s về chuẩn" % layer_id)

func reset_all_pivots(sample_id: String) -> bool:
    if not sessions.has(sample_id):
        return false
    var sess: Dictionary = sessions[sample_id]
    var cur: Dictionary = sess.current_pivots
    var base: Dictionary = sess.base_pivots
    var changed := false
    for lid: String in sess.editable_ids:
        if cur[lid] != base[lid]:
            changed = true
            break
    if not changed:
        return false
    var before := _clone_pivots(cur)
    var after := _clone_pivots(base)
    sess.current_pivots = _clone_pivots(base)
    (sess.undo_stack as Array).append({
        "desc": "Đặt lại toàn bộ điểm xoay mẫu %s về chuẩn" % sample_id,
        "before": before,
        "after": after,
    })
    sess.redo_stack = [] as Array[Dictionary]
    return true

func can_undo(sample_id: String) -> bool:
    if not sessions.has(sample_id):
        return false
    return not ((sessions[sample_id] as Dictionary).undo_stack as Array).is_empty()

func can_redo(sample_id: String) -> bool:
    if not sessions.has(sample_id):
        return false
    return not ((sessions[sample_id] as Dictionary).redo_stack as Array).is_empty()

func undo(sample_id: String) -> bool:
    if not can_undo(sample_id):
        return false
    var sess: Dictionary = sessions[sample_id]
    var ust: Array = sess.undo_stack
    var step: Dictionary = ust.pop_back()
    (sess.redo_stack as Array).append(step)
    sess.current_pivots = _clone_pivots(step.before as Dictionary)
    return true

func redo(sample_id: String) -> bool:
    if not can_redo(sample_id):
        return false
    var sess: Dictionary = sessions[sample_id]
    var rst: Array = sess.redo_stack
    var step: Dictionary = rst.pop_back()
    (sess.undo_stack as Array).append(step)
    sess.current_pivots = _clone_pivots(step.after as Dictionary)
    return true

func get_modified_count(sample_id: String) -> int:
    if not sessions.has(sample_id):
        return 0
    var sess: Dictionary = sessions[sample_id]
    var cur: Dictionary = sess.current_pivots
    var base: Dictionary = sess.base_pivots
    var n := 0
    for lid: String in sess.editable_ids:
        if cur[lid] != base[lid]:
            n += 1
    return n

func has_edits_from_canonical(sample_id: String) -> bool:
    return get_modified_count(sample_id) > 0

func is_dirty(sample_id: String) -> bool:
    if not sessions.has(sample_id):
        return false
    var sess: Dictionary = sessions[sample_id]
    var cur: Dictionary = sess.current_pivots
    var saved: Dictionary = sess.saved_pivots
    for lid: String in sess.editable_ids:
        if cur[lid] != saved[lid]:
            return true
    return false

func get_dirty_sample_ids() -> Array[String]:
    var out: Array[String] = []
    # Deterministic canonical order: front first, then crossed, then any others
    for preferred: String in ["front", "crossed"]:
        if sessions.has(preferred) and is_dirty(preferred):
            out.append(preferred)
    for sid_v: Variant in sessions.keys():
        var sid := String(sid_v)
        if not out.has(sid) and is_dirty(sid):
            out.append(sid)
    return out

func has_any_dirty() -> bool:
    return not get_dirty_sample_ids().is_empty()

func discard_unsaved_changes(sample_id: String) -> void:
    if not sessions.has(sample_id):
        return
    var sess: Dictionary = sessions[sample_id]
    sess.current_pivots = _clone_pivots(sess.saved_pivots as Dictionary)
    sess.undo_stack = [] as Array[Dictionary]
    sess.redo_stack = [] as Array[Dictionary]

func discard_all_dirty_changes() -> void:
    for sid: String in get_dirty_sample_ids():
        discard_unsaved_changes(sid)

func save_all_dirty_versions(projects_root: String) -> Dictionary:
    var dirty_ids := get_dirty_sample_ids()
    var saved: Array[Dictionary] = []
    for sid: String in dirty_ids:
        var sess_asset := String((sessions[sid] as Dictionary).get("asset_type", "character"))
        var res := save_new_version(projects_root, sid, sess_asset)
        if not bool(res.ok):
            return {
                "ok": false,
                "failed_sample": sid,
                "error_path": String(res.get("error_path", projects_root)),
                "error_msg": "Lưu mẫu '%s' (%s) thất bại: %s" % [sid, sess_asset, String(res.get("error_msg", ""))],
                "saved": saved,
            }
        saved.append({
            "asset_type": sess_asset,
            "sample_id": sid,
            "version_id": String(res.version_id),
            "path": String(res.path),
        })
    return {
        "ok": true,
        "saved": saved,
    }

static func _timestamp_compact() -> String:
    var dt := Time.get_datetime_dict_from_system()
    return "%04d%02d%02d-%02d%02d%02d" % [
        int(dt.year),
        int(dt.month),
        int(dt.day),
        int(dt.hour),
        int(dt.minute),
        int(dt.second),
    ]

static func _timestamp_iso() -> String:
    var dt := Time.get_datetime_dict_from_system()
    return "%04d-%02d-%02dT%02d:%02d:%02d" % [
        int(dt.year),
        int(dt.month),
        int(dt.day),
        int(dt.hour),
        int(dt.minute),
        int(dt.second),
    ]

func save_new_version(projects_root: String, sample_id: String, asset_type: String = "") -> Dictionary:
    if not sessions.has(sample_id):
        return {"ok": false, "error_path": projects_root, "error_msg": "Chưa có phiên làm việc cho mẫu '%s'." % sample_id}
    var sess: Dictionary = sessions[sample_id]
    var effective_asset := asset_type if not asset_type.is_empty() else String(sess.get("asset_type", "character"))
    var ts := _timestamp_compact()
    var ver_num := 1
    var version_id := ""
    var version_dir := ""
    while true:
        version_id = "%s-%s-v%03d" % [ts, sample_id, ver_num]
        version_dir = projects_root.path_join(version_id)
        if not DirAccess.dir_exists_absolute(version_dir):
            break
        ver_num += 1
        if ver_num > 9999:
            return {"ok": false, "error_path": projects_root, "error_msg": "Không tạo được thư mục phiên bản mới."}

    if FileAccess.file_exists(projects_root):
        return {"ok": false, "error_path": projects_root, "error_msg": "Đường dẫn thư mục lưu đang trỏ tới một tệp tin, không thể tạo thư mục phiên bản."}
    var mk_err := DirAccess.make_dir_recursive_absolute(version_dir)
    if mk_err != OK:
        return {"ok": false, "error_path": version_dir, "error_msg": "Không tạo được thư mục lưu phiên bản (mã %d)." % mk_err}

    var json_path := version_dir.path_join("workspace.json")
    if FileAccess.file_exists(json_path):
        return {"ok": false, "error_path": json_path, "error_msg": "Từ chối ghi đè tệp phiên bản đã tồn tại."}

    var pivots_arr: Array[Dictionary] = []
    var cur: Dictionary = sess.current_pivots
    var base: Dictionary = sess.base_pivots
    for lid: String in sess.editable_ids:
        var bpt: Vector2i = base[lid]
        var cpt: Vector2i = cur[lid]
        pivots_arr.append({
            "layer_id": lid,
            "base": [bpt.x, bpt.y],
            "pivot": [cpt.x, cpt.y],
        })

    var dims: Vector2i = sess.dims
    var payload := {
        "schema_version": SCHEMA_VERSION,
        "version_id": version_id,
        "created_at": _timestamp_iso(),
        "asset_type": effective_asset,
        "sample_id": sample_id,
        "source_id": String(sess.source_id),
        "metadata_sha256": String(sess.metadata_sha256),
        "canvas_size": [dims.x, dims.y],
        "pivots": pivots_arr,
    }

    var f := FileAccess.open(json_path, FileAccess.WRITE)
    if f == null:
        return {"ok": false, "error_path": json_path, "error_msg": "Không mở được tệp để ghi bản làm việc."}
    f.store_string(JSON.stringify(payload, "  ") + "\n")
    f.close()

    sess.saved_pivots = _clone_pivots(cur)
    sess.loaded_project_path = json_path
    sess.loaded_version_id = version_id
    return {
        "ok": true,
        "version_id": version_id,
        "path": json_path,
        "modified_from_canonical": get_modified_count(sample_id),
    }

static func _parse_int_pair(v: Variant, field_name: String, err_fields: Array[String], err_msgs: Array[String]) -> Dictionary:
    if typeof(v) != TYPE_ARRAY:
        if not err_fields.has(field_name):
            err_fields.append(field_name)
        err_msgs.append("%s: sai kiểu (cần mảng 2 số nguyên)" % field_name)
        return {"ok": false}
    var arr: Array = v
    if arr.size() != 2:
        if not err_fields.has(field_name):
            err_fields.append(field_name)
        err_msgs.append("%s: cần đúng 2 tọa độ [x, y]" % field_name)
        return {"ok": false}
    var coords: Array[int] = []
    for i in range(2):
        var elem: Variant = arr[i]
        var t := typeof(elem)
        if t == TYPE_INT:
            coords.append(int(elem))
        elif t == TYPE_FLOAT:
            var fv := float(elem)
            if is_nan(fv) or is_inf(fv) or fv != floor(fv):
                if not err_fields.has(field_name):
                    err_fields.append(field_name)
                err_msgs.append("%s: tọa độ phải là số nguyên (nhận %s)" % [field_name, str(elem)])
                return {"ok": false}
            coords.append(int(fv))
        else:
            if not err_fields.has(field_name):
                err_fields.append(field_name)
            err_msgs.append("%s: tọa độ sai kiểu (cần số nguyên, nhận %s)" % [field_name, type_string(t)])
            return {"ok": false}
    return {"ok": true, "value": Vector2i(coords[0], coords[1])}

func validate_project_file(json_path: String, sample_id: String, expected_asset_type: String = "character") -> Dictionary:
    if not sessions.has(sample_id):
        return {
            "ok": false,
            "error_path": json_path,
            "error_fields": ["<session>"],
            "error_msg": "Chưa nạp dữ liệu nguồn cho mẫu '%s'." % sample_id,
        }
    if not FileAccess.file_exists(json_path):
        return {
            "ok": false,
            "error_path": json_path,
            "error_fields": ["<file>"],
            "error_msg": "Không tìm thấy tệp bản làm việc.",
        }
    var txt := FileAccess.get_file_as_string(json_path)
    if txt.strip_edges().is_empty():
        return {
            "ok": false,
            "error_path": json_path,
            "error_fields": ["<json>"],
            "error_msg": "Tệp JSON bản làm việc rỗng.",
        }
    var parsed: Variant = JSON.parse_string(txt)
    if typeof(parsed) != TYPE_DICTIONARY:
        return {
            "ok": false,
            "error_path": json_path,
            "error_fields": ["<json>"],
            "error_msg": "JSON hỏng hoặc không phải đối tượng.",
        }

    var doc: Dictionary = parsed
    var sess: Dictionary = sessions[sample_id]
    var err_fields: Array[String] = []
    var err_msgs: Array[String] = []

    var add_e := func(fn: String, m: String):
        if not err_fields.has(fn):
            err_fields.append(fn)
        err_msgs.append("%s: %s" % [fn, m])

    # Required header fields
    if not doc.has("schema_version") or typeof(doc.schema_version) != TYPE_STRING or String(doc.schema_version) != SCHEMA_VERSION:
        add_e.call("schema_version", "thiếu hoặc sai phiên bản lược đồ (cần %s)" % SCHEMA_VERSION)

    var ver_id := ""
    if not doc.has("version_id") or typeof(doc.version_id) != TYPE_STRING or String(doc.version_id).strip_edges().is_empty():
        add_e.call("version_id", "thiếu hoặc sai kiểu version_id")
    else:
        ver_id = String(doc.version_id).strip_edges()

    if not doc.has("asset_type") or typeof(doc.asset_type) != TYPE_STRING:
        add_e.call("asset_type", "thiếu hoặc sai kiểu asset_type")
    elif String(doc.asset_type) != expected_asset_type:
        add_e.call("asset_type", "sai loại tài sản (tệp='%s', đang chọn='%s')" % [String(doc.asset_type), expected_asset_type])

    if not doc.has("sample_id") or typeof(doc.sample_id) != TYPE_STRING:
        add_e.call("sample_id", "thiếu hoặc sai kiểu sample_id")
    elif String(doc.sample_id) != sample_id:
        add_e.call("sample_id", "sai mẫu (tệp='%s', đang mở='%s')" % [String(doc.sample_id), sample_id])

    if not doc.has("source_id") or typeof(doc.source_id) != TYPE_STRING:
        add_e.call("source_id", "thiếu hoặc sai kiểu source_id")
    elif String(doc.source_id) != String(sess.source_id):
        add_e.call("source_id", "sai ID nguồn (tệp='%s', chuẩn='%s')" % [String(doc.source_id), String(sess.source_id)])

    if not doc.has("metadata_sha256") or typeof(doc.metadata_sha256) != TYPE_STRING:
        add_e.call("metadata_sha256", "thiếu hoặc sai kiểu metadata_sha256")
    elif String(doc.metadata_sha256).to_lower() != String(sess.metadata_sha256).to_lower():
        add_e.call("metadata_sha256", "sai mã băm metadata.json nguồn")

    var expected_dims: Vector2i = sess.dims
    if not doc.has("canvas_size"):
        add_e.call("canvas_size", "thiếu kích thước canvas_size")
    else:
        var cs_r := _parse_int_pair(doc.canvas_size, "canvas_size", err_fields, err_msgs)
        if cs_r.ok and (cs_r.value as Vector2i) != expected_dims:
            add_e.call("canvas_size", "sai kích thước ảnh (tệp=%s, chuẩn=%s)" % [str(cs_r.value), str(expected_dims)])

    # Pivots array validation
    var parsed_pivots := {}
    var base_map: Dictionary = sess.base_pivots
    if not doc.has("pivots") or typeof(doc.pivots) != TYPE_ARRAY:
        add_e.call("pivots", "thiếu hoặc sai kiểu mảng pivots")
    else:
        var p_arr: Array = doc.pivots
        var seen := {}
        for idx in range(p_arr.size()):
            var entry_v: Variant = p_arr[idx]
            var pf := "pivots[%d]" % idx
            if typeof(entry_v) != TYPE_DICTIONARY:
                add_e.call(pf, "phần tử phải là đối tượng JSON")
                continue
            var entry: Dictionary = entry_v
            if not entry.has("layer_id") or typeof(entry.layer_id) != TYPE_STRING or String(entry.layer_id).strip_edges().is_empty():
                add_e.call(pf + ".layer_id", "thiếu hoặc sai kiểu layer_id")
                continue
            var lid := String(entry.layer_id).strip_edges()
            if seen.has(lid):
                add_e.call("pivots." + lid, "trùng lớp '%s' trong tệp bản làm việc" % lid)
                continue
            seen[lid] = true
            if not base_map.has(lid):
                add_e.call("pivots." + lid, "lớp '%s' không thuộc danh sách điểm xoay hợp lệ của mẫu '%s'" % [lid, sample_id])
                continue
            if not entry.has("pivot"):
                add_e.call("pivots." + lid + ".pivot", "thiếu tọa độ pivot của lớp '%s'" % lid)
                continue
            var pt_r := _parse_int_pair(entry.pivot, "pivots." + lid + ".pivot", err_fields, err_msgs)
            if pt_r.ok:
                var pt: Vector2i = pt_r.value
                if pt.x < 0 or pt.y < 0 or pt.x >= expected_dims.x or pt.y >= expected_dims.y:
                    add_e.call("pivots." + lid + ".pivot", "tọa độ (%d, %d) nằm ngoài ảnh (%dx%d)" % [pt.x, pt.y, expected_dims.x, expected_dims.y])
                else:
                    parsed_pivots[lid] = pt
            if entry.has("base"):
                var b_r := _parse_int_pair(entry.base, "pivots." + lid + ".base", err_fields, err_msgs)
                if b_r.ok and (b_r.value as Vector2i) != (base_map[lid] as Vector2i):
                    add_e.call("pivots." + lid + ".base", "tâm gốc không khớp metadata chuẩn (%s != %s)" % [str(b_r.value), str(base_map[lid])])

        var missing: Array[String] = []
        for req_lid: String in sess.editable_ids:
            if not seen.has(req_lid):
                missing.append(req_lid)
        if not missing.is_empty():
            add_e.call("pivots", "thiếu lớp bắt buộc: %s" % ", ".join(missing))

    if not err_msgs.is_empty():
        return {
            "ok": false,
            "error_path": json_path,
            "error_fields": err_fields,
            "error_msg": "; ".join(err_msgs),
        }

    return {
        "ok": true,
        "path": json_path,
        "version_id": ver_id,
        "pivots": parsed_pivots,
    }

func load_project_file(json_path: String, sample_id: String, expected_asset_type: String = "character") -> Dictionary:
    var v := validate_project_file(json_path, sample_id, expected_asset_type)
    if not bool(v.ok):
        # Strictly preserve current working session on ANY error!
        return v
    var sess: Dictionary = sessions[sample_id]
    sess.current_pivots = _clone_pivots(v.pivots as Dictionary)
    sess.saved_pivots = _clone_pivots(v.pivots as Dictionary)
    sess.undo_stack = [] as Array[Dictionary]
    sess.redo_stack = [] as Array[Dictionary]
    sess.loaded_project_path = json_path
    sess.loaded_version_id = String(v.version_id)
    return v
