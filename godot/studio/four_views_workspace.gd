class_name StudioFourViewsWorkspace
extends RefCounted

# Quan ly bo anh tham chieu Bon goc nhin cap 1 (M1.5-04) — ngoai tuyen 100% tren CPU:
# - Quyen uoc trai/phai thong nhat: theo phia co the nhan vat nhin thay
#   (Nghieng trai = phia than trai cua nhan vat; Nghieng phai = phia than phai cua nhan vat).
# - Khong mac dinh anh goc la chinh dien; chi gan lam goc Truoc khi nguoi dung chon.
# - Tao prompt tieng Viet + huong dan dinh kem anh goc ngoai tuyen (bang 2x2 & tung goc rieng), xuat TXT UTF-8.
# - Nhap tung anh (PNG/JPG/JPEG/WebP) hoac chia bang 2x2 co xem truoc va gan lai o truoc khi ap dung.
# - Luu ban phien ban hoa kem ban sao anh bang duong dan tuong doi (di chuyen may/thu muc van mo lai duoc).
# - Giu doc lap voi studio-pivot-workspace.v1, lop tinh M1, M1-04 va M1-05.

const SCHEMA_VERSION := "studio-four-views.v1"
const DEFAULT_STORAGE_REL := "runs/studio-four-views"
const SLOT_ORDER: Array[String] = ["front", "back", "left_side", "right_side"]
const SUPPORTED_EXTS: Array[String] = ["png", "jpg", "jpeg", "webp"]
const ASPECT_WARN_TOL := 0.20

const SLOT_LABELS_VI := {
    "front": "Trước (Chính diện)",
    "back": "Sau (Mặt lưng)",
    "left_side": "Nghiêng trái (phía thân trái nhân vật)",
    "right_side": "Nghiêng phải (phía thân phải nhân vật)",
}

const SLOT_SHORT_VI := {
    "front": "Trước",
    "back": "Sau",
    "left_side": "Nghiêng trái",
    "right_side": "Nghiêng phải",
}

const PROMPT_MODES: Array[Dictionary] = [
    {"id": "sheet_2x2", "label": "Bảng 2×2 (đủ 4 góc)"},
    {"id": "single_front", "label": "Riêng góc Trước"},
    {"id": "single_back", "label": "Riêng góc Sau"},
    {"id": "single_left_side", "label": "Riêng Nghiêng trái"},
    {"id": "single_right_side", "label": "Riêng Nghiêng phải"},
]

var sessions: Dictionary = {} # sample_id -> Dictionary

static func slot_label(slot_id: String) -> String:
    return String(SLOT_LABELS_VI.get(slot_id, slot_id))

static func slot_short(slot_id: String) -> String:
    return String(SLOT_SHORT_VI.get(slot_id, slot_id))

static func _sha256_bytes(bytes: PackedByteArray) -> String:
    var ctx := HashingContext.new()
    ctx.start(HashingContext.HASH_SHA256)
    ctx.update(bytes)
    return ctx.finish().hex_encode()

static func _image_content_sha256(img: Image) -> String:
    if img == null or img.is_empty():
        return ""
    # Hash raw RGBA8 dimensions + pixel bytes so identical visual content matches across formats
    var ctx := HashingContext.new()
    ctx.start(HashingContext.HASH_SHA256)
    ctx.update(("%dx%d:" % [img.get_width(), img.get_height()]).to_utf8_buffer())
    ctx.update(img.get_data())
    return ctx.finish().hex_encode()

static func load_supported_image(file_path: String) -> Dictionary:
    if file_path.strip_edges().is_empty():
        return {"ok": false, "error_path": file_path, "error_msg": "Đường dẫn tệp ảnh rỗng."}
    var ext := file_path.get_extension().to_lower()
    if not SUPPORTED_EXTS.has(ext):
        return {
            "ok": false,
            "error_path": file_path,
            "error_msg": "Định dạng '.%s' không được hỗ trợ. Chỉ nhận PNG, JPG/JPEG hoặc WebP." % ext,
        }
    if not FileAccess.file_exists(file_path):
        return {"ok": false, "error_path": file_path, "error_msg": "Không tìm thấy tệp ảnh."}
    var raw_bytes := FileAccess.get_file_as_bytes(file_path)
    if raw_bytes.size() < 12:
        return {
            "ok": false,
            "error_path": file_path,
            "error_msg": "Tệp ảnh quá nhỏ hoặc bị cắt cụt (%d byte)." % raw_bytes.size(),
        }
    var sig_ok := false
    if ext == "png":
        sig_ok = (raw_bytes[0] == 0x89 and raw_bytes[1] == 0x50 and raw_bytes[2] == 0x4E and raw_bytes[3] == 0x47 and raw_bytes[4] == 0x0D and raw_bytes[5] == 0x0A and raw_bytes[6] == 0x1A and raw_bytes[7] == 0x0A)
    elif ext == "jpg" or ext == "jpeg":
        sig_ok = (raw_bytes[0] == 0xFF and raw_bytes[1] == 0xD8 and raw_bytes[2] == 0xFF)
    elif ext == "webp":
        sig_ok = (raw_bytes[0] == 0x52 and raw_bytes[1] == 0x49 and raw_bytes[2] == 0x46 and raw_bytes[3] == 0x46 and raw_bytes[8] == 0x57 and raw_bytes[9] == 0x45 and raw_bytes[10] == 0x42 and raw_bytes[11] == 0x50)
    if not sig_ok:
        return {
            "ok": false,
            "error_path": file_path,
            "error_msg": "Nội dung tệp không khớp chữ ký định dạng '.%s' (tệp hỏng hoặc đổi đuôi)." % ext,
        }
    var im := Image.new()
    var err := im.load(file_path)
    if err != OK or im.is_empty():
        return {
            "ok": false,
            "error_path": file_path,
            "error_msg": "Tệp ảnh hỏng hoặc không giải mã được (mã lỗi %d)." % err,
        }
    im.convert(Image.FORMAT_RGBA8)
    var file_sha := FileAccess.get_sha256(file_path)
    var content_sha := _image_content_sha256(im)
    return {
        "ok": true,
        "path": file_path,
        "image": im,
        "dims": im.get_size(),
        "file_sha256": file_sha,
        "content_sha256": content_sha,
    }

static func _make_empty_slot(slot_id: String) -> Dictionary:
    return {
        "slot_id": slot_id,
        "status": "empty", # "empty" | "assigned" | "missing"
        "reviewed": false,
        "source_kind": "",
        "source_path": "",
        "rel_path": "",
        "file_sha256": "",
        "content_sha256": "",
        "dims": Vector2i.ZERO,
        "image": null,
        "error_msg": "",
    }

