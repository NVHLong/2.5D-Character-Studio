# ASF-00 · Xuất hoạt ảnh Studio sang Godot

[Agent Sprite Forge](https://github.com/0x0funky/agent-sprite-forge/tree/b04eff2879d7197150dc0cc62ced638d3f0ddeb8) được clone tại runs/asf-00/upstream. [Bảng kiểm kê](ASF_00_INVENTORY.csv) gồm 113 tệp trực tiếp trong 5 thư mục scripts, có cả thư viện dùng chung và bản sao. Đây là kiểm kê tĩnh, chưa chạy toàn bộ.

| Nhóm | Tệp | Quyết định |
|---|---:|---|
| generate2dsprite | 29 | Dùng export_engine.py và forge_core.py. Giữ căn khung theo tọa độ chung của Studio. Xem xét sheet_qc, scale_frames, assemble_frames khi nhập sheet ngoài. |
| video2dsprite | 21 | Để riêng cho video, tách nền và căn pha. |
| generate2dmedia | 9 | Chưa bật dịch vụ AI hay dùng hạn mức. |
| generate2dmap | 40 | Dành cho Environment. |
| codeart2d | 14 | Đánh giá riêng rig SVG, IK, FX và parallax sau. |

Hai tệp Python từ skills/generate2dsprite/scripts được sao chép nguyên bản, so sánh từng byte, kèm LICENSE MIT và THIRD_PARTY_NOTICES.md trong third_party/asf. Không cài skill toàn hệ thống. Môi trường Studio có NumPy và Pillow, chưa có SciPy. Hai tệp đã chạy không cần SciPy. Không sửa Wolf Lab.

## Dùng bộ xuất

Chạy từ gốc workspace bằng PowerShell. Đầu vào là thư mục Studio có rig.json và frames/00.png đến 47.png. Đích phải mới. Thay đường dẫn đầu vào bằng job của bạn.

~~~powershell
.\.venv\Scripts\python.exe -B scripts/asf_export.py runs/m2-preview/mesh-v3/front runs/asf-00/my-front --name Front
.\.venv\Scripts\python.exe -B scripts/asf_export.py runs/m2-preview/build/session/rig_1798712720_16268_1488444 runs/asf-00/my-chibi --name Chibi --ms 80 --target all
~~~

Mặc định godot-spriteframes, 100 ms/khung. Có thể chọn aseprite-json, godot-sprite3d hoặc all. Sao chép nguyên thư mục godot của mỗi nhân vật vào thư mục riêng trong project Godot và kéo scene .tscn vào cây node. Chỉ xuất sprite đã dựng. Không xuất Skeleton2D hoặc trọng số. Chưa có nút trong Studio.

Bộ chuyển đổi cắt theo hợp tất cả biên alpha, dùng giữa đáy khung đầu làm neo gần đúng. Clip đơn 48 hình giới hạn cạnh dài 576 px khi xuất atlas để vừa trang 4096. Chọn godot-sprite3d riêng nếu muốn giữ độ phân giải sau crop. Không tự suy đoán bố cục Wolf Lab.

## Kiểm chứng

[Project mẫu](../../releases/ASF-00-Godot.zip) mở bằng project.godot, nhấn F6 trong Main.tscn hoặc F5. Front gồm idle, left_arm, right_arm, legs, 12 khung mỗi clip. Chibi idle 48 khung, 80 ms theo GIF. Có thêm Chibi 3D và Aseprite JSON. Chưa thử ứng dụng Aseprite.

Godot 4.7.2 headless nạp project mẫu và scripts/check_asf.gd kiểm tra khung, kích thước texture, neo, loop và thời lượng ở ba scene. Đã kiểm tra lại sau giải nén, xem runs/asf-00/verified.log. Khi import, sandbox cảnh báo ghi cài đặt editor. Các scene vẫn nạp được. Chưa đánh giá trực quan và chưa tích hợp bản Windows.
