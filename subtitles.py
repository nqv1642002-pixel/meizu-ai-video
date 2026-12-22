"""Tạo phụ đề SRT và ASS tiếng Việt đẹp, dễ đọc cho khung hình 16:9."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Tuple

from config import find_font_family


def _format_srt_time(seconds: float) -> str:
    ms = int(round(max(0.0, seconds) * 1000))
    hrs, ms = divmod(ms, 3_600_000)
    mins, ms = divmod(ms, 60_000)
    secs, ms = divmod(ms, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def _format_ass_time(seconds: float) -> str:
    cs = int(round(max(0.0, seconds) * 100))
    hrs, cs = divmod(cs, 360_000)
    mins, cs = divmod(cs, 6_000)
    secs, cs = divmod(cs, 100)
    return f"{hrs}:{mins:02d}:{secs:02d}.{cs:02d}"


def _escape_ass(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace("{", "\\{")
        .replace("}", "\\}")
        .replace("\n", "\\N")
    )


def _split_into_caption_chunks(text: str, max_words: int = 14, max_chars: int = 72) -> List[str]:
    """Chia lời thoại dài thành các câu phụ đề ngắn, ưu tiên ngắt ở dấu câu tự nhiên."""
    import re

    clauses = [c.strip() for c in re.split(r"(?<=[.!?;:,])\s+", text.strip()) if c.strip()]
    chunks: List[str] = []
    cur: List[str] = []

    for clause in clauses:
        words = clause.split()
        # Nếu cả cụm ghép vào câu hiện tại vẫn gọn thì giữ chung
        candidate = " ".join(cur + words)
        if cur and len(cur) + len(words) <= max_words and len(candidate) <= max_chars:
            cur.extend(words)
            if clause[-1] in ".!?;:":
                chunks.append(" ".join(cur))
                cur = []
            continue

        if cur:
            chunks.append(" ".join(cur))
            cur = []

        if len(words) <= max_words and len(clause) <= max_chars:
            chunks.append(clause)
        else:
            buf: List[str] = []
            for w in words:
                cand = " ".join(buf + [w])
                if buf and (len(buf) >= max_words or len(cand) > max_chars):
                    chunks.append(" ".join(buf))
                    buf = [w]
                else:
                    buf.append(w)
            if buf:
                cur = buf

    if cur:
        chunks.append(" ".join(cur))
    return chunks


def _wrap_two_lines(text: str, max_line_chars: int = 44) -> str:
    if len(text) <= max_line_chars:
        return text
    words = text.split()
    mid = len(words) // 2
    best_idx = mid
    best_diff = 10_000
    for i in range(1, len(words)):
        left = len(" ".join(words[:i]))
        right = len(" ".join(words[i:]))
        diff = abs(left - right)
        if diff < best_diff:
            best_diff = diff
            best_idx = i
    return " ".join(words[:best_idx]) + "\n" + " ".join(words[best_idx:])


def build_subtitle_events(
    scene_items: List[Dict],
) -> List[Tuple[float, float, str]]:
    """
    Tính danh sách (start, end, text) toàn bộ video từ thông tin từng cảnh:
    scene_item: {narration, duration, timings}
    """
    events: List[Tuple[float, float, str]] = []
    cursor = 0.0

    for item in scene_items:
        narration = item["narration"].strip()
        duration = float(item["duration"])
        timings = item.get("timings") or []
        word_events = [t for t in timings if t.get("type") == "WordBoundary"]

        if word_events and len(word_events) >= 3:
            group: List[Dict] = []
            for ev in word_events:
                group.append(ev)
                joined = " ".join(g["text"] for g in group)
                ends_punct = ev["text"] and ev["text"][-1] in ".!?;:,"
                if len(group) >= 13 or len(joined) >= 68 or (ends_punct and len(group) >= 5):
                    s = cursor + group[0]["start"]
                    e = cursor + max(group[-1]["end"], group[0]["start"] + 0.5)
                    events.append((s, min(cursor + duration, e), joined))
                    group = []
            if group:
                joined = " ".join(g["text"] for g in group)
                s = cursor + group[0]["start"]
                e = cursor + max(group[-1]["end"], group[0]["start"] + 0.5)
                events.append((s, min(cursor + duration, e), joined))
        else:
            chunks = _split_into_caption_chunks(narration)
            if chunks:
                total_chars = sum(max(1, len(c)) for c in chunks)
                local_pos = 0.0
                for c in chunks:
                    seg_dur = duration * (max(1, len(c)) / total_chars)
                    events.append((cursor + local_pos, cursor + local_pos + seg_dur, c))
                    local_pos += seg_dur

        cursor += duration

    # Chống chồng lấn thời gian giữa 2 dòng liên tiếp
    cleaned: List[Tuple[float, float, str]] = []
    for i, (s, e, txt) in enumerate(events):
        if i + 1 < len(events):
            next_s = events[i + 1][0]
            if e > next_s:
                e = max(s + 0.15, next_s - 0.02)
        if e > s and txt.strip():
            cleaned.append((s, e, txt.strip()))
    return cleaned


def write_srt(events: List[Tuple[float, float, str]], output_path: Path) -> Path:
    lines: List[str] = []
    for idx, (s, e, txt) in enumerate(events, start=1):
        lines.append(str(idx))
        lines.append(f"{_format_srt_time(s)} --> {_format_srt_time(e)}")
        lines.append(_wrap_two_lines(txt))
        lines.append("")
    output_path.write_text("\n".join(lines), encoding="utf-8")
    return output_path


def write_ass(
    events: List[Tuple[float, float, str]],
    output_path: Path,
    width: int = 1280,
    height: int = 720,
) -> Path:
    font_name = find_font_family()
    font_size = max(24, int(height * 0.048))
    margin_v = max(32, int(height * 0.068))
    margin_h = max(60, int(width * 0.08))

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font_name},{font_size},&H00FFFFFF,&H0000FFFF,&H800A0F1A,&H800A0F1A,-1,0,0,0,100,100,0,0,3,8,0,2,{margin_h},{margin_h},{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    body_lines = []
    for s, e, txt in events:
        wrapped = _wrap_two_lines(txt, max_line_chars=52)
        body_lines.append(
            f"Dialogue: 0,{_format_ass_time(s)},{_format_ass_time(e)},Default,,0,0,0,,{_escape_ass(wrapped)}"
        )

    output_path.write_text(header + "\n".join(body_lines) + "\n", encoding="utf-8")
    return output_path
