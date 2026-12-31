# Báo cáo M1-00 · Kiểm kê môi trường và cài đặt công cụ

**Trạng thái:** CHỜ DUYỆT
**Mã lượt chạy:** `runs/m1-00/20261229-214800` · **Thời điểm hoàn tất:** 2026-12-29 22:14 +07:00
**Tóm tắt điều hành (12 dòng):**
1. Hoàn tất kiểm kê trước/sau, cài đặt tách biệt vào `runs/m1-tools/` và kiểm thử CPU ngoại tuyến (chặn mạng mức OS sandbox) cho cả **5/5 công cụ**: `FFmpeg/ffprobe` (**ĐÃ CÓ**), `psutil`, `ImageHash`, `LaMa`, `2DAutoRigger` lõi (**CÀI MỚI**); không có công cụ nào bị chặn.
2. Môi trường nền `.venv` (Python 3.12.10), `models/`, `fixtures/`, `runs/auto/`, `runs/m1/`, `latest.json` và mã nguồn sản xuất giữ nguyên **100%** (23/23 tệp trọng yếu + toàn bộ trọng số mô hình khớp SHA-256 trước/sau; không đổi nhánh/reset/commit).
3. Kiểm thử nền trước và sau cùng lệnh trên mốc `runs/auto/benchmark/geometry-e4597eea` đều đạt **50/50 tests OK** (`8.372s` trước → `9.523s` sau).
4. `psutil 7.2.2` đo thành công tiến trình thử theo cây tiến trình Windows venv (15 mẫu mỗi 50 ms; Peak RSS `46.555 MiB`, Peak CPU `133.0%`).
5. `ImageHash 5.0.3` tính pHash 64-bit kết hợp SHA-256: bản sao Hamming `0` (SHA-256 khớp), ảnh lệch 1 px Hamming `0` (SHA-256 khác), ảnh khác Hamming `26` (`front` vs `armor`) và `32` (ảnh tổng hợp).
6. `FFmpeg 9.0.2` + `ffprobe` có sẵn từ `Gyan.FFmpeg` tạo clip `320×240` (12 frames, 6 fps), probe và trích xuất đủ 12/12 PNG đúng kích thước.
7. `LaMa` (`advimman/lama` + `big-lama.zip` khớp SHA-256 HF) chạy suy luận CPU ngoại tuyến (`0.789s` cho `256×256`, Peak RAM `999.47 MiB`, PSNR `32.163 dB`); generator gốc làm lệch `99.3%` pixel ngoài mask nên **bắt buộc cần bộ chuyển đổi** ghép pixel gốc ngoài mask, pad/unpad bội số 8 và tách/khôi phục alpha cho RGBA.
8. `2DAutoRigger` phần lõi (Apache-2.0, không ML, không dựng rig dự án, không tải `sam3` bị giới hạn quyền) đạt `license_check`, `schema_check`, `80/80 pytest` và chạy `core.fallback` xuất 79 tệp trên hình mẫu tổng hợp.
9. Ngoại lệ đã ghi nhận: Windows Application Control chặn `pip.exe` hệ thống và DLL `kornia_rs` của `kornia 0.10.0` (đã xử lý bằng `python -m pip` và `kornia==0.6.12` thuần Python); `2DAutoRigger` cài editable `-e` do lỗi trùng tệp trong `force-include` của upstream.
10. Tổng dung lượng `runs/m1-tools/`: `2,420.76 MiB` (gồm cache pip `243.71 MiB`). Chưa tích hợp công cụ vào bộ quét, chưa bắt đầu M1-01. **Dừng tại đây chờ Codex nghiệm thu.**

---

## 1. Bảng tổng hợp 5 công cụ

