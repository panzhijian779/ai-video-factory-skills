"""Hook/metaphor rotation registry, Slide-9/Ad-law auto-sanitizer, cross-project dedup, and metrics feedback."""

from __future__ import annotations
import os

import argparse
import datetime
import json
import re
import sys
from pathlib import Path
from typing import Any

REGISTRY_PATH = Path(
    r"<STUDIO_ROOT>\00_知识库_长期进化\L3_拆片观察池_Staging\copy_rotation_registry.json"
)
PROJECTS_DIR = Path(os.environ.get("AI_VIDEO_STUDIO_ROOT", str(Path.home() / "AI_Video_Factory"))) / "03_项目工程_Projects"
CONCEPT_RE = re.compile(r"[\u4e00-\u9fffA-Za-z0-9]+")

SAFE_REPLACEMENTS = {
    "清热解毒": "清润降火气",
    "疏肝利胆": "减轻日常负荷",
    "消除疲劳": "赶走疲惫感",
    "新陈代谢": "身体日常节律运转",
    "100%有效": "实打实看得到的",
    "抗氧化": "抵御日常氧化消耗",
    "内分泌": "日常内在节律",
    "荷尔蒙": "内在平衡状态",
    "全网最低": "厂发高性价比",
    "国家级": "高标准严选",
    "保肝": "减少熬夜透支负担",
    "护肝": "减少熬夜透支负担",
    "排毒": "帮助轻松顺畅",
    "解毒": "缓解饮食重口负担",
    "修复": "温和细心养护",
    "治愈": "稳步调整状态",
    "抗炎": "温柔舒缓",
    "消炎": "舒缓不适感",
    "活血": "让状态更顺畅",
    "镇静": "温和放松",
    "安神": "安心舒缓",
    "养脑": "让思路更清醒",
    "补血": "补足好气色",
    "防癌": "日常基础防护",
    "止脱": "强韧发丝养护",
    "生发": "头皮发丝养护",
    "脱发": "掉发尴尬困扰",
    "便秘": "上厕所费劲卡壳",
    "治疗": "针对性日常调理",
    "杀菌": "洁净防护",
    "抗菌": "温和防护",
    "第一": "头部爆款优选",
    "顶级": "高配用心版本",
    "最强": "硬核协同版本",
    "绝对": "真真正正",
    "根治": "科学长期打底",
    "特效": "协同进阶",
    "神效": "省心高效",
    "包治": "省心补齐",
}

ALL_BAN_WORDS = sorted(SAFE_REPLACEMENTS.keys(), key=len, reverse=True)

DEFAULT_HOOKS = [
    {"id": "H01", "name": "凌晨续杯截停式", "skeleton": "物理动作抢停坏习惯（如按死冰美式/抢走宵夜）+ 电量/警报可视化截停", "audiences": ["熬夜职场打工人", "通用"], "weight": 1.0},
    {"id": "H02", "name": "镜前垮脸暴击式", "skeleton": "高对比冷光镜前近景放大早起倦容/状态掉线 + 外星人冷峻破门亮扫描仪", "audiences": ["熟龄轻奢保养", "通用"], "weight": 1.0},
    {"id": "H03", "name": "购物车最后1秒拦单式", "skeleton": "正要下单高溢价平替/单品前一秒被科幻光束截胡 + 揭开配方偷工减料猫腻", "audiences": ["通用", "熟龄轻奢保养"], "weight": 1.0},
    {"id": "H04", "name": "餐桌外卖盒突袭式", "skeleton": "桌上油腻外卖堆如小山 + 外星人打开体内能量漏斗实验打脸「顿顿吃哪会缺」", "audiences": ["青年重口饮食", "熬夜职场打工人"], "weight": 1.0},
    {"id": "H05", "name": "工位断电机器人反讽式", "skeleton": "主角打哈欠如断电机器卡顿瘫椅 + 外星人弹出日常微营养亏空雷达", "audiences": ["熬夜职场打工人"], "weight": 1.0},
    {"id": "H06", "name": "闺蜜/同事私下追问悬念式", "skeleton": "同龄人悄悄追问「最近状态怎么亮了这么多」 + 反转拆解不是昂贵表面护理", "audiences": ["熟龄轻奢保养", "通用"], "weight": 1.0},
    {"id": "H07", "name": "超市果蔬账单算账吓退式", "skeleton": "主角豪言多吃水果就行 → 天降具体斤数实物山瞬间掩埋主角", "audiences": ["通用", "熬夜职场打工人", "青年重口饮食"], "weight": 1.0},
    {"id": "H08", "name": "外星母星扫描异常误判式", "skeleton": "外星人把普通生活场景误判为「高危损耗状态」，强迫式硬核科普纠偏", "audiences": ["通用"], "weight": 1.0},
    {"id": "H09", "name": "旧空瓶对比魔术升维式", "skeleton": "随手捏瘪旧空瓶对比新装加量实拍瓶，用视觉差制造物超所值第一眼钩子", "audiences": ["通用", "熬夜职场打工人"], "weight": 1.0},
    {"id": "H10", "name": "早高峰通勤打盹失重式", "skeleton": "地铁扶手突然歪头惊醒转场 + 揭开精力透支背后的高频消耗漏洞", "audiences": ["熬夜职场打工人"], "weight": 1.0},
    {"id": "H11", "name": "化妆台瓶瓶罐罐推翻式", "skeleton": "推开满桌徒劳的高价瓶罐 + 点透外抹不如内里搭子协同给足底层支撑", "audiences": ["熟龄轻奢保养"], "weight": 1.0},
    {"id": "H12", "name": "实验室极速拆表质检式", "skeleton": "FPV 直冲进产品配方表底层，把隐形添加与协同成分拆成直观机械协同阵", "audiences": ["通用", "青年重口饮食"], "weight": 1.0},
]

