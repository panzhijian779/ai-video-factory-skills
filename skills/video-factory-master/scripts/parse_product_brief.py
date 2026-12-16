"""Stdlib-only PPTX / DOCX / TXT / MD / JSON product brief parser and IP audience router."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

SLIDE9_BAN_WORDS = [
    "保肝", "护肝", "排毒", "解毒", "清热解毒", "疏肝利胆", "抗氧化", "新陈代谢",
    "修复", "治愈", "抗炎", "活血", "镇静", "安神", "养脑", "补血", "防癌",
    "止脱", "生发", "脱发", "便秘", "内分泌", "荷尔蒙", "消炎", "治疗",
    "杀菌", "抗菌", "消除疲劳",
]

AD_LAW_BAN_WORDS = [
    "第一", "国家级", "顶级", "最强", "绝对", "根治", "特效", "神效", "包治", "100%有效", "全网最低",
]

AUDIENCE_RULES = [
    {
        "audience": "熬夜职场打工人",
        "ip_profile": "Role_Alien_Observer_A_with_Office_Partner",
        "keywords": ["熬夜", "加班", "打工人", "咖啡", "冰美式", "犯困", "外卖", "B族", "牛磺酸", "水飞蓟", "上班", "精力"],
    },
    {
        "audience": "熟龄轻奢保养",
        "ip_profile": "Role_Alien_Observer_B_with_Mature_Partner",
        "keywords": ["烟酰胺", "维C", "维E", "胶原", "抗衰", "抗初老", "熟龄", "贵妇", "护肤", "气色", "透亮", "35+", "美容院"],
    },
    {
        "audience": "青年重口饮食",
        "ip_profile": "Role_Alien_Observer_A_with_Youth_Partner",
        "keywords": ["肠道", "益生菌", "火锅", "烧烤", "重口", "油腻", "奶茶", "外卖党", "腹胀", "消化"],
    },
    {
        "audience": "日常大众科普",
        "ip_profile": "Role_Alien_Observer_A_with_Office_Partner",
        "keywords": ["维生素", "矿物质", "钙", "营养", "补剂", "日常"],
    },
]


def _extract_xml_texts(raw_xml: bytes) -> list[str]:
    root = ET.fromstring(raw_xml)
    chunks: list[str] = []
    for elem in root.iter():
        if elem.text and elem.text.strip():
            chunks.append(elem.text.strip())
    return chunks


def parse_pptx(path: Path, extract_media_dir: Path | None) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    sections: list[dict[str, Any]] = []
    images: list[dict[str, Any]] = []
    with zipfile.ZipFile(path, "r") as zf:
        slide_names = [n for n in zf.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)]
        slide_names.sort(key=lambda n: int(re.search(r"slide(\d+)\.xml", n).group(1)))
        for idx, sname in enumerate(slide_names, start=1):
            texts = _extract_xml_texts(zf.read(sname))
            sections.append({"index": idx, "source": sname, "lines": texts, "text": "\n".join(texts)})

        if extract_media_dir is not None:
            extract_media_dir.mkdir(parents=True, exist_ok=True)
            media_names = [
                n for n in zf.namelist()
                if n.startswith("ppt/media/") and Path(n).suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")
            ]
            for mname in media_names:
                raw_bytes = zf.read(mname)
                target = extract_media_dir / Path(mname).name
                target.write_bytes(raw_bytes)
                images.append({"file": str(target), "name": target.name, "size_bytes": len(raw_bytes)})
            images.sort(key=lambda x: x["size_bytes"], reverse=True)
    return sections, images


def parse_docx(path: Path) -> list[dict[str, Any]]:
    with zipfile.ZipFile(path, "r") as zf:
        if "word/document.xml" not in zf.namelist():
            return []
        texts = _extract_xml_texts(zf.read("word/document.xml"))
        return [{"index": 1, "source": "word/document.xml", "lines": texts, "text": "\n".join(texts)}]


def parse_plain_or_json(path: Path) -> list[dict[str, Any]]:
    raw = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix.lower() == ".json":
        try:
            obj = json.loads(raw)
            pretty = json.dumps(obj, ensure_ascii=False, indent=2)
            return [{"index": 1, "source": path.name, "lines": pretty.splitlines(), "text": pretty}]
        except json.JSONDecodeError:
            pass
    lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
    return [{"index": 1, "source": path.name, "lines": lines, "text": "\n".join(lines)}]


def route_audience_and_ip(full_text: str) -> tuple[str, str, int]:
    best = ("熬夜职场打工人", "Role_Alien_Observer_A_with_Office_Partner", 0)
    for rule in AUDIENCE_RULES:
        score = sum(1 for kw in rule["keywords"] if kw.lower() in full_text.lower())
        if score > best[2]:
            best = (rule["audience"], rule["ip_profile"], score)
    return best


def analyze_brief(
    source_path: Path,
    product_name: str | None = None,
    extract_media_dir: Path | None = None,
) -> dict[str, Any]:
    if not source_path.is_file():
        raise FileNotFoundError(f"Brief file not found: {source_path}")

    ext = source_path.suffix.lower()
    images: list[dict[str, Any]] = []
    if ext == ".pptx":
        sections, images = parse_pptx(source_path, extract_media_dir)
    elif ext == ".docx":
        sections = parse_docx(source_path)
    elif ext in (".txt", ".md", ".json", ".csv"):
        sections = parse_plain_or_json(source_path)
    else:
        raise ValueError(f"Unsupported brief format '{ext}': use .pptx, .docx, .md, .txt, or .json")

    full_text = "\n".join(sec["text"] for sec in sections)
    inferred_name = product_name or source_path.stem
    if not product_name and sections:
        for ln in sections[0]["lines"]:
            if 3 <= len(ln) <= 36 and not re.fullmatch(r"[\d\W]+", ln):
                inferred_name = ln
                break

    specs = sorted(
        set(
            re.findall(
                r"(?:\d+(?:\.\d+)?\s*(?:mg|μg|ug|g|克|粒|片|瓶|支|袋|ml|L|%|倍|种|大))",
                full_text,
                flags=re.IGNORECASE,
            )
        )
    )
    prices = sorted(
        set(
            re.findall(
                r"(?:\d+(?:\.\d+)?\s*(?:元|块|毛|折)(?:/[瓶盒天粒片])?|\d+(?:\.\d+)?元/\d+瓶)",
                full_text,
            )
        )
    )
    ban_hits = sorted({w for w in (SLIDE9_BAN_WORDS + AD_LAW_BAN_WORDS) if w in full_text})
    audience, ip_profile, route_score = route_audience_and_ip(inferred_name + "\n" + full_text)

    return {
        "ok": True,
        "source_file": str(source_path),
        "product_name": inferred_name,
        "section_count": len(sections),
        "sections": sections,
        "detected_specs": specs[:40],
        "detected_prices": prices[:30],
        "source_blacklist_hits": ban_hits,
        "compliance_warning": bool(ban_hits),
        "audience_profile": audience,
        "recommended_ip_profile": ip_profile,
        "route_match_score": route_score,
        "extracted_images": images[:20],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Parse PPTX/DOCX/MD/TXT/JSON product brief into product_facts.json.")
    parser.add_argument("--input", required=True, help="Path to product brief (.pptx/.docx/.md/.txt/.json)")
    parser.add_argument("--product-name", help="Optional explicit product name override")
    parser.add_argument("--extract-media-dir", help="Optional directory to extract embedded PPTX product images")
    parser.add_argument("--output", required=True, help="Output product_facts.json path")
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    media_dir = Path(args.extract_media_dir) if args.extract_media_dir else None
    facts = analyze_brief(Path(args.input), args.product_name, media_dir)

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(facts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    summary = {
        "ok": True,
        "output": str(out_path),
        "product_name": facts["product_name"],
        "section_count": facts["section_count"],
        "specs_found": len(facts["detected_specs"]),
        "prices_found": len(facts["detected_prices"]),
        "source_blacklist_hits": facts["source_blacklist_hits"],
        "audience_profile": facts["audience_profile"],
        "recommended_ip_profile": facts["recommended_ip_profile"],
        "images_extracted": len(facts["extracted_images"]),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
