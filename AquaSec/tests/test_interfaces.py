import asyncio
import json
import struct
import tempfile
import unittest
from pathlib import Path

from aquasec.bench import run
from aquasec.modbus import TAGS, connection, frame, registers, respond
from aquasec.monitor import analyze
from aquasec.plant import simulate
from aquasec.report import ROOT, demo
from aquasec.service import metrics

ZE = ROOT / "fixtures/modbus.ndjson"


class ProtocolTests(unittest.IsolatedAsyncioTestCase):
    def test_exception_codes_and_immutability(self):
        words = registers(next(simulate()))
        self.assertEqual(len(words), len(TAGS))
        for fc in range(1, 128):
            if fc != 4:
                self.assertEqual(respond(bytes([fc]), words), bytes([128+fc, 1]))
        for raw, error in [("04", 3), ("0400000000", 3), ("040000007e", 3),
                           ("04000b0002", 2), ("04ffff0001", 2)]:
            self.assertEqual(respond(bytes.fromhex(raw), words), bytes([132, error]))
        self.assertEqual(words, registers(next(simulate())))

    async def asyncSetUp(self):
        row = next(simulate())
        async def client(reader, writer):
            await connection(reader, writer, lambda: row)
        self.server = await asyncio.start_server(client, "127.0.0.1", 0)
        self.reader, self.writer = await asyncio.open_connection(*self.server.sockets[0].getsockname())

    async def asyncTearDown(self):
        self.writer.close()
        await self.writer.wait_closed()
        self.server.close()
        await self.server.wait_closed()

    async def test_fragmented_and_pipelined_reads(self):
        request = bytes.fromhex("010200000006010400000002")
        self.writer.write(request[:3])
        await self.writer.drain()
        await asyncio.sleep(.01)
        self.writer.write(request[3:] + frame(3, bytes.fromhex("0400060001")))
        expected = bytes.fromhex("010200000007010404012c0000 0003000000050104020001")
        self.assertEqual(await asyncio.wait_for(self.reader.readexactly(len(expected)), 1), expected)

    async def test_non_lab_unit_closes(self):
        self.writer.write(struct.pack(">HHHB", 1, 0, 6, 2))
        self.assertEqual(await asyncio.wait_for(self.reader.read(1), 1), b"")

    async def test_invalid_length_closes(self):
        self.writer.write(struct.pack(">HHHB", 1, 0, 255, 1))
        self.assertEqual(await asyncio.wait_for(self.reader.read(1), 1), b"")


class EvidenceTests(unittest.TestCase):
    def test_offline_formats(self):
        zeek = analyze(ZE)
        tshark = analyze(ROOT / "fixtures/requests.csv", "tshark")
        self.assertEqual(len(zeek["assets"]), 3)
        self.assertEqual(zeek["functions"], {"4": 2, "6": 1, "3": 1})
        self.assertEqual(zeek["assets"], tshark["assets"])
        self.assertEqual({**tshark["counts"], "exception": 1}, zeek["counts"])
        self.assertEqual(zeek["counts"].get("write_request"), 1)
        self.assertEqual(len(zeek["findings"]), 5)

    def test_rejected_data_and_unknown_functions(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "sample"
            record = json.loads(ZE.read_text().splitlines()[0])
            record["func"] = "UNMAPPED"
            path.write_text("null\n{\n{}\n" + json.dumps(record) + "\n" +
                            json.dumps(dict(record, ts="nan")) + "\n")
            result = analyze(path)
            self.assertEqual(result["rejected_lines"], [1, 2, 3, 5])
            self.assertEqual(result["counts"], {"unknown_function": 1})

    def test_dashboard_metric_contract(self):
        dashboard = json.loads((ROOT / "observability/dashboards/station.json").read_text())
        output = metrics(next(simulate()), analyze(ZE), "normal").decode()
        for panel in dashboard["panels"]:
            for query in panel["targets"]:
                if query["expr"].startswith("aquasec_"):
                    self.assertIn(query["expr"], output)

    def test_artifacts_match_source(self):
        with tempfile.TemporaryDirectory() as d:
            out = demo(d).parent
            for file in ("examples/monitor.json", "examples/summary.json", "scada/tags.csv"):
                self.assertEqual((out / Path(file).name).read_text(), (ROOT / file).read_text())
            self.assertNotIn("/*DATA*/null", (out / "AquaSec.html").read_text())

    def test_processor_bridge(self):
        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / "trace"
            self.assertEqual(run("overfill", log)["matched"], 240)
            self.assertEqual(json.loads(log.read_text().splitlines()[104])["latched"], 17)
            with self.assertRaises(FileExistsError):
                run("normal", log)
