#!/usr/bin/env python3
"""Local foreground stage supervisor and one-shot event waiter (POSIX, Python 3.9+)."""

import argparse
import fcntl
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid
from contextlib import contextmanager


HEARTBEAT = 5
STALE = 30


def require(ok, message):
    if not ok:
        raise ValueError(message)


def seconds(value):
    n = float(value)
    require(math.isfinite(n) and n > 0, "expected positive finite seconds")
    return n


def read_plan(path):
    plan = json.loads(path.read_text(encoding="utf-8"))
    require(isinstance(plan, dict) and set(plan) == {"stages"}, "expected {stages: [...]}")
    stages = plan["stages"]
    require(isinstance(stages, list) and stages, "missing stages")
    names = set()
    allowed = {"name", "argv", "verify", "timeout_s", "stall_s", "verify_timeout_s",
               "retry_codes", "max_retries", "max_repairs", "decision_after"}
    for stage in stages:
        require(isinstance(stage, dict) and not stage.keys() - allowed, "invalid stage or unknown key")
        name = stage.get("name")
        require(isinstance(name, str) and name.strip() and name not in names, "invalid/duplicate stage")
        names.add(name)
        for key in ("argv", "verify"):
            args = stage.get(key)
            require(isinstance(args, list) and args and args[0]
                    and all(isinstance(x, str) and "\0" not in x for x in args), f"{name}: {key}")
        for key in ("timeout_s", "stall_s", "verify_timeout_s"):
            if key == "timeout_s" or key in stage:
                require(type(stage.get(key)) in (int, float), f"{name}: {key}")
                seconds(stage[key])
        for key in ("max_retries", "max_repairs"):
            require(type(stage.get(key, 0)) is int and stage.get(key, 0) >= 0, f"{name}: {key}")
        codes = stage.get("retry_codes", [])
        require(isinstance(codes, list) and all(type(c) is int and 1 <= c <= 255 for c in codes)
                and bool(codes) == bool(stage.get("max_retries")), f"{name}: invalid retry policy")
        require(type(stage.get("decision_after", False)) is bool, f"{name}: decision_after")
    return stages


@contextmanager
def exclusive(root):
    # Keep this inode stable. Only the state snapshot is replaced.
    with (root / "writer.lock").open("a") as file:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("writer active; use status or wait") from None
        yield


