"""Analyze existing Zeek NDJSON and TShark request CSV without opening sockets."""
import csv
import hashlib
import json
import math
from collections import Counter
from ipaddress import ip_address
from pathlib import Path

POLICY = Path(__file__).resolve().parents[1] / "network/policy.json"
FUNCTIONS = {"READ_COILS": 1, "READ_DISCRETE_INPUTS": 2, "READ_HOLDING_REGISTERS": 3,
             "READ_INPUT_REGISTERS": 4, "WRITE_SINGLE_COIL": 5, "WRITE_SINGLE_REGISTER": 6,
             "WRITE_MULTIPLE_COILS": 15, "WRITE_MULTIPLE_REGISTERS": 16,
             "MASK_WRITE_REGISTER": 22, "READ_WRITE_MULTIPLE_REGISTERS": 23}
SEVERITY = {"unexpected_peer": "high", "write_request": "high", "wrong_unit": "medium",
            "other_function": "medium", "exception": "review", "unknown_function": "review"}


def policy_pair(policy):
    rule = next(r for r in policy["passes"] if r["id"] == policy["modbus"]["conduit"])
    return policy["hosts"][rule["src"]], policy["hosts"][rule["dst"]], rule["port"]


def number(value, maximum):
    if type(value) not in (int, str) or not str(value).isdecimal():
        raise ValueError("invalid unsigned field")
    n = int(value)
    if n > maximum:
        raise ValueError("out of range")
    return n


def parse(row, zeek):
    keys = (("ts", "id.orig_h", "id.resp_h", "id.resp_p", "unit", "func") if zeek else
            ("frame.time_epoch", "ip.src", "ip.dst", "tcp.dstport", "mbtcp.unit_id", "modbus.func_code"))
    stamp, src, dst, port, unit, function = (row[k] for k in keys)
    ts = float(stamp)
    if not math.isfinite(ts) or ts < 0 or not isinstance(src, str) or not isinstance(dst, str):
        raise ValueError("bad source data")
    if zeek and isinstance(function, str) and not function.isdecimal():
        fc = FUNCTIONS.get(function.upper().removeprefix("MODBUS_"))
    else:
        fc = number(function, 127)
    return (ts, str(ip_address(src)), str(ip_address(dst)), number(port, 65535),
            number(unit, 255), fc, bool(row.get("exception") not in (None, "", "-")))


def analyze(path, fmt="zeek", policy_file=POLICY):
    path = Path(path)
    policy_bytes = Path(policy_file).read_bytes()
    policy = json.loads(policy_bytes)
    pair = policy_pair(policy)
    allowed = policy["modbus"]
    if fmt not in ("zeek", "tshark"):
        raise ValueError("choose zeek or tshark")
    zeek = fmt == "zeek"
    inventory, counts, findings, rejected = {}, Counter(), [], []
    functions = Counter()
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = f if zeek else csv.DictReader(f)
        for line, item in enumerate(rows, 1 if zeek else 2):
            try:
                row = json.loads(item) if zeek else item
                ts, src, dst, port, unit, fc, error = parse(row, zeek)
            except (KeyError, TypeError, ValueError, OverflowError):
                rejected.append(line)
                continue
            functions[str(fc) if fc is not None else "unknown"] += 1
            for ip, role in ((src, "client"), (dst, "server")):
                asset = inventory.setdefault(ip, dict(first=ts, last=ts, roles=[], records=0))
                asset["first"], asset["last"] = min(ts, asset["first"]), max(ts, asset["last"])
                asset["records"] += 1
                if role not in asset["roles"]:
                    asset["roles"].append(role)
            reasons = []
            if (src, dst, port) != pair:
                reasons.append("unexpected_peer")
            if unit != allowed["unit"]:
                reasons.append("wrong_unit")
            if fc is None:
                reasons.append("unknown_function")
            elif fc in (5, 6, 15, 16, 21, 22, 23):
                reasons.append("write_request")
            elif fc not in allowed["functions"]:
                reasons.append("other_function")
            if error:
                reasons.append("exception")
            for rule in reasons:
                counts[rule] += 1
                findings.append(dict(line=line, ts=ts, src=src, dst=dst, port=port,
                                     unit=unit, fc=fc, rule=rule, priority=SEVERITY[rule]))
    return dict(source=path.name, format=fmt, sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                policy_sha256=hashlib.sha256(policy_bytes).hexdigest(), parsed=sum(functions.values()),
                rejected_lines=rejected, assets=inventory, functions=dict(functions),
                counts=dict(counts), findings=findings)
