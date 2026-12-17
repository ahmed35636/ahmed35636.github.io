"""Serve a looping scenario, passive fixture metrics and a local replay."""
import asyncio
import json
from pathlib import Path

from .modbus import connection
from .monitor import analyze
from .plant import simulate

ROOT = Path(__file__).resolve().parents[1]


def metrics(row, report, case):
    lines = []
    for field in ("litres", "command", "feedback", "active", "latched", "unmet", "spill", "t"):
        lines.append(f'aquasec_{field}{{case="{case}"}} {int(row[field])}')
    for key in ("parsed", "assets", "findings", "rejected_lines"):
        value = report[key] if key == "parsed" else len(report[key])
        lines.append(f'aquasec_offline_{key} {value}')
    for rule, count in report["counts"].items():
        lines.append(f'aquasec_offline_rule_records{{rule="{rule}"}} {count}')
    return ("\n".join(lines) + "\n").encode()


async def serve(case, container=False, source=None):
    report = analyze(source or ROOT / "fixtures/modbus.ndjson")
    rows = list(simulate(case))
    row = rows[0]

    async def http(reader, writer):
        try:
            head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 3)
            request = head.split(b"\r\n")[0].split()
            status = "200 OK"
            mime = "text/plain; version=0.0.4"
            if request[:2] == [b"GET", b"/metrics"]:
                body = metrics(row, report, case)
            elif request[:2] == [b"GET", b"/state"]:
                body = json.dumps(dict(case=case, **row)).encode()
                mime = "application/json"
            else:
                status, body = "404 Not Found", b"Use /state or /metrics\n"
            writer.write(f"HTTP/1.1 {status}\r\nContent-Type: {mime}\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode() + body)
            await asyncio.wait_for(writer.drain(), 2)
        except (TimeoutError, ConnectionError, asyncio.IncompleteReadError, asyncio.LimitOverrunError):
            pass
        finally:
            writer.close()

    async def telemetry(reader, writer):
        await connection(reader, writer, lambda: row)

    host = "0.0.0.0" if container else "127.0.0.1"
    web = await asyncio.start_server(http, host, 9108, limit=4096)
    mb = await asyncio.start_server(telemetry, "127.0.0.1", 1502)
    async with web, mb:
        print(f"Simulation {case} • metrics {host}:9108 • FC04 127.0.0.1:1502", flush=True)
        while True:
            for row in rows:
                await asyncio.sleep(1)