| Công cụ | Trạng thái | Phiên bản / Commit | Đường dẫn cài đặt / thực thi | Giấy phép mã & trọng số | Nguồn tải & kiểm tra SHA-256 | Lệnh chạy lại (CPU ngoại tuyến) | Kết quả CPU ngoại tuyến | Tài nguyên (Thời gian / RAM / Đĩa) |
|---|---|---|---|---|---|---|---|---|
| **psutil** | **CÀI MỚI** | `7.2.2` | `runs/m1-tools/psutil/.venv/Scripts/python.exe` | Mã: `BSD-3-Clause` · Trọng số: không | PyPI (`psutil-7.2.2-cp37-abi3-win_amd64.whl`), SHA-256 `eb7e8143...84b3d988` (**khớp PyPI**) | `& .\runs\m1-tools\psutil\.venv\Scripts\python.exe -X utf8 runs\m1-00\20261229-214800\tests\test_psutil_offline.py` | **ĐẠT** (chặn mạng xác nhận; 15 mẫu @ 50 ms; worker exit `0`; `cpu_user=0.5938s`, `cpu_sys=0.0781s`, `peak_cpu=133.0%`, `mean_cpu=86.17%`) | Wall `0.8365s` · Peak RSS `46.555 MiB` · Đĩa `12.38 MiB` |
| **ImageHash** | **CÀI MỚI** | `5.0.3` | `runs/m1-tools/imagehash/.venv/Scripts/python.exe` | Mã: `BSD-2-Clause` (phụ thuộc: NumPy/SciPy BSD-3, Pillow HPND, PyWavelets MIT) · Trọng số: không | PyPI (`imagehash-5.0.3-py2.py3-none-any.whl`), SHA-256 `cd6ccb08...6acac568` (**khớp PyPI**) | `& .\runs\m1-tools\imagehash\.venv\Scripts\python.exe -X utf8 runs\m1-00\20261229-214800\tests\test_imagehash_offline.py` | **ĐẠT** (pHash 64-bit + SHA-256: `front` vs copy Hamming `0` & SHA khớp; `front` vs lệch 1 px Hamming `0` & SHA khác; `front` vs `armor` Hamming `26`; `synth_a` vs `synth_b` Hamming `32`) | Wall `0.9036s` · Peak RSS `63.719 MiB` · Đĩa `281.58 MiB` |
| **FFmpeg + ffprobe** | **ĐÃ CÓ** | `9.0.2-full_build-www.gyan.dev` | `C:\Users\ADMIN\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.0.2-full_build\bin\ffmpeg.EXE` & `ffprobe.EXE` | Binary build: `GPL-3.0` (`--enable-gpl --enable-version3`, nguồn chính thức giới thiệu trên `ffmpeg.org`) | Có sẵn qua WinGet (`Gyan.FFmpeg`). SHA-256 `ffmpeg.EXE`: `589e50b7...118a28d0`; `ffprobe.EXE`: `02264dfa...09e75fd3` | `& .\runs\m1-tools\imagehash\.venv\Scripts\python.exe -X utf8 runs\m1-00\20261229-214800\tests\test_ffmpeg_offline.py` | **ĐẠT** (mã hóa `libx264/yuv420p` 12 frames `320×240` @ 6 fps → `ffprobe` báo `320×240`, `nb_read_frames=12` → trích xuất đủ `12/12` PNG đều `320×240`) | Encode `0.0862s`, Extract `0.0886s`, Tổng `1.0657s` · Đĩa thêm `0 MiB` |
| **LaMa** | **CÀI MỚI** | Repo `advimman/lama` `@786f5936` + `big-lama` (`HF @05cb2be7`) + `torch 2.9.1+cpu` | `runs/m1-tools/lama/.venv/Scripts/python.exe` · Mã: `runs/m1-tools/lama/repo` · Trọng số: `runs/m1-tools/lama/weights/big-lama` | Mã: `Apache-2.0` · Trọng số: thẻ HF `apache-2.0` (`gated: false`), lưu ý huấn luyện trên Places2 (cần xem xét điều khoản tập dữ liệu nếu thương mại hóa) | `big-lama.zip` từ `huggingface.co/smartywu/big-lama`, SHA-256 `f1b358ca...e7b4575f6` (**khớp LFS HF**); `best.ckpt` `fccb7adf...6fd5d423` | `& .\runs\m1-tools\lama\.venv\Scripts\python.exe -X utf8 runs\m1-00\20261229-214800\tests\test_lama_offline.py` | **ĐẠT** (`strict=True` nạp 50.98M tham số; `256×256` & `250×244` bảo toàn kích thước; lấp 100% mask, PSNR `32.163`/`32.193 dB`; generator gốc sửa `99.3%` pixel ngoài mask, bộ chuyển đổi ghép giữ `0` pixel sai lệch) | Nạp `0.9077s`, Suy luận `0.7886s` (`256×256`) / `0.8298s` (`250×244`) · Peak RAM `999.47 MiB` · Đĩa `1,734.73 MiB` |
| **2DAutoRigger** | **CÀI MỚI** (chỉ phần lõi) | `rigger2d 0.1.0` (`matbn/2DAutoRigger` `@a0e7c259`) | `runs/m1-tools/2dautorigger/.venv/Scripts/python.exe` · Mã: `runs/m1-tools/2dautorigger/repo` | Mã lõi: `Apache-2.0` (xác nhận từ `LICENSE` UTF-16, `NOTICE`, `pyproject.toml`) · Các adapter ML riêng chưa cài (`sam3` là `LicenseRef-Meta-SAM` gated) | GitHub `matbn/2DAutoRigger` commit `a0e7c259753b9fe349b96f2663c9e3285c29dc31` + 36 wheel PyPI trong `runs/m1-tools/2dautorigger/wheels/` | `& .\runs\m1-tools\2dautorigger\.venv\Scripts\python.exe -X utf8 runs\m1-00\20261229-214800\tests\test_2dautorigger_offline.py` | **ĐẠT phần lõi** (`license_check` PASS, `schema_check` PASS 6 manifests/1 template, `pytest` `80 passed`, chạy `core.fallback` trên mẫu tổng hợp xuất 79 tệp gồm `rig.json` & `scene.tscn`). **Chưa cài mô hình ML** | Tổng `50.32s` (`pytest` `45.88s`, `core.fallback` `1.74s`) · Peak RSS `108.19 MiB` · Đĩa `148.37 MiB` |

