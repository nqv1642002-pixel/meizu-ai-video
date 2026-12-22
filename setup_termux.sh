#!/data/data/com.termux/files/usr/bin/bash
set -e

echo "=================================================="
echo "  CÀI ĐẶT MEIZU 21 AI VIDEO STUDIO (16:9 - FREE)"
echo "=================================================="

echo "[1/5] Cập nhật gói Termux..."
pkg update -y && pkg upgrade -y

echo "[2/5] Cài đặt Python, FFmpeg, thư viện ảnh và font tiếng Việt..."
pkg install -y python ffmpeg libjpeg-turbo zlib freetype fontconfig termux-api
pkg install -y python-pillow 2>/dev/null || true

echo "[3/5] Cấp quyền truy cập bộ nhớ để lưu video vào Thư viện ảnh..."
if [ ! -d "$HOME/storage/movies" ]; then
  termux-setup-storage || true
  sleep 2
fi

echo "[4/5] Cài đặt gói Python nhẹ (edge-tts, Pillow)..."
pip install --upgrade pip
pip install edge-tts
python -c "import PIL" 2>/dev/null || pip install Pillow

echo "[5/5] Tạo thư mục & file cấu hình..."
mkdir -p assets/bgm output
if [ ! -f .env ]; then
  cp .env.example .env
fi

echo ""
echo "✅ CÀI ĐẶT XONG!"
echo "👉 Bước tiếp theo:"
echo "   1. Mở file .env điền GEMINI_API_KEY miễn phí (nếu muốn AI tự viết kịch bản):"
echo "      nano .env"
echo "   2. Chạy thử ngay video demo 16:9:"
echo "      python main.py --demo"
echo "   3. Hoặc mở menu / giao diện web:"
echo "      bash run.sh"
echo ""
echo "💡 Mẹo cho Meizu 21 (Flyme OS): Vào Cài đặt -> Pin -> Termux -> Cho phép chạy nền"
echo "   để hệ thống không tắt tiến trình khi đang xuất video dài."
