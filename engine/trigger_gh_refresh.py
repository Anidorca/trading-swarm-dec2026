#!/usr/bin/env python3
"""macOS LaunchAgent helper: triggers GitHub Actions workflow only if current UTC half-hour lacks a refresh."""
import base64
import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone

REPO = "Anidorca/trading-swarm-dec2026"
WORKFLOW = "refresh-live-prices.yml"
REF = "main"
GH_BIN = shutil.which("gh") or "/opt/homebrew/bin/gh"
ACTIVE_STATUSES = {"queued", "in_progress", "waiting", "requested", "pending"}


def parse_iso(txt: str):
    if not txt:
        return None
    try:
        dt = datetime.fromisoformat(str(txt).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def run_gh(args: list, timeout: int = 20):
    return subprocess.run(
        [GH_BIN] + args,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def log(msg: str):
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    print(f"[{now}] {msg}", flush=True)


def remote_journal_is_fresh(slot_start: datetime, slot_key: str) -> bool:
    res = run_gh(
        [
            "api",
            "-H",
            "Accept: application/vnd.github.raw+json",
            f"repos/{REPO}/contents/data/trade_journal.json?ref={REF}",
        ]
    )
    if res.returncode != 0 or not res.stdout.strip():
        log(f"Could not read remote journal (rc={res.returncode}); continuing check.")
        return False
    try:
        data = json.loads(res.stdout)
        if isinstance(data, dict) and "content" in data and data.get("encoding") == "base64":
            data = json.loads(base64.b64decode(data["content"]).decode("utf-8"))
        upd = parse_iso(data.get("updated_utc"))
        if data.get("last_checkpoint_slot") == slot_key and upd and upd >= slot_start:
            log(f"Remote journal already fresh for slot {slot_key} (updated {data.get('updated_utc')}); skipping.")
            return True
    except Exception as exc:
        log(f"Remote journal parse error ({exc}); continuing check.")
    return False


def active_or_done_run_exists(slot_start: datetime, slot_key: str) -> bool:
    res = run_gh(
        [
            "run",
            "list",
            "--repo",
            REPO,
            "--workflow",
            WORKFLOW,
            "--limit",
            "5",
            "--json",
            "databaseId,status,conclusion,createdAt,event",
        ]
    )
    if res.returncode != 0:
        log(f"gh run list failed (rc={res.returncode}): {res.stderr.strip()}")
        return True  # Avoid spamming triggers if API/auth is temporarily unreachable

    runs = json.loads(res.stdout or "[]")
    for r in runs:
        status = (r.get("status") or "").lower()
        if status in ACTIVE_STATUSES:
            log(f"Run {r.get('databaseId')} already {status}; skipping.")
            return True

    for r in runs:
        status = (r.get("status") or "").lower()
        concl = (r.get("conclusion") or "").lower()
        created = parse_iso(r.get("createdAt"))
        if status == "completed" and concl == "success" and created and created >= slot_start:
            log(f"Successful run {r.get('databaseId')} already ran in slot {slot_key}; skipping.")
            return True

    return False


def main() -> int:
    now = datetime.now(timezone.utc)
    slot_min = 0 if now.minute < 30 else 30
    slot_start = now.replace(minute=slot_min, second=0, microsecond=0)
    slot_key = slot_start.strftime("%Y%m%d%H%M")

    if remote_journal_is_fresh(slot_start, slot_key):
        return 0
    if active_or_done_run_exists(slot_start, slot_key):
        return 0

    log(f"Slot {slot_key} needs refresh; triggering {WORKFLOW} on {REF}...")
    trig = run_gh(["workflow", "run", WORKFLOW, "--repo", REPO, "--ref", REF])
    if trig.returncode != 0:
        log(f"Trigger failed (rc={trig.returncode}): {trig.stderr.strip()}")
        return trig.returncode
    log(f"Triggered {WORKFLOW} cleanly for slot {slot_key}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
