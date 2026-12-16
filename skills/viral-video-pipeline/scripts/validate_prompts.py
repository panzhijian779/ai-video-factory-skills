"""Programmatic validator for HappyWan prompts (verbatim script, timestamps, CPS, nodes, anchors)."""

import argparse
import json
import re
import sys
from pathlib import Path

NO_SUB_TAG_RE = re.compile(r"[(（]\s*不出字幕\s*[)）]")
CLEAN_CHAR_RE = re.compile(r"[\u4e00-\u9fffA-Za-z0-9]")
SCRIPT_SEC_RE = re.compile(r"^### .*?\b(S\d+)\b(.*)$", re.MULTILINE)
TIMECODE_RE = re.compile(r"^\s*\[(\d+(?:\.\d+)?)\s*[-–—~到至]\s*(\d+(?:\.\d+)?)\s*秒\]", re.MULTILINE)
SPEECH_QUOTE_RE = re.compile(r"[：:]\s*“([^”]+)”")


def strip_to_chars(text: str) -> str:
    """Keep only Chinese characters, ASCII letters, and digits after removing annotation tags."""
    cleaned = NO_SUB_TAG_RE.sub("", text)
    return "".join(CLEAN_CHAR_RE.findall(cleaned))


def parse_script_segments(script_path: Path) -> dict[str, str]:
    """Parse locked spoken segments (S01, S02, ...) from 00_原脚本核对稿.md."""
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


def infer_segment_id(prompt_path: Path, explicit: str | None) -> str | None:
    if explicit:
        return explicit.upper()
    m = re.search(r"\b(S\d+)", prompt_path.stem, re.IGNORECASE)
    return m.group(1).upper() if m else None


def extract_edl_section(text: str) -> str:
    """Slice from 【分镜头脚本】 up to 【音频与画质约束】 to avoid anchor/audio boilerplate."""
    m_start = re.search(r"【分镜头脚本[^】]*】", text)
    start = m_start.end() if m_start else 0
    m_end = re.search(r"【音频与画质约束】", text[start:])
    end = start + m_end.start() if m_end else len(text)
    return text[start:end]


def infer_duration(text: str, explicit: float | None) -> float | None:
    if explicit is not None:
        return explicit
    m = re.search(r"【分镜头脚本[^】]*?(\d+(?:\.\d+)?)\s*秒", text)
    return float(m.group(1)) if m else None


