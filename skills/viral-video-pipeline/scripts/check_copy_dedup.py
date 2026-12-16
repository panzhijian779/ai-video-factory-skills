"""0-credit local copy deduplication radar (n-gram containment, >=6-char consecutive span alerts, volume delta)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

NO_SUB_TAG_RE = re.compile(r"[(（]\s*不出字幕\s*[)）]")
CLEAN_CHAR_RE = re.compile(r"[\u4e00-\u9fffA-Za-z0-9]")
SPEECH_BRACKET_RE = re.compile(r"「([^」]+)」")
SPEECH_QUOTE_RE = re.compile(r"[：:]\s*“([^”]+)”")


def extract_spoken_or_raw(text: str) -> str:
    """If text looks like a markdown script with quoted lines, extract spoken lines; else keep raw."""
    brackets = SPEECH_BRACKET_RE.findall(text)
    if len(brackets) >= 2:
        return "".join(brackets)
    quotes = SPEECH_QUOTE_RE.findall(text)
    if len(quotes) >= 2:
        return "".join(quotes)
    return text


def normalize_pure_chars(text: str) -> str:
    cleaned = NO_SUB_TAG_RE.sub("", extract_spoken_or_raw(text))
    return "".join(CLEAN_CHAR_RE.findall(cleaned))


def mask_ignored(pure_text: str, ignore_terms: list[str], sentinel: str) -> str:
    if not ignore_terms:
        return pure_text
    # Sort longest first so compound terms like "亮采复合营养片示例" mask cleanly before shorter terms
    terms = sorted({normalize_pure_chars(t) for t in ignore_terms if normalize_pure_chars(t)}, key=len, reverse=True)
    out = pure_text
    for t in terms:
        out = out.replace(t, sentinel)
    return out


def compute_ngrams(masked_text: str, n: int, forbidden_sentinel: str) -> set[str]:
    grams: set[str] = set()
    for i in range(0, len(masked_text) - n + 1):
        g = masked_text[i : i + n]
        if forbidden_sentinel not in g:
            grams.add(g)
    return grams


def find_maximal_matching_spans(src_masked: str, drf_masked: str, min_span: int) -> tuple[int, list[str]]:
    """Find all maximal substrings in drf_masked of length >= min_span that also appear in src_masked."""
    n = len(drf_masked)
    spans: list[tuple[int, int, str]] = []
    i = 0
    while i < n:
        if "\x02" in drf_masked[i]:
            i += 1
            continue
        # Binary/linear grow from min_span while present in src_masked
        if i + min_span > n:
            break
        seed = drf_masked[i : i + min_span]
        if "\x02" in seed or seed not in src_masked:
            i += 1
            continue
        end = i + min_span
        while end < n and drf_masked[end] != "\x02" and drf_masked[i : end + 1] in src_masked:
            end += 1
        spans.append((i, end, drf_masked[i:end]))
        i = end  # Jump past this maximal span to avoid emitting nested suffixes

    # Deduplicate keeping longest spans first
    unique_spans: list[str] = []
    seen: set[str] = set()
    for _, _, sub in sorted(spans, key=lambda x: (-len(x[2]), x[0])):
        if sub not in seen and not any(sub in existing and sub != existing for existing in unique_spans):
            seen.add(sub)
            unique_spans.append(sub)
    max_len = max((len(s) for s in unique_spans), default=0)
    return max_len, unique_spans


def load_input(path_arg: str | None, text_arg: str | None, label: str) -> str:
    if path_arg:
        return Path(path_arg).read_text(encoding="utf-8")
    if text_arg is not None:
        return text_arg
    raise ValueError(f"Provide either --{label} <file> or --{label}-text <string>")


def main() -> int:
    parser = argparse.ArgumentParser(description="0-credit copywriting deduplication radar.")
    src_grp = parser.add_mutually_exclusive_group(required=True)
    src_grp.add_argument("--source", help="Path to original reference copy or transcript")
    src_grp.add_argument("--source-text", help="Original reference copy string")
    drf_grp = parser.add_mutually_exclusive_group(required=True)
    drf_grp.add_argument("--draft", help="Path to rewritten draft copy")
    drf_grp.add_argument("--draft-text", help="Rewritten draft copy string")
    parser.add_argument("--ignore-terms", default="", help="Comma-separated brand/ingredient/consensus terms to exclude")
    parser.add_argument("--min-span", type=int, default=6, help="Minimum consecutive matching char length to flag (default 6)")
    parser.add_argument("--ngram", type=int, default=4, help="Character n-gram size for containment ratio (default 4)")
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    src_raw = load_input(args.source, args.source_text, "source")
    drf_raw = load_input(args.draft, args.draft_text, "draft")

    src_pure = normalize_pure_chars(src_raw)
    drf_pure = normalize_pure_chars(drf_raw)
    if not src_pure or not drf_pure:
        raise ValueError("Source or draft produced 0 pure characters after normalization.")

    ignore_list = [x.strip() for x in args.ignore_terms.split(",") if x.strip()]
    src_masked = mask_ignored(src_pure, ignore_list, "\x01")
    drf_masked = mask_ignored(drf_pure, ignore_list, "\x02")

    src_grams = compute_ngrams(src_masked, args.ngram, "\x01")
    drf_grams = compute_ngrams(drf_masked, args.ngram, "\x02")
    overlap_count = len(src_grams & drf_grams)
    containment_pct = round((overlap_count / len(drf_grams) * 100.0) if drf_grams else 0.0, 2)

    max_match, flagged_spans = find_maximal_matching_spans(src_masked, drf_masked, args.min_span)
    length_delta_pct = round(((len(drf_pure) - len(src_pure)) / len(src_pure)) * 100.0, 2)

    if containment_pct < 15.0 and max_match < 8:
        verdict = "PASS_HIGH_ORIGINALITY"
    elif containment_pct < 28.0 and max_match < 12:
        verdict = "WARN_CHECK_SPANS"
    else:
        verdict = "HIGH_OVERLAP_REWRITE"

    report: dict[str, Any] = {
        "ok": True,
        "verdict": verdict,
        "source_chars": len(src_pure),
        "draft_chars": len(drf_pure),
        "length_delta_pct": length_delta_pct,
        "within_5pct_volume_rule": abs(length_delta_pct) <= 5.0,
        "ngram": args.ngram,
        "ngram_containment_pct": containment_pct,
        "min_span": args.min_span,
        "max_consecutive_match": max_match,
        "flagged_spans": flagged_spans,
        "ignored_terms": ignore_list,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
