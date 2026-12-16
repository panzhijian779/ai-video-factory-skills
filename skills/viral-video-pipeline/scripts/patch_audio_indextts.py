"""Reusable 0-credit local IndexTTS-2.5 voice patch generator and FFmpeg crossfade splicer."""

from __future__ import annotations
import os

import argparse
import contextlib
import json
import math
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from typing import Any

import numpy as np

FACTORY_SCRIPTS_DIR = Path.home() / ".agents" / "skills" / "video-factory-master" / "scripts"
try:
    sys.path.insert(0, str(FACTORY_SCRIPTS_DIR))
    from factory_guards import acquire_gpu_lock  # type: ignore
except Exception:
    @contextlib.contextmanager
    def acquire_gpu_lock(owner: str, timeout_sec: int = 1800, stale_sec: int = 2700):
        yield {"owner": owner, "lock_bypassed": True}

INDEXTTS_ROOT = Path(os.environ.get("INDEXTTS_ROOT", str(Path.home() / "AI_Tools" / "IndexTTS-2.5")))
INDEXTTS_CFG = INDEXTTS_ROOT / "checkpoints_25" / "config.yaml"
INDEXTTS_MODEL_DIR = INDEXTTS_ROOT / "checkpoints_25"
INDEXTTS_PYTHON = Path(os.environ.get("INDEXTTS_PYTHON", sys.executable))


def check_environment() -> dict[str, Any]:
    ffmpeg_bin = shutil.which("ffmpeg")
    ffprobe_bin = shutil.which("ffprobe")
    status = {
        "indextts_root_exists": INDEXTTS_ROOT.is_dir(),
        "config_exists": INDEXTTS_CFG.is_file(),
        "model_dir_exists": INDEXTTS_MODEL_DIR.is_dir(),
        "venv_python_exists": INDEXTTS_PYTHON.is_file(),
        "ffmpeg": ffmpeg_bin or "",
        "ffprobe": ffprobe_bin or "",
    }
    status["ok"] = all(
        [
            status["indextts_root_exists"],
            status["config_exists"],
            status["model_dir_exists"],
            status["venv_python_exists"],
            bool(ffmpeg_bin),
            bool(ffprobe_bin),
        ]
    )
    return status


def extract_wav_slice(src: Path, st: float, et: float, out_wav: Path, sr: int = 24000, ch: int = 1) -> None:
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-ss",
            f"{st:.3f}",
            "-to",
            f"{et:.3f}",
            "-i",
            str(src),
            "-vn",
            "-acodec",
            "pcm_s16le",
            "-ar",
            str(sr),
            "-ac",
            str(ch),
            str(out_wav),
        ],
        check=True,
    )


def wav_rms_dbfs(wav_path: Path) -> float:
    with wave.open(str(wav_path), "rb") as wf:
        raw = wf.readframes(wf.getnframes())
    samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if len(samples) == 0:
        return -90.0
    rms = float(np.sqrt(np.mean(samples ** 2) + 1e-12))
    return 20.0 * math.log10(rms + 1e-12)


