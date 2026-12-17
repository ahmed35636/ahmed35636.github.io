import asyncio
import ctypes
import json
import socket
import struct
import unittest

from aquasec.beagley import Board, INVALID, LIB, Station, board_registers, run, scale


class StationTests(unittest.TestCase):
    def test_span(self):
        self.assertEqual([scale(n) for n in (0, 368, 369, 410, 2048, 3685, 3726, 3727, 4095)],
                         [INVALID, INVALID, 0, 0, 500, 1000, 1000, INVALID, INVALID])
        values = list(map(scale, range(369, 3727)))
        self.assertEqual(values, sorted(values))

    def test_held_start_inhibit(self):
        s = Station()
        for t, held in enumerate([16, 16, 0, 16]):
            self.assertEqual(s.scan(t, (1000, 3000, held))["command"], int(t == 3))

    def test_source_hysteresis(self):
        s = Station()
        self.assertEqual([s.scan(i, (1000, v, 0))["source_ok"]
                          for i, v in enumerate([1150, 1500, 1150, 900, 1500, 4095])],
                         [False, True, True, False, True, False])

    def test_lost_feedback_latch_reset_restart(self):
        s = Station()
        rows = [s.scan(i, (1000, 3000, bits))
                for i, bits in enumerate([0, 16, 0, 0, 8, 0, 16, 1, 3])]
        self.assertEqual([r["latched"] for r in rows], [0, 0, 0, 16, 0, 0, 0, 0, 1])
        self.assertEqual([r["command"] for r in rows], [0, 1, 1, 0, 0, 0, 1, 1, 0])

    def test_image_map_and_wrap(self):
        station = Station()
        station.scan(0, (2048, 3000, 0))
        row = station.scan(65535, (2048, 3000, 31))
        self.assertEqual(board_registers(row)[10:],
                         (65535, 65535, 500, 0, 1, 1, 1, 1, 1, 1, 2048, 3000))

    def test_missing_spi_fails(self):
        self.assertTrue(LIB.exists())
        with self.assertRaises(ValueError):
            Board("/dev/null")
        with self.assertRaises(FileNotFoundError):
            Board("/dev/spidev999999.999999")
        self.assertEqual(ctypes.CDLL(str(LIB)).aq_close(), 0)


class FakeBoard:
    def __init__(self, samples):
        self.samples = iter(samples)
        self.commands = []
        self.closed = False

    def sample(self):
        v = next(self.samples)
        if isinstance(v, Exception):
            raise v
        return v

    def lamp(self, on):
        self.commands.append(on)

    def close(self):
        self.lamp(0)
        self.closed = True


class LoopTests(unittest.IsolatedAsyncioTestCase):
    async def test_error_cleanup(self):
        board = FakeBoard([(1000, 3000, 0), (1000, 3000, 16), OSError("SPI")])
        with self.assertRaisesRegex(OSError, "SPI"):
            await run(board, asyncio.Event(), port=0, period=.03, log=lambda *a, **kw: None)
        self.assertEqual(board.commands, [0, 1, 0])
        self.assertTrue(board.closed)

    async def test_fc04_and_stop(self):
        board = FakeBoard([(2048, 3000, 0)])
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        ready, stop, records = asyncio.Event(), asyncio.Event(), []
        def receive(line, **kwargs):
            records.append(json.loads(line))
            ready.set()
        task = asyncio.create_task(run(board, stop, port=port, period=5, log=receive))
        try:
            await asyncio.wait_for(ready.wait(), 2)
            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            writer.write(bytes.fromhex("0001000000060104000c0008"))
            response = await asyncio.wait_for(reader.readexactly(25), 1)
            self.assertEqual(response[:9].hex(), "000100000013010410")
            self.assertEqual(struct.unpack(">8H", response[9:]), (500, 1, 0, 0, 1, 0, 0, 0))
            writer.close()
            await writer.wait_closed()
        finally:
            stop.set()
            await task
        self.assertEqual(records[0]["ch0"], 2048)
        self.assertTrue(board.closed)
