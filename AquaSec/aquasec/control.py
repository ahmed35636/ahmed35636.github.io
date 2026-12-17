"""One deterministic scan. No clock, network, field I/O or hidden global state."""
from dataclasses import dataclass
from enum import IntFlag


class Trip(IntFlag):
    NONE = 0
    HIGH_HIGH = 1
    BAD_LEVEL = 2
    STALE = 4
    SOURCE_LOW = 8
    MISMATCH = 16
    STOP = 32


@dataclass(frozen=True)
class Inputs:
    level: int  # LT-101, 0..1000 per mille
    sequence: int  # increments on every acquisition, even at constant level
    feedback: bool = False
    high_switch: bool = False
    source_ok: bool = True
    stop: bool = False
    reset: bool = False
    start: bool = False


@dataclass
class Controller:
    running: bool = False
    command: bool = False
    latched: Trip = Trip.NONE
    previous_seq: int = -1
    repeats: int = 0
    mismatches: int = 0
    was_reset: bool = False
    was_start: bool = False

    def scan(self, x: Inputs) -> Trip:
        reset_edge = x.reset and not self.was_reset
        start_edge = x.start and not self.was_start
        self.was_reset, self.was_start = x.reset, x.start
        self.repeats = min(3, self.repeats + 1) if x.sequence == self.previous_seq else 0
        self.previous_seq = x.sequence
        # Compare proof contact with the command issued at the previous scan.
        self.mismatches = min(2, self.mismatches + 1) if x.feedback != self.command else 0

        active = Trip.NONE
        if x.high_switch or 900 <= x.level <= 1000:
            active |= Trip.HIGH_HIGH
        if not 0 <= x.level <= 1000:
            active |= Trip.BAD_LEVEL
        if self.repeats >= 3:
            active |= Trip.STALE
        if not x.source_ok:
            active |= Trip.SOURCE_LOW
        if self.mismatches >= 2:
            active |= Trip.MISMATCH
        if x.stop:
            active |= Trip.STOP

        self.latched |= active
        if self.latched:
            self.running = self.command = False
            if reset_edge and not active and x.level <= 800 and not x.feedback and not self.repeats:
                self.latched = Trip.NONE
        elif start_edge and not x.reset and not self.repeats and not x.feedback:
            self.running = True

        if not self.running or x.level >= 750:
            self.command = False
        elif x.level <= 350:
            self.command = True
        return active
