"""Unified 100% Antigravity-native loop runner (stack health check + dreamina batch + automated first-pass QA)."""

from __future__ import annotations

import argparse
import importlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
REQUIRED_SCRIPTS = [
    "init_project.py",
    "check_copy_dedup.py",
    "validate_prompts.py",
    "run_dreamina_batch.py",
    "auto_qa_clips.py",
    "patch_audio_indextts.py",
    "extract_whisper_words.py",
    "make_qa_contact_sheet.py",
    "build_publish_pack.py",
    "run_antigravity_loop.py",
]


def check_full_stack(profile: str, region: str) -> dict[str, Any]:
    missing_scripts = [s for s in REQUIRED_SCRIPTS if not (SCRIPTS_DIR / s).is_file()]

    # 1. Dreamina auth & balance
    auth_ok = False
    credits_val: int | None = None
    auth_err: str | None = None
    try:
        ap = subprocess.run(
            ["dreamina-canvas", "auth", "account", "--profile", profile, "--region", region, "--non-interactive", "--format", "json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if ap.returncode == 0 and ap.stdout.strip():
            adata = json.loads(ap.stdout)
            auth_ok = bool(adata.get("ok"))
            if auth_ok:
                credits_val = int(adata["data"]["availableCredits"])
        else:
            auth_err = (ap.stderr or ap.stdout).strip()
    except Exception as exc:
        auth_err = str(exc)

    # 2. FFmpeg / FFprobe
    ffmpeg_path = shutil.which("ffmpeg") or ""
    ffprobe_path = shutil.which("ffprobe") or ""

    # 3. Python packages
    pkg_status: dict[str, bool] = {}
    for mod_name in ("faster_whisper", "PIL", "numpy"):
        try:
            importlib.import_module(mod_name)
            pkg_status[mod_name] = True
        except Exception:
            pkg_status[mod_name] = False

    # 4. Local IndexTTS-2.5
    indextts_status: dict[str, Any] = {"ok": False}
    try:
        tp = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "patch_audio_indextts.py"), "--check-env"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if tp.stdout.strip():
            indextts_status = json.loads(tp.stdout)
    except Exception as exc:
        indextts_status = {"ok": False, "error": str(exc)}

    all_ok = (
        not missing_scripts
        and auth_ok
        and bool(ffmpeg_path)
        and bool(ffprobe_path)
        and all(pkg_status.values())
        and bool(indextts_status.get("ok"))
    )

    return {
        "ok": all_ok,
        "scripts_dir": str(SCRIPTS_DIR),
        "scripts_present": len(REQUIRED_SCRIPTS) - len(missing_scripts),
        "missing_scripts": missing_scripts,
        "dreamina_auth": {
            "ok": auth_ok,
            "available_credits": credits_val,
            "error": auth_err,
        },
        "media_tools": {
            "ffmpeg": ffmpeg_path,
            "ffprobe": ffprobe_path,
        },
        "python_packages": pkg_status,
        "indextts": indextts_status,
    }


def resolve_locked_script(manifest: dict[str, Any]) -> Path | None:
    qa_cfg = manifest.get("qa") or {}
    val_cfg = manifest.get("validation") or {}
    candidate = qa_cfg.get("script") or val_cfg.get("script")
    if candidate and Path(candidate).is_file():
        return Path(candidate)
    proj_dir = manifest.get("project_dir")
    if proj_dir:
        default_script = Path(proj_dir) / "01_剧本与分镜" / "00_原脚本核对稿.md"
        if default_script.is_file():
            return default_script
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="100% Antigravity-native viral video loop runner.")
    parser.add_argument("--check-stack", action="store_true", help="Check all scripts, auth, FFmpeg, Whisper, PIL, and IndexTTS-2.5 (0 credits)")
    parser.add_argument("--manifest", help="Path to batch manifest JSON")
    mode_grp = parser.add_mutually_exclusive_group()
    mode_grp.add_argument("--dry-run", action="store_true", help="Dry-run validation only (0 credits)")
    mode_grp.add_argument("--quote-only", action="store_true", help="Quote-only budget check (0 credits)")
    mode_grp.add_argument("--execute", action="store_true", help="Execute generation + download + auto first-pass QA")
    mode_grp.add_argument("--resume", action="store_true", help="Resume recorded submitIds + auto first-pass QA")
    parser.add_argument("--skip-qa", action="store_true", help="Skip auto_qa_clips.py even if video clips succeeded")
    parser.add_argument("--max-wait-rounds", type=int, default=4)
    parser.add_argument("--profile", default="default")
    parser.add_argument("--region", default="cn")
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    if args.check_stack:
        report = check_full_stack(args.profile, args.region)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report["ok"] else 1

    if not args.manifest:
        raise ValueError("Provide --manifest <path> or --check-stack")

    manifest_path = Path(args.manifest)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    mode_flag = "--dry-run"
    mode_name = "dry_run"
    if args.quote_only:
        mode_flag, mode_name = "--quote-only", "quote_only"
    elif args.execute:
        mode_flag, mode_name = "--execute", "execute"
    elif args.resume:
        mode_flag, mode_name = "--resume", "resume"

    batch_cmd = [
        sys.executable,
        str(SCRIPTS_DIR / "run_dreamina_batch.py"),
        "--manifest",
        str(manifest_path),
        mode_flag,
        "--max-wait-rounds",
        str(args.max_wait_rounds),
        "--profile",
        args.profile,
        "--region",
        args.region,
    ]
    bproc = subprocess.run(batch_cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    batch_out: dict[str, Any] | None = None
    if bproc.stdout.strip():
        try:
            batch_out = json.loads(bproc.stdout)
        except json.JSONDecodeError:
            batch_out = {"raw_stdout": bproc.stdout}

    if bproc.returncode != 0 or not batch_out:
        print(
            json.dumps(
                {
                    "ok": False,
                    "mode": mode_name,
                    "batch_returncode": bproc.returncode,
                    "batch": batch_out,
                    "stderr": bproc.stderr.strip(),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return bproc.returncode or 1

    auto_qa_out: dict[str, Any] | None = None
    succeeded_videos: list[str] = []
    if mode_name in ("execute", "resume") and not args.skip_qa:
        video_ids = {j["id"] for j in (manifest.get("jobs") or []) if j.get("kind") == "video"}
        for jr in batch_out.get("jobs") or []:
            if jr.get("status") == "succeeded" and jr.get("id") in video_ids and jr.get("output_path"):
                if Path(jr["output_path"]).suffix.lower() in (".mp4", ".mov", ".mkv"):
                    succeeded_videos.append(jr["output_path"])

        if succeeded_videos:
            proj_dir = Path(manifest.get("project_dir") or Path(manifest["job_state_file"]).parent.parent)
            qa_out_dir = Path((manifest.get("qa") or {}).get("out_dir") or (proj_dir / "03_即梦原始素材" / "qa_reports"))
            qa_cmd = [
                sys.executable,
                str(SCRIPTS_DIR / "auto_qa_clips.py"),
                "--inputs",
                *succeeded_videos,
                "--out-dir",
                str(qa_out_dir),
            ]
            locked_script = resolve_locked_script(manifest)
            if locked_script:
                qa_cmd.extend(["--script", str(locked_script)])
            qproc = subprocess.run(qa_cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
            if qproc.returncode != 0:
                print(
                    json.dumps(
                        {
                            "ok": False,
                            "mode": mode_name,
                            "batch": batch_out,
                            "auto_qa_error": qproc.stderr.strip() or qproc.stdout.strip(),
                        },
                        ensure_ascii=False,
                        indent=2,
                    )
                )
                return qproc.returncode or 1
            auto_qa_out = json.loads(qproc.stdout)

    combined = {
        "ok": bool(batch_out.get("ok")),
        "mode": mode_name,
        "batch": batch_out,
        "auto_qa": auto_qa_out,
        "ready_for_antigravity_review": bool(succeeded_videos) if mode_name in ("execute", "resume") else False,
    }
    print(json.dumps(combined, ensure_ascii=False, indent=2))
    return 0 if combined["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
