"""Small, loopback-only Modbus TCP telemetry endpoint. Unit 1, FC04 only."""
import asyncio
import struct

TAGS = (
    ("LT101", "permille", "Transmitter, 65535 invalid"),
    ("P101_CMD", "bool", "Pump request"),
    ("P101_FB", "bool", "Proof contact sampled before scan"),
    ("TRIP_LATCH", "mask", "Latched trip causes"),
    ("TRIP_NOW", "mask", "Present trip causes"),
    ("AUTO", "bool", "Controller armed"),
    ("SEQ", "count", "Acquisition sequence modulo 65536"),
    ("LSHH101", "bool", "Independent high switch"),
    ("SOURCE_OK", "bool", "Suction permissive"),
    ("SIM_SEC", "s", "Scenario time modulo 65536"),
    ("FLOW_IN", "L/s", "Simulated inlet after command"),
    ("FLOW_OUT", "L/s", "Simulated delivered demand"),
)


def registers(r):
    return tuple(map(int, (r["level"], r["command"], r["feedback"], r["latched"],
                           r["active"], r["running"], r["sequence"], r["high_switch"],
                           r["source_ok"], r["t"] % 65536, r["supply"], r["delivered"])))


def respond(pdu, words):
    fc = pdu[0]
    if fc != 4:
        return bytes([fc | 0x80, 1])
    if len(pdu) != 5:
        return b"\x84\x03"
    start, count = struct.unpack(">HH", pdu[1:])
    if not 1 <= count <= 125:
        return b"\x84\x03"
    if start + count > len(words):
        return b"\x84\x02"
    return struct.pack(f">BB{count}H", 4, count * 2, *words[start:start + count])


def frame(transaction, pdu):
    return struct.pack(">HHHB", transaction, 0, len(pdu) + 1, 1) + pdu


async def connection(reader, writer, snapshot, encode=registers):
    try:
        while True:
            head = await asyncio.wait_for(reader.readexactly(7), 10)
            tx, proto, length, unit = struct.unpack(">HHHB", head)
            if proto or unit != 1 or not 2 <= length <= 254:
                break
            body = await asyncio.wait_for(reader.readexactly(length - 1), 3)
            writer.write(frame(tx, respond(body, encode(snapshot()))))
            await asyncio.wait_for(writer.drain(), 3)
    except (asyncio.IncompleteReadError, TimeoutError, ConnectionError):
        pass
    finally:
        writer.close()
