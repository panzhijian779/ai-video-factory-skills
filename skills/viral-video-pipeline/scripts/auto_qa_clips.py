"""Automated local first-pass QA: Whisper verbatim match, silence-gap BGM scan, and X=60% guide contact sheets."""

from __future__ import annotations

import argparse
import contextlib
import difflib
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from faster_whisper import WhisperModel

FACTORY_SCRIPTS_DIR = Path.home() / ".agents" / "skills" / "video-factory-master" / "scripts"
try:
    sys.path.insert(0, str(FACTORY_SCRIPTS_DIR))
    from factory_guards import acquire_gpu_lock  # type: ignore
except Exception:
    @contextlib.contextmanager
    def acquire_gpu_lock(owner: str, timeout_sec: int = 1800, stale_sec: int = 2700):
        yield {"owner": owner, "lock_bypassed": True}

NO_SUB_TAG_RE = re.compile(r"[(（]\s*不出字幕\s*[)）]")
CLEAN_CHAR_RE = re.compile(r"[\u4e00-\u9fffA-Za-z0-9]")
SCRIPT_SEC_RE = re.compile(r"^### .*?\b(S\d+)\b(.*)$", re.MULTILINE)
SPEECH_QUOTE_RE = re.compile(r"[：:]\s*“([^”]+)”")
FONT_BOLD = r"C:\Windows\Fonts\msyhbd.ttc"


def strip_to_chars(text: str) -> str:
    cleaned = NO_SUB_TAG_RE.sub("", text)
    return "".join(CLEAN_CHAR_RE.findall(cleaned))


def parse_script_segments(script_path: Path) -> dict[str, str]:
    raw = script_path.read_text(encoding="utf-8")
    matches = list(SCRIPT_SEC_RE.finditer(raw))
    result: dict[str, str] = {}
    for idx, m in enumerate(matches):
        seg_id = m.group(1).upper()
        start = m.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(raw)
        block = raw[start:end]
        lines_text: list[str] = []
        for line in block.splitlines():
            quotes = re.findall(r"「([^」]+)」", line)
            if not quotes:
                quotes = SPEECH_QUOTE_RE.findall(line)
            lines_text.extend(quotes)
        result[seg_id] = strip_to_chars("".join(lines_text))
    return result


def infer_segment_id(path: Path, explicit: str | None) -> str | None:
    if explicit:
        return explicit.upper()
    m = re.search(r"(S\d+)", path.stem, re.IGNORECASE)
    return m.group(1).upper() if m else None


def probe_media(media_path: Path) -> dict[str, Any]:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_streams",
            "-show_format",
            "-of",
            "json",
            str(media_path),
        ],
        text=True,
        encoding="utf-8",
    )
    raw = json.loads(out)
    v_stream = next((s for s in raw.get("streams", []) if s.get("codec_type") == "video"), {})
    a_stream = next((s for s in raw.get("streams", []) if s.get("codec_type") == "audio"), {})
    dur = float((raw.get("format") or {}).get("duration", 0.0))
    return {
        "duration_sec": round(dur, 3),
        "width": int(v_stream.get("width", 0)),
        "height": int(v_stream.get("height", 0)),
        "fps": v_stream.get("r_frame_rate", ""),
        "audio_codec": a_stream.get("codec_name", ""),
        "audio_sample_rate": int(a_stream.get("sample_rate", 0)) if a_stream.get("sample_rate") else 0,
    }


def decode_audio_16k_mono(media_path: Path) -> np.ndarray:
    proc = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(media_path),
            "-ac",
            "1",
            "-ar",
            "16000",
            "-f",
            "f32le",
            "pipe:1",
        ],
        capture_output=True,
        check=True,
    )
    return np.frombuffer(proc.stdout, dtype=np.float32)


def analyze_dialogue(
    actual_pure: str,
    expected_pure: str | None,
    words: list[dict[str, Any]],
) -> dict[str, Any]:
    if not expected_pure:
        return {"status": "WARN", "note": "No locked script segment provided"}
    sm = difflib.SequenceMatcher(None, actual_pure, expected_pure)
    ratio = round(sm.ratio(), 4)
    diffs: list[dict[str, Any]] = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        diffs.append(
            {
                "op": tag,
                "heard": actual_pure[i1:i2],
                "expected": expected_pure[j1:j2],
                "char_index_heard": i1,
                "word_count": len(words),
            }
        )
    if ratio >= 0.98:
        status = "PASS"
    elif ratio >= 0.90:
        status = "UNCERTAIN"
    else:
        status = "FAIL"
    return {
        "status": status,
        "match_ratio": ratio,
        "heard_chars": len(actual_pure),
        "expected_chars": len(expected_pure),
        "diffs": diffs,
    }