---

## 2. Kiểm kê môi trường trước khi thay đổi

Bản kê JSON đầy đủ: [`inventory_before.json`](../../runs/m1-00/20261229-214800/inventory_before.json).

### 2.1 Hệ điều hành, phần cứng, Git, sao lưu và tiến trình
- **Windows:** `Windows-11-10.0.26300-SP0` (DisplayVersion `26H2`, Build `26300.10248`, `AMD64`; registry `ProductName` báo chuỗi tương thích `Windows 10 Pro`).
- **CPU:** `11th Gen Intel(R) Core(TM) i5-11300H @ 3.10GHz`, **8 luồng logic**.
- **RAM:** Tổng `15.70 GiB` (`16,856,289,280` bytes), khả dụng lúc kiểm kê `4.74 GiB` (`69%` tải).
- **Dung lượng đĩa trống lúc kiểm kê:** Ổ `C:` trống `92.18 / 237.11 GiB`; ổ `D:` trống `137.98 / 237.99 GiB`.
- **Git status trước & sau:** `## No commits yet on master` (kho chưa có commit nào; không đổi nhánh, không reset, không dọn tệp, không commit).
- **Bản sao lưu gần nhất trong `backups/`:** `full-20261229-213921-8236.zip` (`2,618,371,174` bytes, 2026-12-29 21:39) kèm tệp `.sha256`; gần nhất dạng quét: `scan-20261229-174119-22636.zip` (`101,672,830` bytes).
- **Tiến trình nền lúc kiểm kê:** Không có tiến trình `python`, `godot`, `ffmpeg`, `git`, `pip`, `conda`, `uv` nào đang chạy tranh chấp khóa `scan.lock`.

### 2.2 Python, `.venv`, pip, Godot và phụ thuộc
- **Python nền:** `C:\Users\ADMIN\AppData\Local\Programs\Python\Python312\python.exe` — `Python 3.12.10` (`pip 25.0.1` qua `python -m pip`). Lưu ý `C:\Users\ADMIN\AppData\Local\Programs\Python\Python312\Scripts\pip.EXE` bị chính sách Windows Application Control chặn (`[WinError 4551]`), còn `python.exe -m pip` hoạt động bình thường.
- **Python `.venv` dự án:** `D:\2.5D-Character-Studio\.venv\Scripts\python.exe` — `Python 3.12.10`, `pip 25.0.1`, `pip check` đạt `No broken requirements found.`. Tệp `.venv/pyvenv.cfg` bật `include-system-site-packages = true` (kế thừa gói hệ thống `Python312`).
- **Phân tách gói `.venv` nhìn thấy (65 bản phân phối tại kiểm kê trước):**
  - Trực tiếp trong `.venv\Lib\site-packages` (**26 gói**): `torch==2.9.1`, `torchvision==0.24.1`, `onnxruntime==1.32.0`, `transformers==4.57.3`, `jsonschema==4.25.1`, `huggingface_hub==0.36.2`, `safetensors==0.8.0`, `tokenizers==0.22.2`, `PyYAML==6.0.5`, `regex==2024.11.6`, `networkx==3.7`, `sympy==1.14.0`, `Jinja2==3.1.6`, `protobuf==7.37.1`, `pip==25.0.1`, `setuptools==84.2.1`, v.v.
  - Từ Python hệ thống/người dùng (`Python312\Lib\site-packages` & `Roaming\Python\Python312\site-packages`, **39 gói**): `opencv-python==5.1.0.95`, `pillow==13.0.0`, `numpy==2.5.5`, `requests==2.34.2`, `truststore==0.10.5`, `pydantic==2.14.4`, `google-genai==3.6.1`, `scenedetect==0.7.3`, `yt-dlp==2026.11.23`, `uv==0.14.0`, v.v.