DEFAULT_METAPHORS = [
    {"id": "M01", "name": "1%红闪快充电池+漏气孔", "pain": "提神只是虚电泡，边冲边漏", "barrier": "两米果蔬山斤数实物砸桌", "audiences": ["熬夜职场打工人", "通用"]},
    {"id": "M02", "name": "老房子砖瓦里子vs刷白漆", "pain": "表面涂抹不养里子", "barrier": "工厂流水线直发降维打击", "audiences": ["熟龄轻奢保养"]},
    {"id": "M03", "name": "单兵作战vs五大金刚协同方阵", "pain": "单补一味吸收受限", "barrier": "多束微光聚合进小颗粒", "audiences": ["通用", "熬夜职场打工人"]},
    {"id": "M04", "name": "卡壳齿轮工厂停摆警报", "pain": "人体无法自己生产全靠外部投喂", "barrier": "一天所需食物摆满整个办公桌", "audiences": ["熬夜职场打工人", "通用"]},
    {"id": "M05", "name": "堵车隧道与润滑油通道", "pain": "重油重盐像给能量通道添堵", "barrier": "极微米清润光流疏通可视化", "audiences": ["青年重口饮食", "通用"]},
    {"id": "M06", "name": "硬币拆算日常开销天平", "pain": "以为加料加量必然高价劝退", "barrier": "大厂直发日均不到几毛实体对比", "audiences": ["通用"]},
    {"id": "M07", "name": "沙漏加速流失计时器", "pain": "熬夜盯着屏幕营养倍速漏沙", "barrier": "精准配方锁水蓄能玻璃舱", "audiences": ["熬夜职场打工人", "熟龄轻奢保养"]},
    {"id": "M08", "name": "透明雨伞挡风浪护盾", "pain": "换季熬夜状态一碰就脆", "barrier": "多维营养矩阵联合护航盾", "audiences": ["通用", "熟龄轻奢保养"]},
]


