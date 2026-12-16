"""Aggregate multi-window ConversationService runState, job_state.json, and Final archive deliverables into a dashboard."""

from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
import urllib.request
from pathlib import Path
from typing import Any

FACTORY_DIR = Path(r"<STUDIO_ROOT>\05_批量工厂_Factory")
FINAL_ARCHIVE_ROOT = Path(os.environ.get("AI_VIDEO_FINAL_DIR", str(Path.home() / "AI_Video_Factory" / "Final_Outputs")))


def query_conv_state(conv_id: str) -> str:
    addr = os.environ.get("ANTIGRAVITY_LS_ADDRESS", "").strip()
    csrf = os.environ.get("ANTIGRAVITY_CSRF_TOKEN", "").strip()
    if not addr or not csrf or not conv_id:
        return "UNKNOWN"
    try:
        req = urllib.request.Request(
            f"http://{addr}/product.v1.ConversationService/GetConversation",
            data=json.dumps({"conversationId": conv_id}).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Connect-Protocol-Version": "1",
                "x-antigravity-csrf-token": csrf,
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return str((data.get("state") or {}).get("runState", "UNKNOWN"))
    except Exception:
        return "QUERY_ERROR"


def check_deliverables(final_dir: Path) -> dict[str, Any]:
    if not final_dir.is_dir():
        return {"dir_exists": False, "found": {}, "missing": ["16x9_mp4", "9x16_mp4", "cover_3x4", "cover_4x3", "publish_pack"]}

    found: dict[str, str] = {}
    patterns = {
        "16x9_mp4": "*16x9*.mp4",
        "9x16_mp4": "*9x16*.mp4",
        "cover_3x4": "*3x4*.png",
        "cover_4x3": "*4x3*.png",
        "publish_pack": "发布包_视频号标题简介标签.md",
    }
    missing: list[str] = []
    for key, pat in patterns.items():
        matches = [p for p in final_dir.glob(pat) if p.is_file() and "_raw" not in p.name]
        if matches:
            found[key] = str(matches[0])
        else:
            missing.append(key)

    return {"dir_exists": True, "found": found, "missing": missing}


def sum_credits_from_job_state(js_path: Path) -> tuple[str, int]:
    if not js_path.is_file():
        return "NO_JOB_STATE", 0
    try:
        js = json.loads(js_path.read_text(encoding="utf-8"))
    except Exception:
        return "CORRUPT_JOB_STATE", 0

    status = str(js.get("factory_status") or js.get("active_task") or "RUNNING")
    spent = 0
    for sec in ("segments", "ip_canvas_nodes", "covers"):
        mapping = js.get(sec) or {}
        if isinstance(mapping, dict):
            for rec in mapping.values():
                if isinstance(rec, dict):
                    val = rec.get("creditsAmount") or rec.get("quotedCredits") or (rec.get("quote") or {}).get("quotedMaxCredits") or 0
                    spent += int(val)
    return status, spent


def render_dashboard_md(report: dict[str, Any]) -> str:
    lines = [
        f"# 批量工厂交付总看板 · `{report['batch_id']}`",
        "",
        f"> **统计时间**：{report['checked_at']}  ",
        f"> **总产线数**：`{report['summary']['total']}` ｜ **已完成**：`{report['summary']['completed']}` ｜ **运行中**：`{report['summary']['running']}` ｜ **待复核**：`{report['summary']['needs_review']}` ｜ **累计估算积分**：`{report['summary']['total_credits_estimated']}`",
        "",
        "| # | 产品名 | 窗口状态 | 工厂状态 | 已配钩子 | 积分 | 成品齐套检查（16:9 / 9:16 / 3:4 / 4:3 / 发布包） | 目录 |",
        "|---|---|---|---|---|---:|---|---|",
    ]
    for row in report["rows"]:
        missing = row["deliverables"]["missing"]
        deliv_str = "✅ 5/5 齐套" if not missing else f"缺: {', '.join(missing)}"
        link = f"[{row['project_name']}](file:///{Path(row['final_dir']).as_posix()})"
        lines.append(
            f"| {row['index']} | {row['product_name']} | `{row['conv_run_state']}` | `{row['factory_status']}` | `{row['hook_id']}` | {row['credits_estimated']} | {deliv_str} | {link} |"
        )
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect multi-window factory progress and generate delivery dashboard.")
    grp = parser.add_mutually_exclusive_group(required=True)
    grp.add_argument("--batch-state", help="Path to batch_state.json")
    grp.add_argument("--batch-id", help="Batch ID under 05_批量工厂_Factory/")
    parser.add_argument("--out-md", help="Optional override path for summary Markdown dashboard")
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    state_path = Path(args.batch_state) if args.batch_state else (FACTORY_DIR / args.batch_id / "batch_state.json")
    state = json.loads(state_path.read_text(encoding="utf-8"))
    batch_id = state["batch_id"]

    rows: list[dict[str, Any]] = []
    completed = running = needs_review = total_credits = 0
    for t in state.get("tasks") or []:
        proj_dir = Path(t["project_dir"])
        final_dir = Path(t["final_dir"])
        conv_state = query_conv_state(t.get("conversation_id", ""))
        fstatus, credits = sum_credits_from_job_state(proj_dir / "03_即梦原始素材" / "job_state.json")
        deliv = check_deliverables(final_dir)
        if not deliv["missing"] and fstatus != "NEEDS_REVIEW":
            completed += 1
        elif fstatus in ("NEEDS_REVIEW", "FAILED") or (conv_state == "RUN_STATE_IDLE" and deliv["missing"]):
            needs_review += 1
        else:
            running += 1
        total_credits += credits
        rows.append(
            {
                "index": t["index"],
                "product_name": t["product_name"],
                "project_name": t["project_name"],
                "final_dir": str(final_dir),
                "conversation_id": t.get("conversation_id", ""),
                "conv_run_state": conv_state,
                "factory_status": fstatus,
                "hook_id": t.get("hook_id", ""),
                "credits_estimated": credits,
                "deliverables": deliv,
            }
        )

    report = {
        "ok": True,
        "batch_id": batch_id,
        "checked_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "summary": {
            "total": len(rows),
            "completed": completed,
            "running": running,
            "needs_review": needs_review,
            "total_credits_estimated": total_credits,
        },
        "rows": rows,
    }
    out_md = Path(args.out_md) if args.out_md else (FINAL_ARCHIVE_ROOT / f"BATCH_{batch_id}_总交付看板.md")
    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text(render_dashboard_md(report), encoding="utf-8")
    report["dashboard_md"] = str(out_md)

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
