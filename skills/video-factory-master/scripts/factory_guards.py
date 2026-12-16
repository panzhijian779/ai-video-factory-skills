"""Shared concurrency locks (local GPU mutex, Jimeng cloud slots) and OAuth TTL guard for multi-window factory."""

from __future__ import annotations

import argparse
import contextlib
import ctypes
import datetime
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Iterator

HUB_ROOT = Path(os.environ.get("AI_VIDEO_STUDIO_ROOT", str(Path.home() / "AI_Video_Factory")))
LOCKS_ROOT = HUB_ROOT / ".locks"
GPU_LOCK_FILE = LOCKS_ROOT / "gpu_local.lock"
JIMENG_SLOTS_DIR = LOCKS_ROOT / "jimeng_slots"

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
STILL_ACTIVE = 259


def now_iso() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def is_pid_alive(pid: int) -> bool:
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            err = ctypes.GetLastError()
            # Error 5 (ERROR_ACCESS_DENIED) means process exists under another privilege
            return err == 5
        try:
            exit_code = ctypes.c_ulong()
            ok = kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code))
            if not ok:
                return False
            return exit_code.value == STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _is_lock_stale(lock_path: Path, stale_sec: int) -> bool:
    try:
        raw = json.loads(lock_path.read_text(encoding="utf-8"))
        pid = int(raw.get("pid", 0))
        if pid and not is_pid_alive(pid):
            return True
        ts_val = float(raw.get("acquired_epoch", 0.0))
        if ts_val > 0 and (time.time() - ts_val) > stale_sec:
            return True
    except Exception:
        try:
            age = time.time() - lock_path.stat().st_mtime
            if age > 10.0:
                return True
        except FileNotFoundError:
            return True
    return False


