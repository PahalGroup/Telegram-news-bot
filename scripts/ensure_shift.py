"""Watchdog: if no market-wire chunk is running or queued, restart the chain.

The chain runs around the clock (out-of-window chunks idle), so this works at any hour.
"""
import json
import os
import subprocess
import sys
from datetime import datetime, timezone


WORKFLOW = "market-wire.yml"
STALE_QUEUED_SECONDS = 15 * 60


def gh(*args, check=True):
    result = subprocess.run(["gh", *args], check=False, capture_output=True, text=True)
    if check and result.returncode != 0:
        sys.stderr.write(result.stderr)
        raise SystemExit(f"gh {' '.join(args)} failed ({result.returncode})")
    return result


def main():
    raw = gh("run", "list", "-w", WORKFLOW, "-L", "20",
             "--json", "databaseId,status,createdAt,url,event").stdout
    runs = json.loads(raw)
    live = [r for r in runs if r["status"] == "in_progress"]
    if live:
        print("shift already running", live[0]["url"])
        return 0
    now = datetime.now(timezone.utc)
    for run in runs:
        if run["status"] not in ("queued", "waiting", "pending"):
            continue
        created = datetime.fromisoformat(run["createdAt"].replace("Z", "+00:00"))
        age = (now - created).total_seconds()
        if age <= STALE_QUEUED_SECONDS:
            print("shift already queued", run["url"])
            return 0
        print("stale queued run", run["url"], "age_s=", int(age), "; will start a new one")
        gh("run", "cancel", str(run["databaseId"]), check=False)
        gh("api", "-X", "POST",
           f"repos/{os.environ.get('GITHUB_REPOSITORY', 'PahalGroup/Telegram-news-bot')}/actions/runs/{run['databaseId']}/force-cancel",
           check=False)
    ref = os.environ.get("CHAIN_REF") or os.environ.get("GITHUB_REF_NAME") or "main"
    print("dispatching live shift on", ref)
    result = gh("workflow", "run", WORKFLOW, "--ref", ref,
                "-f", "max_minutes=0", "-f", "dry_run=false")
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