- **Godot:** Đường dẫn thực thi theo `scripts/scan_tools.py` là `D:\Godot_v4.7.2-stable_win64_console.exe` (tồn tại trên đĩa; không nằm trên `PATH`; tệp [`godot-check.log`](../../godot-check.log) xác nhận phiên bản `Godot Engine v4.7.2.stable.official.ed1daf0bf`). Trong sandbox workspace, gọi trực tiếp file thực thi tại gốc `D:\` trả `[WinError 5] Access is denied` (ranh giới sandbox).
- **Công cụ hệ thống khác:** `git 2.56.0.windows.4` (`C:\Program Files\Git\cmd\git.EXE`), `ffmpeg 9.0.2` & `ffprobe 9.0.2` (WinGet `Gyan.FFmpeg`); không có `cmake`, `cl`, hay `uv.exe` trên `PATH`.

### 2.3 Phân biệt tệp đã tải, gói import được và công cụ chạy được (trước M1-00)

| Thành phần | Tệp trên đĩa | Gói import được trong `.venv` | Công cụ / suy luận chạy được |
|---|---|---|---|
| **OpenCV (`cv2`)** | System site-packages | **Có** (`5.1.0` / `5.1.0.95`) | **Có** (CPU, đang dùng trong pipeline) |
| **Pillow (`PIL`)** | System site-packages | **Có** (`13.0.0`) | **Có** |
| **NumPy (`numpy`)** | System site-packages | **Có** (`2.5.5`) | **Có** |
| **PyTorch (`torch`, `torchvision`)** | `.venv` site-packages | **Có** (`2.9.1+cpu`, `0.24.1+cpu`, `cuda=False`, `threads=4`) | **Có** (CPU) |
| **ONNX Runtime (`onnxruntime`)** | `.venv` site-packages | **Có** (`1.32.0`, `CPUExecutionProvider`) | **Có** (CPU) |
| **JSON Schema (`jsonschema`)** | `.venv` site-packages | **Có** (`4.25.1`) | **Có** |
| **SciPy / scikit-image / PyMaxflow** | **Đã tải giải nén** tại `models/vitpose-deps/` (`134.34 MiB`) và `models/geometry-deps/` (`32.95 MiB`) | **Không** import mặc định (chỉ import khi mã dự án chèn `sys.path`) | **Có** qua bộ nạp đường dẫn của dự án |
| **Mô hình hiện có trong `models/`** | **Đã tải** (~1.29 GiB trọng số): `cpu-extra/dwpose` (`128.2 MiB`), `cpu-extra/matting` (`24.7 MiB`), `cpu-extra/parsing` (`104.9 MiB`), `depth` (`94.6 MiB`), `dino` (`658.3 MiB`), `pose.onnx` (`5.3 MiB`), `sam` (`148.7 MiB`), `vitpose` (`126.5 MiB`) | N/A (tệp `.onnx`/`.safetensors`) | **Có** trong pipeline M0.5 (`runs/auto/benchmark/state.json` `complete`) |
| **FFmpeg + ffprobe** | **Đã tải** (WinGet `Gyan.FFmpeg 9.0.2`) | N/A (CLI binary) | **Có** — đã kiểm thử ngoại tuyến đạt |
| **psutil / ImageHash / LaMa / 2DAutoRigger** | **Chưa có** trước M1-00 | **Không** trong `.venv` (và giữ nguyên không cài vào `.venv`) | **Chưa có** trước M1-00 → đã cài tách biệt & kiểm thử CPU ngoại tuyến đạt trong `runs/m1-tools/` |

---

## 3. Chi tiết kiểm thử CPU ngoại tuyến từng công cụ

Mọi lượt kiểm thử dưới đây chạy trong môi trường sandbox **đã tắt hoàn toàn mạng** (mỗi script tự kiểm chứng `socket.getaddrinfo(...)` đều thất bại `[Errno 11001] getaddrinfo failed`).

### 3.1 `psutil` (`7.2.2`)
- **Đánh giá nguồn & giấy phép:** Chính thức trên PyPI (`github.com/giampaolo/psutil`), `BSD-3-Clause`, bảo trì tích cực, có wheel ABI3 Windows (`137,737` bytes), hỗ trợ Python `>=3.6`, không phụ thuộc ngoài.
- **Cách lấy mẫu & đơn vị:** Khởi chạy tiến trình con Python (cấp phát mảng `32 MiB` + vòng lặp CPU ~`0.75s`). Vì trên Windows `python.exe` trong venv là launcher sinh tiến trình con tới `Python312\python.exe`, script lấy mẫu trên **cây tiến trình** (`root + children(recursive=True)`), giữ handle `psutil.Process` bền vững, gọi prime `cpu_percent(interval=None)`, sau đó lấy mẫu mỗi **50 ms** bằng `Process.oneshot()`. Đơn vị: thời gian `giây (s)`, CPU `%` theo 1 luồng logic (tối đa `800%` trên 8 luồng), RAM `bytes` và `MiB` (`1 MiB = 1,048,576 bytes`).
- **Kết quả (`15` mẫu):** `wall_time = 0.8365s`, `cpu_user = 0.5938s`, `cpu_system = 0.0781s`, `peak_cpu = 133.0%`, `mean_cpu = 86.17%`, `peak_rss = 48,816,128 bytes` (`46.555 MiB`).
- **Bằng chứng:** [`psutil_result.json`](../../runs/m1-00/20261229-214800/tests/psutil_result.json) · [`test_psutil_offline.log`](../../runs/m1-00/20261229-214800/logs/test_psutil_offline.log).

### 3.2 `ImageHash` (`5.0.3`)
- **Đánh giá nguồn & giấy phép:** Chính thức trên PyPI (`github.com/JohannesBuchner/imagehash`), `BSD-2-Clause`, Python `>=3.8`, phụ thuộc CPU thuần (`numpy 2.6.0`, `scipy 1.18.1`, `pillow 13.0.0`, `PyWavelets 1.10.0`).
- **Kết quả kiểm thử pHash (64-bit DCT, `hash_size=8`) kết hợp SHA-256 (chỉ đọc `fixtures/`, mọi bản sao ghi trong `runs/m1-00/`):**
  - `fixtures/front.png` (`fae59698651e88c9`) vs bản sao nguyên vẹn: **Hamming = `0`**, **SHA-256 khớp (`true`)**.
  - `fixtures/front.png` vs bản lệch 1 pixel góc `(0,0)`: **Hamming = `0`**, **SHA-256 khác (`false`)** — xác nhận pHash chỉ dùng so sánh tương đồng thị giác, còn **SHA-256 bắt buộc giữ để kiểm tra toàn vẹn tệp**.
  - `fixtures/front.png` vs `fixtures/armor.png` (`bbf181a6d40486fb`): **Hamming = `26`**, **SHA-256 khác (`false`)**.
  - Ảnh tổng hợp `synth_a` (`a257e770db63a940`) vs bản sao: **Hamming = `0`**, SHA-256 khớp; vs `synth_b` (`83a2fca23f826baa`): **Hamming = `32`**, SHA-256 khác.
- **Bằng chứng:** [`imagehash_result.json`](../../runs/m1-00/20261229-214800/tests/imagehash_result.json) · [`test_imagehash_offline.log`](../../runs/m1-00/20261229-214800/logs/test_imagehash_offline.log).

### 3.3 `FFmpeg` + `ffprobe` (`9.0.2-full_build-www.gyan.dev`)
- **Đánh giá nguồn & giấy phép:** `gyan.dev` là một trong hai nguồn build Windows chính thức được giới thiệu trực tiếp trên `https://ffmpeg.org/download.html`. Bản có sẵn qua WinGet là `9.0.2-full_build` biên dịch với `--enable-gpl --enable-version3` (giấy phép `GPL-3.0`, chỉ gọi dạng tiến trình CLI ngoài, không liên kết tĩnh vào mã Python). Đạt kiểm tra nên tận dụng bản có sẵn, không tải trùng lặp.
- **Kết quả kiểm thử:** Sinh cục bộ 12 PNG `320×240` → mã hóa `test_clip.mp4` (`libx264`, `yuv420p`, `6 fps`, `3,387` bytes, `0.0862s`) → `ffprobe` xác nhận `codec=h264`, `320×240`, `nb_read_frames=12`, `duration=2.000000s` → trích xuất `12/12` PNG (`0.0886s`), toàn bộ 12 ảnh đều đúng kích thước `320×240`.
- **Bằng chứng:** [`ffmpeg_result.json`](../../runs/m1-00/20261229-214800/tests/ffmpeg_result.json) · [`test_ffmpeg_offline.log`](../../runs/m1-00/20261229-214800/logs/test_ffmpeg_offline.log).

