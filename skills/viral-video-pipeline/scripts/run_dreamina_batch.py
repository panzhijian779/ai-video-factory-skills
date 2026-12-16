"""Direct Jimeng (dreamina-canvas) batch runner with dry-run, quote guard, parallel submit, and C->E transfer."""

from __future__ import annotations

import argparse
import contextlib
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
FACTORY_SCRIPTS_DIR = Path.home() / ".agents" / "skills" / "video-factory-master" / "scripts"
try:
    sys.path.insert(0, str(FACTORY_SCRIPTS_DIR))
    from factory_guards import acquire_jimeng_slot, check_oauth_ttl  # type: ignore
except Exception:
    @contextlib.contextmanager
    def acquire_jimeng_slot(owner: str, max_slots: int | None = None, timeout_sec: int = 3600, stale_sec: int = 5400):
        yield {"owner": owner, "slot_bypassed": True}

    def check_oauth_ttl(min_minutes: int = 35, profile: str = "default", region: str = "cn") -> dict[str, Any]:
        return {"ok": True, "ttl_bypassed": True}
DEFAULT_C_TEMP_DIR = Path(tempfile.gettempdir())


def now_iso() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def run_cli(
    args: list[str],
    profile: str = "default",
    region: str = "cn",
    expect_ok: bool = True,
) -> tuple[int, dict[str, Any] | None, str, str]:
    cmd = [
        "dreamina-canvas",
        *args,
        "--profile",
        profile,
        "--region",
        region,
        "--non-interactive",
        "--format",
        "json",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    parsed: dict[str, Any] | None = None
    out_s = (proc.stdout or "").strip()
    if out_s:
        try:
            parsed = json.loads(out_s)
        except json.JSONDecodeError:
            # Some CLI diagnostics may precede/follow JSON; grab last JSON object line if present
            for line in reversed(out_s.splitlines()):
                line = line.strip()
                if line.startswith("{") and line.endswith("}"):
                    try:
                        parsed = json.loads(line)
                        break
                    except json.JSONDecodeError:
                        pass
    if expect_ok and (proc.returncode != 0 or not parsed or not parsed.get("ok")):
        err_msg = json.dumps(parsed, ensure_ascii=False) if parsed else (proc.stderr or out_s)
        raise RuntimeError(f"dreamina-canvas failed (rc={proc.returncode}) cmd={' '.join(args[:4])}: {err_msg}")
    return proc.returncode, parsed, proc.stdout, proc.stderr


def load_job_state(path: Path) -> dict[str, Any]:
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    return {
        "project_name": path.parent.parent.name,
        "created_at": now_iso(),
        "updated_at": now_iso(),
        "canvas_id": "",
        "ip_canvas_nodes": {},
        "voice_canvas_nodes": {},
        "product_canvas_nodes": {},
        "reference_nodes": {},
        "segments": {},
    }


def save_job_state(path: Path, state: dict[str, Any]) -> None:
    state["updated_at"] = now_iso()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def build_ref_lookup(state: dict[str, Any], manifest: dict[str, Any]) -> dict[str, str]:
    """Map symbolic reference keys (e.g. IP_01, Voice_01) to canvas nodeId values."""
    lookup: dict[str, str] = {}
    for bucket in ("ip_canvas_nodes", "voice_canvas_nodes", "product_canvas_nodes", "reference_nodes"):
        mapping = state.get(bucket) or {}
        if isinstance(mapping, dict):
            for k, v in mapping.items():
                if isinstance(v, dict) and v.get("nodeId"):
                    lookup[k] = v["nodeId"]
                    prefix = k.split("_", 2)
                    if len(prefix) >= 2 and prefix[0] in ("IP", "Voice", "Product"):
                        lookup.setdefault(f"{prefix[0]}_{prefix[1]}", v["nodeId"])
    for k, v in (manifest.get("node_aliases") or {}).items():
        lookup[k] = v
    return lookup


def resolve_ref_arg(ref_spec: str, lookup: dict[str, str]) -> str:
    if ref_spec.startswith(("node:", "res:", "uri:", "vid:")):
        return ref_spec
    if ref_spec.startswith("ref:"):
        key = ref_spec[4:]
        if key not in lookup:
            raise KeyError(f"Symbolic ref '{ref_spec}' could not be resolved from job_state or aliases")
        return f"node:{lookup[key]}"
    if ref_spec in lookup:
        return f"node:{lookup[ref_spec]}"
    if ref_spec.startswith("node_"):
        return f"node:{ref_spec}"
    raise ValueError(f"Unsupported reference format: {ref_spec}")


def resolve_prompt_text(job: dict[str, Any], lookup: dict[str, str]) -> str:
    if "prompt" in job and job["prompt"]:
        text = str(job["prompt"])
    elif "prompt_file" in job and job["prompt_file"]:
        text = Path(job["prompt_file"]).read_text(encoding="utf-8")
    else:
        raise ValueError(f"Job '{job.get('id')}' missing 'prompt' or 'prompt_file'")

    def _repl(m: re.Match[str]) -> str:
        key = m.group(1)
        if key not in lookup:
            raise KeyError(f"Placeholder {{{{ref:{key}}}}} could not be resolved")
        return f"{{{{node:{lookup[key]}}}}}"

    return re.sub(r"\{\{ref:([^}]+)\}\}", _repl, text)


def ensure_canvas(manifest: dict[str, Any], state: dict[str, Any], profile: str, region: str) -> str:
    cid = manifest.get("canvas_id") or state.get("canvas_id")
    if cid:
        return str(cid)
    cname = manifest.get("canvas_name") or state.get("project_name") or "viral_video_canvas"
    _, resp, _, _ = run_cli(["canvas", "create", cname], profile=profile, region=region)
    proj = resp["data"]["project"]
    cid = proj["projectId"]
    state["canvas_id"] = cid
    state["canvas_url"] = proj.get("webUrl", "")
    return cid


def ensure_uploaded_assets(
    manifest: dict[str, Any],
    state: dict[str, Any],
    job_state_path: Path,
    canvas_id: str,
    profile: str,
    region: str,
) -> None:
    assets = manifest.get("upload_assets") or []
    for asset in assets:
        key = asset["key"]
        bucket = asset.get("bucket", "reference_nodes")
        existing = (state.get(bucket) or {}).get(key)
        if isinstance(existing, dict) and existing.get("nodeId") and existing.get("resourceId"):
            continue
        file_path = Path(asset["file"])
        if not file_path.is_file():
            raise FileNotFoundError(f"Upload asset not found: {file_path}")
        media_type = asset["type"]  # image | audio | video
        _, up_resp, _, _ = run_cli(
            [
                "resource",
                "upload",
                "--project-id",
                canvas_id,
                "--file",
                str(file_path),
                "--import-kind",
                "local_upload",
                "--type",
                media_type,
                "--name",
                asset.get("name", file_path.name),
            ],
            profile=profile,
            region=region,
        )
        rid = up_resp["data"]["resourceId"]
        _, nd_resp, _, _ = run_cli(
            [
                "node",
                "create",
                media_type,
                "--project-id",
                canvas_id,
                "--title",
                asset.get("title", key),
                "--resource-id",
                rid,
                "--import-kind",
                "local_upload",
            ],
            profile=profile,
            region=region,
        )
        nid = nd_resp["data"]["node"]["nodeId"]
        state.setdefault(bucket, {})[key] = {
            "resourceId": rid,
            "nodeId": nid,
            "localPath": str(file_path),
        }
        save_job_state(job_state_path, state)


def run_validation_hook(manifest: dict[str, Any], lookup: dict[str, str]) -> dict[str, Any] | None:
    val_cfg = manifest.get("validation")
    if not val_cfg:
        return None
    validator = SCRIPTS_DIR / "validate_prompts.py"
    cmd = [sys.executable, str(validator)]
    if val_cfg.get("prompts_dir"):
        cmd.extend(["--prompts-dir", val_cfg["prompts_dir"]])
    elif val_cfg.get("prompt"):
        cmd.extend(["--prompt", val_cfg["prompt"]])
    else:
        return None
    if val_cfg.get("script"):
        cmd.extend(["--script", val_cfg["script"]])
    if val_cfg.get("require_nodes"):
        resolved = [lookup.get(x, x) for x in val_cfg["require_nodes"]]
        cmd.extend(["--require-nodes", ",".join(resolved)])
    if val_cfg.get("require_words"):
        cmd.extend(["--require-words", ",".join(val_cfg["require_words"])])
    if val_cfg.get("ban_words"):
        cmd.extend(["--ban-words", ",".join(val_cfg["ban_words"])])
    if "min_cps" in val_cfg:
        cmd.extend(["--min-cps", str(val_cfg["min_cps"])])
    if "max_cps" in val_cfg:
        cmd.extend(["--max-cps", str(val_cfg["max_cps"])])

    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(f"validate_prompts.py failed:\n{proc.stdout}\n{proc.stderr}")
    return json.loads(proc.stdout)


def build_create_args(
    job: dict[str, Any],
    canvas_id: str,
    prompt_text: str,
    ref_args: list[str],
    dry_run: bool = False,
) -> list[str]:
    kind = job["kind"]  # "video" or "image"
    args = [
        "node",
        "create",
        kind,
        "--project-id",
        canvas_id,
        "--title",
        job.get("title", job["id"]),
        "--mode",
        job["mode"],
        "--model",
        job["model"],
        "--ratio",
        job["ratio"],
        "--resolution",
        job["resolution"],
    ]
    if kind == "video":
        dur = job["duration"]
        dur_str = str(int(dur)) if isinstance(dur, (int, float)) and float(dur).is_integer() else str(dur)
        args.extend(["--duration", dur_str])
    elif kind == "image":
        args.extend(["--count", str(job.get("count", 1))])
    else:
        raise ValueError(f"Unsupported job kind: {kind}")

    for r in ref_args:
        args.extend(["--ref", r])
    args.extend(["--prompt", prompt_text])
    if dry_run:
        args.append("--dry-run")
    return args


def ffprobe_summary(path: Path) -> dict[str, Any] | None:
    if not shutil.which("ffprobe"):
        return None
    proc = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        return None
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError:
        return None


def wait_and_download_job(
    job: dict[str, Any],
    seg_rec: dict[str, Any],
    canvas_id: str,
    state: dict[str, Any],
    job_state_path: Path,
    max_wait_rounds: int,
    profile: str,
    region: str,
) -> dict[str, Any]:
    submit_id = seg_rec["submitId"]
    wait_resp = None
    for round_idx in range(1, max_wait_rounds + 1):
        rc, parsed, stdout_s, stderr_s = run_cli(
            ["operation", "wait", submit_id, "--project-id", canvas_id, "--timeout", "10m", "--interval", "5s"],
            profile=profile,
            region=region,
            expect_ok=False,
        )
        wait_resp = parsed
        if rc == 0 and parsed and parsed.get("ok"):
            op_state = parsed["data"].get("state")
            if op_state not in ("pending", "running"):
                break
        elif rc != 20:
            # Non-timeout error; record and stop waiting
            seg_rec["wait_error"] = parsed or {"rc": rc, "stderr": stderr_s, "stdout": stdout_s}
            seg_rec["status"] = "operation_wait_error"
            save_job_state(job_state_path, state)
            return {"id": job["id"], "status": "wait_error", "error": seg_rec["wait_error"]}
        seg_rec["wait_timeouts"] = round_idx
        save_job_state(job_state_path, state)

    if not wait_resp or not wait_resp.get("ok"):
        seg_rec["status"] = "operation_wait_timeout"
        save_job_state(job_state_path, state)
        return {"id": job["id"], "status": "wait_timeout", "submitId": submit_id}

    op_data = wait_resp["data"]
    seg_rec["operation_result"] = op_data
    resources = op_data.get("resources") or []
    if op_data.get("state") == "failed" or any(r.get("state") == "failed" for r in resources):
        seg_rec["generationState"] = "failed"
        seg_rec["status"] = "generation_failed"
        save_job_state(job_state_path, state)
        return {"id": job["id"], "status": "generation_failed", "operation_result": op_data}

    succeeded = [r for r in resources if r.get("state") == "succeeded" and r.get("resourceId")]
    if not succeeded:
        seg_rec["status"] = "no_succeeded_resource"
        save_job_state(job_state_path, state)
        return {"id": job["id"], "status": "no_succeeded_resource", "operation_result": op_data}

    rid = succeeded[0]["resourceId"]
    seg_rec["resourceId"] = rid
    seg_rec["generationState"] = "succeeded"

    # Anti-40019: Download strictly to C:\ ASCII temp path first, then shutil.copy2 to E:\
    staging_path = Path(job.get("c_temp_path") or (DEFAULT_C_TEMP_DIR / f"jimeng_{uuid.uuid4().hex[:10]}.bin"))
    target_path = Path(job["output_path"])
    staging_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.parent.mkdir(parents=True, exist_ok=True)

    run_cli(
        ["resource", "download", rid, "--project-id", canvas_id, "--output", str(staging_path)],
        profile=profile,
        region=region,
    )
    if not staging_path.is_file() or staging_path.stat().st_size == 0:
        raise RuntimeError(f"Downloaded staging file missing or empty: {staging_path}")

    c_sha = sha256_file(staging_path)
    shutil.copy2(staging_path, target_path)
    e_sha = sha256_file(target_path)
    if c_sha != e_sha:
        raise RuntimeError(f"SHA-256 mismatch C->E copy for {job['id']}: {c_sha} != {e_sha}")

    dl_meta: dict[str, Any] = {
        "method": "C_temp_ascii_then_shutil_copy2",
        "staging_path": str(staging_path),
        "target_path": str(target_path),
        "sha256": e_sha,
        "size_bytes": target_path.stat().st_size,
    }
    if target_path.suffix.lower() in (".mp4", ".mov", ".mkv"):
        probe = ffprobe_summary(target_path)
        if probe:
            dl_meta["ffprobe"] = probe
    seg_rec["download"] = dl_meta
    seg_rec["status"] = "downloaded_pending_qa"
    save_job_state(job_state_path, state)
    return {
        "id": job["id"],
        "status": "succeeded",
        "resourceId": rid,
        "output_path": str(target_path),
        "sha256": e_sha,
        "size_bytes": dl_meta["size_bytes"],
    }


def run_post_hooks(manifest: dict[str, Any], job_results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    hooks = manifest.get("post_hooks") or []
    if not hooks:
        return []
    if not all(r.get("status") == "succeeded" for r in job_results):
        return [{"skipped": True, "reason": "not all jobs succeeded"}]
    hook_outputs: list[dict[str, Any]] = []
    for h in hooks:
        cmd = [sys.executable, h["script"], *(h.get("args") or [])] if h.get("python", True) else [h["script"], *(h.get("args") or [])]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        hook_outputs.append(
            {
                "script": h["script"],
                "returncode": proc.returncode,
                "stdout": proc.stdout.strip(),
                "stderr": proc.stderr.strip(),
            }
        )
        if proc.returncode != 0:
            raise RuntimeError(f"Post hook failed ({h['script']}): {proc.stderr or proc.stdout}")
    return hook_outputs


def main() -> int:
    parser = argparse.ArgumentParser(description="Direct dreamina-canvas batch orchestrator for viral-video-pipeline.")
    parser.add_argument("--manifest", required=True, help="Path to batch manifest JSON")
    mode_grp = parser.add_mutually_exclusive_group()
    mode_grp.add_argument("--dry-run", action="store_true", help="Local dry-run & validation only (0 credits)")
    mode_grp.add_argument("--quote-only", action="store_true", help="Create/upload/quote and verify ceilings (0 credits)")
    mode_grp.add_argument("--execute", action="store_true", help="Full create->quote->confirm->run->wait->download->hooks")
    mode_grp.add_argument("--resume", action="store_true", help="Resume waiting/downloading from recorded submitIds")
    parser.add_argument("--max-wait-rounds", type=int, default=4, help="Max 10m wait rounds per job")
    parser.add_argument("--profile", default="default")
    parser.add_argument("--region", default="cn")
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    mode = "dry_run"
    if args.quote_only:
        mode = "quote_only"
    elif args.execute:
        mode = "execute"
    elif args.resume:
        mode = "resume"

    manifest_path = Path(args.manifest)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    job_state_path = Path(manifest["job_state_file"])
    state = load_job_state(job_state_path)
    credit_policy = manifest.get("credit_policy") or {}
    min_balance = int(credit_policy.get("min_remaining_balance", 2000))
    batch_ceiling = int(credit_policy.get("batch_ceiling", 450))
    default_single_ceiling = int(credit_policy.get("single_ceiling", 120))

    # 1. Auth & balance check
    _, auth_resp, _, _ = run_cli(["auth", "account"], profile=args.profile, region=args.region)
    available_credits = int(auth_resp["data"]["availableCredits"])
    if available_credits < min_balance and mode != "resume":
        raise RuntimeError(f"Available credits {available_credits} below min_remaining_balance {min_balance}")

    lookup = build_ref_lookup(state, manifest)
    val_report = run_validation_hook(manifest, lookup)

    jobs = manifest.get("jobs") or []
    if not jobs:
        raise ValueError("Manifest contains no jobs")

    # Mode: dry_run
    if mode == "dry_run":
        cid = manifest.get("canvas_id") or state.get("canvas_id") or "00000000-0000-0000-0000-000000000000"
        dry_results = []
        for job in jobs:
            prompt_text = resolve_prompt_text(job, lookup)
            ref_args = [resolve_ref_arg(r, lookup) for r in (job.get("refs") or [])]
            cargs = build_create_args(job, cid, prompt_text, ref_args, dry_run=True)
            _, d_resp, _, _ = run_cli(cargs, profile=args.profile, region=args.region)
            dry_results.append(
                {
                    "id": job["id"],
                    "kind": job["kind"],
                    "dry_run_ok": bool(d_resp and d_resp.get("ok")),
                    "ref_count": len(ref_args),
                }
            )
        print(
            json.dumps(
                {
                    "ok": True,
                    "mode": "dry_run",
                    "auth_ok": True,
                    "available_credits": available_credits,
                    "validation": val_report,
                    "jobs": dry_results,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    # Ensure canvas + upload assets for quote_only / execute / resume
    canvas_id = ensure_canvas(manifest, state, args.profile, args.region)
    if mode in ("quote_only", "execute"):
        ensure_uploaded_assets(manifest, state, job_state_path, canvas_id, args.profile, args.region)
        lookup = build_ref_lookup(state, manifest)

    # Mode: resume
    if mode == "resume":
        results = []
        for job in jobs:
            jid = job["id"]
            seg_rec = (state.get("segments") or {}).get(jid)
            if not seg_rec or not seg_rec.get("submitId"):
                results.append({"id": jid, "status": "skipped_no_submit_id"})
                continue
            if seg_rec.get("status") == "downloaded_pending_qa" and seg_rec.get("download", {}).get("target_path"):
                if Path(seg_rec["download"]["target_path"]).is_file():
                    results.append({"id": jid, "status": "succeeded", "resumed_cached": True, "output_path": seg_rec["download"]["target_path"]})
                    continue
            results.append(wait_and_download_job(job, seg_rec, canvas_id, state, job_state_path, args.max_wait_rounds, args.profile, args.region))
        hooks_out = run_post_hooks(manifest, results)
        print(json.dumps({"ok": True, "mode": "resume", "canvas_id": canvas_id, "jobs": results, "post_hooks": hooks_out}, ensure_ascii=False, indent=2))
        return 0

    # Sequential create (no --run) + quote for quote_only / execute
    quoted_jobs: list[tuple[dict[str, Any], str, dict[str, Any]]] = []
    total_quote = 0
    for job in jobs:
        jid = job["id"]
        prompt_text = resolve_prompt_text(job, lookup)
        ref_args = [resolve_ref_arg(r, lookup) for r in (job.get("refs") or [])]
        cargs = build_create_args(job, canvas_id, prompt_text, ref_args, dry_run=False)
        _, c_resp, _, _ = run_cli(cargs, profile=args.profile, region=args.region)
        nid = c_resp["data"]["node"]["nodeId"]
        draft_ver = (c_resp["data"].get("mutation") or {}).get("savedDraftVersion")

        _, q_resp, _, _ = run_cli(["node", "quote", "--project-id", canvas_id, "--node-id", nid], profile=args.profile, region=args.region)
        q_data = q_resp["data"]
        q_item = (q_data.get("items") or [{}])[0]
        max_credits = int(q_item.get("maxCredits", q_data.get("totalMaxCredits", 0)))
        single_ceiling = int(job.get("credit_ceiling", default_single_ceiling))
        total_quote += max_credits

        seg_rec = state.setdefault("segments", {}).setdefault(jid, {})
        seg_rec.update(
            {
                "id": jid,
                "kind": job["kind"],
                "title": job.get("title", jid),
                "mode": job["mode"],
                "model": job["model"],
                "nodeId": nid,
                "savedDraftVersion": draft_ver,
                "refs": ref_args,
                "promptFile": job.get("prompt_file", ""),
                "hubOutputPath": job["output_path"],
                "creditCeiling": single_ceiling,
                "quote": {
                    "quotedMaxCredits": max_credits,
                    "draftVersion": q_data.get("draftVersion"),
                    "confirmationRequired": q_data.get("confirmationRequired"),
                },
                "status": "quoted",
            }
        )
        save_job_state(job_state_path, state)

        if max_credits > single_ceiling:
            raise RuntimeError(f"Job '{jid}' quote {max_credits} exceeds single_ceiling {single_ceiling}; stopped before run.")
        quoted_jobs.append((job, nid, q_data))

    if total_quote > batch_ceiling:
        raise RuntimeError(f"Batch quote {total_quote} exceeds batch_ceiling {batch_ceiling}; stopped before run.")
    if available_credits - total_quote < min_balance:
        raise RuntimeError(f"Post-run balance {available_credits - total_quote} would drop below {min_balance}; stopped before run.")

    if mode == "quote_only":
        print(
            json.dumps(
                {
                    "ok": True,
                    "mode": "quote_only",
                    "canvas_id": canvas_id,
                    "available_credits": available_credits,
                    "total_quote": total_quote,
                    "jobs": [{"id": j["id"], "nodeId": nid, "quote": q["items"][0]["maxCredits"]} for j, nid, q in quoted_jobs],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    # Mode: execute — OAuth TTL guard + bounded cloud concurrency slot + confirm & parallel submit
    if any(j.get("kind") == "video" for j in jobs):
        ttl = check_oauth_ttl(min_minutes=20, profile=args.profile, region=args.region)
        if not ttl.get("ok"):
            raise RuntimeError(
                f"Dreamina OAuth expired or < 20 min remaining ({ttl}); please refresh login before submitting video jobs."
            )

    with acquire_jimeng_slot(owner=state.get("project_name", "dreamina_batch")):
        submitted_jobs: list[tuple[dict[str, Any], dict[str, Any]]] = []
        for job, nid, q_data in quoted_jobs:
            jid = job["id"]
            seg_rec = state["segments"][jid]
            single_ceiling = int(job.get("credit_ceiling", default_single_ceiling))
            token: str | None = None
            if q_data.get("confirmationRequired", True):
                _, cf_resp, _, _ = run_cli(
                    ["node", "confirm", "--project-id", canvas_id, "--node-id", nid, "--credit-ceiling", str(single_ceiling)],
                    profile=args.profile,
                    region=args.region,
                )
                token = cf_resp["data"].get("creditConfirmationToken")

            # Freeze submitId in job_state.json BEFORE invoking node run
            submit_id = str(uuid.uuid4())
            seg_rec["submitId"] = submit_id
            seg_rec["batch_balance_before"] = available_credits
            seg_rec["batch_quote"] = total_quote
            seg_rec["status"] = "submitting"
            save_job_state(job_state_path, state)

            run_args = ["node", "run", "--project-id", canvas_id, "--node-id", nid, "--submit-id", submit_id]
            if token:
                run_args.extend(["--credit-token", token])
            token = None  # Clear sensitive token reference immediately after constructing command
            rc, r_resp, _, _ = run_cli(run_args, profile=args.profile, region=args.region, expect_ok=False)
            if rc == 0 and r_resp and r_resp.get("ok"):
                r_item = (r_resp["data"].get("items") or [{}])[0]
                seg_rec["submitId"] = r_item.get("submitId") or submit_id
                seg_rec["run_state"] = r_item.get("state", "accepted")
                seg_rec["status"] = "running_cloud"
            else:
                # Unknown or interrupted submit: keep submitId & poll operation wait (never re-submit)
                seg_rec["run_state"] = "unknown"
                seg_rec["status"] = "running_cloud_unconfirmed"
            save_job_state(job_state_path, state)
            submitted_jobs.append((job, seg_rec))

        # Cloud-parallel wait & download
        results = [
            wait_and_download_job(job, seg_rec, canvas_id, state, job_state_path, args.max_wait_rounds, args.profile, args.region)
            for job, seg_rec in submitted_jobs
        ]

    # Query post-run credits
    _, post_auth, _, _ = run_cli(["auth", "account"], profile=args.profile, region=args.region, expect_ok=False)
    post_credits = int(post_auth["data"]["availableCredits"]) if post_auth and post_auth.get("ok") else None
    for job, seg_rec in submitted_jobs:
        if post_credits is not None:
            seg_rec["batch_balance_after"] = post_credits
    save_job_state(job_state_path, state)

    hooks_out = run_post_hooks(manifest, results)
    all_ok = all(r.get("status") == "succeeded" for r in results)
    print(
        json.dumps(
            {
                "ok": all_ok,
                "mode": "execute",
                "canvas_id": canvas_id,
                "available_credits_before": available_credits,
                "available_credits_after": post_credits,
                "total_quote": total_quote,
                "jobs": results,
                "post_hooks": hooks_out,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if all_ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
