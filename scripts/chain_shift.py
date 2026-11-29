"""Queue the next market-wire chunk.

The chain runs around the clock (out-of-window chunks idle), so 07:00 IST needs no
cron. A shift that failed within MIN_HEALTHY_SECONDS of starting is not chained:
that is a crash at start, and chaining it repeats the crash every ~25 seconds
(18-27 Nov: 8,855 failed runs). The watchdog restarts the chain later.

The current job is still running when this script runs, so it must only
dispatch (which queues behind the concurrency group) and never cancel.
"""
import os
import subprocess
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scripts.actions_shift import IST

WORKFLOW = "market-wire.yml"
MIN_HEALTHY_SECONDS = 10 * 60


def main():
    outcome = os.environ.get("SHIFT_OUTCOME", "success")
    if outcome != "success":
        started = os.environ.get("SHIFT_STARTED_AT")
        ran = int(datetime.now(IST).timestamp()) - int(started) if started else 0
        if ran < MIN_HEALTHY_SECONDS:
            print(f"shift {outcome} after {ran} s; not chaining a crash at start")
            return 0
    ref = os.environ.get("CHAIN_REF") or os.environ.get("GITHUB_REF_NAME") or "main"
    cmd = ["gh", "workflow", "run", WORKFLOW, "--ref", ref,
           "-f", "max_minutes=0", "-f", "dry_run=false"]
    print("chaining next chunk on", ref)
    result = subprocess.run(cmd, check=False)
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
