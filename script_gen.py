"""Tạo kịch bản video 16:9 bằng Gemini API (miễn phí), file văn bản/JSON, hoặc kịch bản demo."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List

GEMINI_FALLBACK_MODELS = [
    "gemini-2.5-flash",
    "gemini-2.0-flash",
    "gemini-1.5-flash",
]


def _slugify(text: str, max_len: int = 40) -> str:
    text = text.lower().strip()
    replacements = {
        "à": "a", "á": "a", "ạ": "a", "ả": "a", "ã": "a",
        "â": "a", "ầ": "a", "ấ": "a", "ậ": "a", "ẩ": "a", "ẫ": "a",
        "ă": "a", "ằ": "a", "ắ": "a", "ặ": "a", "ẳ": "a", "ẵ": "a",
        "è": "e", "é": "e", "ẹ": "e", "ẻ": "e", "ẽ": "e",
        "ê": "e", "ề": "e", "ế": "e", "ệ": "e", "ể": "e", "ễ": "e",
        "ì": "i", "í": "i", "ị": "i", "ỉ": "i", "ĩ": "i",
        "ò": "o", "ó": "o", "ọ": "o", "ỏ": "o", "õ": "o",
        "ô": "o", "ồ": "o", "ố": "o", "ộ": "o", "ổ": "o", "ỗ": "o",
        "ơ": "o", "ờ": "o", "ớ": "o", "ợ": "o", "ở": "o", "ỡ": "o",
        "ù": "u", "ú": "u", "ụ": "u", "ủ": "u", "ũ": "u",
        "ư": "u", "ừ": "u", "ứ": "u", "ự": "u", "ử": "u", "ữ": "u",
        "ỳ": "y", "ý": "y", "ỵ": "y", "ỷ": "y", "ỹ": "y",
        "đ": "d",
    }
    for src, dst in replacements.items():
        text = text.replace(src, dst)
    text = re.sub(r"[^a-z0-9]+", "_", text).strip("_")
    return (text[:max_len].strip("_")) or "video_ai"


def make_slug(title: str) -> str:
    return _slugify(title)


def _extract_json_block(raw_text: str) -> Dict[str, Any]:
    raw_text = raw_text.strip()
    if raw_text.startswith("```"):
        raw_text = re.sub(r"^```(?:json)?\s*", "", raw_text)
        raw_text = re.sub(r"\s*```$", "", raw_text)
    try:
        return json.loads(raw_text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", raw_text, flags=re.DOTALL)
        if not match:
            raise ValueError("Gemini không trả về JSON hợp lệ.")
        return json.loads(match.group(0))


def _normalize_script(data: Dict[str, Any], fallback_title: str = "Video AI 16:9") -> Dict[str, Any]:
    title = str(data.get("title") or fallback_title).strip()
    description = str(data.get("description") or "").strip()
    raw_scenes = data.get("scenes") or []
    scenes: List[Dict[str, str]] = []
    for idx, item in enumerate(raw_scenes, start=1):
        narration = str(item.get("narration") or "").strip()
        if not narration:
            continue
        visual_prompt = str(
            item.get("visual_prompt")
            or f"cinematic widescreen 16:9 illustration representing {title}, scene {idx}, high detail, soft dramatic lighting, no text"
        ).strip()
        keywords = str(item.get("search_keywords") or "technology abstract cinematic").strip()
        heading = str(item.get("heading") or f"Cảnh {idx}").strip()
        scenes.append(
            {
                "heading": heading,
                "narration": narration,
                "visual_prompt": visual_prompt,
                "search_keywords": keywords,
            }
        )
    if not scenes:
        raise ValueError("Kịch bản không có cảnh nào có lời thoại.")
    return {
        "title": title,
        "description": description,
        "scenes": scenes,
    }


def generate_with_gemini(
    topic: str,
    api_key: str,
    num_scenes: int = 6,
    preferred_model: str = "gemini-2.5-flash",
    style: str = "chia sẻ kiến thức hấp dẫn, dễ hiểu",
) -> Dict[str, Any]:
    """Gọi REST API miễn phí của Google Gemini để tạo kịch bản JSON cho video 16:9."""
    if not api_key:
        raise ValueError("Chưa cấu hình GEMINI_API_KEY trong file .env.")

    prompt = (
        f"Bạn là biên kịch YouTube chuyên nghiệp. Hãy viết kịch bản cho một video khung hình ngang 16:9 "
        f"về chủ đề: \"{topic}\".\n"
        f"Phong cách: {style}.\n"
        f"Số lượng cảnh: đúng {num_scenes} cảnh (cảnh 1 mở đầu thu hút, các cảnh giữa triển khai ý rõ ràng, cảnh cuối kết luận & kêu gọi hành động ngắn).\n"
        f"Yêu cầu:\n"
        f"- Mỗi cảnh có lời thoại tiếng Việt tự nhiên (narration), dài khoảng 25-45 từ, không dùng emoji, không ghi chú đạo diễn.\n"
        f"- Mỗi cảnh có heading ngắn tiếng Việt (tối đa 6 từ).\n"
        f"- Mỗi cảnh có visual_prompt bằng tiếng Anh mô tả hình ảnh điện ảnh 16:9 rõ nét, không chứa chữ/watermark.\n"
        f"- Mỗi cảnh có search_keywords bằng tiếng Anh (2-4 từ khóa ngắn để tìm video/ảnh stock trên Pexels).\n"
        f"Chỉ trả về đúng JSON theo cấu trúc:\n"
        "{\n"
        '  "title": "Tiêu đề hấp dẫn tiếng Việt",\n'
        '  "description": "Mô tả ngắn 2 câu cho YouTube",\n'
        '  "scenes": [\n'
        "    {\n"
        '      "heading": "Tiêu đề cảnh",\n'
        '      "narration": "Lời thoại tiếng Việt",\n'
        '      "visual_prompt": "English cinematic 16:9 prompt, no text",\n'
        '      "search_keywords": "short english keywords"\n'
        "    }\n"
        "  ]\n"
        "}"
    )

    payload = json.dumps(
        {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.7,
                "responseMimeType": "application/json",
            },
        }
    ).encode("utf-8")

    models_to_try = [preferred_model] + [m for m in GEMINI_FALLBACK_MODELS if m != preferred_model]
    last_err: Exception | None = None

    for model in models_to_try:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model}:generateContent?key={api_key}"
        )
        req = urllib.request.Request(
            url,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            text = body["candidates"][0]["content"]["parts"][0]["text"]
            parsed = _extract_json_block(text)
            return _normalize_script(parsed, fallback_title=topic)
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="ignore")
            last_err = RuntimeError(f"Gemini ({model}) HTTP {exc.code}: {err_body[:300]}")
            if exc.code in (404, 400):
                continue
            raise last_err from exc
        except Exception as exc:  # noqa: BLE001
            last_err = exc

    raise RuntimeError(f"Không gọi được Gemini API: {last_err}")


def parse_plain_script(text: str, title: str = "Video từ kịch bản") -> Dict[str, Any]:
    """Tách văn bản tiếng Việt thuần thành các cảnh (mỗi đoạn cách dòng trống là 1 cảnh)."""
    raw_blocks = [b.strip() for b in re.split(r"\n\s*\n+", text.strip()) if b.strip()]
    if len(raw_blocks) == 1:
        # Nếu người dùng dán liền 1 đoạn dài, tách theo dấu câu
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", raw_blocks[0]) if s.strip()]
        raw_blocks = []
        chunk: List[str] = []
        for s in sentences:
            chunk.append(s)
            if len(" ".join(chunk).split()) >= 22:
                raw_blocks.append(" ".join(chunk))
                chunk = []
        if chunk:
            raw_blocks.append(" ".join(chunk))

    scenes = []
    for idx, block in enumerate(raw_blocks, start=1):
        scenes.append(
            {
                "heading": f"Phần {idx}",
                "narration": re.sub(r"\s+", " ", block),
                "visual_prompt": (
                    "cinematic widescreen 16:9 digital illustration, clean modern composition, "
                    "soft atmospheric lighting, moody teal and gold color palette, ultra detailed, no text"
                ),
                "search_keywords": "cinematic landscape nature technology",
            }
        )
    return _normalize_script({"title": title, "scenes": scenes}, fallback_title=title)


def load_script_file(path: str) -> Dict[str, Any]:
    p = Path(path).expanduser()
    if not p.is_file():
        raise FileNotFoundError(f"Không tìm thấy file kịch bản: {p}")
    content = p.read_text(encoding="utf-8")
    if p.suffix.lower() == ".json":
        return _normalize_script(json.loads(content), fallback_title=p.stem)
    return parse_plain_script(content, title=p.stem.replace("_", " ").replace("-", " ").title())


def demo_script() -> Dict[str, Any]:
    """Kịch bản mẫu tiếng Việt 16:9 để chạy thử ngay không cần API key."""
    return {
        "title": "Quy trình sản xuất video AI tự động trên Meizu 21",
        "description": "Video demo được tạo tự động bằng Python, Edge TTS và FFmpeg với tỉ lệ khung hình 16:9.",
        "scenes": [
            {
                "heading": "Xin chào Meizu 21",
                "narration": (
                    "Bạn có tin rằng chỉ với một chiếc điện thoại Android, chúng ta có thể tự động hóa "
                    "gần như toàn bộ quy trình sản xuất video AI khung hình ngang 16 chia 9?"
                ),
                "visual_prompt": (
                    "sleek modern smartphone on dark minimalist desk glowing with subtle holographic timeline, "
                    "cinematic studio lighting, widescreen 16:9, ultra sharp, no text"
                ),
                "search_keywords": "modern smartphone desk dark",
            },
            {
                "heading": "Kịch bản & Giọng đọc",
                "narration": (
                    "Bước đầu tiên, hệ thống tự tạo kịch bản chia từng cảnh rõ ràng, sau đó chuyển lời thoại "
                    "thành giọng đọc tiếng Việt tự nhiên hoàn toàn miễn phí kèm mốc thời gian phụ đề."
                ),
                "visual_prompt": (
                    "glowing sound wave equalizer and flowing digital script particles in dark navy space, "
                    "amber and cyan accents, cinematic 16:9, photorealistic lighting, no text"
                ),
                "search_keywords": "audio wave studio microphone",
            },
            {
                "heading": "Hình ảnh & Hiệu ứng",
                "narration": (
                    "Tiếp theo, từng cảnh được gắn hình ảnh AI hoặc video stock sắc nét, kết hợp hiệu ứng "
                    "chuyển động máy quay mượt mà và phụ đề tiếng Việt gọn gàng dễ đọc."
                ),
                "visual_prompt": (
                    "futuristic cinema camera lens floating over glowing landscape layers, "
                    "depth of field, dramatic teal and gold color grading, widescreen 16:9, no text"
                ),
                "search_keywords": "cinema camera film editing",
            },
            {
                "heading": "Xuất video tự động",
                "narration": (
                    "Cuối cùng, FFmpeg ghép tất cả thành một file MP4 hoàn chỉnh và lưu thẳng vào thư viện ảnh. "
                    "Hãy bắt đầu sáng tạo video đầu tiên của bạn ngay hôm nay."
                ),
                "visual_prompt": (
                    "bright sunrise over misty mountain peaks viewed from above, inspiring epic mood, "
                    "golden hour cinematography, widescreen 16:9, ultra detailed, no text"
                ),
                "search_keywords": "sunrise mountain aerial landscape",
            },
        ],
    }