static func build_prompt_template(prompt_mode: String, sample_id: String, keep_traits: String, origin_path: String = "") -> String:
    var traits_clean := keep_traits.strip_edges()
    var traits_block := traits_clean if not traits_clean.is_empty() else "(Ghi thêm đặc điểm nhân vật cần giữ: kiểu tóc, khuôn mặt, trang phục, họa tiết, màu sắc, vũ khí và bên đeo...)"
    var ref_name := origin_path.get_file() if not origin_path.is_empty() else "ảnh gốc nhân vật"
    var base_header := (
        "[HƯỚNG DẪN SỬ DỤNG NGOẠI TUYẾN]\n" +
        "- Đính kèm ảnh gốc '%s' (mẫu %s) trong Google Flow hoặc công cụ tạo ảnh bên ngoài.\n" +
        "- Quy ước góc nhìn: Nghiêng trái = nhìn phía thân trái của nhân vật; Nghiêng phải = nhìn phía thân phải của nhân vật.\n\n" +
        "[YÊU CẦU GIỮ NHẤT QUÁN]\n" +
        "- Giữ cùng nhận dạng khuôn mặt, kiểu tóc, vóc dáng, tỷ lệ đầu–thân–chi, trang phục, hoa văn, bảng màu, phụ kiện, vũ khí và đúng bên đeo như ảnh gốc.\n" +
        "- Cùng tư thế đứng trung tính (thẳng lưng, hai tay thả tự nhiên/ổn định để đối chiếu giải phẫu), cùng tỷ lệ nhân vật và ánh sáng dịu đồng đều.\n" +
        "- Góc nhìn trực giao (orthographic turnaround), hiển thị đủ toàn thân từ đỉnh đầu đến hết giày/ủng, không cắt chi tiết, nền đơn giản đồng màu (không chữ, không ký hiệu).\n" +
        "- Đặc điểm riêng cần ưu tiên giữ: %s\n\n"
    ) % [ref_name, sample_id, traits_block]

    var target_block := ""
    if prompt_mode == "sheet_2x2":
        target_block = (
            "[BỐ CỤC BẢNG 2×2 — BỐN GÓC NHÌN]\n" +
            "- Tạo đúng một bảng lưới 2×2 gồm 4 ô kích thước bằng nhau, có khoảng trống gọn đều giữa các ô, KHÔNG chữ chú thích, KHÔNG khung tiêu đề, KHÔNG cắt tay/chân/vũ khí/tóc:\n" +
            "  • Ô Trên-Trái: Góc Trước (chính diện nhân vật).\n" +
            "  • Ô Trên-Phải: Góc Sau (mặt lưng nhân vật, thấy rõ sau tóc, sau áo, thắt lưng, tà sau và phụ kiện sau lưng).\n" +
            "  • Ô Dưới-Trái: Góc Nghiêng trái (nhìn ngang phía thân trái của nhân vật, lộ đúng vũ khí/phụ kiện đeo bên trái).\n" +
            "  • Ô Dưới-Phải: Góc Nghiêng phải (nhìn ngang phía thân phải của nhân vật, lộ đúng vũ khí/phụ kiện đeo bên phải).\n"
        )
    elif prompt_mode == "single_front":
        target_block = "[GÓC CẦN TẠO: TRƯỚC (CHÍNH DIỆN)]\n- Tạo 1 ảnh đơn toàn thân góc Trước (nhìn thẳng chính diện nhân vật), tư thế đứng trung tính, đủ từ đầu đến chân, nền đơn giản không chữ.\n"
    elif prompt_mode == "single_back":
        target_block = "[GÓC CẦN TẠO: SAU (MẶT LƯNG)]\n- Tạo 1 ảnh đơn toàn thân góc Sau (nhìn thẳng mặt lưng nhân vật), giữ đúng kiểu tóc phía sau, phần lưng trang phục, tà sau và bên đeo vũ khí tương ứng với ảnh gốc, nền đơn giản không chữ.\n"
    elif prompt_mode == "single_left_side":
        target_block = "[GÓC CẦN TẠO: NGHIÊNG TRÁI (PHÍA THÂN TRÁI NHÂN VẬT)]\n- Tạo 1 ảnh đơn toàn thân góc Nghiêng trái (nhìn trực giao 90° vào phía thân trái của nhân vật), giữ đúng hình khối bên trái, tay áo, túi và vũ khí đúng bên đeo, nền đơn giản không chữ.\n"
    else:
        target_block = "[GÓC CẦN TẠO: NGHIÊNG PHẢI (PHÍA THÂN PHẢI NHÂN VẬT)]\n- Tạo 1 ảnh đơn toàn thân góc Nghiêng phải (nhìn trực giao 90° vào phía thân phải của nhân vật), giữ đúng hình khối bên phải, tay áo, túi và vũ khí đúng bên đeo, nền đơn giản không chữ.\n"

    var honesty_note := (
        "\n[LƯU Ý KIỂM TRA]\n" +
        "- Công cụ tạo ảnh bên ngoài có thể vẫn tạo sai lệch nhỏ về hoa văn, phụ kiện hoặc bên trái/phải; hãy đối chiếu từng góc với ảnh gốc và tự xác nhận trước khi dùng làm tham chiếu trong Studio."
    )
    return base_header + target_block + honesty_note

func _compute_fingerprint(sess: Dictionary) -> String:
    var parts: Array = [
        String(sess.origin.get("source_kind", "")),
        String(sess.origin.get("source_path", "")),
        String(sess.origin.get("content_sha256", "")),
        String(sess.get("keep_traits", "")),
        String(sess.get("prompt_mode", "")),
        String(sess.get("prompt_text", "")),
        String(sess.get("notes", "")),
    ]
    var sls: Dictionary = sess.slots
    for sid: String in SLOT_ORDER:
        var sl: Dictionary = sls[sid]
        parts.append("%s|%s|%s|%s|%s" % [
            sid,
            String(sl.status),
            str(bool(sl.reviewed)),
            String(sl.content_sha256),
            String(sl.source_path),
        ])
    var drafts: Dictionary = sess.get("prompt_drafts", {})
    for pm_e: Dictionary in PROMPT_MODES:
        var pmid := String(pm_e.id)
        if drafts.has(pmid):
            parts.append("draft:%s=%s" % [pmid, String(drafts[pmid])])
    return _sha256_bytes("\n".join(PackedStringArray(parts)).to_utf8_buffer())

func init_sample(static_data: Dictionary, asset_type: String = "character") -> Dictionary:
    var sample_id := String(static_data.get("sample_id", ""))
    var source_id := String(static_data.get("source_id", ""))
    var meta_sha := String(static_data.get("metadata_sha256", ""))

    if sessions.has(sample_id):
        var ex: Dictionary = sessions[sample_id]
        if String(ex.source_id) == source_id and String(ex.metadata_sha256) == meta_sha:
            return ex

    var orig_path := String(static_data.get("source_dir", "")).path_join("original.png")
    var orig_img: Image = static_data.get("original", null)
    var orig_file_sha := FileAccess.get_sha256(orig_path) if FileAccess.file_exists(orig_path) else ""
    var orig_content_sha := _image_content_sha256(orig_img) if orig_img != null else ""
    var orig_dims := orig_img.get_size() if orig_img != null else Vector2i.ZERO

    var slots := {}
    for sid: String in SLOT_ORDER:
        slots[sid] = _make_empty_slot(sid)

    var default_traits := (
        "Nhân vật mẫu front: áo giáp vải xanh ngọc thắt lưng da nâu, bao cổ tay da, quần tối màu, ủng nâu, tóc ngắn nâu."
        if sample_id == "front"
        else "Nhân vật mẫu crossed: tóc tím buộc cao, áo sơ mi trắng khoác corset nâu, thắt lưng nhiều túi da bên phải, tà váy đỏ thêu vàng, kiếm đeo bên trái, ủng nâu cao cổ."
    )
    var default_prompt := build_prompt_template("sheet_2x2", sample_id, default_traits, orig_path)

    var sess := {
        "asset_type": asset_type,
        "sample_id": sample_id,
        "source_id": source_id,
        "metadata_sha256": meta_sha,
        "canonical_origin": {
            "source_kind": "canonical_m1",
            "source_path": orig_path,
            "rel_path": "images/origin.png",
            "file_sha256": orig_file_sha,
            "content_sha256": orig_content_sha,
            "dims": orig_dims,
            "image": orig_img,
        },
        "origin": {
            "source_kind": "canonical_m1",
            "source_path": orig_path,
            "rel_path": "images/origin.png",
            "file_sha256": orig_file_sha,
            "content_sha256": orig_content_sha,
            "dims": orig_dims,
            "image": orig_img,
        },
        "slots": slots,
        "keep_traits": default_traits,
        "prompt_mode": "sheet_2x2",
        "prompt_text": default_prompt,
        "prompt_custom_edited": false,
        "prompt_drafts": {},
        "notes": "",
        "loaded_bundle_path": "",
        "loaded_version_id": "",
        "saved_snapshot": {},
        "saved_fingerprint": "",
    }
    sess.saved_fingerprint = _compute_fingerprint(sess)
    sess.saved_snapshot = _snapshot_session_state(sess)
    sessions[sample_id] = sess
    return sess