### 3.4 `LaMa` (`advimman/lama` + trọng số `big-lama`)
- **Đánh giá nguồn, giấy phép & tương thích Windows CPU:**
  - Kho nguồn chính thức `https://github.com/advimman/lama` (commit `786f5936b27fb3dacd2b1ad799e4de968ea697e7`, `Apache-2.0`, chưa lưu trữ).
  - Trọng số `big-lama.zip` (`381,428,720` bytes) tải từ đường dẫn trong README chính thức `https://huggingface.co/smartywu/big-lama/resolve/main/big-lama.zip` (`gated: false`, thẻ HF ghi `apache-2.0`, **SHA-256 `f1b358ca24093b93a106183b98a3dea6e8ed09f3b43ea7251eb2c81e7b4575f6` khớp tuyệt đối với LFS OID của Hugging Face**). Lưu ý cộng đồng: trọng số `big-lama` huấn luyện trên Places2 nên nếu phân phối thương mại cần cân nhắc điều khoản tập dữ liệu Places2.
  - **Rà soát phụ thuộc thực tế:** `requirements.txt` gốc của `advimman/lama` khóa các bản rất cũ cho Python 3.7–3.8 (`pytorch-lightning==1.2.9`, `albumentations==0.5.2`, `scikit-image==0.17.2`, `tensorflow`) không còn wheel cho Windows Python 3.12. Môi trường tách biệt `runs/m1-tools/lama/.venv` cài bộ phụ thuộc suy luận CPU tối thiểu tương thích Python 3.12 (`torch==2.9.1+cpu`, `numpy 2.6.0`, `opencv-python 5.1.0.95`, `pillow 13.0.0`, `pyyaml`, `omegaconf`, `kornia==0.6.12`, `pytorch-lightning==2.6.6`, `torchmetrics==1.9.0`, `psutil`), nạp trực tiếp `saicinpainting.training.modules.ffc.FFCResNetGenerator` từ kho `advimman/lama` **nguyên bản không chỉnh sửa** và nạp `best.ckpt` (`410,046,389` bytes) với `strict=True` (`0` missing keys, `0` unexpected keys, `50,975,875` tham số).
  - **Ngoại lệ đã xử lý:** `kornia 0.10.0` kéo theo DLL Rust `kornia_rs` bị Windows Application Control chặn nạp (`ImportError: DLL load failed while importing kornia_rs: An Application Control policy has blocked this file`). Chuyển sang `kornia==0.6.12` (wheel thuần Python, không có DLL native) giải quyết hoàn toàn lỗi import mà không sửa mã `advimman/lama` hay thay thế thư viện chính.
