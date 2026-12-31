class_name StudioPivotPreview
extends RefCounted

# Bo quay cung 1 lop trong he toa do anh nguon (M1.5-03):
# - He toa do anh (+X phai, +Y xuong): goc duong (+deg) quay thuan chieu kim dong ho.
# - Tam xoay P=(px,py) dung yen tuyet doi o moi goc.
# - Goc 0° tra lai chinh xac lop goc (khop tung byte RGBA voi anh ghep tinh).
# - Tach san lop duoi (below) va lop tren + residual (above) de ghep nhanh tren CPU
#   nhung giu nguyen thu tu ghep z_order, alpha, cac lop khac va vung du.
# - Bao chinh xac so pixel opaque vuot bien canvas khi quay.

var _bbox_cache: Dictionary = {} # "sample::layer" -> {"bbox": Rect2i, "bytes": PackedByteArray, "w": int, "h": int, "boundary": PackedVector2Array}

static func rotate_point_forward(pt: Vector2, pivot: Vector2, angle_deg: float) -> Vector2:
    var rad := deg_to_rad(angle_deg)
    var c := cos(rad)
    var s := sin(rad)
    var dx := pt.x - pivot.x
    var dy := pt.y - pivot.y
    return Vector2(pivot.x + dx * c - dy * s, pivot.y + dx * s + dy * c)

func _get_layer_meta(sample_id: String, layer_id: String, img: Image, layer_rev: int = 0) -> Dictionary:
    var key := "%s::%s::r%d" % [sample_id, layer_id, layer_rev]
    if _bbox_cache.has(key):
        return _bbox_cache[key]
    var w := img.get_width()
    var h := img.get_height()
    var bytes := img.get_data()
    var min_x := w
    var min_y := h
    var max_x := -1
    var max_y := -1
    var boundary := PackedVector2Array()
    var stride := w * 4
    for y in range(h):
        var roff := y * stride
        for x in range(w):
            if bytes[roff + x * 4 + 3] == 0:
                continue
            if x < min_x: min_x = x
            if x > max_x: max_x = x
            if y < min_y: min_y = y
            if y > max_y: max_y = y
            var is_edge := (
                x == 0 or x == w - 1 or y == 0 or y == h - 1
                or bytes[roff + (x - 1) * 4 + 3] == 0
                or bytes[roff + (x + 1) * 4 + 3] == 0
                or bytes[(y - 1) * stride + x * 4 + 3] == 0
                or bytes[(y + 1) * stride + x * 4 + 3] == 0
            )
            if is_edge:
                boundary.append(Vector2(float(x), float(y)))
    var bbox := Rect2i() if max_x < min_x else Rect2i(min_x, min_y, max_x - min_x + 1, max_y - min_y + 1)
    var entry := {
        "bbox": bbox,
        "bytes": bytes,
        "w": w,
        "h": h,
        "boundary": boundary,
    }
    _bbox_cache[key] = entry
    return entry

