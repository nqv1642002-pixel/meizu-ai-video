"""Tạo ảnh AI miễn phí (Pollinations.ai), tải video/ảnh stock (Pexels), hoặc ảnh nền điện ảnh dự phòng."""

from __future__ import annotations

import json
import math
import textwrap
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Tuple

from config import find_font

PALETTES = [
    ((10, 22, 40), (20, 62, 92), (56, 189, 248)),
    ((22, 14, 38), (64, 32, 96), (244, 114, 182)),
    ((12, 30, 28), (22, 78, 68), (52, 211, 153)),
    ((32, 20, 14), (88, 48, 22), (251, 191, 36)),
    ((15, 23, 42), (49, 46, 129), (129, 140, 248)),
    ((28, 16, 26), (82, 32, 58), (251, 113, 133)),
]


def _normalize_image(image_path: Path, width: int, height: int) -> None:
    """Kiểm tra file ảnh hợp lệ và crop/resize về đúng tỉ lệ 16:9."""
    from PIL import Image, ImageOps

    with Image.open(image_path) as img:
        img = img.convert("RGB")
        fitted = ImageOps.fit(img, (width, height), method=Image.Resampling.LANCZOS)
        fitted.save(image_path, format="JPEG", quality=92)


def generate_local_card(
    output_path: Path,
    scene_index: int,
    heading: str,
    width: int = 1280,
    height: int = 720,
) -> Path:
    """Tạo ảnh nền 16:9 phong cách điện ảnh bằng Pillow khi offline hoặc API lỗi."""
    from PIL import Image, ImageDraw, ImageFont

    c_dark, c_mid, c_accent = PALETTES[(scene_index - 1) % len(PALETTES)]
    base = Image.new("RGBA", (width, height), (*c_dark, 255))
    bg_draw = ImageDraw.Draw(base)

    # Gradient chéo mượt
    for y in range(height):
        t = y / max(1, height - 1)
        r = int(c_dark[0] + (c_mid[0] - c_dark[0]) * t)
        g = int(c_dark[1] + (c_mid[1] - c_dark[1]) * t)
        b = int(c_dark[2] + (c_mid[2] - c_dark[2]) * t)
        bg_draw.line([(0, y), (width, y)], fill=(r, g, b, 255))

    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Vòng sáng bokeh tinh tế
    cx = int(width * (0.28 if scene_index % 2 == 1 else 0.72))
    cy = int(height * 0.38)
    max_rad = int(height * 0.52)
    for step in range(28, 0, -1):
        ratio = step / 28.0
        rad = int(max_rad * ratio)
        alpha = int(14 * (1.0 - ratio) ** 1.35)
        draw.ellipse(
            [cx - rad, cy - rad, cx + rad, cy + rad],
            fill=(c_accent[0], c_accent[1], c_accent[2], alpha),
        )

    # Lưới đường mỏng tạo chiều sâu
    grid_step = max(60, width // 16)
    for gx in range(0, width, grid_step):
        draw.line([(gx, 0), (gx, height)], fill=(255, 255, 255, 10), width=1)
    for gy in range(0, height, grid_step):
        draw.line([(0, gy), (width, gy)], fill=(255, 255, 255, 10), width=1)

    # Đáy khung tối nhẹ giúp phụ đề nổi bật hơn
    vignette_h = int(height * 0.28)
    for dy in range(vignette_h):
        y = height - 1 - dy
        alpha = int(135 * math.pow(1.0 - dy / vignette_h, 1.4))
        draw.line([(0, y), (width, y)], fill=(0, 0, 0, alpha))

    # Thanh nhấn góc trái (giữ trong vùng an toàn tránh bị crop khi Ken Burns zoom)
    pad_x = int(width * 0.09)
    bar_y = int(height * 0.30)
    draw.rounded_rectangle(
        [pad_x, bar_y, pad_x + 96, bar_y + 8],
        radius=4,
        fill=(c_accent[0], c_accent[1], c_accent[2], 235),
    )

    font_bold_path = find_font(bold=True)
    font_reg_path = find_font(bold=False)

    def load_font(path: str | None, size: int):
        if path:
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                pass
        return ImageFont.load_default()

    f_badge = load_font(font_bold_path, max(20, int(height * 0.036)))
    f_title = load_font(font_bold_path, max(36, int(height * 0.080)))
    f_bg_num = load_font(font_bold_path, max(120, int(height * 0.34)))
    f_foot = load_font(font_reg_path, max(14, int(height * 0.024)))

    # Số thứ tự mờ tinh tế ở bên phải
    num_str = f"{scene_index:02d}"
    draw.text(
        (width - pad_x - int(height * 0.44), int(height * 0.16)),
        num_str,
        font=f_bg_num,
        fill=(255, 255, 255, 22),
    )

    draw.text(
        (pad_x, bar_y + 24),
        f"CẢNH {scene_index:02d}",
        font=f_badge,
        fill=(c_accent[0], c_accent[1], c_accent[2], 245),
    )

    wrapped = textwrap.wrap(heading, width=26)[:2]
    ty = bar_y + int(height * 0.095)
    for line in wrapped:
        draw.text((pad_x, ty), line, font=f_title, fill=(248, 250, 252, 245))
        ty += int(height * 0.105)

    # Nhãn nhỏ đặt góc trên-phải trong vùng an toàn để không đụng phụ đề hay bị zoom cắt
    draw.text(
        (width - pad_x - int(width * 0.18), int(height * 0.09)),
        "AI VIDEO STUDIO • 16:9",
        font=f_foot,
        fill=(255, 255, 255, 110),
    )

    img = Image.alpha_composite(base, overlay)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(output_path, format="JPEG", quality=92)
    return output_path


def download_pollinations_image(
    prompt: str,
    output_path: Path,
    width: int = 1280,
    height: int = 720,
    seed: int = 42,
    retries: int = 1,
) -> Path:
    """Tạo ảnh AI 16:9 miễn phí không cần API key qua Pollinations Free API Classic."""
    encoded = urllib.parse.quote(prompt)
    # Free API Classic giới hạn tối đa khung 768x768; lấy 768x432 (đúng tỉ lệ 16:9) rồi phóng nét lại
    req_w, req_h = 768, 432
    url = (
        f"https://image.pollinations.ai/prompt/{encoded}"
        f"?width={req_w}&height={req_h}&nologo=true&seed={seed}"
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    last_err: Exception | None = None

    for attempt in range(retries + 1):
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "Mozilla/5.0 (Android; Mobile) MeizuAIVideo/1.0"},
        )
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                data = resp.read()
            if len(data) < 4096:
                raise ValueError(f"Ảnh tải về quá nhỏ ({len(data)} bytes).")
            output_path.write_bytes(data)
            _normalize_image(output_path, width, height)
            return output_path
        except urllib.error.HTTPError as exc:
            last_err = exc
            # 402/401 là giới hạn theo IP (1 ảnh/45s) — dừng retry ngay để không tốn thời gian chờ
            if exc.code in (401, 402, 429):
                break
            if attempt < retries:
                time.sleep(2.0 * (attempt + 1))
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            if attempt < retries:
                time.sleep(2.0 * (attempt + 1))

    raise RuntimeError(f"Pollinations lỗi ({last_err})")