def scan_non_speech_bgm(
    audio: np.ndarray,
    duration: float,
    words: list[dict[str, Any]],
    threshold_dbfs: float = -38.0,
    min_gap_sec: float = 0.25,
) -> dict[str, Any]:
    """Check non-speech pauses and tail for sustained residual energy above threshold."""
    sr = 16000
    speech_spans = [(max(0.0, w["start"] - 0.04), min(duration, w["end"] + 0.04)) for w in words]
    merged: list[tuple[float, float]] = []
    for st, et in sorted(speech_spans):
        if not merged or st > merged[-1][1]:
            merged.append((st, et))
        else:
            merged[-1] = (merged[-1][0], max(merged[-1][1], et))

    gaps: list[tuple[float, float]] = []
    cursor = 0.0
    for st, et in merged:
        if st - cursor >= min_gap_sec:
            gaps.append((cursor, st))
        cursor = max(cursor, et)
    if duration - cursor >= min_gap_sec:
        gaps.append((cursor, duration))

    flagged: list[dict[str, Any]] = []
    win_len = int(0.30 * sr)
    hop_len = int(0.10 * sr)
    for gs, ge in gaps:
        s_idx = int(gs * sr)
        e_idx = int(ge * sr)
        seg = audio[s_idx:e_idx]
        if len(seg) < win_len:
            rms = float(np.sqrt(np.mean(seg ** 2) + 1e-12))
            db = round(20.0 * math.log10(rms + 1e-12), 2)
            if db > threshold_dbfs and (ge - gs) >= 0.30:
                flagged.append({"start_sec": round(gs, 2), "end_sec": round(ge, 2), "rms_dbfs": db})
            continue
        for pos in range(0, len(seg) - win_len + 1, hop_len):
            sub = seg[pos : pos + win_len]
            rms = float(np.sqrt(np.mean(sub ** 2) + 1e-12))
            db = round(20.0 * math.log10(rms + 1e-12), 2)
            if db > threshold_dbfs:
                t0 = round(gs + pos / sr, 2)
                t1 = round(t0 + 0.30, 2)
                if flagged and t0 <= flagged[-1]["end_sec"] + 0.15:
                    flagged[-1]["end_sec"] = max(flagged[-1]["end_sec"], t1)
                    flagged[-1]["rms_dbfs"] = max(flagged[-1]["rms_dbfs"], db)
                else:
                    flagged.append({"start_sec": t0, "end_sec": t1, "rms_dbfs": db})

    return {
        "status": "UNCERTAIN" if flagged else "PASS",
        "non_speech_gaps_checked": len(gaps),
        "threshold_dbfs": threshold_dbfs,
        "suspected_intervals": flagged,
    }


def build_qa_sheet(
    video_path: Path,
    duration: float,
    out_jpg: Path,
    sample_interval: float,
    card_x_ratio: float,
    cols: int = 3,
    thumb_w: int = 560,
) -> list[float]:
    times_set = {round(min(max(0.1, 0.5), duration - 0.1), 2)}
    t = sample_interval
    while t < duration - 0.3:
        times_set.add(round(t, 2))
        t += sample_interval
    if duration > 0.6:
        times_set.add(round(duration - 0.4, 2))
    times = sorted(times_set)

    tmp_dir = Path(tempfile.mkdtemp(prefix="auto_qa_"))
    try:
        font = ImageFont.truetype(FONT_BOLD, 22) if Path(FONT_BOLD).exists() else ImageFont.load_default()
        thumbs: list[Image.Image] = []
        for idx, ts in enumerate(times):
            jpg = tmp_dir / f"f_{idx:02d}.jpg"
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-v",
                    "error",
                    "-ss",
                    f"{ts:.3f}",
                    "-i",
                    str(video_path),
                    "-frames:v",
                    "1",
                    str(jpg),
                ],
                check=True,
            )
            im = Image.open(jpg).convert("RGB")
            th = int(im.height * (thumb_w / im.width))
            im = im.resize((thumb_w, th), Image.Resampling.LANCZOS)
            draw = ImageDraw.Draw(im)

            # Vertical red dashed guide at X = card_x_ratio (e.g. 60%) for left-person/right-card audit
            gx = int(thumb_w * card_x_ratio)
            for y in range(0, th, 16):
                draw.line([(gx, y), (gx, min(th, y + 9))], fill=(255, 64, 64), width=2)
            draw.text((gx + 6, 12), f"X={int(card_x_ratio*100)}%", font=font, fill=(255, 90, 90))

            label = f"#{idx + 1} t={ts:.2f}s"
            bbox = draw.textbbox((0, 0), label, font=font)
            tw, th_txt = bbox[2] - bbox[0], bbox[3] - bbox[1]
            draw.rounded_rectangle((10, 10, 24 + tw, 20 + th_txt), radius=6, fill=(10, 10, 14))
            draw.text((17, 13), label, font=font, fill=(255, 235, 160))
            thumbs.append(im)

        rows = math.ceil(len(thumbs) / cols)
        cw, ch = thumbs[0].width, thumbs[0].height
        pad = 10
        sheet = Image.new("RGB", (cols * cw + (cols + 1) * pad, rows * ch + (rows + 1) * pad), (18, 18, 22))
        for idx, im in enumerate(thumbs):
            r, c = divmod(idx, cols)
            sheet.paste(im, (pad + c * (cw + pad), pad + r * (ch + pad)))
        out_jpg.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(str(out_jpg), quality=92)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
    return times


