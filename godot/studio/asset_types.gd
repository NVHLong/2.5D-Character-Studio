class_name StudioAssetTypes
extends RefCounted

# Cau hinh doc lap 4 loai tai san Studio (tach khoi bo doc Character).
# Chi Character hoat dong o dot M1.5-01; ba muc con lai ghi "Chua ho tro"
# va tuyet doi khong tu ap khop nguoi.

const ORDER: Array[String] = ["character", "creature", "object", "environment"]

static func get_catalog() -> Array[Dictionary]:
    return [
        {
            "id": "character",
            "title": "Character",
            "subtitle": "Người, NPC, quái vật",
            "supported": true,
            "status_label": "Hoạt động (M1 / M1-04)",
            "loader": "character_m1",
            "note": "Hỗ trợ xem lớp tĩnh M1 và phát khung chuyển động đã dựng M1-04 trên dữ liệu Character hiện có.",
        },
        {
            "id": "creature",
            "title": "Creature",
            "subtitle": "Động vật, sinh vật",
            "supported": false,
            "status_label": "Chưa hỗ trợ",
            "loader": "",
            "note": "Chưa hỗ trợ trong đợt M1.5-01. Không tự áp cấu trúc khớp người (vai/khuỷu/cổ tay) lên sinh vật.",
        },
        {
            "id": "object",
            "title": "Object",
            "subtitle": "Vật phẩm, vũ khí, kiến trúc",
            "supported": false,
            "status_label": "Chưa hỗ trợ",
            "loader": "",
            "note": "Chưa hỗ trợ trong đợt M1.5-01. Không tự áp khung khớp người lên vật phẩm, vũ khí hay kiến trúc.",
        },
        {
            "id": "environment",
            "title": "Environment",
            "subtitle": "Địa hình, cây cối, cảnh quan",
            "supported": false,
            "status_label": "Chưa hỗ trợ",
            "loader": "",
            "note": "Chưa hỗ trợ trong đợt M1.5-01. Không tự áp khung khớp người lên địa hình, cây cối hay cảnh quan.",
        },
    ]

static func get_by_id(type_id: String) -> Dictionary:
    for item: Dictionary in get_catalog():
        if String(item.id) == type_id:
            return item
    return {}
