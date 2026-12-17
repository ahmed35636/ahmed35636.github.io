"""BeagleY-AI indicator bench. One owner for the SPI/GPIO devices."""
import argparse
import asyncio
import ctypes as ct
import json
import os
import re
import signal
import time
from dataclasses import asdict
from pathlib import Path

from .control import Controller, Inputs
from .modbus import connection, registers
from .plant import local_scan

LIB = Path(__file__).resolve().parents[1] / "beagley-ai/build/libaquasec.so"
MODEL = Path("/proc/device-tree/model")
INVALID = 65535


def check(rc):
    if rc < 0:
        raise OSError(-rc, os.strerror(-rc))


class Board:
    def __init__(self, device):
        if not re.fullmatch(r"/dev/spidev[0-9]+\.[0-9]+", device):
            raise ValueError("select the SPI device node for the HAT CS0 bus")
        self.lib = ct.CDLL(str(LIB))
        self.lib.aq_open.argtypes = [ct.c_char_p]
        self.lib.aq_sample.argtypes = [ct.POINTER(ct.c_uint16)] * 3
        self.lib.aq_lamp.argtypes = [ct.c_int]
        self.lib.aq_close.argtypes = []
        check(self.lib.aq_open(os.fsencode(device)))

    def sample(self):
        values = [ct.c_uint16() for _ in range(3)]
        check(self.lib.aq_sample(*(ct.byref(v) for v in values)))
        return tuple(v.value for v in values)

    def lamp(self, on):
        check(self.lib.aq_lamp(int(on)))

    def close(self):
        check(self.lib.aq_close())


def scale(raw):
    # Span 10-90% Vref. A small guard band prevents chatter at the ends.
    if not 369 <= raw <= 3726:
        return INVALID
    return max(0, min(1000, ((raw - 410) * 1000 + 1637) // 3275))


class Station:
    def __init__(self):
        self.controller = Controller()
        self.source_ok = False
        self.released = False

    def scan(self, tick, sample):
        raw_level, raw_source, switches = sample
        if not 0 <= switches <= 31:
            raise ValueError("unknown contact bit")
        source = scale(raw_source)
        if source == INVALID or source <= 200:
            self.source_ok = False
        elif source >= 250:
            self.source_ok = True
        # A stuck button at power-up must be released before it can start the lamp.
        if not switches & 16:
            self.released = True
        x = Inputs(level=scale(raw_level), sequence=(tick+1) % 65536,
                   feedback=bool(switches & 1), high_switch=bool(switches & 2),
                   source_ok=self.source_ok, stop=bool(switches & 4),
                   reset=bool(switches & 8), start=self.released and bool(switches & 16))
        state = local_scan(self.controller, x)
        return dict(t=tick, **asdict(x), **state, ch0=raw_level, ch1=raw_source,
                    contacts=switches, source_level=source, supply=INVALID, delivered=INVALID)


def board_registers(row):
    # One FC04 read of offsets 12..19 provides the entire OpenPLC input image.
    image = (row["level"], row["sequence"], row["feedback"], row["high_switch"],
             row["source_ok"], row["stop"], row["reset"], row["start"])
    return registers(row) + tuple(map(int, image)) + (row["ch0"], row["ch1"])


async def run(board, stop, scans=None, port=1502, period=1.0, log=print):
    station = Station()
    row = None
    clients = set()

    async def read_only(reader, writer):
        clients.add(writer)
        try:
            if row is None:
                writer.close()
                return
            await connection(reader, writer, lambda: row, encode=board_registers)
        finally:
            clients.discard(writer)

    try:
        server = await asyncio.start_server(read_only, "127.0.0.1", port)
        async with server:
            tick = 0
            epoch = time.monotonic()
            while not stop.is_set() and (scans is None or tick < scans):
                due = epoch + tick * period
                if tick:
                    try:
                        await asyncio.wait_for(stop.wait(), max(0.0, due-time.monotonic()))
                        break
                    except asyncio.TimeoutError:
                        pass
                sample = board.sample()
                current = station.scan(tick, sample)
                if time.monotonic() - due >= period:
                    raise TimeoutError("missed scan deadline")
                board.lamp(current["command"])
                row = dict(**current, utc_ns=time.time_ns(),
                           elapsed_us=round((time.monotonic()-epoch)*1e6))
                log(json.dumps(row, sort_keys=True), flush=True)
                tick += 1
    finally:
        for writer in list(clients):
            writer.close()
        board.close()


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spi", required=True)
    parser.add_argument("--scans", type=int, help="stop after this many samples")
    args = parser.parse_args()
    if args.scans is not None and args.scans < 1:
        parser.error("scans must be positive")
    if not MODEL.is_file() or "beagley-ai" not in MODEL.read_text().lower():
        parser.error("BeagleY-AI device tree required")
    stop = asyncio.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        asyncio.get_running_loop().add_signal_handler(sig, stop.set)
    await run(Board(args.spi), stop, args.scans)


if __name__ == "__main__":
    asyncio.run(main())
