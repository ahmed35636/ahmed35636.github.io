"""Produce deterministic, inspectable scenario traces and standalone replay."""
import csv
import json
from pathlib import Path

from .control import Trip
from .modbus import TAGS
from .monitor import analyze
from .plant import SCENARIOS, simulate

ROOT = Path(__file__).resolve().parents[1]


def summary(rows):
    return dict(first_trip_s=next((r["t"] for r in rows if r["latched"]), None),
                min_L=min(r["end_litres"] for r in rows),
                max_L=max(r["end_litres"] for r in rows),
                spill_L=sum(r["spill"] for r in rows),
                unmet_L=sum(r["unmet"] for r in rows),
                starts=sum(r["command"] and not rows[i-1]["command"]
                           for i, r in enumerate(rows) if i))


def write_json(path, content):
    path.write_text(json.dumps(content, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def demo(directory):
    out = Path(directory)
    out.mkdir(parents=True, exist_ok=True)
    report = analyze(ROOT / "fixtures/modbus.ndjson")
    write_json(out / "monitor.json", report)
    cases = {}
    for case, description in SCENARIOS.items():
        rows = list(simulate(case))
        with (out / (case + ".csv")).open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)
        fields = "litres level running command feedback latched active supply delivered unmet spill".split()
        cases[case] = dict(description=description, summary=summary(rows),
                           **{key: [int(r[key]) for r in rows] for key in fields})
    write_json(out / "summary.json", {key: value["summary"] for key, value in cases.items()})
    with (out / "tags.csv").open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(("tag", "function", "offset", "reference", "type", "unit", "description"))
        for i, (tag, unit, desc) in enumerate(TAGS):
            writer.writerow((tag, 4, i, 30001 + i, "UINT16", unit, desc))
    template = (ROOT / "scada/replay.html").read_text(encoding="utf-8")
    payload = json.dumps(dict(cases=cases, trips={int(x): x.name for x in Trip},
                              counts=report["counts"]), separators=(",", ":"))
    (out / "AquaSec.html").write_text(template.replace("/*DATA*/null", payload), encoding="utf-8")
    return out / "AquaSec.html"
