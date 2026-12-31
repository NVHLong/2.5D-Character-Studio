# M2-03F sửa lần 1 · Nghiệm thu Codex

**Đạt F01, đóng M2-03F v1.0.1_fix1.** Kế thừa [F02–F06](M2_03F_CODEX_REVIEW.md). Dùng [run_1](../../runs/m2-03f/fix1/run_1/m2_03f_manifest.json) cho [M2-03G](../architecture/M2_03G_ACCEPTANCE.md).

- [Bộ thử bước v1](../../scripts/accept_m203f_steps.py) đúng hash đã khóa, chạy lại hai lần. [Ca thay bước 7 bằng 6](../../runs/review-m203f-fix1-a12c/1.log) bị từ chối ngay khi đọc trace trước sửa cẳng chân trái, trước khi chia tập chẵn/lẻ. Bộ kiểm trả 0 như kỳ vọng.
- [Kiểm kê độc lập](../../runs/review-m203f-fix1-a12c/audit.log) trên hai lượt Anti và [một lượt Codex](../../runs/review-m203f-fix1-a12c/run/m2_03f_manifest.json). Mỗi lượt có 10 trace, mỗi trace 48 bước và 34 mesh, khớp từng cặp step và pose_id. Dữ liệu chính trùng từng byte giữa ba lượt. GIF, PNG và comparison.json không đổi so với v1 ban đầu.
- [Bốn ca giả lập](../../runs/review-m203f-fix1-a12c/verify.log) đạt trên cả bước chẵn và lẻ. [GIF](../../runs/m2-03f/fix1/run_1/comparison.gif) minh họa sửa rig. Vẫn còn viền sáng và đường nối thuộc B01/B02.
- Codex chạy [23/23 kiểm thử D–F](../../runs/review-m203f-fix1-a12c/5.log) và D02 18/18. [Anti báo 182/182 toàn kho](M2_03F_FIX1_RESULT.md). Godot ở lượt Codex báo lỗi ghi user://logs, log ngoài và kết quả đối chiếu đầy đủ, mã thoát 0.