def download_pexels_media(
    keywords: str,
    out_stem: Path,
    api_key: str,
    width: int = 1280,
    height: int = 720,
    scene_index: int = 1,
) -> Tuple[Path, str]:
    """Tải video ngang (ưu tiên) hoặc ảnh ngang miễn phí từ Pexels API."""
    headers = {
        "Authorization": api_key,
        "User-Agent": "MeizuAIVideo/1.0",
    }
    q = urllib.parse.quote(keywords)

    # 1. Thử tìm video stock 16:9
    vid_url = f"https://api.pexels.com/videos/search?query={q}&orientation=landscape&per_page=5"
    try:
        req = urllib.request.Request(vid_url, headers=headers)
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        videos = data.get("videos") or []
        if videos:
            chosen = videos[(scene_index - 1) % len(videos)]
            files = [
                f for f in chosen.get("video_files", [])
                if f.get("file_type") == "video/mp4" and f.get("width", 0) >= 960
            ]
            files.sort(key=lambda f: abs(f.get("width", 0) - width))
            if files:
                dl_url = files[0]["link"]
                out_mp4 = out_stem.with_suffix(".mp4")
                req_dl = urllib.request.Request(dl_url, headers={"User-Agent": headers["User-Agent"]})
                with urllib.request.urlopen(req_dl, timeout=60) as r:
                    out_mp4.write_bytes(r.read())
                if out_mp4.stat().st_size > 20_000:
                    return out_mp4, "video"
    except Exception:  # noqa: BLE001
        pass

    # 2. Fallback sang ảnh ngang Pexels
    img_url = f"https://api.pexels.com/v1/search?query={q}&orientation=landscape&per_page=5"
    req = urllib.request.Request(img_url, headers=headers)
    with urllib.request.urlopen(req, timeout=25) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    photos = data.get("photos") or []
    if not photos:
        raise RuntimeError(f"Pexels không có kết quả cho '{keywords}'.")
    chosen = photos[(scene_index - 1) % len(photos)]
    dl_url = chosen["src"].get("large2x") or chosen["src"].get("large")
    out_jpg = out_stem.with_suffix(".jpg")
    req_dl = urllib.request.Request(dl_url, headers={"User-Agent": headers["User-Agent"]})
    with urllib.request.urlopen(req_dl, timeout=30) as r:
        out_jpg.write_bytes(r.read())
    _normalize_image(out_jpg, width, height)
    return out_jpg, "image"