def _try_claim_file(lock_path: Path, payload: dict[str, Any], stale_sec: int) -> bool:
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    if lock_path.exists() and _is_lock_stale(lock_path, stale_sec):
        try:
            lock_path.unlink()
        except FileNotFoundError:
            pass
    try:
        fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        try:
            os.write(fd, (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        finally:
            os.close(fd)
        return True
    except FileExistsError:
        return False


def _release_file(lock_path: Path, expected_token: str) -> None:
    try:
        raw = json.loads(lock_path.read_text(encoding="utf-8"))
        if raw.get("token") == expected_token or raw.get("pid") == os.getpid():
            lock_path.unlink()
    except FileNotFoundError:
        pass
    except Exception:
        pass


@contextlib.contextmanager
def acquire_gpu_lock(owner: str, timeout_sec: int = 1800, stale_sec: int = 2700) -> Iterator[dict[str, Any]]:
    """Serialize heavy local GPU tasks (IndexTTS-2.5, faster-whisper) across concurrent windows."""
    token = f"{os.getpid()}_{time.time_ns()}"
    deadline = time.time() + timeout_sec
    while True:
        payload = {
            "pid": os.getpid(),
            "owner": owner,
            "token": token,
            "acquired_at": now_iso(),
            "acquired_epoch": time.time(),
            "host": os.environ.get("COMPUTERNAME", ""),
        }
        if _try_claim_file(GPU_LOCK_FILE, payload, stale_sec):
            try:
                yield payload
            finally:
                _release_file(GPU_LOCK_FILE, token)
            return
        if time.time() >= deadline:
            raise TimeoutError(f"Timed out after {timeout_sec}s waiting for local GPU lock: {GPU_LOCK_FILE}")
        time.sleep(2.0)


@contextlib.contextmanager
def acquire_jimeng_slot(
    owner: str,
    max_slots: int | None = None,
    timeout_sec: int = 3600,
    stale_sec: int = 5400,
) -> Iterator[dict[str, Any]]:
    """Bounded concurrency semaphore (1..3 slots) for Jimeng cloud generation across parallel windows."""
    if max_slots is None:
        env_val = os.environ.get("FACTORY_MAX_JIMENG_SLOTS", "2").strip()
        try:
            max_slots = int(env_val)
        except ValueError:
            max_slots = 2
    max_slots = max(1, min(3, int(max_slots)))

    token = f"{os.getpid()}_{time.time_ns()}"
    deadline = time.time() + timeout_sec
    while True:
        for idx in range(max_slots):
            slot_path = JIMENG_SLOTS_DIR / f"slot_{idx}.lock"
            payload = {
                "slot": idx,
                "max_slots": max_slots,
                "pid": os.getpid(),
                "owner": owner,
                "token": token,
                "acquired_at": now_iso(),
                "acquired_epoch": time.time(),
            }
            if _try_claim_file(slot_path, payload, stale_sec):
                try:
                    yield payload
                finally:
                    _release_file(slot_path, token)
                return
        if time.time() >= deadline:
            raise TimeoutError(f"Timed out after {timeout_sec}s waiting for Jimeng cloud slot (max_slots={max_slots})")
        time.sleep(3.0)


def check_oauth_ttl(min_minutes: int = 35, profile: str = "default", region: str = "cn") -> dict[str, Any]:
    """Verify Dreamina OAuth login state and remaining token lifetime."""
    cmd = [
        "dreamina-canvas",
        "auth",
        "status",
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
        return {
            "ok": False,
            "logged_in": False,
            "remaining_minutes": 0.0,
            "needs_relogin": True,
            "error": (proc.stderr or proc.stdout).strip(),
        }

    parsed = json.loads(proc.stdout)
    data = parsed.get("data") or {}
    logged_in = bool(parsed.get("ok") and data.get("loggedIn"))
    expires_raw = str(data.get("expiresAt", "")).strip()
    remaining_min = 0.0
    if expires_raw:
        norm = expires_raw[:-1] + "+00:00" if expires_raw.endswith("Z") else expires_raw
        # Truncate >6 fractional digits so Python fromisoformat always accepts .NET 7-digit ticks
        if "." in norm:
            head, tail = norm.split(".", 1)
            tz_pos = max(tail.find("+"), tail.find("-"))
            if tz_pos > 6:
                norm = f"{head}.{tail[:6]}{tail[tz_pos:]}"
        exp_dt = datetime.datetime.fromisoformat(norm)
        now_dt = datetime.datetime.now(exp_dt.tzinfo or datetime.timezone.utc)
        remaining_min = round((exp_dt - now_dt).total_seconds() / 60.0, 2)

    enough_ttl = logged_in and remaining_min >= float(min_minutes)
    return {
        "ok": enough_ttl,
        "logged_in": logged_in,
        "expires_at": expires_raw,
        "remaining_minutes": remaining_min,
        "min_required_minutes": min_minutes,
        "needs_relogin": not enough_ttl,
    }


def read_locks_status() -> dict[str, Any]:
    gpu_info = None
    if GPU_LOCK_FILE.is_file():
        try:
            gpu_info = json.loads(GPU_LOCK_FILE.read_text(encoding="utf-8"))
        except Exception:
            gpu_info = {"corrupt": True}

    slots: list[dict[str, Any]] = []
    if JIMENG_SLOTS_DIR.is_dir():
        for sp in sorted(JIMENG_SLOTS_DIR.glob("slot_*.lock")):
            try:
                slots.append(json.loads(sp.read_text(encoding="utf-8")))
            except Exception:
                slots.append({"file": sp.name, "corrupt": True})

    return {
        "locks_root": str(LOCKS_ROOT),
        "gpu_lock": gpu_info,
        "jimeng_active_slots": slots,
        "oauth_ttl": check_oauth_ttl(min_minutes=20),
    }


def run_self_test() -> dict[str, Any]:
    with acquire_gpu_lock("self_test_gpu", timeout_sec=10):
        assert GPU_LOCK_FILE.is_file(), "GPU lock file was not created"
        gpu_holder = json.loads(GPU_LOCK_FILE.read_text(encoding="utf-8"))["owner"]
    assert not GPU_LOCK_FILE.is_file(), "GPU lock file was not released"

    with acquire_jimeng_slot("self_test_s0", max_slots=2, timeout_sec=10) as s0:
        with acquire_jimeng_slot("self_test_s1", max_slots=2, timeout_sec=10) as s1:
            assert s0["slot"] != s1["slot"], "Expected two distinct Jimeng semaphore slots"
    remaining_locks = list(JIMENG_SLOTS_DIR.glob("slot_*.lock")) if JIMENG_SLOTS_DIR.is_dir() else []
    assert not remaining_locks, f"Jimeng slots leaked: {remaining_locks}"

    # Verify stale dead-PID lock auto-recovery
    stale_path = JIMENG_SLOTS_DIR / "slot_0.lock"
    stale_path.parent.mkdir(parents=True, exist_ok=True)
    stale_path.write_text(json.dumps({"pid": 999999, "owner": "dead_proc", "acquired_epoch": 1.0}), encoding="utf-8")
    with acquire_jimeng_slot("self_test_reclaim", max_slots=1, timeout_sec=10) as s_rec:
        assert s_rec["owner"] == "self_test_reclaim"

    ttl = check_oauth_ttl(min_minutes=1)
    return {
        "ok": True,
        "gpu_lock_tested": gpu_holder == "self_test_gpu",
        "jimeng_semaphore_tested": True,
        "stale_lock_reclaim_tested": True,
        "oauth_ttl": ttl,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Multi-window engineering lock & OAuth TTL guard utility.")
    parser.add_argument("--status", action="store_true", help="Print active locks and OAuth TTL status")
    parser.add_argument("--self-test", action="store_true", help="Run non-destructive GPU/Jimeng/TTL self-test")
    parser.add_argument("--min-oauth-minutes", type=int, default=35)
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    if args.self_test:
        res = run_self_test()
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["ok"] else 1

    status = read_locks_status()
    status["oauth_ttl"] = check_oauth_ttl(min_minutes=args.min_oauth_minutes)
    print(json.dumps(status, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