static func _snapshot_session_state(sess: Dictionary) -> Dictionary:
    var slots_copy := {}
    for sid: String in SLOT_ORDER:
        slots_copy[sid] = (sess.slots[sid] as Dictionary).duplicate(false)
    return {
        "origin": (sess.origin as Dictionary).duplicate(false),
        "slots": slots_copy,
        "keep_traits": String(sess.keep_traits),
        "prompt_mode": String(sess.prompt_mode),
        "prompt_text": String(sess.prompt_text),
        "prompt_custom_edited": bool(sess.prompt_custom_edited),
        "prompt_drafts": (sess.get("prompt_drafts", {}) as Dictionary).duplicate(true),
        "notes": String(sess.notes),
    }

func _restore_snapshot(sess: Dictionary, snap: Dictionary) -> void:
    sess.origin = (snap.origin as Dictionary).duplicate(false)
    var sls := {}
    for sid: String in SLOT_ORDER:
        sls[sid] = (snap.slots[sid] as Dictionary).duplicate(false)
    sess.slots = sls
    sess.keep_traits = String(snap.keep_traits)
    sess.prompt_mode = String(snap.prompt_mode)
    sess.prompt_text = String(snap.prompt_text)
    sess.prompt_custom_edited = bool(snap.prompt_custom_edited)
    sess.prompt_drafts = (snap.get("prompt_drafts", {}) as Dictionary).duplicate(true)
    sess.notes = String(snap.notes)

func has_session(sample_id: String) -> bool:
    return sessions.has(sample_id)

func get_session(sample_id: String) -> Dictionary:
    return sessions.get(sample_id, {})

func is_dirty(sample_id: String) -> bool:
    if not sessions.has(sample_id):
        return false
    var sess: Dictionary = sessions[sample_id]
    return _compute_fingerprint(sess) != String(sess.saved_fingerprint)

func get_dirty_sample_ids() -> Array[String]:
    var out: Array[String] = []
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
    if not (sess.saved_snapshot as Dictionary).is_empty():
        _restore_snapshot(sess, sess.saved_snapshot as Dictionary)

func discard_all_dirty_changes() -> void:
    for sid: String in get_dirty_sample_ids():
        discard_unsaved_changes(sid)

# --- Origin & Prompt Controls ---
func set_origin_from_file(sample_id: String, file_path: String) -> Dictionary:
    if not sessions.has(sample_id):
        return {"ok": false, "error_path": file_path, "error_msg": "Chưa khởi tạo phiên cho mẫu '%s'." % sample_id}
    var r := load_supported_image(file_path)
    if not bool(r.ok):
        return r
    var sess: Dictionary = sessions[sample_id]
    sess.origin = {
        "source_kind": "local_file",
        "source_path": file_path,
        "rel_path": "images/origin.png",
        "file_sha256": String(r.file_sha256),
        "content_sha256": String(r.content_sha256),
        "dims": r.dims,
        "image": r.image,
    }
    if not bool(sess.prompt_custom_edited):
        sess.prompt_text = build_prompt_template(String(sess.prompt_mode), sample_id, String(sess.keep_traits), file_path)
    return {"ok": true, "origin": sess.origin}

func restore_canonical_origin(sample_id: String) -> bool:
    if not sessions.has(sample_id):
        return false
    var sess: Dictionary = sessions[sample_id]
    sess.origin = (sess.canonical_origin as Dictionary).duplicate(false)
    if not bool(sess.prompt_custom_edited):
        sess.prompt_text = build_prompt_template(String(sess.prompt_mode), sample_id, String(sess.keep_traits), String(sess.origin.source_path))
    return true

func assign_origin_as_front(sample_id: String) -> Dictionary:
    if not sessions.has(sample_id):
        return {"ok": false, "error_msg": "Chưa có phiên cho mẫu '%s'." % sample_id}
    var sess: Dictionary = sessions[sample_id]
    var orig: Dictionary = sess.origin
    if orig.image == null:
        return {"ok": false, "error_msg": "Chưa có ảnh gốc hợp lệ."}
    sess.slots["front"] = {
        "slot_id": "front",
        "status": "assigned",
        "reviewed": false,
        "source_kind": "origin_ref",
        "source_path": String(orig.source_path),
        "rel_path": "images/slot_front.png",
        "file_sha256": String(orig.file_sha256),
        "content_sha256": String(orig.content_sha256),
        "dims": orig.dims,
        "image": (orig.image as Image).duplicate(),
        "error_msg": "",
    }
    return {"ok": true, "slot": sess.slots["front"]}

func set_prompt_mode(sample_id: String, mode_id: String, regenerate: bool = true) -> void:
    if not sessions.has(sample_id):
        return
    var sess: Dictionary = sessions[sample_id]
    var drafts: Dictionary = sess.get("prompt_drafts", {})
    var prev_mode := String(sess.prompt_mode)
    if bool(sess.prompt_custom_edited):
        drafts[prev_mode] = String(sess.prompt_text)
    sess.prompt_drafts = drafts
    if mode_id == prev_mode and not regenerate:
        return
    sess.prompt_mode = mode_id
    if drafts.has(mode_id):
        sess.prompt_text = String(drafts[mode_id])
        sess.prompt_custom_edited = true
    elif regenerate:
        sess.prompt_custom_edited = false
        sess.prompt_text = build_prompt_template(mode_id, sample_id, String(sess.keep_traits), String(sess.origin.source_path))

func has_custom_prompt(sample_id: String) -> bool:
    if not sessions.has(sample_id):
        return false
    return bool((sessions[sample_id] as Dictionary).get("prompt_custom_edited", false))

func set_keep_traits(sample_id: String, traits: String, regenerate_if_not_custom: bool = true) -> void:
    if not sessions.has(sample_id):
        return
    var sess: Dictionary = sessions[sample_id]
    sess.keep_traits = traits
    if regenerate_if_not_custom and not bool(sess.prompt_custom_edited):
        sess.prompt_text = build_prompt_template(String(sess.prompt_mode), sample_id, traits, String(sess.origin.source_path))