def validate_one(
    prompt_path: Path,
    script_map: dict[str, str],
    seg_id: str | None,
    explicit_dur: float | None,
    req_nodes: list[str],
    req_words: list[str],
    ban_words: list[str],
    min_cps: float,
    max_cps: float,
) -> dict:
    """Validate a single prompt file and return structured check details."""
    text = prompt_path.read_text(encoding="utf-8")
    edl = extract_edl_section(text)
    checks: list[dict] = []

    def add(name: str, status: str, detail: str) -> None:
        checks.append({"check": name, "status": status, "detail": detail})

    # 1. Dialogue verbatim & CPS check
    spoken_raw = "".join(SPEECH_QUOTE_RE.findall(edl))
    spoken_chars = strip_to_chars(spoken_raw)
    if seg_id and seg_id in script_map:
        expected = script_map[seg_id]
        if spoken_chars == expected:
            add("dialogue_verbatim", "PASS", f"{seg_id} matched 100% ({len(spoken_chars)} chars)")
        else:
            add(
                "dialogue_verbatim",
                "FAIL",
                f"{seg_id} mismatch: prompt={len(spoken_chars)} chars vs script={len(expected)} chars",
            )
    elif script_map:
        add("dialogue_verbatim", "FAIL", f"Segment '{seg_id}' not found in script ({list(script_map.keys())})")
    else:
        add("dialogue_verbatim", "WARN", f"No script provided; extracted {len(spoken_chars)} spoken chars")

    # 2. Continuous zero-gap timestamps
    dur = infer_duration(text, explicit_dur)
    tc_matches = [(float(a), float(b)) for a, b in TIMECODE_RE.findall(edl)]
    if not tc_matches:
        add("timestamps", "FAIL", "No [XX-YY秒] shot timestamps found inside EDL section")
    else:
        gaps = []
        max_shot = 0.0
        if abs(tc_matches[0][0] - 0.0) > 1e-6:
            gaps.append(f"starts at {tc_matches[0][0]}s instead of 0s")
        for idx, (st, et) in enumerate(tc_matches):
            shot_len = et - st
            if shot_len <= 0:
                gaps.append(f"shot {idx + 1} non-positive [{st}-{et}]")
            max_shot = max(max_shot, shot_len)
            if idx > 0 and abs(st - tc_matches[idx - 1][1]) > 1e-6:
                gaps.append(f"gap/overlap before shot {idx + 1}: {tc_matches[idx - 1][1]} -> {st}")
        if dur is not None and abs(tc_matches[-1][1] - dur) > 1e-6:
            gaps.append(f"ends at {tc_matches[-1][1]}s vs expected duration {dur}s")
        if gaps:
            add("timestamps", "FAIL", "; ".join(gaps))
        else:
            effective_dur = dur if dur is not None else tc_matches[-1][1]
            status = "WARN" if max_shot > 4.2 else "PASS"
            note = f"{len(tc_matches)} shots, 0->{effective_dur:g}s, max_shot={max_shot:.2f}s"
            if max_shot > 4.2:
                note += " (>4.2s static threshold warning)"
            add("timestamps", status, note)

    # 3. Speech rate (CPS)
    effective_dur = dur if dur is not None else (tc_matches[-1][1] if tc_matches else None)
    if effective_dur and effective_dur > 0:
        cps = len(spoken_chars) / effective_dur
        if cps < min_cps or cps > max_cps:
            add("speech_rate_cps", "FAIL", f"{len(spoken_chars)} chars / {effective_dur:g}s = {cps:.2f} char/s (allowed {min_cps}-{max_cps})")
        elif cps < 6.0 or cps > 6.8:
            add("speech_rate_cps", "WARN", f"{len(spoken_chars)} chars / {effective_dur:g}s = {cps:.2f} char/s (ideal 6.0-6.8)")
        else:
            add("speech_rate_cps", "PASS", f"{len(spoken_chars)} chars / {effective_dur:g}s = {cps:.2f} char/s")

    # 4. Node placeholders
    missing_nodes = [nid for nid in req_nodes if f"{{{{node:{nid}}}}}" not in text]
    if req_nodes:
        if missing_nodes:
            add("reference_nodes", "FAIL", f"Missing placeholders: {missing_nodes}")
        else:
            add("reference_nodes", "PASS", f"All {len(req_nodes)} node placeholders verified")

    # 5. Required anchor words
    missing_words = [w for w in req_words if w not in text]
    if req_words:
        if missing_words:
            add("anchor_words", "FAIL", f"Missing required anchor phrases: {missing_words}")
        else:
            add("anchor_words", "PASS", f"All {len(req_words)} required anchor phrases present")

    # 6. Banned drift words
    found_ban = [w for w in ban_words if w in text]
    if found_ban:
        add("drift_ban_words", "FAIL", f"Banned drift words detected: {found_ban}")
    else:
        add("drift_ban_words", "PASS", "0 drift words found")

    # 7. Explicit no-BGM constraint
    if any(k in text for k in ("无背景音乐", "禁止任何背景音乐", "零背景音乐")):
        add("no_bgm_rule", "PASS", "Explicit no-BGM prohibition present")
    else:
        add("no_bgm_rule", "FAIL", "Missing explicit 无背景音乐 / 禁止任何背景音乐 constraint")

    has_fail = any(c["status"] == "FAIL" for c in checks)
    return {
        "file": str(prompt_path),
        "segment": seg_id,
        "passed": not has_fail,
        "checks": checks,
    }


def split_csv(val: str | None) -> list[str]:
    if not val:
        return []
    return [item.strip() for item in val.split(",") if item.strip()]


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate HappyWan prompt files against locked script and rules.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--prompt", help="Single prompt file path")
    group.add_argument("--prompts-dir", help="Directory containing Sxx_prompt.txt files")
    parser.add_argument("--script", help="Path to locked 00_原脚本核对稿.md")
    parser.add_argument("--segment", help="Segment ID (e.g., S03) when checking a single prompt")
    parser.add_argument("--duration", type=float, help="Expected clip duration in seconds")
    parser.add_argument("--require-nodes", default="", help="Comma-separated node IDs required as {{node:...}}")
    parser.add_argument("--require-words", default="", help="Comma-separated anchor words required in text")
    parser.add_argument("--ban-words", default="男女主", help="Comma-separated banned drift words")
    parser.add_argument("--min-cps", type=float, default=5.8, help="Minimum allowed characters per second")
    parser.add_argument("--max-cps", type=float, default=6.9, help="Maximum allowed characters per second")
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    script_map = parse_script_segments(Path(args.script)) if args.script else {}
    req_nodes = split_csv(args.require_nodes)
    req_words = split_csv(args.require_words)
    ban_words = split_csv(args.ban_words)

    targets = [Path(args.prompt)] if args.prompt else sorted(Path(args.prompts_dir).glob("S*_prompt.txt"))
    if not targets:
        print("No prompt files found to validate.", file=sys.stderr)
        return 1

    results = []
    for p in targets:
        seg = infer_segment_id(p, args.segment if args.prompt else None)
        results.append(
            validate_one(
                p, script_map, seg, args.duration, req_nodes, req_words, ban_words, args.min_cps, args.max_cps
            )
        )

    all_passed = all(r["passed"] for r in results)
    print(json.dumps({"all_passed": all_passed, "reports": results}, ensure_ascii=False, indent=2))
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
