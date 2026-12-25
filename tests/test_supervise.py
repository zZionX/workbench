"""Black-box contract tests. No network, tmux, credentials, or model calls."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

TOOL = Path(__file__).resolve().parents[1] / ".agents/skills/long-task/scripts/supervise.py"


def python(code):
    return [sys.executable, "-c", code]


def stage(name="a", code="print('ok')", **changes):
    return dict({"name": name, "argv": python(code), "verify": python("pass"), "timeout_s": 10},
                **changes)


class Supervision(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base / "run with spaces"
        self.plan = self.base / "plan.json"

    def call(self, cmd, *args, ok=True):
        p = subprocess.run([sys.executable, TOOL, cmd, self.root, *args],
                           capture_output=True, text=True, timeout=15)
        if not ok:
            self.assertNotEqual(p.returncode, 0, p.stdout)
            return
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def launch(self, *stages, background=False):
        self.plan.write_text(json.dumps({"stages": stages}))
        if not background:
            return self.call("run", self.plan)
        proc = subprocess.Popen([sys.executable, TOOL, "run", self.root, self.plan],
                                stdout=subprocess.DEVNULL)

        def cleanup():
            if proc.poll() is None:
                proc.kill()
            proc.wait(timeout=5)

        self.addCleanup(cleanup)
        for _ in range(200):
            if (self.root / "state.json").exists() and self.state()["current"].get("pid"):
                return proc
            time.sleep(0.02)
        self.fail("supervisor never started a child")

    def state(self):
        return json.loads((self.root / "state.json").read_text())

    def claim(self, result, kind):
        evt = result["pending"]
        self.assertEqual(evt["event"], kind, result)
        return self.call("ack", evt["id"], "--owner", "one")["pending"]["id"]

    def resolve(self, event_id, action, **kw):
        return self.call("resolve", event_id, action, "--owner", "one", "--note", "test", **kw)

    def test_gate_replay_and_final_acceptance(self):
        gated = self.launch(stage(decision_after=True), stage("b"), stage("c"))
        self.assertEqual(len(gated["passed"]), 1)
        evt = gated["pending"]["id"]
        self.resolve(evt, "next", ok=False)
        self.assertEqual(self.call("wait")["pending"]["id"], evt)
        self.claim(gated, "DECISION_REQUIRED")
        self.call("ack", evt, "--owner", "two", ok=False)
        self.assertEqual(self.call("wait")["pending"]["owner"], "one")
        self.resolve(evt, "finish", ok=False)
        self.resolve(evt, "retry", ok=False)
        final = self.resolve(evt, "next")
        self.resolve(evt, "next", ok=False)
        self.assertEqual([v["stage"] for v in final["passed"]], list("abc"))
        done = self.claim(final, "ALL_COMPLETED")
        self.assertEqual(self.resolve(done, "finish")["phase"], "FINISHED")
        self.assertEqual(self.call("wait")["phase"], "FINISHED")
        self.assertEqual(len(self.state()["history"]), 2)
        self.call("run", self.plan, ok=False)

    def test_invalid_results_block_advance(self):
        result = self.launch(stage(verify=python("exit(4)")), stage("b"))
        eid = self.claim(result, "INVALID")
        self.assertEqual(result["current"]["argv_exit"], 0)
        self.assertEqual(result["current"]["verify_exit"], 4)
        self.assertFalse(result["passed"])
        self.resolve(eid, "next", ok=False)
        self.resolve(eid, "retry", ok=False)
        self.assertEqual(self.resolve(eid, "stop")["phase"], "STOPPED")

    def test_final_progress_and_separate_execution_times(self):
        code = ('import os, pathlib, time; time.sleep(0.2); '
                'pathlib.Path(os.environ["WB_PROGRESS"]).write_text("6")')
        r = self.launch(stage(code=code, stall_s=3, verify_timeout_s=5))
        self.claim(r, "ALL_COMPLETED")
        cur = self.state()["attempts"][0]
        self.assertEqual(cur["progress"], 6)
        self.assertEqual(cur["timeout_s"], 10)
        self.assertEqual(cur["verify_timeout_s"], 5)
        self.assertLess(cur["started_at"], cur["verify_started_at"])
        self.assertGreaterEqual(cur["argv_duration_s"], 0.2)
        self.assertGreater(cur["verify_duration_s"], 0)

    def test_repeated_count_is_not_progress(self):
        code = """import os, pathlib, time
p = pathlib.Path(os.environ["WB_PROGRESS"])
p.write_text("1")
for i in range(40):
    time.sleep(0.1)
    p.touch()