func regenerate_prompt(sample_id: String) -> String:
    if not sessions.has(sample_id):
        return ""
    var sess: Dictionary = sessions[sample_id]
    var cur_mode := String(sess.prompt_mode)
    var drafts: Dictionary = sess.get("prompt_drafts", {})
    drafts.erase(cur_mode)
    sess.prompt_drafts = drafts
    sess.prompt_custom_edited = false
    sess.prompt_text = build_prompt_template(cur_mode, sample_id, String(sess.keep_traits), String(sess.origin.source_path))
    return String(sess.prompt_text)

func set_prompt_text_custom(sample_id: String, text: String) -> void:
    if not sessions.has(sample_id):
        return
    var sess: Dictionary = sessions[sample_id]
    sess.prompt_text = text
    sess.prompt_custom_edited = true
    var drafts: Dictionary = sess.get("prompt_drafts", {})
    drafts[String(sess.prompt_mode)] = text
    sess.prompt_drafts = drafts

func set_notes(sample_id: String, notes_text: String) -> void:
    if not sessions.has(sample_id):
        return
    (sessions[sample_id] as Dictionary).notes = notes_text

static func export_prompt_txt(file_path: String, text: String) -> Dictionary:
    if file_path.strip_edges().is_empty():
        return {"ok": false, "error_path": file_path, "error_msg": "Đường dẫn xuất TXT rỗng."}
    var parent_dir := file_path.get_base_dir()
    if not parent_dir.is_empty():
        if FileAccess.file_exists(parent_dir):
            return {"ok": false, "error_path": parent_dir, "error_msg": "Đường dẫn thư mục xuất trỏ tới tệp tin."}
        var mk := DirAccess.make_dir_recursive_absolute(parent_dir)
        if mk != OK:
            return {"ok": false, "error_path": parent_dir, "error_msg": "Không tạo được thư mục xuất TXT (mã %d)." % mk}
    var f := FileAccess.open(file_path, FileAccess.WRITE)
    if f == null:
        return {"ok": false, "error_path": file_path, "error_msg": "Không mở được tệp TXT để ghi."}
    f.store_string(text)
    f.close()
    return {"ok": true, "path": file_path, "bytes": text.to_utf8_buffer().size()}

# --- Slot Operations & 2x2 Sheet Split ---
func import_slot_image(sample_id: String, slot_id: String, file_path: String) -> Dictionary:
    if not sessions.has(sample_id) or not SLOT_ORDER.has(slot_id):
        return {"ok": false, "error_path": file_path, "error_msg": "Mẫu hoặc ô góc nhìn không hợp lệ."}
    var r := load_supported_image(file_path)
    if not bool(r.ok):
        # Strictly preserve previous slot on read error / unsupported format!
        return r
    var sess: Dictionary = sessions[sample_id]
    sess.slots[slot_id] = {
        "slot_id": slot_id,
        "status": "assigned",
        "reviewed": false,
        "source_kind": "local_file",
        "source_path": file_path,
        "rel_path": "images/slot_%s.png" % slot_id,
        "file_sha256": String(r.file_sha256),
        "content_sha256": String(r.content_sha256),
        "dims": r.dims,
        "image": r.image,
        "error_msg": "",
    }
    return {"ok": true, "slot": sess.slots[slot_id]}

static func split_sheet_2x2(file_path: String, margin_px: int = 0) -> Dictionary:
    var r := load_supported_image(file_path)
    if not bool(r.ok):
        return r
    var im: Image = r.image
    var w := im.get_width()
    var h := im.get_height()
    if w < 32 or h < 32:
        return {"ok": false, "error_path": file_path, "error_msg": "Ảnh bảng 2×2 quá nhỏ (%dx%d px, cần tối thiểu 32×32)." % [w, h]}
    var hw := w / 2
    var hh := h / 2
    var m := clampi(margin_px, 0, min(hw / 4, hh / 4))
    var rects: Array[Rect2i] = [
        Rect2i(m, m, hw - 2 * m, hh - 2 * m),                     # 0: Top-Left
        Rect2i(hw + m, m, (w - hw) - 2 * m, hh - 2 * m),          # 1: Top-Right
        Rect2i(m, hh + m, hw - 2 * m, (h - hh) - 2 * m),          # 2: Bottom-Left
        Rect2i(hw + m, hh + m, (w - hw) - 2 * m, (h - hh) - 2 * m), # 3: Bottom-Right
    ]
    var cells: Array[Dictionary] = []
    var quad_names := ["Ô 1 · Trên-Trái", "Ô 2 · Trên-Phải", "Ô 3 · Dưới-Trái", "Ô 4 · Dưới-Phải"]
    for i in range(4):
        var rc := rects[i]
        var cell_im := Image.create_empty(rc.size.x, rc.size.y, false, Image.FORMAT_RGBA8)
        cell_im.blit_rect(im, rc, Vector2i.ZERO)
        cells.append({
            "quad_index": i,
            "quad_label": quad_names[i],
            "rect": rc,
            "image": cell_im,
            "dims": cell_im.get_size(),
            "content_sha256": _image_content_sha256(cell_im),
        })
    return {
        "ok": true,
        "source_path": file_path,
        "file_sha256": String(r.file_sha256),
        "sheet_dims": Vector2i(w, h),
        "margin_px": m,
        "cells": cells,
    }

func apply_sheet_2x2(sample_id: String, split_res: Dictionary, quad_to_slot: Array[String]) -> Dictionary:
    if not sessions.has(sample_id):
        return {"ok": false, "error_msg": "Chưa khởi tạo phiên cho mẫu '%s'." % sample_id}
    if not bool(split_res.get("ok", false)):
        return {"ok": false, "error_msg": "Dữ liệu bảng 2×2 không hợp lệ."}
    if quad_to_slot.size() != 4:
        return {"ok": false, "error_msg": "Ánh xạ bảng 2×2 phải có đúng 4 phần tử."}
    var seen := {}
    var assigned_count := 0
    for i in range(4):
        var target := quad_to_slot[i]
        if target.is_empty() or target == "skip":
            continue
        if not SLOT_ORDER.has(target):
            return {"ok": false, "error_msg": "Ô đích '%s' không hợp lệ." % target}
        if seen.has(target):
            return {"ok": false, "error_msg": "Trùng ô đích '%s' trong ánh xạ bảng 2×2." % slot_short(target)}
        seen[target] = true
        assigned_count += 1
    if assigned_count == 0:
        return {"ok": false, "error_msg": "Chưa chọn ô nào để áp dụng từ bảng 2×2."}

    var sess: Dictionary = sessions[sample_id]
    var cells: Array = split_res.cells
    var src_path := String(split_res.source_path)
    var src_fsha := String(split_res.file_sha256)
    for i in range(4):
        var target := quad_to_slot[i]
        if target.is_empty() or target == "skip":
            continue
        var c: Dictionary = cells[i]
        sess.slots[target] = {
            "slot_id": target,
            "status": "assigned",
            "reviewed": false,
            "source_kind": "sheet_2x2",
            "source_path": "%s#quad_%d" % [src_path, i],
            "rel_path": "images/slot_%s.png" % target,
            "file_sha256": src_fsha,
            "content_sha256": String(c.content_sha256),
            "dims": c.dims,
            "image": (c.image as Image).duplicate(),
            "error_msg": "",
        }
    return {"ok": true, "applied": assigned_count}