def run_indextts(
    ref_wav: Path,
    text: str,
    out_wav: Path,
    duration_factor: float,
    emo_alpha: float,
) -> None:
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    runner = (
        "import sys; sys.path.insert(0, r'<INDEXTTS_ROOT>'); "
        "from indextts.infer_v2_5 import IndexTTS2; "
        "tts = IndexTTS2(cfg_path='checkpoints_25/config.yaml', model_dir='checkpoints_25', use_bf16=True, device='cuda:0'); "
        "tts.infer(spk_audio_prompt=sys.argv[1], text=sys.argv[2], output_path=sys.argv[3], lang='zh', "
        "emo_audio_prompt=sys.argv[1], emo_alpha=float(sys.argv[4]), duration_factor=float(sys.argv[5]))"
    )
    proc = subprocess.run(
        [
            str(INDEXTTS_PYTHON),
            "-c",
            runner,
            str(ref_wav),
            text,
            str(out_wav),
            str(emo_alpha),
            str(duration_factor),
        ],
        cwd=str(INDEXTTS_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0 or not out_wav.is_file():
        raise RuntimeError(f"IndexTTS-2.5 inference failed (rc={proc.returncode}):\n{proc.stderr}\n{proc.stdout}")


def splice_into_media(
    source_media: Path,
    patch_wav: Path,
    splice_start: float,
    splice_end: float,
    out_media: Path,
) -> dict[str, Any]:
    tmp_dir = Path(tempfile.mkdtemp(prefix="indextts_splice_"))
    try:
        target_slice = tmp_dir / "orig_slice.wav"
        extract_wav_slice(source_media, splice_start, splice_end, target_slice, sr=44100, ch=2)
        orig_db = wav_rms_dbfs(target_slice)

        # Normalize sample rate/channels first
        patch_44k = tmp_dir / "patch_44k.wav"
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(patch_wav), "-ar", "44100", "-ac", "2", "-acodec", "pcm_s16le", str(patch_44k)],
            check=True,
        )
        patch_db = wav_rms_dbfs(patch_44k)
        gain_db = max(-18.0, min(18.0, orig_db - patch_db))

        # Fit patch length cleanly inside target slot and apply 25ms edge fades
        slot_len = max(0.2, splice_end - splice_start)
        with wave.open(str(patch_44k), "rb") as wf:
            patch_dur = wf.getnframes() / float(wf.getframerate())
        tempo_filter = ""
        if patch_dur > slot_len and slot_len > 0.15:
            ratio = min(2.0, patch_dur / slot_len)
            tempo_filter = f",atempo={ratio:.4f}"

        matched_patch = tmp_dir / "matched_patch.wav"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-i",
                str(patch_44k),
                "-af",
                f"volume={gain_db:.2f}dB{tempo_filter},apad=whole_dur={slot_len:.3f},atrim=0:{slot_len:.3f},afade=t=in:st=0:d=0.025,afade=t=out:st={max(0.0, slot_len-0.025):.3f}:d=0.025",
                str(matched_patch),
            ],
            check=True,
        )

        # Build clean audio replacement: [0..splice_start] + matched_patch + [splice_end..end]
        out_media.parent.mkdir(parents=True, exist_ok=True)
        filter_complex = (
            f"[0:a]aresample=44100,aformat=channel_layouts=stereo,atrim=0:{splice_start:.3f},asetpts=PTS-STARTPTS,afade=t=out:st={max(0.0, splice_start-0.025):.3f}:d=0.025[a0];"
            f"[1:a]aresample=44100,aformat=channel_layouts=stereo,asetpts=PTS-STARTPTS[ap];"
            f"[0:a]aresample=44100,aformat=channel_layouts=stereo,atrim={splice_end:.3f},asetpts=PTS-STARTPTS,afade=t=in:st=0:d=0.025[a2];"
            f"[a0][ap][a2]concat=n=3:v=0:a=1[aout]"
        )
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-i",
                str(source_media),
                "-i",
                str(matched_patch),
                "-filter_complex",
                filter_complex,
                "-map",
                "0:v:0",
                "-map",
                "[aout]",
                "-c:v",
                "copy",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                str(out_media),
            ],
            check=True,
        )
        return {
            "orig_slice_dbfs": round(orig_db, 2),
            "raw_patch_dbfs": round(patch_db, 2),
            "applied_gain_db": round(gain_db, 2),
            "out_media": str(out_media),
        }
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="0-credit local IndexTTS-2.5 voice patch generator and optional splicer.")
    parser.add_argument("--check-env", action="store_true", help="Verify local IndexTTS-2.5 and FFmpeg paths (no inference)")
    parser.add_argument("--source-media", help="Source .mp4/.wav containing target speaker")
    parser.add_argument("--ref-wav", help="Existing clean 3-6s reference .wav (skips slicing)")
    parser.add_argument("--ref-start", type=float, help="Start sec to slice clean reference from --source-media")
    parser.add_argument("--ref-end", type=float, help="End sec to slice clean reference from --source-media")
    parser.add_argument("--text", help="Target Chinese text with optional <word|PINYIN> locks")
    parser.add_argument("--out-wav", help="Output path for generated patch .wav")
    parser.add_argument("--duration-factor", type=float, default=1.0)
    parser.add_argument("--emo-alpha", type=float, default=0.85)
    parser.add_argument("--splice-start", type=float, help="Optional splice start sec in --source-media")
    parser.add_argument("--splice-end", type=float, help="Optional splice end sec in --source-media")
    parser.add_argument("--out-media", help="Optional output .mp4/.wav with spliced audio")
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    env = check_environment()
    if args.check_env:
        print(json.dumps(env, ensure_ascii=False, indent=2))
        return 0 if env["ok"] else 1

    if not env["ok"]:
        raise RuntimeError(f"IndexTTS-2.5 environment incomplete: {json.dumps(env, ensure_ascii=False)}")
    if not args.text or not args.out_wav:
        raise ValueError("--text and --out-wav are required unless --check-env is set")

    out_wav = Path(args.out_wav)
    tmp_dir = Path(tempfile.mkdtemp(prefix="indextts_ref_"))
    try:
        if args.ref_wav:
            ref_wav = Path(args.ref_wav)
        elif args.source_media and args.ref_start is not None and args.ref_end is not None:
            ref_wav = tmp_dir / "ref_slice.wav"
            extract_wav_slice(Path(args.source_media), args.ref_start, args.ref_end, ref_wav)
        else:
            raise ValueError("Provide either --ref-wav or (--source-media + --ref-start + --ref-end)")

        with acquire_gpu_lock(f"indextts:{out_wav.stem}"):
            run_indextts(ref_wav, args.text, out_wav, args.duration_factor, args.emo_alpha)

        splice_info = None
        if args.out_media and args.source_media and args.splice_start is not None and args.splice_end is not None:
            splice_info = splice_into_media(
                Path(args.source_media),
                out_wav,
                args.splice_start,
                args.splice_end,
                Path(args.out_media),
            )

        print(json.dumps({"ok": True, "out_wav": str(out_wav), "splice": splice_info}, ensure_ascii=False, indent=2))
        return 0
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
