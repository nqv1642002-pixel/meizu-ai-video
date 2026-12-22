"""Ghép video 16:9 bằng FFmpeg trực tiếp (nhẹ, nhanh trên Snapdragon 8 Gen 3 / Termux)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Dict, List


def _run_ffmpeg(cmd: List[str], cwd: Path | None = None) -> None:
    res = subprocess.run(cmd, cwd=str(cwd) if cwd else None, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg lỗi:\n{res.stderr[-1000:]}")


def render_image_scene(
    image_path: Path,
    audio_path: Path,
    output_mp4: Path,
    duration: float,
    scene_index: int,
    width: int = 1280,
    height: int = 720,
    fps: int = 30,
) -> Path:
    """Dựng 1 cảnh từ ảnh tĩnh kèm hiệu ứng Ken Burns (zoom mượt) khớp đúng thời lượng audio."""
    frames = max(15, int(round(duration * fps)))
    # Luân phiên zoom-in / zoom-out nhẹ để video sống động
    if scene_index % 2 == 1:
        z_expr = f"min(zoom+0.0009,1.12)"
        x_expr = "iw/2-(iw/zoom/2)"
        y_expr = "ih/2-(ih/zoom/2)"
    else:
        z_expr = f"if(eq(on,1),1.12,max(1.0,zoom-0.0009))"
        x_expr = "iw/2-(iw/zoom/2)"
        y_expr = "ih/2-(ih/zoom/2)"

    fade_out_start = max(0.1, duration - 0.35)
    # Phóng nhẹ trước zoompan giúp chuyển động mượt, ít răng cưa
    pre_w = width * 2
    pre_h = height * 2

    vf = (
        f"scale={pre_w}:{pre_h}:force_original_aspect_ratio=increase,"
        f"crop={pre_w}:{pre_h},"
        f"zoompan=z='{z_expr}':x='{x_expr}':y='{y_expr}':d={frames}:s={width}x{height}:fps={fps},"
        f"fade=t=in:st=0:d=0.30,fade=t=out:st={fade_out_start:.3f}:d=0.35,"
        f"format=yuv420p"
    )
    af = f"afade=t=in:st=0:d=0.10,afade=t=out:st={max(0.05, duration - 0.15):.3f}:d=0.15"

    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(image_path),
        "-i", str(audio_path),
        "-vf", vf,
        "-af", af,
        "-t", f"{duration:.3f}",
        "-r", str(fps),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
        "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2",
        "-shortest",
        str(output_mp4),
    ]
    _run_ffmpeg(cmd)
    return output_mp4


def render_video_scene(
    video_path: Path,
    audio_path: Path,
    output_mp4: Path,
    duration: float,
    width: int = 1280,
    height: int = 720,
    fps: int = 30,
) -> Path:
    """Dựng 1 cảnh từ video stock (tự lặp nếu ngắn hơn audio, crop đúng 16:9)."""
    fade_out_start = max(0.1, duration - 0.35)
    vf = (
        f"scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},fps={fps},"
        f"fade=t=in:st=0:d=0.30,fade=t=out:st={fade_out_start:.3f}:d=0.35,"
        f"format=yuv420p"
    )
    af = f"afade=t=in:st=0:d=0.10,afade=t=out:st={max(0.05, duration - 0.15):.3f}:d=0.15"

    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-stream_loop", "-1", "-i", str(video_path),
        "-i", str(audio_path),
        "-map", "0:v:0", "-map", "1:a:0",
        "-vf", vf,
        "-af", af,
        "-t", f"{duration:.3f}",
        "-r", str(fps),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
        "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2",
        str(output_mp4),
    ]
    _run_ffmpeg(cmd)
    return output_mp4


def assemble_final_video(
    scene_segments: List[Path],
    total_duration: float,
    output_mp4: Path,
    work_dir: Path,
    ass_path: Path | None = None,
    bgm_path: Path | None = None,
    bgm_volume: float = 0.12,
) -> Path:
    """Nối các cảnh, gắn phụ đề ASS và trộn nhạc nền tùy chọn thành MP4 16:9 hoàn chỉnh."""
    concat_file = work_dir / "concat.txt"
    concat_lines = [f"file '{seg.resolve().as_posix()}'" for seg in scene_segments]
    concat_file.write_text("\n".join(concat_lines) + "\n", encoding="utf-8")

    merged_mp4 = work_dir / "merged_raw.mp4"
    _run_ffmpeg(
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "concat", "-safe", "0", "-i", str(concat_file),
            "-c", "copy",
            str(merged_mp4),
        ]
    )

    has_subs = ass_path is not None and ass_path.is_file()
    has_bgm = bgm_path is not None and bgm_path.is_file()

    if not has_subs and not has_bgm:
        shutil.copy2(merged_mp4, output_mp4)
        return output_mp4

    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(merged_mp4.name)]
    if has_bgm and bgm_path is not None:
        cmd += ["-stream_loop", "-1", "-i", str(bgm_path.resolve())]

    if has_subs and ass_path is not None:
        # Chạy trong work_dir và dùng tên file tương đối để tránh lỗi escape đường dẫn
        cmd += ["-vf", f"ass={ass_path.name}"]

    if has_bgm:
        fade_st = max(0.5, total_duration - 2.0)
        filter_a = (
            f"[1:a]volume={bgm_volume:.3f},"
            f"afade=t=in:st=0:d=1.0,afade=t=out:st={fade_st:.3f}:d=2.0[bgm];"
            f"[0:a][bgm]amix=inputs=2:duration=first:dropout_transition=2[aout]"
        )
        cmd += ["-filter_complex", filter_a, "-map", "0:v:0", "-map", "[aout]"]
    else:
        cmd += ["-c:a", "copy"]

    if has_subs:
        cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p"]
    else:
        cmd += ["-c:v", "copy"]

    if has_bgm:
        cmd += ["-c:a", "aac", "-b:a", "128k"]

    cmd += [
        "-t", f"{total_duration:.3f}",
        "-movflags", "+faststart",
        str(output_mp4.resolve()),
    ]
    _run_ffmpeg(cmd, cwd=work_dir)
    return output_mp4


def copy_to_android_gallery(video_path: Path, gallery_dir: Path | None) -> Path | None:
    """Sao chép video vào ~/storage/movies/AI_Videos và làm mới thư viện ảnh Android."""
    if gallery_dir is None:
        return None
    dest = gallery_dir / video_path.name
    shutil.copy2(video_path, dest)
    if shutil.which("termux-media-scan"):
        subprocess.run(["termux-media-scan", str(dest)], capture_output=True)
    return dest