def fetch_scene_visual(
    scene: dict,
    scene_index: int,
    work_dir: Path,
    mode: str = "auto",
    pexels_api_key: str = "",
    width: int = 1280,
    height: int = 720,
    log_fn=print,
) -> Tuple[Path, str]:
    """
    Lấy tài nguyên hình ảnh/video cho 1 cảnh.
    mode: 'auto' | 'pollinations' | 'pexels' | 'local'
    Trả về: (path, 'image' | 'video')
    """
    out_stem = work_dir / f"scene_{scene_index:02d}_media"
    out_jpg = out_stem.with_suffix(".jpg")

    if mode == "local":
        return generate_local_card(out_jpg, scene_index, scene["heading"], width, height), "image"

    if mode == "pexels" or (mode == "auto" and pexels_api_key):
        if pexels_api_key:
            try:
                return download_pexels_media(
                    scene.get("search_keywords", "cinematic abstract"),
                    out_stem,
                    pexels_api_key,
                    width=width,
                    height=height,
                    scene_index=scene_index,
                )
            except Exception as exc:  # noqa: BLE001
                log_fn(f"  [!] Pexels lỗi ({exc}), chuyển sang nguồn khác...")
        elif mode == "pexels":
            log_fn("  [!] Chưa có PEXELS_API_KEY, chuyển sang tạo ảnh AI miễn phí (Pollinations)...")

    if mode in ("auto", "pollinations", "pexels"):
        try:
            img_path = download_pollinations_image(
                scene["visual_prompt"],
                out_jpg,
                width=width,
                height=height,
                seed=100 + scene_index * 37,
            )
            return img_path, "image"
        except Exception as exc:  # noqa: BLE001
            log_fn(f"  [!] Pollinations lỗi ({exc}), dùng ảnh nền điện ảnh dự phòng.")

    return generate_local_card(out_jpg, scene_index, scene["heading"], width, height), "image"
