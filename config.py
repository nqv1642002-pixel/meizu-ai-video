"""Cấu hình chung cho quy trình sản xuất video AI 16:9 trên Android (Termux / Meizu 21)."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Dict, Tuple

BASE_DIR = Path(__file__).resolve().parent
WORK_DIR = BASE_DIR / "work"
DEFAULT_OUTPUT_DIR = BASE_DIR / "output"
BGM_DIR = BASE_DIR / "assets" / "bgm"

# Danh sách giọng đọc tiếng Việt miễn phí của Microsoft Edge TTS
VOICES: Dict[str, Tuple[str, str]] = {
    "hoaimy": ("vi-VN-HoaiMyNeural", "Nữ — Hoài My (truyền cảm)"),
    "namminh": ("vi-VN-NamMinhNeural", "Nam — Nam Minh (trầm ấm)"),
}

# Đường dẫn font phổ biến có hỗ trợ tiếng Việt (Android/Termux & Linux)
CANDIDATE_FONTS = [
    "/system/fonts/Roboto-Regular.ttf",
    "/system/fonts/NotoSans-Regular.ttf",
    "/data/data/com.termux/files/usr/share/fonts/TTF/DejaVuSans.ttf",
    "/data/data/com.termux/files/usr/share/fonts/noto/NotoSans-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
]

CANDIDATE_BOLD_FONTS = [
    "/system/fonts/Roboto-Bold.ttf",
    "/system/fonts/NotoSans-Bold.ttf",
    "/data/data/com.termux/files/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    "/data/data/com.termux/files/usr/share/fonts/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
]


def load_env_file(env_path: Path | None = None) -> None:
    """Đọc file .env đơn giản không cần cài thêm python-dotenv."""
    path = env_path or (BASE_DIR / ".env")
    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def find_font(bold: bool = False) -> str | None:
    """Tìm font TTF có hỗ trợ dấu tiếng Việt trên Android/Termux hoặc Linux."""
    candidates = CANDIDATE_BOLD_FONTS + CANDIDATE_FONTS if bold else CANDIDATE_FONTS
    for font_path in candidates:
        if os.path.isfile(font_path):
            return font_path
    return None


def find_font_family() -> str:
    """Tên họ font dùng cho file phụ đề ASS."""
    font_path = find_font(bold=True) or find_font(bold=False)
    if not font_path:
        return "Sans"
    name = os.path.basename(font_path).lower()
    if "notosans" in name or "noto" in name:
        return "Noto Sans"
    if "roboto" in name:
        return "Roboto"
    if "dejavu" in name:
        return "DejaVu Sans"
    if "liberation" in name:
        return "Liberation Sans"
    return "Sans"


def get_gallery_dir() -> Path | None:
    """Trả về thư mục Movies trên Android (qua termux-setup-storage) nếu có."""
    termux_movies = Path.home() / "storage" / "movies"
    if termux_movies.is_dir():
        target = termux_movies / "AI_Videos"
        target.mkdir(parents=True, exist_ok=True)
        return target
    return None


def get_output_dir(custom: str | None = None) -> Path:
    if custom:
        out = Path(custom).expanduser().resolve()
    else:
        out = DEFAULT_OUTPUT_DIR
    out.mkdir(parents=True, exist_ok=True)
    return out


def check_ffmpeg() -> Tuple[bool, bool]:
    """Kiểm tra ffmpeg và ffprobe đã được cài đặt chưa."""
    return shutil.which("ffmpeg") is not None, shutil.which("ffprobe") is not None


def get_settings() -> dict:
    load_env_file()
    return {
        "gemini_api_key": os.environ.get("GEMINI_API_KEY", "").strip(),
        "gemini_model": os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip(),
        "pexels_api_key": os.environ.get("PEXELS_API_KEY", "").strip(),
        "default_voice": os.environ.get("DEFAULT_VOICE", "hoaimy").strip().lower(),
        "default_rate": os.environ.get("VOICE_RATE", "+0%").strip(),
        "default_visuals": os.environ.get("DEFAULT_VISUALS", "auto").strip().lower(),
        "bgm_volume": float(os.environ.get("BGM_VOLUME", "0.12")),
    }