- **Kết quả suy luận CPU ngoại tuyến (2 ca ảnh tổng hợp có gradient + sọc chéo):**
  - **Ca 1 (`256×256`, mask `64×64` = `4,096` px):** Kích thước ra `256×256×3` (khớp); suy luận `0.7886s`; vùng lấp `100%` pixel khác 0, MAE `4.988`, PSNR `32.163 dB`.
    - **Ngoài mask (generator gốc `raw_pred`):** **`61,007 / 61,440` pixel bị thay đổi (`99.30%`)**, độ lệch tối đa `21` mức uint8, trung bình `3.0966`.
    - **Ngoài mask (qua bộ chuyển đổi ghép `composited`):** **`0 / 61,440` pixel thay đổi**, max diff = `0` (**bảo toàn tuyệt đối từng bit**).
  - **Ca 2 (`250×244`, không chia hết cho 8, mask `3,782` px):** Pad phản chiếu lên `248×256` rồi unpad về đúng `244×250×3`; suy luận `0.8298s`; MAE `4.994`, PSNR `32.193 dB`; ngoài mask generator gốc sửa `56,774 / 57,218` (`99.22%`, max diff `22`), bộ chuyển đổi ghép giữ `0` pixel thay đổi.
  - **Tài nguyên:** Nạp mô hình `0.9077s`; RSS trước nạp `276.15 MiB` → sau nạp `875.96 MiB` → kết thúc `989.76 MiB` → **Peak Working Set `999.47 MiB`**.
- **Kết luận về bộ chuyển đổi (bắt buộc nếu tích hợp về sau):** Khi dùng LaMa trong M1-01 hoặc pipeline nhân vật RGBA, **bắt buộc** phải có bộ chuyển đổi để: (1) pad ảnh & mask lên bội số của `8` và unpad về đúng kích thước canvas gốc; (2) ghép cứng `out[outside] = orig[outside]` trên mảng `uint8` để bảo toàn 100% pixel gốc ngoài mask; (3) tách/khôi phục kênh alpha vì `FFCResNetGenerator` chỉ nhận 3 kênh RGB + 1 kênh mask (`input_nc=4, output_nc=3`).
- **Bằng chứng:** [`lama_result.json`](../../runs/m1-00/20261229-214800/tests/lama_result.json) · [`test_lama_offline.log`](../../runs/m1-00/20261229-214800/logs/test_lama_offline.log) · ảnh đối chứng tại `runs/m1-00/20261229-214800/tests/lama_data/`.

### 3.5 `2DAutoRigger` (`matbn/2DAutoRigger` — chỉ phần lõi)
- **Đánh giá nguồn, giấy phép & phân tách lõi/mô hình:**
  - Kho chính thức `https://github.com/matbn/2DAutoRigger`, commit `a0e7c259753b9fe349b96f2663c9e3285c29dc31` (cập nhật 2026-10-23, còn bảo trì).
  - **Giấy phép:** GitHub API báo `NOASSERTION` vì tệp `LICENSE` của kho lưu dưới mã hóa UTF-16 LE; đọc trực tiếp `LICENSE`, `NOTICE` và `pyproject.toml` xác nhận phần lõi là **Apache-2.0**, không kèm bất kỳ trọng số mô hình hay thư viện ML nào (`tools/license_check.py` cưỡng chế điều này).
  - **Phụ thuộc thực tế phần lõi:** `numpy`, `Pillow`, `pydantic`, `fastapi`, `uvicorn`, `python-multipart` (+ `pytest`, `httpx`, `jsonschema` cho kiểm thử; `scipy` tùy chọn cho mesh Delaunay — khi thiếu sẽ fallback ear-clipping hợp lệ).
  - **Ngoại lệ đóng gói upstream:** Cài non-editable (`pip install runs/m1-tools/2dautorigger/repo`) thất bại với `ValueError: A second file is being added to the wheel archive at the same path: rigger2d/templates/humanoid_biped_v1.json` do `pyproject.toml` của upstream vừa khai báo `packages = ["python/rigger2d"]` vừa `force-include` thư mục `templates`. Đã cài editable `-e` kèm `editables==0.6` đúng như README upstream mà không sửa mã kho ngoài.