def now_iso() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def load_or_init_registry(path: Path = REGISTRY_PATH) -> dict[str, Any]:
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    reg = {
        "updated_at": now_iso(),
        "hooks": [
            {
                **h,
                "used_count": 0,
                "last_used_at": "",
                "metrics": {"avg_completion": 0.0, "avg_ctr": 0.0, "avg_conversion": 0.0, "samples": 0},
            }
            for h in DEFAULT_HOOKS
        ],
        "metaphors": [{**m, "used_count": 0, "last_used_at": "", "weight": 1.0} for m in DEFAULT_METAPHORS],
        "allocations": [],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(reg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return reg


def save_registry(reg: dict[str, Any], path: Path = REGISTRY_PATH) -> None:
    reg["updated_at"] = now_iso()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(reg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def allocate_batch_angles(
    batch_id: str,
    count: int,
    audiences: list[str] | None = None,
    dry_run: bool = False,
    path: Path = REGISTRY_PATH,
) -> dict[str, Any]:
    reg = load_or_init_registry(path)
    hooks = reg["hooks"]
    metaphors = reg["metaphors"]
    if count > len(hooks):
        raise ValueError(f"Requested {count} distinct hooks, but pool has {len(hooks)}")

    used_h: set[str] = set()
    used_m: set[str] = set()
    assigned: list[dict[str, Any]] = []

    for idx in range(count):
        aud = audiences[idx] if audiences and idx < len(audiences) else "通用"

        def _hook_score(h: dict[str, Any]) -> tuple[int, int, float]:
            aud_match = 0 if (aud in h.get("audiences", []) or "通用" in h.get("audiences", [])) else 1
            return (int(h.get("used_count", 0)), aud_match, -float(h.get("weight", 1.0)))

        def _meta_score(m: dict[str, Any]) -> tuple[int, int, float]:
            aud_match = 0 if (aud in m.get("audiences", []) or "通用" in m.get("audiences", [])) else 1
            return (int(m.get("used_count", 0)), aud_match, -float(m.get("weight", 1.0)))

        avail_h = [h for h in hooks if h["id"] not in used_h]
        chosen_h = min(avail_h, key=_hook_score)
        used_h.add(chosen_h["id"])

        avail_m = [m for m in metaphors if m["id"] not in used_m] or metaphors
        chosen_m = min(avail_m, key=_meta_score)
        used_m.add(chosen_m["id"])

        assigned.append(
            {
                "slot_index": idx + 1,
                "target_audience": aud,
                "hook_id": chosen_h["id"],
                "hook_name": chosen_h["name"],
                "hook_skeleton": chosen_h["skeleton"],
                "metaphor_id": chosen_m["id"],
                "metaphor_name": chosen_m["name"],
                "pain_metaphor": chosen_m["pain"],
                "barrier_metaphor": chosen_m["barrier"],
            }
        )

        if not dry_run:
            chosen_h["used_count"] = int(chosen_h.get("used_count", 0)) + 1
            chosen_h["last_used_at"] = now_iso()
            chosen_m["used_count"] = int(chosen_m.get("used_count", 0)) + 1
            chosen_m["last_used_at"] = now_iso()

    if not dry_run:
        reg.setdefault("allocations", []).append({"batch_id": batch_id, "created_at": now_iso(), "items": assigned})
        save_registry(reg, path)

    return {"ok": True, "batch_id": batch_id, "dry_run": dry_run, "assigned": assigned}


def sanitize_text(text: str) -> dict[str, Any]:
    updated = text
    replacements: list[dict[str, str]] = []
    for bad in ALL_BAN_WORDS:
        if bad in updated:
            safe = SAFE_REPLACEMENTS[bad]
            count = updated.count(bad)
            updated = updated.replace(bad, safe)
            replacements.append({"banned": bad, "replaced_with": safe, "count": str(count)})

    remaining = [w for w in ALL_BAN_WORDS if w in updated]
    return {
        "ok": len(remaining) == 0,
        "replacements": replacements,
        "remaining_hits": remaining,
        "sanitized_text": updated,
    }


def _normalize_cjk(text: str) -> str:
    return "".join(CONCEPT_RE.findall(text))


def _ngrams(s: str, n: int = 4) -> set[str]:
    if len(s) < n:
        return set()
    return {s[i : i + n] for i in range(len(s) - n + 1)}


def _extract_spoken_only(script_md: str) -> str:
    # Grab quoted lines 「...」 or “...” if present; else full cleaned text
    quotes = re.findall(r"[「“]([^」”]+)[」”]", script_md)
    if quotes:
        return _normalize_cjk("".join(quotes))
    return _normalize_cjk(script_md)


def check_cross_project_dedup(
    candidate_text: str,
    history_dir: Path = PROJECTS_DIR,
    max_projects: int = 10,
    max_overlap: float = 0.12,
) -> dict[str, Any]:
    cand_norm = _extract_spoken_only(candidate_text)
    cand_grams = _ngrams(cand_norm, 4)

    script_files: list[Path] = []
    if history_dir.is_dir():
        for p in history_dir.iterdir():
            cand = p / "01_剧本与分镜" / "00_原脚本核对稿.md"
            if cand.is_file():
                script_files.append(cand)
    script_files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    script_files = script_files[:max_projects]

    comparisons: list[dict[str, Any]] = []
    flagged: list[str] = []
    for sf in script_files:
        hist_norm = _extract_spoken_only(sf.read_text(encoding="utf-8", errors="replace"))
        hist_grams = _ngrams(hist_norm, 4)
        overlap = len(cand_grams & hist_grams) / max(1, len(cand_grams))
        proj_name = sf.parent.parent.name
        is_high = overlap >= max_overlap
        if is_high:
            flagged.append(proj_name)
        comparisons.append({"project": proj_name, "four_gram_overlap": round(overlap, 4), "flagged": is_high})

    return {
        "ok": len(flagged) == 0,
        "candidate_chars": len(cand_norm),
        "compared_projects": len(comparisons),
        "threshold": max_overlap,
        "flagged_projects": flagged,
        "comparisons": comparisons,
    }


def record_metrics(hook_id: str, completion: float, ctr: float, conversion: float = 0.0, path: Path = REGISTRY_PATH) -> dict[str, Any]:
    reg = load_or_init_registry(path)
    target = next((h for h in reg["hooks"] if h["id"] == hook_id), None)
    if not target:
        raise KeyError(f"Unknown hook_id: {hook_id}")
    m = target.setdefault("metrics", {"avg_completion": 0.0, "avg_ctr": 0.0, "avg_conversion": 0.0, "samples": 0})
    n = int(m.get("samples", 0))
    m["avg_completion"] = round((m["avg_completion"] * n + completion) / (n + 1), 4)
    m["avg_ctr"] = round((m["avg_ctr"] * n + ctr) / (n + 1), 4)
    m["avg_conversion"] = round((m["avg_conversion"] * n + conversion) / (n + 1), 4)
    m["samples"] = n + 1
    # Adaptive weight nudged by real engagement
    target["weight"] = round(max(0.5, min(2.5, 0.8 + m["avg_completion"] * 1.2 + m["avg_ctr"] * 2.0)), 3)
    save_registry(reg, path)
    return {"ok": True, "hook": target}


def main() -> int:
    parser = argparse.ArgumentParser(description="Hook/metaphor rotation pool, sanitizer, cross-dedup, and metrics ledger.")
    parser.add_argument("--allocate", action="store_true")
    parser.add_argument("--batch-id", default="manual_batch")
    parser.add_argument("--count", type=int, default=3)
    parser.add_argument("--audiences", default="", help="Comma-separated audience profiles per slot")
    parser.add_argument("--dry-run", action="store_true")

    parser.add_argument("--sanitize", action="store_true")
    parser.add_argument("--text")
    parser.add_argument("--text-file")
    parser.add_argument("--out-file")

    parser.add_argument("--cross-dedup", action="store_true")
    parser.add_argument("--candidate")
    parser.add_argument("--max-projects", type=int, default=10)
    parser.add_argument("--max-overlap", type=float, default=0.12)

    parser.add_argument("--record-metrics", action="store_true")
    parser.add_argument("--hook-id")
    parser.add_argument("--completion", type=float, default=0.0)
    parser.add_argument("--ctr", type=float, default=0.0)
    parser.add_argument("--conversion", type=float, default=0.0)
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    if args.allocate:
        auds = [x.strip() for x in args.audiences.split(",") if x.strip()] if args.audiences else None
        res = allocate_batch_angles(args.batch_id, args.count, auds, dry_run=args.dry_run)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if args.sanitize:
        txt = args.text if args.text is not None else Path(args.text_file).read_text(encoding="utf-8")
        res = sanitize_text(txt)
        if args.out_file:
            Path(args.out_file).write_text(res["sanitized_text"], encoding="utf-8")
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["ok"] else 2

    if args.cross_dedup:
        if not args.candidate:
            raise ValueError("--cross-dedup requires --candidate <path_or_text>")
        cp = Path(args.candidate)
        txt = cp.read_text(encoding="utf-8") if cp.is_file() else args.candidate
        res = check_cross_project_dedup(txt, max_projects=args.max_projects, max_overlap=args.max_overlap)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["ok"] else 2

    if args.record_metrics:
        if not args.hook_id:
            raise ValueError("--record-metrics requires --hook-id")
        res = record_metrics(args.hook_id, args.completion, args.ctr, args.conversion)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
