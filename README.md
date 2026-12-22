# Meizu 21 AI Video Studio (16:9 • Miễn phí)

Quy trình **tự động hóa sản xuất video AI khung hình ngang 16:9** chạy trực tiếp trên điện thoại **Android Meizu 21** (Snapdragon 8 Gen 3) thông qua **Termux + Python + Edge TTS + FFmpeg**.

## Quy trình tự động 5 bước

1. **Kịch bản & chia cảnh** — Tự viết bằng **Google Gemini API** (gói miễn phí), hoặc đọc từ file `.txt`/`.json` có sẵn.
2. **Giọng đọc tiếng Việt** — Tự tạo bằng **Microsoft Edge TTS** (miễn phí 100%, không cần API key; giọng nữ `Hoài My` hoặc nam `Nam Minh`).
3. **Hình ảnh / Video 16:9** — Ưu tiên miễn phí theo thứ tự:
   - **Pexels Stock Video/Ảnh** (nếu bạn điền `PEXELS_API_KEY` miễn phí).
   - **Pollinations.ai** (tạo ảnh AI 16:9 miễn phí, không cần key).
   - **Nền điện ảnh offline** (Pillow, tự động dự phòng nếu mất mạng).
4. **Phụ đề tiếng Việt** — Tự sinh cả file `.srt` (tải lên YouTube) và phụ đề `.ass` gắn sẵn vào video.
5. **Dựng & xuất MP4** — **FFmpeg** tự thêm hiệu ứng chuyển động Ken Burns, nối cảnh, trộn nhạc nền (tùy chọn trong `assets/bgm/`), xuất `1280x720` hoặc `1920x1080` và tự lưu vào **Thư viện ảnh (`Movies/AI_Videos`)**.

---

## Cài đặt trên Meizu 21 (chỉ làm 1 lần)

1. **Cài Termux từ F-Droid hoặc GitHub** (không dùng bản cũ trên Google Play):
   - Tải tại: https://fdroid.org/packages/com.termux/
2. **Cấp quyền chạy nền trên Flyme OS** (quan trọng để không bị ngắt khi xuất video):
   - *Cài đặt → Ứng dụng → Termux → Pin / Mức tiêu thụ năng lượng → Cho phép chạy nền / Không hạn chế*.
3. **Sao chép thư mục này vào điện thoại** (hoặc `git clone` nếu bạn đẩy lên GitHub), rồi mở Termux và chạy:

```bash
cd ~/meizu-ai-video
bash setup_termux.sh
```

4. *(Tùy chọn)* **Lấy API key miễn phí**:
   - **Gemini API Key** (để nhập chủ đề là AI tự viết kịch bản): https://aistudio.google.com/apikey
   - **Pexels API Key** (nếu muốn video stock thật thay vì ảnh AI): https://www.pexels.com/api/
   - Điền vào file `.env`:
     ```bash
     nano .env
     ```

---

## Cách sử dụng

### Cách 1: Menu tương tác tiếng Việt (dễ nhất)
```bash
bash run.sh
```

### Cách 2: Giao diện Web ngay trên Chrome của Meizu 21
```bash
python3 webui.py
```
Mở Chrome trên điện thoại → truy cập `http://127.0.0.1:8080` → nhập chủ đề/kịch bản → bấm **Sản xuất video 16:9** → xem và tải video trực tiếp.

### Cách 3: Dòng lệnh 1 phát ăn ngay
```bash
# Chạy thử demo không cần API key (nền điện ảnh siêu nhanh)
python3 main.py --demo --visuals local

# Tự viết kịch bản từ chủ đề (cần GEMINI_API_KEY) + ảnh AI miễn phí
python3 main.py --topic "5 bí quyết học lập trình nhanh hơn" --scenes 5

# Dùng file kịch bản tiếng Việt có sẵn + giọng nam + xuất Full HD 1080p
python3 main.py --script sample_script.txt --voice namminh --hd

# Tự trộn thêm nhạc nền
python3 main.py --script sample_script.txt --bgm assets/bgm/nhac_nen.mp3
```

---

## Cấu trúc thư mục

| File | Chức năng |
| --- | --- |
| `main.py` | Điều phối toàn bộ quy trình (CLI + menu tương tác) |
| `webui.py` | Giao diện web nhẹ chạy trên Chrome điện thoại |
| `script_gen.py` | Tạo kịch bản bằng Gemini API / đọc file `.txt`, `.json` / demo |
| `tts.py` | Giọng đọc tiếng Việt Edge TTS + đo thời lượng & mốc thời gian |
| `visuals.py` | Tạo ảnh AI Pollinations / stock Pexels / ảnh nền điện ảnh |
| `subtitles.py` | Sinh phụ đề `.srt` và `.ass` tiếng Việt đẹp cho 16:9 |
| `render.py` | Dựng video 16:9 bằng FFmpeg + đồng bộ Gallery Android |
| `config.py` | Đọc `.env`, chọn font tiếng Việt, đường dẫn thư viện ảnh |
| `setup_termux.sh` | Script cài đặt 1 lệnh cho Termux trên Meizu 21 |
| `assets/bgm/` | Thả file nhạc nền `.mp3` vào đây để tự động trộn |
| `output/` | Nơi lưu `.mp4`, `.srt` và `.script.json` |
