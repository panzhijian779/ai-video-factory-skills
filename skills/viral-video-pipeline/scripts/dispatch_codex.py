"""Non-interactive Codex CLI (`codex.exe exec`) dispatcher for Antigravity -> Codex -> Antigravity automation."""

from __future__ import annotations

import argparse
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

DEFAULT_WORKDIR = Path(os.environ.get("AI_VIDEO_STUDIO_ROOT", str(Path.home() / "AI_Video_Factory")))
DEFAULT_LOG_DIR = DEFAULT_WORKDIR / "02_发给Codex任务箱_Inbox" / "codex_logs"


def now_tag() -> str:
    return datetime.datetime.now().strftime("%Y%m%d_%H%M%S")


def find_codex_exe(explicit: str | None = None) -> Path | None:
    if explicit:
        p = Path(explicit)
        return p if p.is_file() else None

    which_bin = shutil.which("codex")
    if which_bin:
        return Path(which_bin)

    local_app = os.environ.get("LOCALAPPDATA", "")
    if local_app:
        bin_root = Path(local_app) / "OpenAI" / "Codex" / "bin"
        if bin_root.is_dir():
            candidates = list(bin_root.glob("*/codex.exe"))
            direct = bin_root / "codex.exe"
            if direct.is_file():
                candidates.append(direct)
            candidates = [c for c in candidates if c.is_file()]
            if candidates:
                candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
                return candidates[0]
    return None


def build_task_prompt(task_file: Path, extra: str | None = None) -> str:
    prompt = (
        f"请严格读取并执行任务书 `{task_file}`。\n"
        "严格遵循任务书及 `<STUDIO_ROOT>/README_双端协作协议.md` 的全部规则：\n"
        "1. 复用指定画布与固定参考节点；严格执行单条与批次积分上限、扣后保底余额门控；\n"
        "2. 顺序 `node create`（不带 `--run`）与 `node quote` 验价后，依次 `node confirm` 并线提交 `node run`（先保存 `submitId` 防 `40011`，超时仅用 `operation wait` 续接，遇服务端错误严禁自动重提）；\n"
        "3. 下载先写 C 盘纯英文临时路径再 `shutil.copy2` 归档 E 盘并校验 C/E 双端 SHA-256（防 `40019`）；\n"
        "4. 执行 Astra 8 项视听一审产出 `*_codex_qa.json`，按任务书务实判标（480P 瓶标微字与个别单字偏音标 `UNCERTAIN` 不判硬 `FAIL`）；\n"
        "5. 更新项目 `job_state.json`、`active_tasks.json` 与 `current_task.json` 为 `awaiting_antigravity_review`，并在最后总结回复核心结果。"
    )
    if extra and extra.strip():
        prompt += f"\n\n补充要求：{extra.strip()}"
    return prompt


def summarize_job_state(job_state_path: Path) -> dict[str, Any] | None:
    if not job_state_path.is_file():
        return None
    try:
        data = json.loads(job_state_path.read_text(encoding="utf-8"))
        segs = data.get("segments") or {}
        seg_summary = {
            k: {
                "status": v.get("status"),
                "codex_qa_status": v.get("codex_qa_status"),
                "nodeId": v.get("nodeId"),
                "submitId": v.get("submitId"),
                "hubOutputPath": v.get("hubOutputPath"),
            }
            for k, v in segs.items()
            if isinstance(v, dict)
        }
        return {
            "updated_at": data.get("updated_at"),
            "active_task": data.get("active_task"),
            "segments": seg_summary,
        }
    except Exception as exc:
        return {"parse_error": str(exc)}


