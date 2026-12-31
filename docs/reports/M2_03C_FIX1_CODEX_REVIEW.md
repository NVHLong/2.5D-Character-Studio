# M2-03C sửa lần 1 · Nghiệm thu Codex

**Đạt C05 và đóng M2-03C v1.0.1_fix1.** Kế thừa [C01–C04 và C06](M2_03C_CODEX_REVIEW.md). Mở [M2-03D](../architecture/M2_03D_ACCEPTANCE.md) trên [run_1](../../runs/m2-03c/20261231-m2-03c-fix1/run_1/m2_03c_manifest.json).

## Kiểm chứng độc lập

SHA-256 hai bộ thử trùng phiên bản đã khóa. [Mã nhập](../../processing/part_profiles.py#L1274) kiểm manifest, tập đường dẫn và hash từng đồ thị theo [kiểm kê độc lập](../../runs/review-m203b-fix5-481a/inputs.json) trước trích xuất. Dữ liệu tùy chỉnh được đánh dấu completed_custom_unverified.

| Ca C05 trên bản sao mới | Mã thoát CLI | Kết quả |
|---|---:|---|
| Sạch, đường dẫn mới | 0 | completed_verified, 9 đồ thị, 81 phần, 83 vùng |
| Đổi vật liệu thắt lưng | 1 | Sai hash đồ thị |
| Xóa đế trái | 1 | Sai hash đồ thị |
| Thay khóa vùng | 1 | Sai hash đồ thị |
| Bỏ real_crossed | 1 | Sai hash manifest và thiếu đồ thị |

[Log C05](../../runs/review-m203c-fix1-9abc/inputs.log) đạt 5/5, mã thoát bộ thử 0. Bốn bản sai không sinh manifest. [C02](../../runs/qa-m203c-u_99ht64/rules.json) đạt 15/15, [kiểm thử chuyên biệt](../../runs/review-m203c-fix1-9abc/-v.log) đạt 14/14. [Anti báo](M2_03C_FIX1_RESULT.md) 159/159 toàn kho. Codex chỉ chạy lại các bộ liên quan.

[So sánh độc lập](../../runs/review-m203c-fix1-9abc/summary.log) xác nhận cấu hình và hai tệp profiles giống từng byte giữa hai lượt Anti và lượt sạch Codex. So với v1.0.0 chỉ thay phiên bản và hash cấu hình, 83 dòng mỗi chế độ giữ nguyên. Biến dạng khớp 37/37 đề xuất, 46 vùng chưa rõ. Vật liệu 83/83 chưa rõ khi ẩn nhãn, tiếp tục theo [B05](../BACKLOG.md).
