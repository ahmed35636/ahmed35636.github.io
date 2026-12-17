import argparse
import asyncio
import json

from .bench import run
from .monitor import analyze
from .plant import SCENARIOS
from .report import demo
from .service import serve


def main():
    p = argparse.ArgumentParser(description="AquaSec water cell laboratory")
    commands = p.add_subparsers(dest="action", required=True)
    generate = commands.add_parser("demo", help="generate offline replay and audit data")
    generate.add_argument("--out", default="out")
    monitor = commands.add_parser("analyze", help="read offline protocol records")
    monitor.add_argument("path")
    monitor.add_argument("--format", choices=("zeek", "tshark"), default="zeek")
    service = commands.add_parser("serve", help="loop a scenario, serve Modbus and Prometheus")
    service.add_argument("--container-metrics", action="store_true",
                         help="bind metrics to all interfaces on the private Compose network")
    service.add_argument("--zeek", help="static NDJSON file, defaults to synthetic example")
    bench = commands.add_parser("bench", help="compare a subprocess to the reference scan")
    bench.add_argument("--board", action="store_true", help="use preconfigured aquasec-bench SSH alias")
    bench.add_argument("--output", required=True, help="new log filename")
    bench.add_argument("--seconds", type=int, default=240)
    for command in (service, bench):
        command.add_argument("--case", choices=SCENARIOS, default="normal")
    args = p.parse_args()
    if args.action == "demo":
        print(demo(args.out))
    elif args.action == "analyze":
        result = analyze(args.path, args.format)
        print(json.dumps(result, indent=2))
        if result["rejected_lines"] or not result["parsed"]:
            raise SystemExit(2)
    elif args.action == "serve":
        try:
            asyncio.run(serve(args.case, args.container_metrics, args.zeek))
        except KeyboardInterrupt:
            pass
    else:
        print(run(args.case, args.output, args.seconds, args.board))


if __name__ == "__main__":
    main()
