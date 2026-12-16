"""Generate compliant WeChat Channels (视频号) publishing pack and machine-readable metadata."""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any

SLIDE9_BAN_WORDS = [
    "保肝",
    "护肝",
    "排毒",
    "解毒",
    "清热解毒",
    "疏肝利胆",
    "抗氧化",
    "新陈代谢",
    "修复",
    "治愈",
    "抗炎",
    "活血",
    "镇静",
    "安神",
    "养脑",
    "补血",
    "防癌",
    "止脱",
    "生发",
    "脱发",
    "便秘",
    "内分泌",
    "荷尔蒙",
    "消炎",
    "治疗",
    "杀菌",
    "抗菌",
    "消除疲劳",
]

AD_LAW_BAN_WORDS = [
    "第一",
    "国家级",
    "顶级",
    "最强",
    "绝对",
    "根治",
    "特效",
    "神效",
    "包治",
    "100%有效",
    "全网最低",
]


def visible_char_count(text: str) -> int:
    return len(re.findall(r"[\u4e00-\u9fffA-Za-z0-9]", text))


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def normalize_tag(tag: str) -> str:
    t = tag.strip()
    if not t:
        return ""
    return t if t.startswith("#") else f"#{t}"


def scan_blacklist(fields: dict[str, Any], blacklist: list[str]) -> list[dict[str, str]]:
    hits: list[dict[str, str]] = []
    for key, val in fields.items():
        if isinstance(val, list):
            texts = [(f"{key}[{i}]", str(x)) for i, x in enumerate(val)]
        else:
            texts = [(key, str(val or ""))]
        for label, txt in texts:
            for word in blacklist:
                if word and word in txt:
                    hits.append({"field": label, "word": word})
    return hits


def render_markdown(data: dict[str, Any], meta: dict[str, Any]) -> str:
    tags_line = " ".join(meta["hashtags"])
    alt_lines = "\n".join(f"- 备选 {i + 1}（{visible_char_count(t)} 字）：`{t}`" for i, t in enumerate(meta["alt_titles"]))
    if not alt_lines:
        alt_lines = "- （无备选短标题）"

    lines = [
        f"# {data.get('project_name', '视频号发布包')} · 视频号发布包（零违禁词校验通过）",
        "",
        f"> **产品名称**：{data.get('product_name', '')}  ",
        f"> **生成时间**：{meta['generated_at']}  ",
        f"> **合规模检**：违禁词 `0` 命中（已核验 Slide-9 功效红线 + 广告法极限词）",
        "",
        "---",
        "",
        "## 一、视频号短标题（可直接复制，≤16 有效字卡片零截断）",
        "",
        f"- **主推短标题（{meta['title_visible_chars']} 有效字 / {len(meta['title'])} 字符）**：`{meta['title']}`",
        alt_lines,
        "",
        "---",
        "",
        "## 二、视频号简介 / 描述文案（含带货标签，一键全选复制）",
        "",
        "### 1. 精简爆款版（推荐直接粘进视频号描述框）",
        "",
        "```text",
        f"{meta['short_desc']}\n\n{tags_line}",
        "```",
        "",
        "### 2. 卖点详实版（适合挂车卡片配合）",
        "",
        "```text",
        f"{meta['long_desc']}\n\n{tags_line}",
        "```",
        "",
        "---",
        "",
        "## 三、视频号精准流量标签（已格式标准化，共 "
        f"{len(meta['hashtags'])} 个）",
        "",
        "```text",
        tags_line,
        "```",
        "",
        "---",
        "",
        "## 四、评论区置顶首评（建议发布后 1 分钟内作者自评置顶）",
        "",
        "```text",
        meta["pinned_comment"],
        "```",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate & build WeChat Channels (视频号) publishing pack.")
    parser.add_argument("--input-json", required=True, help="Input JSON describing title, descriptions, hashtags, pinned_comment")
    parser.add_argument("--out-md", required=True, help="Output Markdown file path")
    parser.add_argument("--out-json", required=True, help="Output metadata JSON path")
    parser.add_argument("--copy-to", help="Optional final archive directory to copy both files into with SHA-256 verification")
    parser.add_argument("--extra-ban-words", default="", help="Comma-separated extra banned words")
    parser.add_argument("--max-title-visible", type=int, default=16, help="Max visible CJK/alnum chars for primary title (default 16)")
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    in_path = Path(args.input_json)
    data = json.loads(in_path.read_text(encoding="utf-8"))

    title = str(data.get("title", "")).strip()
    alt_titles = [str(x).strip() for x in (data.get("alt_titles") or []) if str(x).strip()]
    short_desc = str(data.get("short_desc", "")).strip()
    long_desc = str(data.get("long_desc", "")).strip() or short_desc
    pinned_comment = str(data.get("pinned_comment", "")).strip()
    hashtags = [normalize_tag(str(x)) for x in (data.get("hashtags") or []) if str(x).strip()]

    if not title:
        raise ValueError("Missing required 'title' in input JSON")
    if not short_desc:
        raise ValueError("Missing required 'short_desc' in input JSON")
    if not (5 <= len(hashtags) <= 8):
        raise ValueError(f"Expected 5-8 hashtags for WeChat Channels, got {len(hashtags)}: {hashtags}")

    vis_chars = visible_char_count(title)
    if vis_chars > args.max_title_visible or len(title) > 20:
        raise ValueError(
            f"Primary title too long for card display ({vis_chars} visible / {len(title)} raw chars; max {args.max_title_visible} visible / 20 raw): {title}"
        )

    extra = [w.strip() for w in args.extra_ban_words.split(",") if w.strip()]
    blacklist = sorted(set(SLIDE9_BAN_WORDS + AD_LAW_BAN_WORDS + extra))

    check_fields = {
        "title": title,
        "alt_titles": alt_titles,
        "short_desc": short_desc,
        "long_desc": long_desc,
        "hashtags": hashtags,
        "pinned_comment": pinned_comment,
    }
    hits = scan_blacklist(check_fields, blacklist)
    if hits:
        print(json.dumps({"ok": False, "blacklist_hits": hits}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 2

    meta = {
        "project_name": data.get("project_name", ""),
        "product_name": data.get("product_name", ""),
        "generated_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "title": title,
        "title_visible_chars": vis_chars,
        "alt_titles": alt_titles,
        "short_desc": short_desc,
        "long_desc": long_desc,
        "hashtags": hashtags,
        "pinned_comment": pinned_comment,
        "blacklist_checked_count": len(blacklist),
        "blacklist_hits": [],
    }

    out_md = Path(args.out_md)
    out_json = Path(args.out_json)
    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_json.parent.mkdir(parents=True, exist_ok=True)

    md_text = render_markdown(data, meta)
    out_md.write_text(md_text, encoding="utf-8")
    out_json.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    copied: list[dict[str, str]] = []
    if args.copy_to:
        dst_dir = Path(args.copy_to)
        dst_dir.mkdir(parents=True, exist_ok=True)
        for src in (out_md, out_json):
            dst = dst_dir / src.name
            shutil.copy2(src, dst)
            hs, hd = sha256_file(src), sha256_file(dst)
            if hs != hd:
                raise RuntimeError(f"SHA-256 mismatch copying {src.name} to {dst}")
            copied.append({"file": str(dst), "sha256": hd})

    print(
        json.dumps(
            {
                "ok": True,
                "out_md": str(out_md),
                "out_json": str(out_json),
                "title_visible_chars": vis_chars,
                "hashtag_count": len(hashtags),
                "blacklist_checked_count": len(blacklist),
                "blacklist_hits": [],
                "copied": copied,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
