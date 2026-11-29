"""The posting chain must start itself at 07:00 IST and stop after a crash at start.

GitHub cron on this repo fires 6-10 hours late, so 07:00 cannot depend on it.
"""
import re
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

from scripts import chain_shift, ensure_shift
from scripts.actions_shift import IST, MAX_SHIFT, idle_seconds

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"


def at(h, m=0):
    return datetime(2026, 11, 4, h, m, tzinfo=IST)


class IdleUntilOpen(unittest.TestCase):
    def test_night_chunk_idles_and_the_last_one_ends_at_0700(self):
        self.assertEqual(idle_seconds(at(23, 30)), MAX_SHIFT)
        self.assertEqual(idle_seconds(at(3, 0)), MAX_SHIFT)
        self.assertEqual(idle_seconds(at(6, 40)), 20 * 60)

    def test_no_idle_inside_the_window(self):
        for h, m in ((7, 0), (12, 0), (23, 29)):
            self.assertEqual(idle_seconds(at(h, m)), 0)


class ChainDecision(unittest.TestCase):
    def run_chain(self, outcome, ran_seconds, now=None):
        now = now or at(10)
        env = {"SHIFT_OUTCOME": outcome, "CHAIN_REF": "main"}
        if ran_seconds is not None:
            env["SHIFT_STARTED_AT"] = str(int(now.timestamp()) - ran_seconds)
        with patch.dict("os.environ", env, clear=False), \
             patch.object(chain_shift, "datetime") as dt, \
             patch.object(chain_shift.subprocess, "run") as run:
            dt.now.return_value = now
            run.return_value = MagicMock(returncode=0)
            code = chain_shift.main()
        return code, run.called

    def test_chains_after_a_good_chunk(self):
        self.assertEqual(self.run_chain("success", 3000), (0, True))

    def test_chains_overnight_so_0700_needs_no_cron(self):
        self.assertEqual(self.run_chain("success", 3000, now=at(23, 30)), (0, True))
        self.assertEqual(self.run_chain("success", 3000, now=at(3, 0)), (0, True))

    def test_chains_after_a_crash_late_in_a_chunk(self):
        self.assertEqual(self.run_chain("failure", 30 * 60), (0, True))

    def test_crash_at_start_does_not_chain(self):
        # 18-27 Nov: a startup crash chained every ~25 s, 8,855 failed runs.
        self.assertEqual(self.run_chain("failure", 20), (0, False))

    def test_shift_never_ran_does_not_chain(self):
        # pip install failed, so the shift step was skipped.
        self.assertEqual(self.run_chain("skipped", None), (0, False))


class Watchdog(unittest.TestCase):
    def test_restarts_a_broken_chain_at_night(self):
        listed = MagicMock(returncode=0, stdout="[]", stderr="")
        with patch.object(ensure_shift, "datetime") as dt, \
             patch.object(ensure_shift.subprocess, "run", return_value=listed) as run:
            dt.now.return_value = at(2, 0).astimezone(timezone.utc)
            ensure_shift.main()
        cmds = [c.args[0] for c in run.call_args_list]
        self.assertTrue(any(c[:3] == ["gh", "workflow", "run"] for c in cmds), cmds)


class WorkflowWiring(unittest.TestCase):
    def setUp(self):
        self.wire = (WORKFLOWS / "market-wire.yml").read_text()

    def test_state_is_saved_only_when_it_was_restored(self):
        # 27 Nov: pip failed, restore was skipped, and saving the bare checkout
        # replaced 15,732 seen IDs with 78.
        save = self.wire.split("name: Save wire state", 1)[1].split("- ", 1)[0]
        self.assertIn("steps.restore.outcome == 'success'", save)
        self.assertRegex(self.wire, r"id: restore\b")

    def test_chain_step_sees_how_the_shift_ended(self):
        chain = self.wire.split("name: Chain next chunk", 1)[1]
        self.assertIn("steps.shift.outcome", chain)
        self.assertIn("SHIFT_STARTED_AT", self.wire)

    def test_no_blind_cron_start(self):
        # Late crons queued behind live chunks and cancelled them; the
        # watchdog checks for a running shift first.
        on = self.wire.split("\njobs:", 1)[0]
        self.assertNotIn("schedule:", on)

    def test_installs_prefer_wheels(self):
        # 27 Nov: lxml 6.2.0 was source-only for minutes and pip could not build it.
        for path in WORKFLOWS.glob("*.yml"):
            for line in path.read_text().splitlines():
                if "pip install" in line:
                    self.assertIn("--prefer-binary", line, f"{path.name}: {line.strip()}")


if __name__ == "__main__":
    unittest.main()