"""
        r = self.launch(stage(code=code, stall_s=0.4))
        self.claim(r, "STALLED")
        self.assertEqual(r["current"]["progress"], 1)

    def test_retry_exhaustion_and_logs(self):
        r = self.launch(stage(code="print('transient'); exit(75)", retry_codes=[75], max_retries=1))
        self.claim(r, "RETRY_EXHAUSTED")
        self.assertEqual(r["retries"], 1)
        self.assertEqual(len(self.state()["attempts"]), 2)
        self.assertEqual(len(list(self.root.glob("*/argv.log"))), 2)

    def test_retry_then_pass(self):
        code = 'import os; exit(75 if os.environ["WB_ATTEMPT"].endswith("0001") else 0)'
        r = self.launch(stage(code=code, retry_codes=[75], max_retries=1))
        self.claim(r, "ALL_COMPLETED")
        self.assertEqual(r["passed"][0]["attempt"], "attempt-0002")

    def test_repair_without_replaying_passed_stages(self):
        code = 'from pathlib import Path; exit(0 if Path("fixed").exists() else 2)'
        r = self.launch(stage(), stage("b", code, max_repairs=1, retry_codes=[75], max_retries=1))
        eid = self.claim(r, "BLOCKED")
        self.assertEqual(r["retries"], 0)
        (self.base / "fixed").touch()
        self.plan.write_text("{}")  # resumption uses the original plan snapshot
        r = self.resolve(eid, "retry")
        self.claim(r, "ALL_COMPLETED")
        self.assertEqual([a["stage"] for a in self.state()["attempts"]], ["a", "b", "b"])

    def test_live_but_stalled_and_deadlines(self):
        s = stage(code="import time; time.sleep(4)", stall_s=0.2, max_repairs=1)
        first = self.launch(s)
        eid = self.claim(first, "STALLED")
        eid = self.claim(self.resolve(eid, "retry"), "STALLED")
        self.resolve(eid, "retry", ok=False)
        for step in ("argv", "verify"):
            self.root = self.base / step
            timeout = stage(**{step: python("import time; time.sleep(4)"),
                               "timeout_s": 0.3, "verify_timeout_s": 0.3})
            r = self.launch(timeout)
            self.claim(r, "TIMEOUT")
            self.assertEqual(r["current"]["step"], step)

    def test_early_waiter_exit_and_window_renewal(self):
        proc = self.launch(stage(code="import time; time.sleep(1.5); exit(3)"), background=True)
        self.assertEqual(self.call("wait", "--timeout", "0.1")["notice"], "WINDOW_END")
        self.call("recover", ok=False)
        self.assertEqual(self.call("status")["phase"], "RUNNING")
        # A 60s waiter would hit call()'s own 15s timeout if the event didn't wake it.
        event = self.call("wait", "--timeout", "60")
        proc.wait(timeout=3)
        self.claim(event, "BLOCKED")

    def test_lost_supervisor_and_reconciliation(self):
        proc = self.launch(stage(code="import time; time.sleep(0.8)"), background=True)
        proc.kill()
        proc.wait(timeout=3)
        self.assertEqual(self.call("wait")["notice"], "SUPERVISOR_LOST")
        evt = self.claim(self.call("recover"), "INTERRUPTED")
        self.call("recover", ok=False)
        self.resolve(evt, "retry", ok=False)
        self.assertFalse(self.state()["passed"])
        time.sleep(0.8)  # allow the independent foreground command to exit

    def test_stale_heartbeat_while_lock_held(self):
        import fcntl
        self.launch(stage())
        s = self.state()
        s.update(phase="RUNNING", pending=None, updated_at=time.time() - 60)
        with (self.root / "writer.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            (self.root / "state.json").write_text(json.dumps(s))
            self.assertEqual(self.call("wait")["notice"], "HEARTBEAT_STALE")
            self.call("recover", ok=False)

    def test_owner_race(self):
        eid = self.launch(stage())["pending"]["id"]

        def ack(owner):
            return subprocess.run([sys.executable, TOOL, "ack", self.root, eid, "--owner", owner],
                                  timeout=5, capture_output=True).returncode

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(ack, ("one", "two"))), [0, 1])

    def test_invalid_plans_do_not_launch_first_stage(self):
        for broken in (stage("b", retry_codes=[0], max_retries=1), stage("b", verify=[]),
                       stage("b", stall_s=-1), stage("b", timeout_s=float("nan")),
                       stage("b", decision_after="false"), stage("b", max_retry=2), stage()):
            self.plan.write_text(json.dumps({"stages": [stage(), broken]}))
            self.call("run", self.plan, ok=False)
            self.assertFalse(self.root.exists())


if __name__ == "__main__":
    unittest.main()
