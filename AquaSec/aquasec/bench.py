"""Line-delimited scan bridge for an indicator-only processor-in-the-loop bench."""
import json
import os
import subprocess
import sys
import time
from dataclasses import asdict
from pathlib import Path
from selectors import DefaultSelector, EVENT_READ

from .control import Controller, Inputs
from .plant import local_scan, simulate


def worker():
    controller = Controller()
    for expected, line in enumerate(sys.stdin):
        req = json.loads(line)
        if req["t"] != expected:
            raise ValueError("nonconsecutive scan")
        x = Inputs(**req["inputs"])
        result = local_scan(controller, x)
        print(json.dumps(dict(t=expected, **result)), flush=True)


def run(case, output, seconds=240, board=False):
    # Fixed alias keeps credentials and shell text out of the protocol.
    cmd = (["ssh", "-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
            "-o", "ConnectTimeout=5", "aquasec-bench", "cd AquaSec && python3 -m aquasec.bench"]
           if board else [sys.executable, "-m", "aquasec.bench"])
    reference = Controller()
    durations = []
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as child:
        try:
            with DefaultSelector() as selector, Path(output).open("x") as log:
                selector.register(child.stdout, EVENT_READ)
                deadline = time.monotonic()

                def exchange(t, x):
                    nonlocal deadline
                    if board:
                        time.sleep(max(0, deadline - time.monotonic()))
                    sent = time.monotonic()
                    child.stdin.write((json.dumps(dict(t=t, inputs=asdict(x))) + "\n").encode())
                    child.stdin.flush()
                    timeout = 10 if not t else 0.8
                    reply = bytearray()
                    while not reply.endswith(b"\n"):
                        remaining = timeout - (time.monotonic() - sent)
                        if remaining <= 0 or not selector.select(remaining):
                            raise TimeoutError(f"incomplete reply at scan {t}")
                        chunk = os.read(child.stdout.fileno(), 1024)
                        if not chunk or len(reply) + len(chunk) > 1024:
                            raise ValueError(f"invalid frame at scan {t}")
                        reply.extend(chunk)
                    data = json.loads(reply)
                    elapsed = time.monotonic() - sent
                    if elapsed >= timeout:
                        raise TimeoutError(f"late reply at scan {t}")
                    if not t:
                        deadline = time.monotonic()
                    deadline += 1
                    durations.append(round(elapsed * 1000, 3))
                    expected = dict(t=t, **local_scan(reference, x))
                    if data != expected:
                        raise ValueError(f"scan {t}: expected {expected}, received {data}")
                    data.pop("t")
                    return data

                for row in simulate(case, seconds, exchange):
                    record = dict(mode="ssh" if board else "local", case=case,
                                  exchange_ms=durations[-1], **row)
                    print(json.dumps(record), file=log, flush=True)
        finally:
            child.terminate()
            try:
                child.wait(2)
            except subprocess.TimeoutExpired:
                child.kill()
    return {"matched": len(durations), "max_ms_including_startup": max(durations)}


if __name__ == "__main__":
    worker()