func swap_slots(sample_id: String, slot_a: String, slot_b: String) -> bool:
    if not sessions.has(sample_id) or not SLOT_ORDER.has(slot_a) or not SLOT_ORDER.has(slot_b) or slot_a == slot_b:
        return false
    var sess: Dictionary = sessions[sample_id]
    var a: Dictionary = (sess.slots[slot_a] as Dictionary).duplicate(false)
    var b: Dictionary = (sess.slots[slot_b] as Dictionary).duplicate(false)
    a.slot_id = slot_b
    a.rel_path = "images/slot_%s.png" % slot_b if String(a.status) != "empty" else ""
    b.slot_id = slot_a
    b.rel_path = "images/slot_%s.png" % slot_a if String(b.status) != "empty" else ""
    sess.slots[slot_a] = b
    sess.slots[slot_b] = a
    return true

func unlink_slot(sample_id: String, slot_id: String) -> bool:
    # Chi go lien ket trong Studio, TUYET DOI khong xoa tep goc tren o cung!
    if not sessions.has(sample_id) or not SLOT_ORDER.has(slot_id):
        return false
    var sess: Dictionary = sessions[sample_id]
    sess.slots[slot_id] = _make_empty_slot(slot_id)
    return true

func set_slot_reviewed(sample_id: String, slot_id: String, reviewed: bool) -> bool:
    if not sessions.has(sample_id) or not SLOT_ORDER.has(slot_id):
        return false
    var sl: Dictionary = (sessions[sample_id] as Dictionary).slots[slot_id]
    if String(sl.status) != "assigned":
        return false
    sl.reviewed = reviewed
    return true

func get_diagnostics(sample_id: String) -> Dictionary:
    if not sessions.has(sample_id):
        return {"assigned_count": 0, "reviewed_count": 0, "missing_slots": SLOT_ORDER.duplicate(), "broken_slots": [], "duplicate_groups": [], "aspect_warnings": [], "warnings": []}
    var sess: Dictionary = sessions[sample_id]
    var orig_dims: Vector2i = sess.origin.get("dims", Vector2i.ZERO)
    var ref_aspect := float(orig_dims.x) / float(orig_dims.y) if orig_dims.y > 0 else 0.0

    var assigned := 0
    var reviewed := 0
    var missing_slots: Array[String] = []
    var broken_slots: Array[Dictionary] = []
    var by_hash := {}
    var aspect_warnings: Array[String] = []

    for sid: String in SLOT_ORDER:
        var sl: Dictionary = sess.slots[sid]
        var st := String(sl.status)
        if st == "assigned":
            assigned += 1
            if bool(sl.reviewed):
                reviewed += 1
            var ch := String(sl.content_sha256)
            if not ch.is_empty():
                if not by_hash.has(ch):
                    by_hash[ch] = []
                (by_hash[ch] as Array).append(sid)
            var d: Vector2i = sl.dims
            if ref_aspect > 0.0 and d.y > 0:
                var ar := float(d.x) / float(d.y)
                var diff_ratio := absf(ar - ref_aspect) / ref_aspect
                if diff_ratio > ASPECT_WARN_TOL:
                    aspect_warnings.append("%s (%.2f so với gốc %.2f, lệch %.0f%%)" % [slot_short(sid), ar, ref_aspect, diff_ratio * 100.0])
        elif st == "missing":
            broken_slots.append({"slot_id": sid, "path": String(sl.rel_path), "error_msg": String(sl.error_msg)})
            missing_slots.append(sid)
        else:
            missing_slots.append(sid)

    var dup_groups: Array[Array] = []
    for h: Variant in by_hash.keys():
        var arr: Array = by_hash[h]
        if arr.size() >= 2:
            dup_groups.append(arr)

    var warnings: Array[String] = []
    if not broken_slots.is_empty():
        var bnames: PackedStringArray = PackedStringArray()
        for b: Dictionary in broken_slots:
            bnames.append("%s (%s)" % [slot_short(String(b.slot_id)), String(b.path)])
        warnings.append("Thiếu/hỏng tệp ảnh đã liên kết: %s — bấm 'Liên kết lại' để khắc phục." % ", ".join(bnames))
    for grp: Array in dup_groups:
        var names: PackedStringArray = PackedStringArray()
        for sid_v: Variant in grp:
            names.append(slot_short(String(sid_v)))
        warnings.append("Cảnh báo ảnh trùng nội dung giữa các ô: %s." % " ↔ ".join(names))
    if not aspect_warnings.is_empty():
        warnings.append("Cảnh báo lệch tỷ lệ khung hình (>20%%): %s." % "; ".join(PackedStringArray(aspect_warnings)))
    if not missing_slots.is_empty():
        var mnames: PackedStringArray = PackedStringArray()
        for sid: String in missing_slots:
            mnames.append(slot_short(sid))
        warnings.append("Còn thiếu %d góc nhìn: %s." % [missing_slots.size(), ", ".join(mnames)])

    return {
        "assigned_count": assigned,
        "reviewed_count": reviewed,
        "missing_slots": missing_slots,
        "broken_slots": broken_slots,
        "duplicate_groups": dup_groups,
        "aspect_warnings": aspect_warnings,
        "warnings": warnings,
    }

# --- Compose 2x2 Visual Overview Sheet for Center Canvas ---
func build_grid_preview_image(sample_id: String, selected_slot_id: String = "") -> Image:
    var cell_w := 260
    var cell_h := 340
    var pad := 14
    var header_h := 28
    var total_w := pad * 3 + cell_w * 2
    var total_h := pad * 3 + cell_h * 2
    var out := Image.create_empty(total_w, total_h, false, Image.FORMAT_RGBA8)
    out.fill(Color("121924"))
    if not sessions.has(sample_id):
        return out
    var sess: Dictionary = sessions[sample_id]
    var positions: Array[Vector2i] = [
        Vector2i(pad, pad),
        Vector2i(pad * 2 + cell_w, pad),
        Vector2i(pad, pad * 2 + cell_h),
        Vector2i(pad * 2 + cell_w, pad * 2 + cell_h),
    ]
    for i in range(4):
        var sid := SLOT_ORDER[i]
        var sl: Dictionary = sess.slots[sid]
        var pos := positions[i]
        var is_sel := (sid == selected_slot_id)
        var bg_col := Color("1a2636") if String(sl.status) == "assigned" else (Color("3a1c24") if String(sl.status) == "missing" else Color("171f2b"))
        var bd_col := Color("56e3be") if is_sel else (Color("e05268") if String(sl.status) == "missing" else (Color("ffc76b") if bool(sl.reviewed) else Color("334760")))
        out.fill_rect(Rect2i(pos, Vector2i(cell_w, cell_h)), bg_col)
        # Subtle top header bar per quadrant (distinct accent if selected/reviewed/missing)
        var hdr_col := Color("1f3a47") if is_sel else (Color("4d202b") if String(sl.status) == "missing" else (Color("2d2a1b") if bool(sl.reviewed) else Color("1d293a")))
        out.fill_rect(Rect2i(pos.x + 2, pos.y + 2, cell_w - 4, header_h - 2), hdr_col)
        # Draw 2px crisp border
        out.fill_rect(Rect2i(pos.x, pos.y, cell_w, 2), bd_col)
        out.fill_rect(Rect2i(pos.x, pos.y + cell_h - 2, cell_w, 2), bd_col)
        out.fill_rect(Rect2i(pos.x, pos.y, 2, cell_h), bd_col)
        out.fill_rect(Rect2i(pos.x + cell_w - 2, pos.y, 2, cell_h), bd_col)
        if String(sl.status) == "assigned" and sl.image != null:
            var src_im: Image = (sl.image as Image).duplicate()
            var avail_w := cell_w - 16
            var avail_h := cell_h - header_h - 14
            var sc := minf(float(avail_w) / float(maxi(1, src_im.get_width())), float(avail_h) / float(maxi(1, src_im.get_height())))
            var nw: int = maxi(1, int(round(float(src_im.get_width()) * sc)))
            var nh: int = maxi(1, int(round(float(src_im.get_height()) * sc)))
            src_im.resize(nw, nh, Image.INTERPOLATE_BILINEAR)
            var dx: int = pos.x + (cell_w - nw) / 2
            var dy: int = pos.y + header_h + (avail_h - nh) / 2
            out.blend_rect(src_im, Rect2i(0, 0, nw, nh), Vector2i(dx, dy))
    return out