func prepare_layer_stack(sample_data: Dictionary, visible_map: Dictionary, solo_id: String, active_layer_id: String) -> Dictionary:
    var dims: Vector2i = sample_data.dims
    var rect := Rect2i(Vector2i.ZERO, dims)
    var below := Image.create_empty(dims.x, dims.y, false, Image.FORMAT_RGBA8)
    var above := Image.create_empty(dims.x, dims.y, false, Image.FORMAT_RGBA8)
    var layers: Array = sample_data.layers
    var active_idx := -1
    var active_img: Image = null
    var active_visible := false
    var active_has_paint_edits := false
    var above_has_paint_edits := false
    var active_rev: int = 0

    for i in range(layers.size()):
        var it_a: Dictionary = layers[i]
        if String(it_a.id) == active_layer_id:
            active_idx = i
            active_img = it_a.image
            active_has_paint_edits = bool(it_a.get("has_paint_edits", false))
            active_rev = int(it_a.get("paint_revision", 0))
            break

    var all_vis := true
    for i in range(layers.size()):
        var item: Dictionary = layers[i]
        var lid := String(item.id)
        if not bool(visible_map.get(lid, true)):
            all_vis = false
        var show_it: bool = (lid == solo_id) if not solo_id.is_empty() else bool(visible_map.get(lid, true))
        if i == active_idx:
            active_visible = show_it
            continue
        if not show_it:
            continue
        var im: Image = item.image
        var use_blend := bool(item.get("has_paint_edits", false))
        if active_idx < 0 or i < active_idx:
            if use_blend:
                below.blend_rect(im, rect, Vector2i.ZERO)
            else:
                below.blit_rect_mask(im, im, rect, Vector2i.ZERO)
        else:
            if use_blend:
                above_has_paint_edits = true
                above.blend_rect(im, rect, Vector2i.ZERO)
            else:
                above.blit_rect_mask(im, im, rect, Vector2i.ZERO)

    # Preserve residual.png identically to StudioCharacterLoader.compose_layers
    if solo_id.is_empty() and all_vis and sample_data.residual != null:
        var rim: Image = sample_data.residual
        above.blit_rect_mask(rim, rim, rect, Vector2i.ZERO)

    return {
        "sample_id": String(sample_data.sample_id),
        "layer_id": active_layer_id,
        "dims": dims,
        "below": below,
        "above": above,
        "active_img": active_img,
        "active_visible": active_visible,
        "active_has_paint_edits": active_has_paint_edits,
        "above_has_paint_edits": above_has_paint_edits,
        "active_rev": active_rev,
    }

func rotate_single_layer(sample_id: String, layer_id: String, layer_img: Image, pivot: Vector2i, angle_deg: float, layer_rev: int = 0) -> Dictionary:
    var w := layer_img.get_width()
    var h := layer_img.get_height()
    if absf(angle_deg) < 0.0001:
        return {
            "image": layer_img,
            "dst_rect": Rect2i(0, 0, w, h),
            "out_of_bounds": false,
            "clipped_boundary_points": 0,
            "rotated_bbox": _get_layer_meta(sample_id, layer_id, layer_img, layer_rev).bbox,
        }

    var meta := _get_layer_meta(sample_id, layer_id, layer_img, layer_rev)
    var src_bbox: Rect2i = meta.bbox
    var out_img := Image.create_empty(w, h, false, Image.FORMAT_RGBA8)
    if src_bbox.size.x <= 0 or src_bbox.size.y <= 0:
        return {
            "image": out_img,
            "dst_rect": Rect2i(),
            "out_of_bounds": false,
            "clipped_boundary_points": 0,
            "rotated_bbox": Rect2i(),
        }

    var rad := deg_to_rad(angle_deg)
    var c := cos(rad)
    var s := sin(rad)
    var px := float(pivot.x)
    var py := float(pivot.y)

    # Exact out-of-bounds check on opaque boundary pixels + rotated bbox
    var bpts: PackedVector2Array = meta.boundary
    var fmin_x := 1e9
    var fmin_y := 1e9
    var fmax_x := -1e9
    var fmax_y := -1e9
    var clipped_pts := 0
    for i in range(bpts.size()):
        var bp := bpts[i]
        var dx := bp.x - px
        var dy := bp.y - py
        var rx := px + dx * c - dy * s
        var ry := py + dx * s + dy * c
        if rx < fmin_x: fmin_x = rx
        if rx > fmax_x: fmax_x = rx
        if ry < fmin_y: fmin_y = ry
        if ry > fmax_y: fmax_y = ry
        var irx := int(round(rx))
        var iry := int(round(ry))
        if irx < 0 or irx >= w or iry < 0 or iry >= h:
            clipped_pts += 1

    var x0 := clampi(int(floor(fmin_x)) - 1, 0, w - 1)
    var y0 := clampi(int(floor(fmin_y)) - 1, 0, h - 1)
    var x1 := clampi(int(ceil(fmax_x)) + 1, 0, w - 1)
    var y1 := clampi(int(ceil(fmax_y)) + 1, 0, h - 1)

    var dst_w := x1 - x0 + 1
    var dst_h := y1 - y0 + 1
    if dst_w <= 0 or dst_h <= 0:
        return {
            "image": out_img,
            "dst_rect": Rect2i(),
            "out_of_bounds": clipped_pts > 0,
            "clipped_boundary_points": clipped_pts,
            "rotated_bbox": Rect2i(),
        }

    # Inverse nearest-neighbor sampling strictly inside clamped rotated destination bbox
    var src_bytes: PackedByteArray = meta.bytes
    var sub_bytes := PackedByteArray()
    sub_bytes.resize(dst_w * dst_h * 4)
    var src_stride := w * 4
    var sub_stride := dst_w * 4
    var bx0 := src_bbox.position.x
    var by0 := src_bbox.position.y
    var bx1 := src_bbox.end.x - 1
    var by1 := src_bbox.end.y - 1

    for yy in range(dst_h):
        var dy_out := float(y0 + yy) - py
        # Inverse rotation: sx = px + dx_out*c + dy_out*s, sy = py - dx_out*s + dy_out*c
        var base_sx := px + dy_out * s + float(x0) * c - px * c
        var base_sy := py + dy_out * c - float(x0) * s + px * s
        var dst_row := yy * sub_stride
        for xx in range(dst_w):
            var sx := int(round(base_sx + float(xx) * c))
            var sy := int(round(base_sy - float(xx) * s))
            if sx < bx0 or sx > bx1 or sy < by0 or sy > by1:
                continue
            var si := sy * src_stride + sx * 4
            var a := src_bytes[si + 3]
            if a == 0:
                continue
            var di := dst_row + xx * 4
            sub_bytes[di] = src_bytes[si]
            sub_bytes[di + 1] = src_bytes[si + 1]
            sub_bytes[di + 2] = src_bytes[si + 2]
            sub_bytes[di + 3] = a

    var sub_img := Image.create_from_data(dst_w, dst_h, false, Image.FORMAT_RGBA8, sub_bytes)
    var dst_rect := Rect2i(x0, y0, dst_w, dst_h)
    out_img.blit_rect(sub_img, Rect2i(0, 0, dst_w, dst_h), dst_rect.position)

    return {
        "image": out_img,
        "dst_rect": dst_rect,
        "out_of_bounds": clipped_pts > 0,
        "clipped_boundary_points": clipped_pts,
        "rotated_bbox": Rect2i(int(floor(fmin_x)), int(floor(fmin_y)), int(ceil(fmax_x - fmin_x)) + 1, int(ceil(fmax_y - fmin_y)) + 1),
    }