- **Kết quả kiểm thử CPU ngoại tuyến (chỉ phần lõi, KHÔNG dựng rig dự án):**
  - `python tools/license_check.py` → `licence check passed` (exit `0`, `0.26s`).
  - `python tools/schema_check.py` → `schema check passed (6 manifests, 1 templates, 0 rigs)` (exit `0`, `0.45s`).
  - `python -m pytest tests -q` → **`80 passed, 1 warning in 44.54s`** (exit `0`).
  - `python -m rigger2d.cli models` (không plugin ML) → chỉ có `core.fallback` (`Apache-2.0`); với `RIGGER2D_PLUGINS=examples/mock_adapter` → thêm `example.mock` (`Apache-2.0`, không suy luận ML).
  - Chạy tối thiểu `python -m rigger2d.cli run synthetic_character.png --project synthetic.rig --targets native,godot` trên hình mẫu tổng hợp chuẩn từ `tests/fixtures.py` (`512×1024`): hoàn tất `1.74s` (exit `0`), xuất **79 tệp** (`19 bones, 28 layers, 16 meshes, skinning=hybrid`, gồm `exports/rig.json`, `exports/provenance.json`, `exports/godot/scene.tscn`, `layers/*.png`).
- **Phân biệt rõ khả năng chạy lõi vs chạy mô hình ML:**
  - **Khả năng chạy lõi:** **Đã kiểm chứng chạy hoàn chỉnh ngoại tuyến trên CPU Windows** (cắt lớp, dựng khung xương mẫu, lưới, trọng số, xuất native/Godot/Spine/Unity schema).
  - **Khả năng chạy mô hình ML:** **Chưa cài đặt, chưa tải trọng số** cho 5 adapter trong `adapters/`: `birefnet` (MIT, open), `humanparsing` (MIT, open, lưu ý tập LIP/ATR), `lama` (Apache-2.0, open), `rtmpose` (Apache-2.0, open), và đặc biệt `sam3` (**`LicenseRef-Meta-SAM`, `gated: true`, `requires_acceptance: true`** — tuyệt đối không tải khi chưa có quyền người dùng).
- **Bằng chứng:** [`2dautorigger_result.json`](../../runs/m1-00/20261229-214800/tests/2dautorigger_result.json) · [`test_2dautorigger_offline.log`](../../runs/m1-00/20261229-214800/logs/test_2dautorigger_offline.log).

---

## 4. Kiểm thử nền trước & sau và đối chiếu toàn vẹn

### 4.1 Kết quả `unittest` dự án (trước và sau bằng cùng lệnh, cùng đầu vào)
- **Mốc sử dụng (đã đối chiếu `runs/auto/benchmark/state.json` `steps.geometry.out`):** `runs/auto/benchmark/geometry-e4597eea`.
- **Lệnh chạy:** `$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'; & .\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests`
- **Trước M1-00:** `Ran 50 tests in 8.372s` — **OK** ([`unittest_before.log`](../../runs/m1-00/20261229-214800/unittest_before.log)).
- **Sau M1-00:** `Ran 50 tests in 9.523s` — **OK** ([`unittest_after.log`](../../runs/m1-00/20261229-214800/unittest_after.log)).

### 4.2 Đối chiếu mã băm toàn vẹn (0 thay đổi ngoài phạm vi)
Tất cả **23/23 tệp đầu vào/báo cáo/con trỏ** (`ANTIGRAVITY_TASK.md`, `PROJECT_STATUS.md`, `docs/reports/M1_PILOT.md`, `requirements*.txt`, `.venv/pyvenv.cfg`, `runs/auto/latest.json`, `runs/auto/runtime.json`, `runs/auto/benchmark/{state.json,summary.txt,delta.json,validated.json}`, `runs/m1/latest.json`, `runs/m1/20261229-175700-78967/{summary.json,front/quality_report.json,crossed/quality_report.json}`, `fixtures/*.png`) và **toàn bộ 8 tệp trọng số trong `models/`** đều có `key_file_diffs = []` và `model_weight_diffs = []` (`all_baseline_unchanged = true`). Chi tiết trong [`downloads_and_integrity.json`](../../runs/m1-00/20261229-214800/downloads_and_integrity.json).

---

## 5. Cách tái tạo và gỡ riêng từng môi trường

### 5.1 Tệp khóa phiên bản (`pip freeze`) & bản kê SHA-256
- Khóa phiên bản (tất cả đều đạt `pip check` exit `0`):
  - [`project_venv_after_freeze.txt`](../../runs/m1-00/20261229-214800/locks/project_venv_after_freeze.txt) (63 gói, không thay đổi)
  - [`psutil_freeze.txt`](../../runs/m1-00/20261229-214800/locks/psutil_freeze.txt) (1 gói)
  - [`imagehash_freeze.txt`](../../runs/m1-00/20261229-214800/locks/imagehash_freeze.txt) (5 gói)
  - [`lama_freeze.txt`](../../runs/m1-00/20261229-214800/locks/lama_freeze.txt) (23 gói)
  - [`2dautorigger_freeze.txt`](../../runs/m1-00/20261229-214800/locks/2dautorigger_freeze.txt) (37 gói)