def main() -> int:
    parser = argparse.ArgumentParser(description="Dispatch a task or prompt non-interactively to local codex.exe exec.")
    parser.add_argument("--codex-bin", help="Optional explicit path to codex.exe")
    parser.add_argument("--check-env", action="store_true", help="Verify codex.exe discovery and version (no API call)")
    parser.add_argument("--task-file", help="Path to TASK_XXX.md to execute")
    parser.add_argument("--prompt", help="Custom instruction text (alternative to --task-file)")
    parser.add_argument("--prompt-file", help="Path to UTF-8 text file containing custom prompt")
    parser.add_argument("--extra-instruction", help="Optional extra instruction appended to --task-file prompt")
    parser.add_argument("--workdir", default=str(DEFAULT_WORKDIR), help="Working directory (-C)")
    parser.add_argument("--add-dir", action="append", default=[], help="Additional writable directory")
    parser.add_argument("--model", help="Optional model override (-m)")
    parser.add_argument("--ephemeral", action="store_true", help="Do not persist Codex session files")
    parser.add_argument("--log-dir", default=str(DEFAULT_LOG_DIR), help="Directory for JSONL logs and last message")
    parser.add_argument("--job-state", help="Optional job_state.json path to summarize after run")
    parser.add_argument("--timeout-sec", type=int, default=2100, help="Subprocess timeout in seconds (default 2100)")
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    codex_bin = find_codex_exe(args.codex_bin)
    if args.check_env:
        if not codex_bin:
            print(json.dumps({"ok": False, "error": "codex.exe not found"}, ensure_ascii=False, indent=2))
            return 1
        v_proc = subprocess.run([str(codex_bin), "--version"], capture_output=True, text=True, encoding="utf-8", errors="replace")
        print(
            json.dumps(
                {
                    "ok": v_proc.returncode == 0,
                    "codex_bin": str(codex_bin),
                    "version": v_proc.stdout.strip(),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0 if v_proc.returncode == 0 else 1

    if not codex_bin:
        raise FileNotFoundError("codex.exe could not be located in PATH or %LOCALAPPDATA%\\OpenAI\\Codex\\bin")

    if args.task_file:
        tpath = Path(args.task_file)
        if not tpath.is_file():
            raise FileNotFoundError(f"Task file not found: {tpath}")
        prompt_text = build_task_prompt(tpath, args.extra_instruction)
        run_prefix = tpath.stem[:48]
    elif args.prompt_file:
        prompt_text = Path(args.prompt_file).read_text(encoding="utf-8")
        run_prefix = Path(args.prompt_file).stem[:48]
    elif args.prompt:
        prompt_text = args.prompt
        run_prefix = "custom_codex_exec"
    else:
        raise ValueError("Provide --task-file, --prompt-file, or --prompt (or --check-env)")

    log_dir = Path(args.log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    run_id = f"{now_tag()}_{run_prefix}"
    events_log = log_dir / f"{run_id}_events.jsonl"
    last_msg_path = log_dir / f"{run_id}_last_message.md"

    temp_dir = str(Path(tempfile.gettempdir()))
    add_dirs = [temp_dir]
    for d in args.add_dir:
        if d and d not in add_dirs:
            add_dirs.append(d)

    cmd = [
        str(codex_bin),
        "exec",
        "--skip-git-repo-check",
        "-C",
        args.workdir,
        "--dangerously-bypass-approvals-and-sandbox",
    ]
    for d in add_dirs:
        cmd.extend(["--add-dir", d])
    if args.model:
        cmd.extend(["-m", args.model])
    if args.ephemeral:
        cmd.append("--ephemeral")
    cmd.extend(["--json", "-o", str(last_msg_path), "-"])

    t0 = time.monotonic()
    timed_out = False
    returncode = -1
    stderr_text = ""

    with events_log.open("w", encoding="utf-8") as log_fh:
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=log_fh,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        try:
            _, stderr_text = proc.communicate(input=prompt_text, timeout=args.timeout_sec)
            returncode = proc.returncode
        except subprocess.TimeoutExpired:
            timed_out = True
            proc.terminate()
            try:
                _, stderr_text = proc.communicate(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
                _, stderr_text = proc.communicate()
            returncode = -1

    dur_sec = round(time.monotonic() - t0, 2)
    last_msg_text = last_msg_path.read_text(encoding="utf-8", errors="replace").strip() if last_msg_path.is_file() else ""
    preview = last_msg_text[:1500]

    result: dict[str, Any] = {
        "ok": (not timed_out) and (returncode == 0),
        "codex_bin": str(codex_bin),
        "returncode": returncode,
        "timed_out": timed_out,
        "duration_sec": dur_sec,
        "events_log": str(events_log),
        "last_message_file": str(last_msg_path),
        "last_message_preview": preview,
    }
    if timed_out:
        result["recovery_note"] = "Timed out; check job_state.json submitIds and resume via operation wait. Do NOT blindly re-submit."
    if stderr_text.strip():
        result["stderr_tail"] = stderr_text.strip()[-800:]
    if args.job_state:
        result["job_state_after"] = summarize_job_state(Path(args.job_state))

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else (124 if timed_out else (returncode or 1))


if __name__ == "__main__":
    raise SystemExit(main())