# --- Portable Versioned Save & Strict Load ---
static func _ts_compact() -> String:
    var dt := Time.get_datetime_dict_from_system()
    return "%04d%02d%02d-%02d%02d%02d" % [int(dt.year), int(dt.month), int(dt.day), int(dt.hour), int(dt.minute), int(dt.second)]

static func _ts_iso() -> String:
    var dt := Time.get_datetime_dict_from_system()
    return "%04d-%02d-%02dT%02d:%02d:%02d" % [int(dt.year), int(dt.month), int(dt.day), int(dt.hour), int(dt.minute), int(dt.second)]

static func _is_safe_rel_path(rel: String) -> bool:
    if rel.is_empty():
        return false
    if rel.is_absolute_path() or rel.begins_with("/") or rel.begins_with("\\") or rel.find(":") >= 0:
        return false
    if rel.find("..") >= 0:
        return false
    return true

func save_new_version(storage_root: String, sample_id: String) -> Dictionary:
    if not sessions.has(sample_id):
        return {"ok": false, "error_path": storage_root, "error_msg": "Chưa có phiên Bốn góc nhìn cho mẫu '%s'." % sample_id}
    if FileAccess.file_exists(storage_root):
        return {"ok": false, "error_path": storage_root, "error_msg": "Đường dẫn lưu Bốn góc nhìn đang trỏ tới tệp tin, không phải thư mục."}
    var sess: Dictionary = sessions[sample_id]
    var ts := _ts_compact()
    var ver_num := 1
    var version_id := ""
    var version_dir := ""
    while true:
        version_id = "%s-%s-4v-v%03d" % [ts, sample_id, ver_num]
        version_dir = storage_root.path_join(version_id)
        if not DirAccess.dir_exists_absolute(version_dir):
            break
        ver_num += 1
        if ver_num > 9999:
            return {"ok": false, "error_path": storage_root, "error_msg": "Không tạo được thư mục phiên bản Bốn góc nhìn mới."}

    var imgs_dir := version_dir.path_join("images")
    var mk_err := DirAccess.make_dir_recursive_absolute(imgs_dir)
    if mk_err != OK:
        return {"ok": false, "error_path": imgs_dir, "error_msg": "Không tạo được thư mục ảnh phiên bản (mã %d)." % mk_err}

    var json_path := version_dir.path_join("four_views.json")
    if FileAccess.file_exists(json_path):
        return {"ok": false, "error_path": json_path, "error_msg": "Từ chối ghi đè tệp phiên bản đã tồn tại."}

    # Save copy of origin image via relative path
    var orig: Dictionary = sess.origin
    var orig_rel := "images/origin.png"
    var orig_abs := version_dir.path_join(orig_rel)
    var orig_saved_sha := ""
    if orig.image != null:
        var sv_err := (orig.image as Image).save_png(orig_abs)
        if sv_err != OK:
            return {"ok": false, "error_path": orig_abs, "error_msg": "Không lưu được bản sao ảnh gốc (mã %d)." % sv_err}
        orig_saved_sha = FileAccess.get_sha256(orig_abs)
    var orig_dims: Vector2i = orig.get("dims", Vector2i.ZERO)

    # Save copies of assigned slots via relative paths (supports 0..4 partial sets!)
    var slots_arr: Array[Dictionary] = []
    for sid: String in SLOT_ORDER:
        var sl: Dictionary = sess.slots[sid]
        var st := String(sl.status)
        var s_rel := ""
        var s_saved_sha := ""
        var s_dims: Vector2i = sl.dims
        if st == "assigned" and sl.image != null:
            s_rel = "images/slot_%s.png" % sid
            var s_abs := version_dir.path_join(s_rel)
            var s_err := (sl.image as Image).save_png(s_abs)
            if s_err != OK:
                return {"ok": false, "error_path": s_abs, "error_msg": "Không lưu được bản sao ảnh ô '%s' (mã %d)." % [slot_short(sid), s_err]}
            s_saved_sha = FileAccess.get_sha256(s_abs)
        elif st == "missing":
            s_rel = String(sl.rel_path)
            s_saved_sha = String(sl.file_sha256)
        slots_arr.append({
            "slot_id": sid,
            "label_vi": slot_label(sid),
            "status": st,
            "reviewed": bool(sl.reviewed),
            "source_kind": String(sl.source_kind),
            "source_origin_path": String(sl.source_path),
            "rel_path": s_rel,
            "file_sha256": s_saved_sha,
            "content_sha256": String(sl.content_sha256),
            "dims": [s_dims.x, s_dims.y],
        })

    var payload := {
        "schema_version": SCHEMA_VERSION,
        "version_id": version_id,
        "created_at": _ts_iso(),
        "asset_type": String(sess.get("asset_type", "character")),
        "sample_id": sample_id,
        "source_id": String(sess.source_id),
        "metadata_sha256": String(sess.metadata_sha256),
        "left_right_convention": "character_body_visible_side",
        "origin": {
            "source_kind": String(orig.source_kind),
            "source_origin_path": String(orig.source_path),
            "rel_path": orig_rel,
            "file_sha256": orig_saved_sha,
            "content_sha256": String(orig.content_sha256),
            "dims": [orig_dims.x, orig_dims.y],
        },
        "keep_traits": String(sess.keep_traits),
        "prompt_mode": String(sess.prompt_mode),
        "prompt_text": String(sess.prompt_text),
        "prompt_custom_edited": bool(sess.prompt_custom_edited),
        "prompt_drafts": (sess.get("prompt_drafts", {}) as Dictionary).duplicate(true),
        "notes": String(sess.notes),
        "slots": slots_arr,
    }

    var f := FileAccess.open(json_path, FileAccess.WRITE)
    if f == null:
        return {"ok": false, "error_path": json_path, "error_msg": "Không mở được tệp four_views.json để ghi."}
    f.store_string(JSON.stringify(payload, "  ") + "\n")
    f.close()

    sess.loaded_bundle_path = json_path
    sess.loaded_version_id = version_id
    sess.saved_fingerprint = _compute_fingerprint(sess)
    sess.saved_snapshot = _snapshot_session_state(sess)
    var diag := get_diagnostics(sample_id)
    return {
        "ok": true,
        "asset_type": String(sess.get("asset_type", "character")),
        "sample_id": sample_id,
        "version_id": version_id,
        "path": json_path,
        "version_dir": version_dir,
        "assigned_count": int(diag.assigned_count),
        "reviewed_count": int(diag.reviewed_count),
    }

