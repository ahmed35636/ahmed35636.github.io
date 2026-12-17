"""Capture a bounded run from the actual board. Keep failed evidence separate."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
MODEL = Path("/proc/device-tree/model")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def summarize(rows, count):
    if len(rows) != count or count < 2:
        raise ValueError("incomplete scan series")
    for t, row in enumerate(rows):
        if row["t"] != t or row["sequence"] != (t+1) % 65536:
            raise ValueError("scan discontinuity")
        if row["command"] and (not row["running"] or row["latched"]):
            raise ValueError("lamp request conflicts with controller state")
    intervals = [b["elapsed_us"] - a["elapsed_us"] for a, b in zip(rows, rows[1:])]
    if min(intervals) <= 0:
        raise ValueError("non-monotonic timing")
    return dict(scans=count, min_interval_us=min(intervals), max_interval_us=max(intervals),
                peak_abs_jitter_us=max(abs(x-1000000) for x in intervals),
                trip_scans=sum(bool(r["latched"]) for r in rows),
                lamp_on_scans=sum(r["command"] for r in rows),
                observed_masks=sorted({r["latched"] for r in rows}))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--spi", required=True)
    p.add_argument("--scans", type=int, default=60)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if not 2 <= args.scans <= 3600:
        p.error("choose 2 to 3600 scans")
    if not MODEL.exists() or "beagley-ai" not in MODEL.read_text().lower():
        p.error("run on BeagleY-AI")
    files = ["beagley-ai/build/libaquasec.so", "beagley-ai/hal/station.c",
             "aquasec/beagley.py", "aquasec/control.py", "aquasec/plant.py",
             "aquasec/modbus.py", "beagley-ai/record.py"]
    metadata = dict(model=MODEL.read_text().rstrip("\0"), kernel=platform.release(),
                    machine=platform.machine(), python=platform.python_version(),
                    spi=args.spi, started_ns=time.time_ns(),
                    sources={f: digest(ROOT/f) for f in files})
    args.out.mkdir(mode=0o700, parents=True, exist_ok=False)
    trace = args.out / "scans.ndjson"
    with trace.open("x") as stream, (args.out / "stderr.log").open("x") as errors:
        subprocess.run([sys.executable, "-B", "-m", "aquasec.beagley",
                        "--spi", args.spi, "--scans", str(args.scans)],
                       cwd=ROOT, stdout=stream, stderr=errors, check=True,
                       timeout=args.scans+10)
    rows = [json.loads(line) for line in trace.read_text().splitlines()]
    result = summarize(rows, args.scans)
    metadata.update(result, trace_sha256=digest(trace))
    (args.out / "summary.json").write_text(json.dumps(metadata, indent=2)+"\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