func render_preview_frame(stack: Dictionary, pivot: Vector2i, angle_deg: float) -> Dictionary:
    var t0 := Time.get_ticks_usec()
    var dims: Vector2i = stack.dims
    var full_rect := Rect2i(Vector2i.ZERO, dims)
    var composed := Image.create_empty(dims.x, dims.y, false, Image.FORMAT_RGBA8)
    composed.copy_from(stack.below as Image)

    var out_of_bounds := false
    var clipped_pts := 0
    var rot_layer_img: Image = null

    if bool(stack.active_visible) and stack.active_img != null:
        var rot := rotate_single_layer(String(stack.sample_id), String(stack.layer_id), stack.active_img as Image, pivot, angle_deg, int(stack.get("active_rev", 0)))
        rot_layer_img = rot.image
        out_of_bounds = bool(rot.out_of_bounds)
        clipped_pts = int(rot.clipped_boundary_points)
        var drect: Rect2i = rot.dst_rect
        if drect.size.x > 0 and drect.size.y > 0:
            if bool(stack.get("active_has_paint_edits", false)):
                composed.blend_rect(rot_layer_img, drect, drect.position)
            else:
                composed.blit_rect_mask(rot_layer_img, rot_layer_img, drect, drect.position)

    var above_im: Image = stack.above
    if bool(stack.get("above_has_paint_edits", false)):
        composed.blend_rect(above_im, full_rect, Vector2i.ZERO)
    else:
        composed.blit_rect_mask(above_im, above_im, full_rect, Vector2i.ZERO)
    var elapsed_ms := snappedf(float(Time.get_ticks_usec() - t0) / 1000.0, 0.01)
    return {
        "image": composed,
        "rotated_layer": rot_layer_img,
        "out_of_bounds": out_of_bounds,
        "clipped_boundary_points": clipped_pts,
        "elapsed_ms": elapsed_ms,
    }