func save_all_dirty_versions(storage_root: String) -> Dictionary:
    var dirty_ids := get_dirty_sample_ids()
    var saved: Array[Dictionary] = []
    for sid: String in dirty_ids:
        var res := save_new_version(storage_root, sid)
        if not bool(res.ok):
            return {
                "ok": false,
                "failed_sample": sid,
                "error_path": String(res.get("error_path", storage_root)),
                "error_msg": "Lưu bộ 4 góc mẫu '%s' thất bại: %s" % [sid, String(res.get("error_msg", ""))],
                "saved": saved,
            }
        saved.append({
            "kind": "four_views",
            "asset_type": String(res.asset_type),
            "sample_id": sid,
            "version_id": String(res.version_id),
            "path": String(res.path),
        })
    return {"ok": true, "saved": saved}

func validate_bundle_file(json_path: String, sample_id: String, expected_asset_type: String = "character") -> Dictionary:
    if not sessions.has(sample_id):
        return {"ok": false, "structural_error": true, "error_path": json_path, "error_fields": ["<session>"], "error_msg": "Chưa nạp dữ liệu nguồn cho mẫu '%s'." % sample_id}
    if not FileAccess.file_exists(json_path):
        return {"ok": false, "structural_error": true, "error_path": json_path, "error_fields": ["<file>"], "error_msg": "Không tìm thấy tệp bộ bốn góc nhìn."}
    var txt := FileAccess.get_file_as_string(json_path)
    if txt.strip_edges().is_empty():
        return {"ok": false, "structural_error": true, "error_path": json_path, "error_fields": ["<json>"], "error_msg": "Tệp JSON rỗng."}
    var parsed: Variant = JSON.parse_string(txt)
    if typeof(parsed) != TYPE_DICTIONARY:
        return {"ok": false, "structural_error": true, "error_path": json_path, "error_fields": ["<json>"], "error_msg": "JSON hỏng hoặc không phải đối tượng."}

    var doc: Dictionary = parsed
    var sess: Dictionary = sessions[sample_id]
    var err_fields: Array[String] = []
    var err_msgs: Array[String] = []
    var add_e := func(fn: String, m: String):
        if not err_fields.has(fn):
            err_fields.append(fn)
        err_msgs.append("%s: %s" % [fn, m])

    if not doc.has("schema_version") or typeof(doc.schema_version) != TYPE_STRING or String(doc.schema_version) != SCHEMA_VERSION:
        add_e.call("schema_version", "thiếu hoặc sai phiên bản lược đồ (cần %s)" % SCHEMA_VERSION)
    var ver_id := ""
    if not doc.has("version_id") or typeof(doc.version_id) != TYPE_STRING or String(doc.version_id).strip_edges().is_empty():
        add_e.call("version_id", "thiếu version_id")
    else:
        ver_id = String(doc.version_id).strip_edges()
    if not doc.has("asset_type") or typeof(doc.asset_type) != TYPE_STRING or String(doc.asset_type) != expected_asset_type:
        add_e.call("asset_type", "sai loại tài sản (tệp='%s', cần='%s')" % [str(doc.get("asset_type", "")), expected_asset_type])
    if not doc.has("sample_id") or typeof(doc.sample_id) != TYPE_STRING or String(doc.sample_id) != sample_id:
        add_e.call("sample_id", "sai mẫu (tệp='%s', đang mở='%s')" % [str(doc.get("sample_id", "")), sample_id])
    if not doc.has("source_id") or typeof(doc.source_id) != TYPE_STRING or String(doc.source_id) != String(sess.source_id):
        add_e.call("source_id", "sai ID nguồn (tệp='%s', chuẩn='%s')" % [str(doc.get("source_id", "")), String(sess.source_id)])
    if not doc.has("metadata_sha256") or typeof(doc.metadata_sha256) != TYPE_STRING or String(doc.metadata_sha256).to_lower() != String(sess.metadata_sha256).to_lower():
        add_e.call("metadata_sha256", "sai mã băm metadata.json nguồn")
    if not doc.has("origin") or typeof(doc.origin) != TYPE_DICTIONARY:
        add_e.call("origin", "thiếu đối tượng origin")
    if not doc.has("slots") or typeof(doc.slots) != TYPE_ARRAY:
        add_e.call("slots", "thiếu mảng slots")
    if not doc.has("prompt_text") or typeof(doc.prompt_text) != TYPE_STRING:
        add_e.call("prompt_text", "thiếu chuỗi prompt_text")
    if not doc.has("notes") or typeof(doc.notes) != TYPE_STRING:
        add_e.call("notes", "thiếu chuỗi notes")

    if not err_msgs.is_empty():
        return {"ok": false, "structural_error": true, "error_path": json_path, "error_fields": err_fields, "error_msg": "; ".join(err_msgs)}

    var base_dir := json_path.get_base_dir()
    # Validate origin image
    var orig_raw: Dictionary = doc.origin
    var orig_rel := String(orig_raw.get("rel_path", ""))
    var loaded_origin := (sess.canonical_origin as Dictionary).duplicate(false)
    if not _is_safe_rel_path(orig_rel):
        add_e.call("origin.rel_path", "đường dẫn ảnh gốc phải là đường dẫn tương đối an toàn")
    else:
        var orig_abs := base_dir.path_join(orig_rel)
        var or_img := load_supported_image(orig_abs)
        if not bool(or_img.ok):
            add_e.call("origin", "ảnh gốc thiếu hoặc hỏng tại '%s': %s" % [orig_abs, String(or_img.error_msg)])
        else:
            var exp_fsha := String(orig_raw.get("file_sha256", ""))
            if not exp_fsha.is_empty() and String(or_img.file_sha256).to_lower() != exp_fsha.to_lower():
                add_e.call("origin.file_sha256", "mã băm tệp ảnh gốc '%s' không khớp" % orig_rel)
            else:
                loaded_origin = {
                    "source_kind": String(orig_raw.get("source_kind", "canonical_m1")),
                    "source_path": String(orig_raw.get("source_origin_path", orig_abs)),
                    "rel_path": orig_rel,
                    "file_sha256": String(or_img.file_sha256),
                    "content_sha256": String(or_img.content_sha256),
                    "dims": or_img.dims,
                    "image": or_img.image,
                }

    # Validate slots structure & load relative images (separating structural errors from missing/corrupt linked slot images)
    var seen_slots := {}
    var loaded_slots := {}
    var missing_slot_issues: Array[Dictionary] = []
    for entry_v: Variant in (doc.slots as Array):
        if typeof(entry_v) != TYPE_DICTIONARY:
            add_e.call("slots", "phần tử slot phải là đối tượng JSON")
            continue
        var entry: Dictionary = entry_v
        var sid := String(entry.get("slot_id", ""))
        if not SLOT_ORDER.has(sid):
            add_e.call("slots." + sid, "tên ô góc nhìn không hợp lệ '%s'" % sid)
            continue
        if seen_slots.has(sid):
            add_e.call("slots." + sid, "trùng ô góc nhìn '%s'" % sid)
            continue
        seen_slots[sid] = true
        var st := String(entry.get("status", "empty"))
        if st != "empty" and st != "assigned" and st != "missing":
            add_e.call("slots." + sid + ".status", "trạng thái ô không hợp lệ '%s'" % st)
            continue
        if typeof(entry.get("reviewed", false)) != TYPE_BOOL:
            add_e.call("slots." + sid + ".reviewed", "trường reviewed phải là bool")
            continue
        if st == "empty":
            loaded_slots[sid] = _make_empty_slot(sid)
            continue
        var s_rel := String(entry.get("rel_path", ""))
        if not _is_safe_rel_path(s_rel):
            add_e.call("slots." + sid + ".rel_path", "đường dẫn ảnh ô '%s' phải là đường dẫn tương đối an toàn" % slot_short(sid))
            continue
        var s_abs := base_dir.path_join(s_rel)
        var sr := load_supported_image(s_abs)
        var exp_s_fsha := String(entry.get("file_sha256", ""))
        var slot_broken_msg := ""
        if not bool(sr.ok):
            slot_broken_msg = "Ô %s (%s): %s (%s)" % [slot_short(sid), sid, String(sr.error_msg), s_abs]
        elif not exp_s_fsha.is_empty() and String(sr.file_sha256).to_lower() != exp_s_fsha.to_lower():
            slot_broken_msg = "Ô %s (%s): mã băm tệp '%s' không khớp bản lưu (%s)" % [slot_short(sid), sid, s_rel, s_abs]
        if not slot_broken_msg.is_empty():
            missing_slot_issues.append({"slot_id": sid, "rel_path": s_rel, "abs_path": s_abs, "error_msg": slot_broken_msg})
            loaded_slots[sid] = {
                "slot_id": sid,
                "status": "missing",
                "reviewed": false,
                "source_kind": String(entry.get("source_kind", "")),
                "source_path": String(entry.get("source_origin_path", "")),
                "rel_path": s_rel,
                "file_sha256": exp_s_fsha,
                "content_sha256": String(entry.get("content_sha256", "")),
                "dims": Vector2i.ZERO,
                "image": null,
                "error_msg": slot_broken_msg,
            }
        else:
            loaded_slots[sid] = {
                "slot_id": sid,
                "status": "assigned",
                "reviewed": bool(entry.get("reviewed", false)),
                "source_kind": String(entry.get("source_kind", "local_file")),
                "source_path": String(entry.get("source_origin_path", s_abs)),
                "rel_path": s_rel,
                "file_sha256": String(sr.file_sha256),
                "content_sha256": String(sr.content_sha256),
                "dims": sr.dims,
                "image": sr.image,
                "error_msg": "",
            }

    for req_sid: String in SLOT_ORDER:
        if not seen_slots.has(req_sid):
            add_e.call("slots", "thiếu ô bắt buộc '%s'" % req_sid)

    var loaded_drafts := {}
    if doc.has("prompt_drafts"):
        if typeof(doc.prompt_drafts) != TYPE_DICTIONARY:
            add_e.call("prompt_drafts", "prompt_drafts phải là đối tượng JSON")
        else:
            var valid_pm_ids: Array[String] = []
            for pm_e: Dictionary in PROMPT_MODES:
                valid_pm_ids.append(String(pm_e.id))
            var raw_d: Dictionary = doc.prompt_drafts
            for dk: Variant in raw_d.keys():
                var dk_s := String(dk)
                if not valid_pm_ids.has(dk_s):
                    add_e.call("prompt_drafts." + dk_s, "mẫu prompt không hợp lệ '%s'" % dk_s)
                elif typeof(raw_d[dk]) != TYPE_STRING:
                    add_e.call("prompt_drafts." + dk_s, "nội dung bản nháp phải là chuỗi")
                else:
                    loaded_drafts[dk_s] = String(raw_d[dk])
    var p_mode_s := String(doc.get("prompt_mode", "sheet_2x2"))
    var p_custom_b := bool(doc.get("prompt_custom_edited", false))
    if p_custom_b and not loaded_drafts.has(p_mode_s):
        loaded_drafts[p_mode_s] = String(doc.get("prompt_text", ""))

    if not err_msgs.is_empty():
        return {"ok": false, "structural_error": true, "error_path": json_path, "error_fields": err_fields, "error_msg": "; ".join(err_msgs)}

    var parsed_state := {
        "version_id": ver_id,
        "origin": loaded_origin,
        "slots": loaded_slots,
        "keep_traits": String(doc.get("keep_traits", "")),
        "prompt_mode": p_mode_s,
        "prompt_text": String(doc.get("prompt_text", "")),
        "prompt_custom_edited": p_custom_b,
        "prompt_drafts": loaded_drafts,
        "notes": String(doc.get("notes", "")),
    }

    if not missing_slot_issues.is_empty():
        var m_msgs: PackedStringArray = PackedStringArray()
        var m_fields: Array[String] = []
        for mi: Dictionary in missing_slot_issues:
            m_msgs.append(String(mi.error_msg))
            m_fields.append("slots." + String(mi.slot_id))
        return {
            "ok": false,
            "structural_error": false,
            "recoverable_missing_slots": missing_slot_issues,
            "parsed_state": parsed_state,
            "error_path": json_path,
            "error_fields": m_fields,
            "error_msg": "; ".join(m_msgs),
        }

    return {
        "ok": true,
        "path": json_path,
        "version_id": ver_id,
        "parsed_state": parsed_state,
    }

