"""Master multi-window ConversationService dispatcher for autonomous 3-6 video factory production."""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
PIPELINE_SCRIPTS_DIR = Path.home() / ".agents" / "skills" / "viral-video-pipeline" / "scripts"
HUB_ROOT = Path(os.environ.get("AI_VIDEO_STUDIO_ROOT", str(Path.home() / "AI_Video_Factory")))
PROJECTS_DIR = HUB_ROOT / "03_项目工程_Projects"
FACTORY_DIR = HUB_ROOT / "05_批量工厂_Factory"
IP_LIBRARY_DIR = HUB_ROOT / "01_IP角色库"
FINAL_ARCHIVE_ROOT = Path(os.environ.get("AI_VIDEO_FINAL_DIR", str(Path.home() / "AI_Video_Factory" / "Final_Outputs")))

sys.path.insert(0, str(SCRIPTS_DIR))
import copy_rotation_pool as crp  # noqa: E402
import factory_guards as fg  # noqa: E402
import parse_product_brief as ppb  # noqa: E402


def now_iso() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def sanitize_slug(name: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\s]+', "_", name.strip()).strip("_")
    return cleaned[:48] or "product"


def get_dreamina_credits(profile: str = "default", region: str = "cn") -> int:
    cmd = [
        "dreamina-canvas",
        "auth",
        "account",
        "--profile",
        profile,
        "--region",
        region,
        "--non-interactive",
        "--format",
        "json",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0 or not proc.stdout.strip():
        raise RuntimeError(f"dreamina-canvas auth account failed: {proc.stderr or proc.stdout}")
    data = json.loads(proc.stdout)
    if not data.get("ok"):
        raise RuntimeError(f"dreamina-canvas auth account error: {data}")
    return int(data["data"]["availableCredits"])


def call_conversation_service(method: str, payload: dict[str, Any]) -> dict[str, Any]:
    addr = os.environ.get("ANTIGRAVITY_LS_ADDRESS", "").strip()
    csrf = os.environ.get("ANTIGRAVITY_CSRF_TOKEN", "").strip()
    if not addr or not csrf:
        raise RuntimeError("Missing ANTIGRAVITY_LS_ADDRESS or ANTIGRAVITY_CSRF_TOKEN in environment")

    url = f"http://{addr}/product.v1.ConversationService/{method}"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Connect-Protocol-Version": "1",
            "x-antigravity-csrf-token": csrf,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"ConversationService/{method} HTTP {exc.code}: {body}") from exc