- Toàn bộ SHA-256 của 65 wheel + `big-lama.zip` + `best.ckpt` + `config.yaml`: [`downloads_and_integrity.json`](../../runs/m1-00/20261229-214800/downloads_and_integrity.json).

### 5.2 Tái tạo ngoại tuyến từ wheel đã lưu (PowerShell)
```powershell
$py = 'C:\Users\ADMIN\AppData\Local\Programs\Python\Python312\python.exe'
# 1. psutil
& $py -m venv runs\m1-tools\psutil\.venv
& .\runs\m1-tools\psutil\.venv\Scripts\python.exe -m pip install --no-index --find-links runs\m1-tools\psutil\wheels psutil==7.2.2

# 2. ImageHash
& $py -m venv runs\m1-tools\imagehash\.venv
& .\runs\m1-tools\imagehash\.venv\Scripts\python.exe -m pip install --no-index --find-links runs\m1-tools\imagehash\wheels ImageHash==5.0.3

# 3. LaMa (CPU-only + advimman/lama @786f5936 + big-lama.zip)
& $py -m venv runs\m1-tools\lama\.venv
& .\runs\m1-tools\lama\.venv\Scripts\python.exe -m pip install --no-index --find-links runs\m1-tools\lama\wheels torch==2.9.1+cpu numpy pillow opencv-python pyyaml omegaconf psutil tqdm
& .\runs\m1-tools\lama\.venv\Scripts\python.exe -m pip install --no-index --no-deps --find-links runs\m1-tools\lama\wheels packaging kornia==0.6.12 lightning-utilities torchmetrics pytorch-lightning

# 4. 2DAutoRigger (chỉ lõi @a0e7c259)
& $py -m venv runs\m1-tools\2dautorigger\.venv
& .\runs\m1-tools\2dautorigger\.venv\Scripts\python.exe -m pip install --no-index --find-links runs\m1-tools\2dautorigger\wheels numpy Pillow pydantic fastapi uvicorn python-multipart pytest httpx jsonschema hatchling editables
& .\runs\m1-tools\2dautorigger\.venv\Scripts\python.exe -m pip install --no-index --no-build-isolation --no-deps -e runs\m1-tools\2dautorigger\repo
```

### 5.3 Gỡ riêng từng môi trường (không ảnh hưởng `.venv` hay công cụ khác)
```powershell
Remove-Item -Recurse -Force runs\m1-tools\psutil        # Gỡ psutil (12.38 MiB)
Remove-Item -Recurse -Force runs\m1-tools\imagehash     # Gỡ ImageHash (281.58 MiB)
Remove-Item -Recurse -Force runs\m1-tools\lama          # Gỡ LaMa + weights (1,734.73 MiB)
Remove-Item -Recurse -Force runs\m1-tools\2dautorigger  # Gỡ 2DAutoRigger (148.37 MiB)
Remove-Item -Recurse -Force runs\m1-tools\_cache        # Gỡ cache pip dự án (243.71 MiB)
```
*(FFmpeg/ffprobe dùng bản hệ thống có sẵn qua WinGet nên không tạo tệp trong `runs/m1-tools/` và không cần gỡ.)*

---

## 6. Danh sách tệp thay đổi & liên kết log

Chỉ ghi trong 3 vị trí được phép của M1-00:
1. `docs/reports/M1_00_RESULT.md` (tạo mới báo cáo này).
2. `runs/m1-tools/` (tạo mới: `psutil/`, `imagehash/`, `lama/`, `2dautorigger/`, `_cache/`).
3. `runs/m1-00/20261229-214800/` (tạo mới: bản kê, script kiểm thử, kết quả JSON, khóa phiên bản và log):
   - Bản kê & kiểm chứng: [`inventory_before.json`](../../runs/m1-00/20261229-214800/inventory_before.json), [`sources_check.json`](../../runs/m1-00/20261229-214800/sources_check.json), [`downloads_and_integrity.json`](../../runs/m1-00/20261229-214800/downloads_and_integrity.json).
   - Log kiểm thử nền: [`unittest_before.log`](../../runs/m1-00/20261229-214800/unittest_before.log), [`unittest_after.log`](../../runs/m1-00/20261229-214800/unittest_after.log).
   - Log cài đặt & tải: `runs/m1-00/20261229-214800/logs/` (`download_*.log`, `clone_*.log`, `install_*.log`, `finalize_checks.log`).
   - Log & kết quả chạy thử ngoại tuyến: `runs/m1-00/20261229-214800/logs/test_*_offline.log` và `runs/m1-00/20261229-214800/tests/*_result.json`.

**Không ghi hay chỉnh sửa** bất kỳ tệp nào thuộc `.venv/`, `models/`, `fixtures/`, `processing/`, `scripts/`, `tests/`, `godot/`, `runs/auto/`, `runs/m1/`, `latest.json` hay biến `PATH` hệ thống. Không chứa khóa truy cập. **Dừng tại đây để Codex nghiệm thu M1-00 trước khi mở M1-01.**
