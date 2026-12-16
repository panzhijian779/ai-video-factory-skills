"""Generate timestamped visual QA contact sheets (16:9 / 9:16) and WAV audio slices."""

import argparse
import json
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONT_BOLD = r"C:\Windows\Fonts\msyhbd.ttc"


def get_duration(video_path: Path) -> float:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=nw=1:nk=1",
            str(video_path),
        ],
        text=True,
        encoding="utf-8",
    ).strip()
    return float(out)


def parse_times(times_str: str | None, dur: float, default_count: int) -> list[float]:
    if times_str:
        return [float(x.strip()) for x in times_str.split(",") if x.strip()]
    if default_count <= 1:
        return [round(dur * 0.5, 2)]
    step = (dur - 0.8) / (default_count - 1) if dur > 1.0 else dur / default_count
    return [round(min(dur - 0.1, max(0.2, 0.4 + i * step)), 2) for i in range(default_count)]


def build_contact_sheet(video_path: Path, times: list[float], out_path: Path, cols: int, thumb_w: int) -> None:
    tmp_dir = Path(tempfile.mkdtemp(prefix="qa_sheet_"))
    try:
        font = ImageFont.truetype(FONT_BOLD, 24) if Path(FONT_BOLD).exists() else ImageFont.load_default()
        thumbs: list[Image.Image] = []
        for idx, t in enumerate(times):
            frame_jpg = tmp_dir / f"f_{idx:02d}.jpg"
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-v",
                    "error",
                    "-ss",
                    f"{t:.3f}",
                    "-i",
                    str(video_path),
                    "-frames:v",
                    "1",
                    str(frame_jpg),
                ],
                check=True,
            )
            im = Image.open(frame_jpg).convert("RGB")
            th = int(im.height * (thumb_w / im.width))
            im = im.resize((thumb_w, th), Image.Resampling.LANCZOS)
            draw = ImageDraw.Draw(im)
            label = f"#{idx + 1}  t={t:.2f}s"
            bbox = draw.textbbox((0, 0), label, font=font)
            tw, th_txt = bbox[2] - bbox[0], bbox[3] - bbox[1]
            draw.rounded_rectangle((12, 12, 28 + tw, 24 + th_txt), radius=8, fill=(10, 10, 14))
            draw.text((20, 15), label, font=font, fill=(255, 235, 160))
            thumbs.append(im)

        rows = math.ceil(len(thumbs) / cols)
        cell_w, cell_h = thumbs[0].width, thumbs[0].height
        pad = 12
        sheet = Image.new("RGB", (cols * cell_w + (cols + 1) * pad, rows * cell_h + (rows + 1) * pad), (18, 18, 22))
        for idx, im in enumerate(thumbs):
            r, c = divmod(idx, cols)
            sheet.paste(im, (pad + c * (cell_w + pad), pad + r * (cell_h + pad)))
        out_path.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(str(out_path), quality=92)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def extract_audio_slices(video_path: Path, slices_spec: str, out_dir: Path) -> list[str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    saved = []
    for idx, part in enumerate(slices_spec.split(","), start=1):
        part = part.strip()
        if ":" not in part:
            continue
        st_s, et_s = part.split(":", 1)
        out_wav = out_dir / f"qa_audio_part{idx}.wav"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-ss",
                st_s.strip(),
                "-to",
                et_s.strip(),
                "-i",
                str(video_path),
                "-vn",
                "-acodec",
                "pcm_s16le",
                "-ar",
                "44100",
                "-ac",
                "2",
                str(out_wav),
            ],
            check=True,
        )
        saved.append(str(out_wav))
    return saved


def main() -> int:
    parser = argparse.ArgumentParser(description="Create QA contact sheets and audio verification slices.")
    parser.add_argument("--video16", required=True, help="16:9 final video path")
    parser.add_argument("--times16", help="Comma-separated timestamps in seconds (default: 8 evenly spaced frames)")
    parser.add_argument("--out16", required=True, help="Output JPG path for 16:9 contact sheet")
    parser.add_argument("--cols16", type=int, default=2, help="Grid columns for 16:9 sheet")
    parser.add_argument("--video9", help="Optional 9:16 vertical video path")
    parser.add_argument("--times9", help="Comma-separated timestamps for 9:16 (default: 3 frames)")
    parser.add_argument("--out9", help="Optional output JPG path for 9:16 contact sheet")
    parser.add_argument("--audio-slices", help="Optional comma-separated start:end slices, e.g. 35:51,61.5:71.3")
    parser.add_argument("--audio-dir", help="Output directory for WAV audio slices")
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    v16 = Path(args.video16)
    d16 = get_duration(v16)
    t16 = parse_times(args.times16, d16, 8)
    build_contact_sheet(v16, t16, Path(args.out16), args.cols16, thumb_w=640)

    out9_path = None
    if args.video9 and args.out9:
        v9 = Path(args.video9)
        d9 = get_duration(v9)
        t9 = parse_times(args.times9, d9, 3)
        build_contact_sheet(v9, t9, Path(args.out9), cols=3, thumb_w=360)
        out9_path = args.out9

    wavs = []
    if args.audio_slices and args.audio_dir:
        wavs = extract_audio_slices(v16, args.audio_slices, Path(args.audio_dir))

    print(
        json.dumps(
            {"ok": True, "sheet_16x9": args.out16, "sheet_9x16": out9_path, "audio_slices": wavs},
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