func load_bundle_file(json_path: String, sample_id: String, expected_asset_type: String = "character", allow_relink_missing: bool = false) -> Dictionary:
    var v := validate_bundle_file(json_path, sample_id, expected_asset_type)
    var can_apply: bool = bool(v.ok) or (allow_relink_missing and not bool(v.get("structural_error", true)) and v.has("parsed_state"))
    if not can_apply:
        return v
    var st: Dictionary = v.parsed_state
    var sess: Dictionary = sessions[sample_id]
    sess.origin = st.origin
    sess.slots = st.slots
    sess.keep_traits = String(st.keep_traits)
    sess.prompt_mode = String(st.prompt_mode)
    sess.prompt_text = String(st.prompt_text)
    sess.prompt_custom_edited = bool(st.prompt_custom_edited)
    sess.prompt_drafts = (st.get("prompt_drafts", {}) as Dictionary).duplicate(true)
    sess.notes = String(st.notes)
    sess.loaded_bundle_path = json_path
    sess.loaded_version_id = String(st.version_id)
    sess.saved_fingerprint = _compute_fingerprint(sess)
    sess.saved_snapshot = _snapshot_session_state(sess)
    if not bool(v.ok):
        return {
            "ok": true,
            "partial_relink": true,
            "path": json_path,
            "version_id": String(st.version_id),
            "missing_slots": v.recoverable_missing_slots,
            "warning_msg": String(v.error_msg),
        }
    return {
        "ok": true,
        "partial_relink": false,
        "path": json_path,
        "version_id": String(st.version_id),
    }
