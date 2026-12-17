"""Closed loop around a constant-area service reservoir. Time step = 1 s."""
from dataclasses import asdict, dataclass

from .control import Controller, Inputs

SCENARIOS = {
    "normal": "Two-point control under steady demand",
    "stale": "LT-101 stops updating at 8 s • reset 20 s • restart 23 s",
    "source": "Low suction at 12 s • permissive returns at 22 s",
    "proof": "Start failure at 8 s • proof contact stays open",
    "overfill": "LT-101 biased low • independent switch at 90% • pump stuck on",
    "surge": "Demand rises above supply from 20 to 109 s",
    "stop": "Local stop at 10 s • reset and restart required",
    "invalid": "LT-101 out of range at 8 s",
}


@dataclass
class Tank:
    litres: int = 300
    feedback: bool = False
    last_level: int = 300
    sequence: int = 0

    def sample(self, t, case):
        if not (case == "stale" and 8 <= t < 16):
            self.sequence = (self.sequence + 1) % 65536
            self.last_level = self.litres
        level = self.last_level
        if case == "overfill" and t < 111:
            level = 300
        if case == "invalid" and 8 <= t < 12:
            level = 65535
        return Inputs(level, self.sequence, self.feedback, self.litres >= 900,
                      not (case == "source" and 12 <= t < 22),
                      case == "stop" and 10 <= t < 13,
                      t == 20 or t == 30, t in (1, 23, 33))

    def integrate(self, t, case, command):
        self.feedback = bool(command)
        if case == "proof" and 8 <= t < 18:
            self.feedback = False
        if case == "overfill" and 95 <= t < 123:
            self.feedback = True
        demand = 16 if case == "surge" and 20 <= t < 110 else 4
        supply = 10 if self.feedback else 0
        available = self.litres + supply
        delivered = min(demand, available)
        spill = max(0, available - delivered - 1000)
        self.litres = available - delivered - spill
        return supply, delivered, demand - delivered, spill


def local_scan(controller, inputs):
    active = controller.scan(inputs)
    return dict(command=int(controller.command), running=int(controller.running),
                active=int(active), latched=int(controller.latched))


def simulate(case="normal", seconds=240, external_scan=None):
    if case not in SCENARIOS or not 1 <= seconds <= 86400:
        raise ValueError("unknown case or invalid duration")
    tank, controller = Tank(), Controller()
    for t in range(seconds):
        x = tank.sample(t, case)
        state = external_scan(t, x) if external_scan else local_scan(controller, x)
        initial = tank.litres
        supply, delivered, short, spill = tank.integrate(t, case, state["command"])
        yield dict(t=t, litres=initial, **asdict(x), **state, supply=supply,
                   delivered=delivered, unmet=short, spill=spill, end_litres=tank.litres)