def build_child_prompt(
    batch_id: str,
    project_name: str,
    project_dir: Path,
    final_dir: Path,
    facts_summary: dict[str, Any],
    angle: dict[str, Any],
    credit_cap: int,
    max_slots: int,
    notes: str = "",
) -> str:
    ip_profile = facts_summary.get("recommended_ip_profile", "Role_Alien_Observer_A_with_Office_Partner")
    specs = ", ".join(facts_summary.get("detected_specs", [])[:12]) or "见 product_facts.json"
    prices = ", ".join(facts_summary.get("detected_prices", [])[:8]) or "见 product_facts.json"
    ban_hits = ", ".join(facts_summary.get("source_blacklist_hits", [])) or "无"
    product_image = facts_summary.get("product_image") or ""
    img_hint = product_image or f"从 {project_dir / '04_后期贴片与音频' / 'product_assets'} 选用最清晰实拍主图"

    return (
        f"你是全自动视频工厂批次 `{batch_id}` 的独立生产窗口（**`--autonomous` 全自动免人工闸口模式**）。\n"
        f"请严格读取 `viral-copywriting`、`alien-video-director` 与 `viral-video-pipeline` 技能，独立完成以下单品的全流程生产与归档，**中途禁止停下等待人工回复确认**：\n\n"
        f"### 一、生产靶点与分配角标（严禁撞车）\n"
        f"- **项目目录**：`{project_dir}`\n"
        f"- **最终归档目录**：`{final_dir}`\n"
        f"- **产品名称**：{facts_summary.get('product_name', project_name)}\n"
        f"- **指定 IP 角色组合**：`{ip_profile}`（位于 `{IP_LIBRARY_DIR / ip_profile}`）\n"
        f"- **实拍产品参考图**：`{img_hint}`\n"
        f"- **已提取事实摘要**（详表见 `{project_dir / '01_剧本与分镜' / 'product_facts.json'}`）：规格 `{specs}`；价格 `{prices}`；原稿高危禁用词提醒 `{ban_hits}`\n"
        f"- **本条专属爆款切入角（总控强制防撞车配额）**：\n"
        f"  - 开场钩子 `{angle['hook_id']} {angle['hook_name']}`：{angle['hook_skeleton']}\n"
        f"  - 核心比喻 `{angle['metaphor_id']} {angle['metaphor_name']}`：痛点=`{angle['pain_metaphor']}` ｜ 壁垒=`{angle['barrier_metaphor']}`\n"
        + (f"- **附加要求**：{notes}\n" if notes else "")
        + "\n### 二、端到端全自动执行规则（免闸门）\n"
        "1. **自动写稿 + 合规自愈 + 跨项目查重**：写出 4 幕完整口播（纯汉字 `6.0–6.8 字/秒`，严禁照抄上面原稿禁用词）。执行 `copy_rotation_pool.py --sanitize` 清零全部违禁词，并执行 `copy_rotation_pool.py --cross-dedup` 确保与最近 10 个项目 4-gram 重合率 `< 12%`。定稿写入 `01_剧本与分镜/00_原脚本核对稿.md`。\n"
        "2. **分镜与提示词校验**：按 `20 镜交替防空墙`（`3.5s` 左留白 ↔ `3.5s` 全屏奇观/双人反转）设计 `01_四幕高燃剧情与运镜设计.md` 与 `S01–S04_prompt.txt`，跑通 `validate_prompts.py` + `--dry-run`（0 报错）。\n"
        f"3. **并线限流生片与预算熔断**：设置单条视频与封面总积分上限 **`{credit_cap}` 积分**（总控并发槽位上限 `FACTORY_MAX_JIMENG_SLOTS={max_slots}` 已由 `run_dreamina_batch.py` 自动排队托管，禁止绕过直呼底层 CLI），先 `S01` 冒烟核验再并线 `S02–S04`。\n"
        "4. **务实联审与 0 积分挽救**：用 `read_file` 亲查接触表与成片音画；局部偏音优先用 `patch_audio_indextts.py`（已内置 GPU 互斥锁）零积分修补；每幕硬崩最多自动重跑 `1` 次，若仍未过审立即停机并在 `job_state.json` 写入 `factory_status = \"NEEDS_REVIEW\"`（严禁无限重试烧积分）。\n"
        "5. **后期双视频 + Codex 双封面 + 视频号发布包 + 归档**：运行 `extract_whisper_words.py`、`build_overlays.py`、`build_final_edit.py` 导出 `16:9` 与 `9:16`；调用 `dispatch_codex.py` + `render_cover.py` 出 `3:4` 与 `4:3` 封面；运行 `build_publish_pack.py` 生成零违禁词视频号标题/简介/标签；全部 5 件交付物同步复制至上述最终归档目录并核验 SHA-256，最后将 `job_state.json` 的 `factory_status` 设为 `\"COMPLETED\"`。\n"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Autonomous multi-window video factory dispatcher.")
    parser.add_argument("--batch-plan", required=True, help="JSON file defining batch_id, budget, and tasks")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true", help="Pre-flight check, parse briefs, preview prompts (0 spawn, 0 credits)")
    mode.add_argument("--spawn", action="store_true", help="Initialize projects, allocate angles, and open worker conversations")
    parser.add_argument("--profile", default="default")
    parser.add_argument("--region", default="cn")
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    plan = json.loads(Path(args.batch_plan).read_text(encoding="utf-8"))
    batch_id = str(plan.get("batch_id") or datetime.datetime.now().strftime("batch_%Y%m%d_%H%M%S"))
    tasks = plan.get("tasks") or []
    if not tasks:
        raise ValueError("batch_plan['tasks'] must contain at least 1 task")
    if len(tasks) > 8:
        raise ValueError(f"Safety limit: max 8 concurrent worker windows per batch (got {len(tasks)})")

    total_budget = int(plan.get("total_credit_budget", len(tasks) * 350))
    min_balance = int(plan.get("min_remaining_balance", 2000))
    max_slots = max(1, min(3, int(plan.get("max_jimeng_slots", 2))))
    model_choice = str(plan.get("model", "pro"))

    # 1. Pre-flight Auth, Credit Pool & OAuth TTL checks
    available_credits = get_dreamina_credits(args.profile, args.region)
    if available_credits - total_budget < min_balance:
        raise RuntimeError(
            f"Budget blocked: available={available_credits}, batch_budget={total_budget}, min_remaining={min_balance}"
        )
    ttl = fg.check_oauth_ttl(min_minutes=35, profile=args.profile, region=args.region)
    if args.spawn and not ttl.get("ok"):
        raise RuntimeError(f"Dreamina OAuth TTL too low or expired ({ttl}); re-login before starting autonomous batch.")

    ls_ready = bool(os.environ.get("ANTIGRAVITY_LS_ADDRESS") and os.environ.get("ANTIGRAVITY_CSRF_TOKEN"))
    if args.spawn and not ls_ready:
        raise RuntimeError("Missing ANTIGRAVITY_LS_ADDRESS or ANTIGRAVITY_CSRF_TOKEN; cannot call CreateConversation.")

    date_tag = datetime.datetime.now().strftime("%Y%m%d")
    batch_work_dir = FACTORY_DIR / batch_id
    if args.spawn:
        batch_work_dir.mkdir(parents=True, exist_ok=True)

    # 2. Parse briefs first so audience routing feeds into hook allocation
    parsed_tasks: list[dict[str, Any]] = []
    for idx, t in enumerate(tasks, start=1):
        pname = str(t.get("product_name") or f"产品_{idx}")
        brief_path = Path(t["brief_file"]) if t.get("brief_file") else None
        slug = sanitize_slug(pname)
        proj_name = str(t.get("project_name") or f"{date_tag}_{slug}")
        proj_dir = PROJECTS_DIR / proj_name
        final_dir = FINAL_ARCHIVE_ROOT / proj_name

        if brief_path is not None:
            media_out = (proj_dir / "04_后期贴片与音频" / "product_assets") if args.spawn else None
            facts = ppb.analyze_brief(brief_path, product_name=pname, extract_media_dir=media_out)
        else:
            aud = str(t.get("audience") or "熬夜职场打工人")
            _, default_ip, _ = ppb.route_audience_and_ip(aud + " " + pname)
            facts = {
                "product_name": pname,
                "detected_specs": [],
                "detected_prices": [],
                "source_blacklist_hits": [],
                "audience_profile": aud,
                "recommended_ip_profile": str(t.get("ip_profile") or default_ip),
                "extracted_images": [],
            }
        if t.get("audience"):
            facts["audience_profile"] = str(t["audience"])
        if t.get("ip_profile"):
            facts["recommended_ip_profile"] = str(t["ip_profile"])
        if t.get("product_image"):
            facts["product_image"] = str(t["product_image"])
        elif facts.get("extracted_images"):
            facts["product_image"] = facts["extracted_images"][0]["file"]

        default_cap = total_budget // len(tasks)
        parsed_tasks.append(
            {
                "index": idx,
                "project_name": proj_name,
                "project_dir": proj_dir,
                "final_dir": final_dir,
                "facts": facts,
                "credit_cap": int(t.get("credit_cap", default_cap)),
                "notes": str(t.get("notes", "")),
            }
        )

    # 3. Allocate strictly distinct hooks & metaphors across batch
    aud_list = [pt["facts"]["audience_profile"] for pt in parsed_tasks]
    alloc_res = crp.allocate_batch_angles(batch_id, len(parsed_tasks), audiences=aud_list, dry_run=args.dry_run)
    assigned_angles = alloc_res["assigned"]

    # 4. Dry-run OR live project init + CreateConversation spawn
    dispatched: list[dict[str, Any]] = []
    project_id_env = os.environ.get("ANTIGRAVITY_PROJECT_ID", "").strip()
    parent_conv_id = os.environ.get("ANTIGRAVITY_CONVERSATION_ID", "").strip()

    for pt, angle in zip(parsed_tasks, assigned_angles):
        proj_dir = pt["project_dir"]
        prompt_text = build_child_prompt(
            batch_id=batch_id,
            project_name=pt["project_name"],
            project_dir=proj_dir,
            final_dir=pt["final_dir"],
            facts_summary=pt["facts"],
            angle=angle,
            credit_cap=pt["credit_cap"],
            max_slots=max_slots,
            notes=pt["notes"],
        )
        entry: dict[str, Any] = {
            "index": pt["index"],
            "project_name": pt["project_name"],
            "project_dir": str(proj_dir),
            "final_dir": str(pt["final_dir"]),
            "product_name": pt["facts"]["product_name"],
            "audience_profile": pt["facts"]["audience_profile"],
            "ip_profile": pt["facts"]["recommended_ip_profile"],
            "hook_id": angle["hook_id"],
            "metaphor_id": angle["metaphor_id"],
            "credit_cap": pt["credit_cap"],
        }

        if args.dry_run:
            entry["dry_run"] = True
            entry["prompt_chars"] = len(prompt_text)
            dispatched.append(entry)
            continue

        # Live spawn: initialize project directories & write product_facts.json + factory config
        init_cmd = [
            sys.executable,
            str(PIPELINE_SCRIPTS_DIR / "init_project.py"),
            "--project-name",
            pt["project_name"],
            "--ip-profile",
            pt["facts"]["recommended_ip_profile"],
            "--single-ceiling",
            "120",
            "--batch-ceiling",
            str(pt["credit_cap"]),
        ]
        subprocess.run(init_cmd, check=True, capture_output=True, text=True, encoding="utf-8")

        facts_path = proj_dir / "01_剧本与分镜" / "product_facts.json"
        facts_path.write_text(json.dumps(pt["facts"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        js_path = proj_dir / "03_即梦原始素材" / "job_state.json"
        if js_path.is_file():
            js_data = json.loads(js_path.read_text(encoding="utf-8"))
            js_data["factory_batch_id"] = batch_id
            js_data["factory_status"] = "DISPATCHED"
            js_data["assigned_angle"] = angle
            js_data["max_jimeng_slots"] = max_slots
            js_path.write_text(json.dumps(js_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        conv_payload: dict[str, Any] = {
            "title": f"【工厂产线 #{pt['index']}】{pt['facts']['product_name']}",
            "model": model_choice,
            "tags": ["video-factory", batch_id],
            "prompt": [{"text": prompt_text}],
        }
        if project_id_env:
            conv_payload["projectId"] = project_id_env

        conv_resp = call_conversation_service("CreateConversation", conv_payload)
        conv_obj = conv_resp.get("conversation") or {}
        conv_id = conv_obj.get("id", "")

        entry["conversation_id"] = conv_id
        entry["spawned_at"] = now_iso()
        dispatched.append(entry)

    result = {
        "ok": True,
        "mode": "dry_run" if args.dry_run else "spawn",
        "batch_id": batch_id,
        "parent_conversation_id": parent_conv_id,
        "conversation_service_ready": ls_ready,
        "available_credits": available_credits,
        "total_credit_budget": total_budget,
        "max_jimeng_slots": max_slots,
        "oauth_ttl": ttl,
        "tasks": dispatched,
    }

    if args.spawn:
        state_file = batch_work_dir / "batch_state.json"
        state_file.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        result["batch_state_file"] = str(state_file)

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