def save(root, state):
    state["updated_at"] = time.time()
    tmp = root / "state.tmp"
    with tmp.open("w", encoding="utf-8") as out:
        json.dump(state, out, ensure_ascii=False, allow_nan=False)
        out.flush()
        os.fsync(out.fileno())
    tmp.replace(root / "state.json")
    fd = os.open(root, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def read(root):
    s = json.loads((root / "state.json").read_text(encoding="utf-8"))
    require(s["version"] == 1, "unsupported state version")
    return s


def summary(s):
    return {k: s[k] for k in ("run_id", "phase", "updated_at", "supervisor_pid",
                              "current", "passed", "retries", "repairs", "pending")}


def pause(root, s, kind, reason):
    s["phase"] = "PAUSED"
    s["pending"] = dict(id=f'{s["run_id"]}-{len(s["history"]) + 1}', event=kind,
                        reason=reason, created_at=time.time(), owner=None)
    save(root, s)
    return summary(s)


def observe(root, timeout):
    end = time.monotonic() + timeout
    # A detached launcher can return before the very first atomic snapshot.
    startup = min(end, time.monotonic() + 5)
    while not (root / "state.json").exists() and time.monotonic() < startup:
        time.sleep(0.1)
    while True:
        s = read(root)
        if s["phase"] != "RUNNING":
            return summary(s)
        # The lock check is independent of a potentially frozen supervisor.
        with (root / "writer.lock").open("r") as file:
            try:
                fcntl.flock(file, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:
                if time.time() - s["updated_at"] >= STALE:
                    return dict(summary(s), notice="HEARTBEAT_STALE")
            else:
                s = read(root)  # close the race with normal exit
                if s["phase"] == "RUNNING":
                    return dict(summary(s), notice="SUPERVISOR_LOST")
                return summary(s)
        remaining = end - time.monotonic()
        if remaining <= 0:
            return dict(summary(s), notice="WINDOW_END") if timeout else summary(s)
        time.sleep(min(1, remaining))


def stop_child(proc):
    # Only the foreground child we spawned. Never signal a PID from stored state.
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=3)


def record_progress(path, cur):
    if not path.exists():
        return False
    count = int(path.read_text(encoding="ascii").strip())
    require(count >= 0, "negative progress")
    if count <= cur.get("progress", 0):
        return False
    cur.update(progress=count, progress_at=time.time())
    return True


def execute(root, s, stage, key):
    cur = s["current"]
    folder = root / cur["attempt"]
    verifying = key == "verify"
    progress = folder / "progress"
    stall = None if verifying else stage.get("stall_s")
    limit = stage.get("verify_timeout_s", 300) if verifying else stage["timeout_s"]
    previous = str(root / s["passed"][-1]["attempt"]) if s["passed"] else ""
    env = dict(os.environ, WB_ATTEMPT=str(folder), WB_PROGRESS=str(progress), WB_PREVIOUS=previous,
               WB_RUN_ID=s["run_id"], WB_STAGE=stage["name"])
    cur.update(step=key, pid=None)
    if verifying:
        cur.update(verify_started_at=time.time(), verify_timeout_s=limit)
    else:
        cur.update(started_at=time.time(), timeout_s=limit)
    save(root, s)  # persist intent before spawning
    start = last = time.monotonic()
    with (folder / (key + ".log")).open("xb") as log:
        proc = subprocess.Popen(stage[key], env=env, cwd=s["cwd"], stdin=subprocess.DEVNULL,
                                stdout=log, stderr=subprocess.STDOUT)
        cur["pid"] = proc.pid
        fault = None
        try:
            save(root, s)
            beat = start
            while proc.poll() is None:
                now = time.monotonic()
                if now - start >= limit:
                    fault = ("TIMEOUT", f"{key}: exceeded {limit}s")
                    break
                if stall:
                    if record_progress(progress, cur):
                        last = now
                    if now - last >= stall:
                        fault = ("STALLED", f"no increasing progress for {stall}s")
                        break
                if now - beat >= HEARTBEAT:
                    save(root, s)
                    beat = now
                delay = min(1, limit - (now - start))
                if stall:
                    delay = min(delay, stall - (now - last))
                try:
                    proc.wait(timeout=delay)
                except subprocess.TimeoutExpired:
                    pass
        finally:
            stop_child(proc)
            cur[key + "_duration_s"] = time.monotonic() - start
            cur[key + "_exit"] = proc.returncode
            cur["pid"] = None
    if stall and not fault:
        # The worker may publish its final count just before exiting.
        record_progress(progress, cur)
    if fault:
        return fault
    if proc.returncode:
        return ("INVALID" if verifying else "BLOCKED", f"{key}: exit {proc.returncode}")
    return None


def advance(root, s):
    s.update(phase="RUNNING", supervisor_pid=os.getpid())
    while len(s["passed"]) < len(s["stages"]):
        stage = s["stages"][len(s["passed"])]
        cur = dict(stage=stage["name"], attempt=f'attempt-{len(s["attempts"]) + 1:04d}')
        s["current"] = cur
        save(root, s)
        (root / cur["attempt"]).mkdir()
        fault = execute(root, s, stage, "argv")
        if not fault:
            fault = execute(root, s, stage, "verify")
        s["attempts"].append(dict(cur, ended_at=time.time(), fault=fault))
        if fault:
            if fault[0] == "BLOCKED" and cur["argv_exit"] in stage.get("retry_codes", []):
                if s["retries"] >= stage["max_retries"]:
                    return pause(root, s, "RETRY_EXHAUSTED", fault[1])
                s["retries"] += 1
                cur["step"] = "backoff"
                save(root, s)
                for _ in range(2 ** min(6, s["retries"] - 1)):
                    time.sleep(1)
                    save(root, s)
                continue
            return pause(root, s, *fault)
        s["passed"].append(dict(stage=cur["stage"], attempt=cur["attempt"]))
        s.update(retries=0, repairs=0)
        if len(s["passed"]) == len(s["stages"]):
            return pause(root, s, "ALL_COMPLETED", "verify final deliverables and resource release")
        if stage.get("decision_after"):
            return pause(root, s, "DECISION_REQUIRED", "review evidence before starting next stage")
    raise ValueError("no remaining stages")


def supervise(root, s):
    try:
        return advance(root, s)
    except (OSError, ValueError, subprocess.SubprocessError, KeyboardInterrupt) as exc:
        cur = s["current"]
        if cur and (not s["attempts"] or s["attempts"][-1]["attempt"] != cur["attempt"]):
            s["attempts"].append(dict(cur, ended_at=time.time(), fault=type(exc).__name__))
        return pause(root, s, "INTERRUPTED", f"{type(exc).__name__}: {str(exc)[:300]}")


def handle(args):
    root = args.directory.resolve()
    if args.cmd in ("wait", "status"):
        return observe(root, getattr(args, "timeout", 0))
    if args.cmd == "run":
        path = args.plan.resolve()
        stages = read_plan(path)
        root.mkdir(mode=0o700, parents=True)  # never adopt an existing run
        with exclusive(root):
            state = dict(version=1, run_id=uuid.uuid4().hex, stages=stages, cwd=str(path.parent),
                         current=None, attempts=[], passed=[], pending=None, history=[],
                         retries=0, repairs=0)
            return supervise(root, state)
    with exclusive(root):
        s = read(root)
        if args.cmd == "recover":
            require(s["phase"] == "RUNNING", "only recover an abandoned RUNNING snapshot")
            cur = s["current"]
            if not s["attempts"] or s["attempts"][-1]["attempt"] != cur["attempt"]:
                s["attempts"].append(dict(cur, fault="unknown outcome"))
            return pause(root, s, "INTERRUPTED", "writer gone; reconcile live jobs and outputs")
        event = s["pending"]
        require(event and event["id"] == args.event_id, "missing or obsolete event")
        require(args.owner.strip(), "empty owner")
        if args.cmd == "ack":
            require(event["owner"] in (None, args.owner), "event claimed by another owner")
            if event["owner"] is None:
                event.update(owner=args.owner, ack_at=time.time())
                save(root, s)
            return summary(s)
        require(event["owner"] == args.owner, "ack with this owner first")
        require(args.note.strip(), "provide evidence or a handoff note")
        kind = event["event"]
        action = args.action
        if action == "next":
            require(kind == "DECISION_REQUIRED", "not at a decision gate")
        elif action == "finish":
            require(kind == "ALL_COMPLETED", "stages incomplete")
        elif action == "retry":
            require(kind not in ("ALL_COMPLETED", "DECISION_REQUIRED"), "cannot replay a passed stage")
            stage = s["stages"][len(s["passed"])]
            require(s["repairs"] < stage.get("max_repairs", 0), "repair budget exhausted")
            s["repairs"] += 1
        event.update(action=action, note=args.note, resolved_at=time.time())
        s["history"].append(dict(event, attempt=s["current"]["attempt"]))
        s["pending"] = None
        if action in ("finish", "stop"):
            s["phase"] = "FINISHED" if action == "finish" else "STOPPED"
            save(root, s)
            return summary(s)
        return supervise(root, s)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="cmd", required=True)
    for cmd in ("run", "wait", "status", "ack", "resolve", "recover"):
        p = subs.add_parser(cmd)
        p.add_argument("directory", type=Path)
        if cmd == "run":
            p.add_argument("plan", type=Path)
        if cmd == "wait":
            p.add_argument("--timeout", type=seconds, default=3600, help="wall seconds")
        if cmd in ("ack", "resolve"):
            p.add_argument("event_id")
            p.add_argument("--owner", required=True)
        if cmd == "resolve":
            p.add_argument("action", choices=["next", "retry", "finish", "stop"])
            p.add_argument("--note", required=True)
    try:
        print(json.dumps(handle(parser.parse_args()), ensure_ascii=False), flush=True)
    except (OSError, KeyError, ValueError, OverflowError) as exc:
        sys.exit(f"supervise: {exc}")


if __name__ == "__main__":
    main()