def main() -> int:
    parser = argparse.ArgumentParser(description="Automated local first-pass QA for HappyWan raw clips.")
    parser.add_argument("--inputs", nargs="+", required=True, help="Input .mp4 files")
    parser.add_argument("--script", help="Optional locked 00_原脚本核对稿.md for verbatim alignment")
    parser.add_argument("--out-dir", required=True, help="Directory for *_auto_qa.json and *_qa_sheet.jpg")
    parser.add_argument("--segment", help="Explicit segment ID (only for single input)")
    parser.add_argument("--card-x-ratio", type=float, default=0.60, help="Vertical guide line ratio (default 0.60)")
    parser.add_argument("--sample-interval", type=float, default=2.0, help="Frame sampling interval in seconds")
    parser.add_argument("--whisper-model", default="small")
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--compute-type", default="int8")
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    script_map = parse_script_segments(Path(args.script)) if args.script else {}
    with contextlib.ExitStack() as gpu_stack:
        gpu_stack.enter_context(acquire_gpu_lock("whisper_qa"))
        model = WhisperModel(args.whisper_model, device=args.device, compute_type=args.compute_type, local_files_only=True)

        summaries: list[dict[str, Any]] = []
        for item in args.inputs:
            vpath = Path(item)
            if not vpath.is_file():
                raise FileNotFoundError(f"Video not found: {vpath}")
            seg_id = infer_segment_id(vpath, args.segment if len(args.inputs) == 1 else None)
            meta = probe_media(vpath)
            audio = decode_audio_16k_mono(vpath)

            seg_iter, _ = model.transcribe(audio, language="zh", word_timestamps=True, vad_filter=False)
            full_parts: list[str] = []
            words: list[dict[str, Any]] = []
            for s in seg_iter:
                full_parts.append(s.text.strip())
                for w in s.words or []:
                    words.append({"start": round(w.start, 3), "end": round(w.end, 3), "word": w.word})

            heard_text = "".join(full_parts)
            heard_pure = strip_to_chars(heard_text)
            expected_pure = script_map.get(seg_id) if seg_id else None
            dialogue_chk = analyze_dialogue(heard_pure, expected_pure, words)
            bgm_chk = scan_non_speech_bgm(audio, meta["duration_sec"], words)

            sheet_path = out_dir / f"{vpath.stem}_qa_sheet.jpg"
            sampled_ts = build_qa_sheet(vpath, meta["duration_sec"], sheet_path, args.sample_interval, args.card_x_ratio)

            statuses = [dialogue_chk["status"], bgm_chk["status"]]
            if "FAIL" in statuses:
                overall = "FAIL"
            elif "UNCERTAIN" in statuses or "WARN" in statuses:
                overall = "NEEDS_ANTIGRAVITY_REVIEW"
            else:
                overall = "PASS_PRELIMINARY"

            report = {
                "segment_id": seg_id,
                "video_path": str(vpath),
                "overall_status": overall,
                "ffprobe": meta,
                "heard_transcript": heard_text,
                "dialogue_alignment": dialogue_chk,
                "bgm_heuristic": bgm_chk,
                "qa_sheet_path": str(sheet_path),
                "sampled_timestamps": sampled_ts,
                "word_timestamps": words,
            }
            qa_json = out_dir / f"{vpath.stem}_auto_qa.json"
            qa_json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            summaries.append(
                {
                    "video": vpath.name,
                    "segment_id": seg_id,
                    "overall_status": overall,
                    "dialogue_status": dialogue_chk["status"],
                    "match_ratio": dialogue_chk.get("match_ratio"),
                    "bgm_status": bgm_chk["status"],
                    "qa_json": str(qa_json),
                    "qa_sheet": str(sheet_path),
                }
            )

    print(json.dumps({"ok": True, "reports": summaries}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
