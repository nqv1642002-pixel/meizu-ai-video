"""Tạo giọng đọc tiếng Việt miễn phí bằng Microsoft Edge TTS và lấy thời lượng/mốc phụ đề."""

from __future__ import annotations

import asyncio
import inspect
import subprocess
from pathlib import Path
from typing import Dict, List, Tuple


def get_audio_duration(audio_path: Path) -> float:
    """Đo chính xác thời lượng file âm thanh bằng ffprobe."""
    cmd = [
        "ffprobe",
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(audio_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return max(0.5, float(res.stdout.strip()))


def _generate_silent_audio(output_path: Path, duration: float) -> None:
    """Tạo file âm thanh im lặng dự phòng khi chạy thử offline không có mạng."""
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
        "-t", f"{duration:.3f}",
        "-c:a", "libmp3lame", "-q:a", "4",
        str(output_path),
    ]
    subprocess.run(cmd, check=True)


async def _edge_tts_stream(
    text: str,
    voice: str,
    output_path: Path,
    rate: str = "+0%",
    use_word_boundary: bool = True,
) -> List[Dict]:
    import edge_tts

    kwargs = {"text": text, "voice": voice, "rate": rate}
    if use_word_boundary:
        sig = inspect.signature(edge_tts.Communicate.__init__)
        if "boundary" in sig.parameters:
            kwargs["boundary"] = "WordBoundary"

    communicate = edge_tts.Communicate(**kwargs)
    timings: List[Dict] = []

    with open(output_path, "wb") as audio_file:
        async for chunk in communicate.stream():
            ctype = chunk.get("type")
            if ctype == "audio":
                audio_file.write(chunk["data"])
            elif ctype in ("WordBoundary", "SentenceBoundary"):
                offset_sec = float(chunk.get("offset", 0)) / 10_000_000.0
                dur_sec = float(chunk.get("duration", 0)) / 10_000_000.0
                token = str(chunk.get("text", "")).strip()
                if token:
                    timings.append(
                        {
                            "type": ctype,
                            "text": token,
                            "start": offset_sec,
                            "end": offset_sec + dur_sec,
                        }
                    )
    return timings


def synthesize_scene_audio(
    text: str,
    output_path: Path,
    voice: str = "vi-VN-HoaiMyNeural",
    rate: str = "+0%",
    allow_offline_fallback: bool = False,
) -> Tuple[float, List[Dict], bool]:
    """
    Tạo giọng đọc MP3 cho một cảnh.
    Trả về: (duration_seconds, timings_list, used_fallback)
    """
    import time

    output_path.parent.mkdir(parents=True, exist_ok=True)
    last_err: Exception | None = None
    backoffs = [0.0, 1.5, 3.0, 5.0]

    for attempt, delay in enumerate(backoffs):
        if delay > 0:
            time.sleep(delay)
        use_wb = attempt < 2
        try:
            timings = asyncio.run(
                _edge_tts_stream(text, voice, output_path, rate=rate, use_word_boundary=use_wb)
            )
            if output_path.is_file() and output_path.stat().st_size > 200:
                duration = get_audio_duration(output_path)
                return duration, timings, False
        except Exception as exc:  # noqa: BLE001
            last_err = exc

    if allow_offline_fallback:
        words = max(1, len(text.split()))
        est_duration = max(3.5, round(words / 2.7, 2))
        _generate_silent_audio(output_path, est_duration)
        print(f"  [chi tiết lỗi TTS]: {last_err}")
        return est_duration, [], True

    raise RuntimeError(
        f"Không thể tạo giọng đọc bằng Edge TTS (kiểm tra kết nối mạng): {last_err}"
    )
