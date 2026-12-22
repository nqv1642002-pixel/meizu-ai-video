#!/usr/bin/env python3
"""
Meizu 21 AI Video Studio (16:9 - Ưu tiên miễn phí)
Quy trình tự động: Kịch bản -> Giọng đọc Việt -> Ảnh/Video 16:9 -> Phụ đề -> Xuất MP4.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, Optional

from config import (
    BGM_DIR,
    VOICES,
    WORK_DIR,
    check_ffmpeg,
    get_gallery_dir,
    get_output_dir,
    get_settings,
)
from render import assemble_final_video, copy_to_android_gallery, render_image_scene, render_video_scene
from script_gen import demo_script, generate_with_gemini, load_script_file, make_slug
from subtitles import build_subtitle_events, write_ass, write_srt
from tts import synthesize_scene_audio
from visuals import fetch_scene_visual


def run_pipeline(
    *,
    topic: Optional[str] = None,
    script_path: Optional[str] = None,
    script_data: Optional[Dict] = None,
    demo: bool = False,
    voice_key: str = "hoaimy",
    rate: str = "+0%",
    visuals_mode: str = "auto",
    num_scenes: int = 5,
    hd: bool = False,
    no_subs: bool = False,
    bgm_path: Optional[str] = None,
    bgm_volume: Optional[float] = None,
    out_dir: Optional[str] = None,
    keep_work: bool = False,
    allow_offline_fallback: bool = False,
    log_fn: Callable[[str], None] = print,
) -> Dict:
    """Chạy toàn bộ quy trình sản xuất video AI 16:9 và trả về thông tin file đầu ra."""
    has_ffmpeg, has_ffprobe = check_ffmpeg()
    if not has_ffmpeg or not has_ffprobe:
        raise RuntimeError(
            "Chưa cài đặt FFmpeg/FFprobe. Trên Termux hãy chạy: bash setup_termux.sh (hoặc pkg install ffmpeg)."
        )

    settings = get_settings()
    voice_id = VOICES.get(voice_key, VOICES["hoaimy"])[0]
    width, height = (1920, 1080) if hd else (1280, 720)
    final_bgm_vol = settings["bgm_volume"] if bgm_volume is None else float(bgm_volume)

    # Bước 1: Chuẩn bị kịch bản
    log_fn("[1/5] Đang chuẩn bị kịch bản...")
    if script_data is not None:
        script = script_data
    elif demo:
        script = demo_script()
    elif script_path:
        script = load_script_file(script_path)
    elif topic:
        if not settings["gemini_api_key"]:
            raise RuntimeError(
                "Chưa có GEMINI_API_KEY trong file .env.\n"
                "Lấy key miễn phí tại https://aistudio.google.com/apikey rồi dán vào .env,\n"
                "hoặc dùng --script <file.txt> / --demo để chạy không cần API key."
            )
        log_fn(f"  -> Đang gọi Gemini AI viết kịch bản {num_scenes} cảnh cho chủ đề: {topic}")
        script = generate_with_gemini(
            topic=topic,
            api_key=settings["gemini_api_key"],
            num_scenes=num_scenes,
            preferred_model=settings["gemini_model"],
        )
    else:
        raise ValueError("Cần truyền --topic, --script hoặc --demo.")

    title = script["title"]
    scenes = script["scenes"]
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    slug = make_slug(title)
    job_name = f"{stamp}_{slug}"
    job_work = WORK_DIR / job_name
    job_work.mkdir(parents=True, exist_ok=True)
    output_dir = get_output_dir(out_dir)

    # Lưu lại kịch bản JSON để người dùng xem lại/tái sử dụng
    script_out = output_dir / f"{job_name}.script.json"
    script_out.write_text(json.dumps(script, ensure_ascii=False, indent=2), encoding="utf-8")
    log_fn(f"  -> Tiêu đề: {title} ({len(scenes)} cảnh)")

    # Tự động tìm nhạc nền trong assets/bgm/ nếu người dùng không chỉ định
    resolved_bgm: Optional[Path] = None
    if bgm_path:
        p = Path(bgm_path).expanduser()
        if p.is_file():
            resolved_bgm = p
        else:
            log_fn(f"  [!] Không tìm thấy nhạc nền: {p}, bỏ qua nhạc nền.")
    elif BGM_DIR.is_dir():
        candidates = sorted(
            [p for p in BGM_DIR.iterdir() if p.suffix.lower() in (".mp3", ".m4a", ".wav", ".ogg")]
        )
        if candidates:
            resolved_bgm = candidates[0]
            log_fn(f"  -> Tự dùng nhạc nền: {resolved_bgm.name}")

    # Bước 2 & 3: Giọng đọc TTS + Hình ảnh/Video 16:9 cho từng cảnh
    t0 = time.time()
    scene_records = []
    scene_segments = []
    used_silent_fallback = False

    for idx, scene in enumerate(scenes, start=1):
        if idx > 1:
            time.sleep(0.8)
        log_fn(f"[2/5] Cảnh {idx}/{len(scenes)} — {scene['heading']}")
        audio_path = job_work / f"scene_{idx:02d}.mp3"
        duration, timings, is_fb = synthesize_scene_audio(
            scene["narration"],
            audio_path,
            voice=voice_id,
            rate=rate,
            allow_offline_fallback=allow_offline_fallback or demo,
        )
        if is_fb:
            used_silent_fallback = True
            log_fn(f"  [!] Không kết nối được Edge TTS, dùng âm thanh im lặng ({duration:.1f}s) để test.")
        else:
            log_fn(f"  -> Giọng đọc: {duration:.2f}s ({voice_id})")

        media_path, media_type = fetch_scene_visual(
            scene=scene,
            scene_index=idx,
            work_dir=job_work,
            mode=visuals_mode,
            pexels_api_key=settings["pexels_api_key"],
            width=width,
            height=height,
            log_fn=log_fn,
        )
        log_fn(f"  -> Tài nguyên ({media_type}): {media_path.name}")

        # Bước 3: Dựng từng cảnh MP4
        seg_mp4 = job_work / f"seg_{idx:02d}.mp4"
        if media_type == "video":
            render_video_scene(media_path, audio_path, seg_mp4, duration, width=width, height=height)
        else:
            render_image_scene(media_path, audio_path, seg_mp4, duration, scene_index=idx, width=width, height=height)

        scene_segments.append(seg_mp4)
        scene_records.append(
            {
                "narration": scene["narration"],
                "duration": duration,
                "timings": timings,
            }
        )

    total_duration = sum(r["duration"] for r in scene_records)

    # Bước 4: Phụ đề SRT & ASS
    srt_out = output_dir / f"{job_name}.srt"
    ass_path: Optional[Path] = None
    log_fn("[4/5] Đang tạo phụ đề tiếng Việt...")
    events = build_subtitle_events(scene_records)
    write_srt(events, srt_out)
    if not no_subs:
        ass_path = write_ass(events, job_work / "subs.ass", width=width, height=height)
    log_fn(f"  -> Đã xuất {len(events)} dòng phụ đề ({srt_out.name})")

    # Bước 5: Ghép & xuất file MP4 16:9 hoàn chỉnh
    output_mp4 = output_dir / f"{job_name}.mp4"
    log_fn(f"[5/5] Đang xuất video {width}x{height} ({total_duration:.1f}s)...")
    assemble_final_video(
        scene_segments=scene_segments,
        total_duration=total_duration,
        output_mp4=output_mp4,
        work_dir=job_work,
        ass_path=ass_path,
        bgm_path=resolved_bgm,
        bgm_volume=final_bgm_vol,
    )

    gallery_copy = copy_to_android_gallery(output_mp4, get_gallery_dir())
    if not keep_work:
        shutil.rmtree(job_work, ignore_errors=True)

    elapsed = time.time() - t0
    size_mb = output_mp4.stat().st_size / (1024 * 1024)
    log_fn(f"\nHOÀN TẤT sau {elapsed:.1f}s!")
    log_fn(f"  Video:   {output_mp4} ({size_mb:.2f} MB)")
    log_fn(f"  Phụ đề:  {srt_out}")
    log_fn(f"  Kịch bản:{script_out}")
    if gallery_copy:
        log_fn(f"  Gallery: {gallery_copy}")
    if used_silent_fallback:
        log_fn("  [Lưu ý] Chế độ thử offline đã dùng audio im lặng; khi có mạng Edge TTS sẽ tự đọc tiếng Việt.")

    return {
        "title": title,
        "video": str(output_mp4),
        "srt": str(srt_out),
        "script": str(script_out),
        "gallery": str(gallery_copy) if gallery_copy else None,
        "duration": round(total_duration, 2),
        "size_mb": round(size_mb, 2),
        "resolution": f"{width}x{height}",
        "used_silent_fallback": used_silent_fallback,
    }


def interactive_menu() -> int:
    settings = get_settings()
    print("\n" + "=" * 52)
    print("   MEIZU 21 AI VIDEO STUDIO (16:9 - MIỄN PHÍ)")
    print("=" * 52)
    print("1. Tạo video từ CHỦ ĐỀ (Gemini AI miễn phí)")
    print("2. Tạo video từ FILE kịch bản (.txt / .json)")
    print("3. Chạy thử DEMO ngay (không cần API key)")
    print("4. Mở giao diện WEB trên trình duyệt điện thoại")
    print("0. Thoát")
    choice = input("\nChọn chức năng [1]: ").strip() or "1"

    if choice == "0":
        return 0
    if choice == "4":
        import webui
        webui.start_server()
        return 0

    print("\nChọn giọng đọc tiếng Việt:")
    print("  1. Nữ — Hoài My (mặc định)")
    print("  2. Nam — Nam Minh")
    v_pick = input("Chọn [1]: ").strip() or "1"
    voice_key = "namminh" if v_pick == "2" else "hoaimy"

    print("\nChọn nguồn hình ảnh 16:9:")
    print("  1. Tự động (Pexels nếu có key -> Ảnh AI Pollinations -> Nền điện ảnh)")
    print("  2. Ảnh AI miễn phí (Pollinations.ai)")
    print("  3. Video/ảnh stock miễn phí (Pexels API)")
    print("  4. Nền điện ảnh offline (siêu nhanh, không cần mạng)")
    m_pick = input("Chọn [1]: ").strip() or "1"
    visuals_map = {"1": "auto", "2": "pollinations", "3": "pexels", "4": "local"}
    visuals_mode = visuals_map.get(m_pick, settings["default_visuals"])

    hd_pick = input("\nĐộ phân giải: 1 = 720p nhanh (mặc định), 2 = 1080p Full HD [1]: ").strip() or "1"
    hd = hd_pick == "2"

    if choice == "1":
        topic = input("\nNhập chủ đề video: ").strip()
        if not topic:
            print("Bạn chưa nhập chủ đề.")
            return 1
        sc = input("Số cảnh (3-10) [5]: ").strip() or "5"
        run_pipeline(
            topic=topic,
            voice_key=voice_key,
            visuals_mode=visuals_mode,
            num_scenes=max(2, min(15, int(sc))),
            hd=hd,
        )
    elif choice == "2":
        path = input("\nĐường dẫn file kịch bản (.txt/.json) [sample_script.txt]: ").strip() or "sample_script.txt"
        run_pipeline(
            script_path=path,
            voice_key=voice_key,
            visuals_mode=visuals_mode,
            hd=hd,
        )
    elif choice == "3":
        run_pipeline(
            demo=True,
            voice_key=voice_key,
            visuals_mode=visuals_mode,
            hd=hd,
            allow_offline_fallback=True,
        )
    else:
        print("Lựa chọn không hợp lệ.")
        return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Quy trình sản xuất video AI 16:9 tự động trên Android (Termux / Meizu 21)."
    )
    src = parser.add_mutually_exclusive_group()
    src.add_argument("--topic", help="Chủ đề để Gemini AI viết kịch bản tự động.")
    src.add_argument("--script", help="Đường dẫn file kịch bản .txt hoặc .json.")
    src.add_argument("--demo", action="store_true", help="Chạy thử kịch bản mẫu có sẵn.")

    parser.add_argument("--voice", choices=list(VOICES.keys()), default="hoaimy", help="Giọng đọc tiếng Việt.")
    parser.add_argument("--rate", default="+0%", help="Tốc độ đọc (vd: +10%%, -5%%).")
    parser.add_argument(
        "--visuals",
        choices=["auto", "pollinations", "pexels", "local"],
        default="auto",
        help="Nguồn hình ảnh/video 16:9.",
    )
    parser.add_argument("--scenes", type=int, default=5, help="Số cảnh khi dùng Gemini tạo kịch bản.")
    parser.add_argument("--hd", action="store_true", help="Xuất Full HD 1920x1080 (mặc định 1280x720 nhanh hơn).")
    parser.add_argument("--bgm", help="Đường dẫn file nhạc nền (.mp3/.m4a/.wav).")
    parser.add_argument("--bgm-volume", type=float, default=None, help="Âm lượng nhạc nền (mặc định 0.12).")
    parser.add_argument("--no-subs", action="store_true", help="Không ghi cứng phụ đề vào video.")
    parser.add_argument("--out", help="Thư mục lưu file đầu ra.")
    parser.add_argument("--keep-work", action="store_true", help="Giữ lại thư mục file tạm.")
    parser.add_argument(
        "--allow-offline-fallback",
        action="store_true",
        help="Dùng audio im lặng nếu Edge TTS không kết nối được mạng.",
    )
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    if not (args.topic or args.script or args.demo):
        return interactive_menu()

    run_pipeline(
        topic=args.topic,
        script_path=args.script,
        demo=args.demo,
        voice_key=args.voice,
        rate=args.rate,
        visuals_mode=args.visuals,
        num_scenes=args.scenes,
        hd=args.hd,
        no_subs=args.no_subs,
        bgm_path=args.bgm,
        bgm_volume=args.bgm_volume,
        out_dir=args.out,
        keep_work=args.keep_work,
        allow_offline_fallback=args.allow_offline_fallback,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
