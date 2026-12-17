# AquaSec · Water distribution and OT security testbed

AquaSec pairs a **BeagleY-AI embedded Linux I/O bench** with a software model of a 1,000 L service reservoir. Both use the same pump control law and read-only Modbus TCP protocol. Eight deterministic scenarios connect process failures to observable controller states. A separate passive-monitoring pipeline evaluates synthetic Zeek and Wireshark records against a proposed network policy.

**[BeagleY-AI hardware guide](beagley-ai/README.md)** · [C SPI/GPIO driver](beagley-ai/hal/station.c) · [Board controller](aquasec/beagley.py) · [OpenPLC observer](beagley-ai/OpenPLC_Mirror.st) · [Verification record](examples/verification.md)

![AquaSec replay at scan 102 showing high-high trip, 902 L model volume, 30 percent indicated level and pump proof still on](docs/station.png)

**Start with the overfill case.** The transmitter reports 30% while the reservoir holds 902 L. The high switch trips at 102 s. Two scans later the controller also latches a feedback mismatch. The pump remains on long enough to spill 28 L. The engineering question is whether the protective action changed the process.

**[Download the interactive replay](https://github.com/ahmed35636/ahmed35636.github.io/raw/refs/heads/aquasec/AquaSec/examples/AquaSec.html)** and open it locally in a browser. Select **Overfill**, press **First trip**, then advance to 104 s to see the mismatch latch. The replay works offline without Python.

## Embedded implementation

The BeagleY-AI samples an MCP3208 over SPI. CH0 represents tank level and CH1 represents source availability. The C driver owns the GPIO lines for four physical contacts, a request LED and a separate electrical feedback input. The Python controller compares feedback against its previous request before deciding the next output. The [wiring schedule and test procedure](beagley-ai/README.md) cover each pin and the loss-of-feedback case.

| Profile | Signal source | Output and evidence |
|---|---|---|
| BeagleY-AI I/O | Two analog dials and four contacts | LED, feedback, FC04 registers and timestamped board capture |
| Processor comparison | Host model over SSH | Remote Python decisions compared scan-by-scan against the host |
| Software simulation | Eight repeatable plant scenarios | Volume, demand, spill, alarms and interactive replay |

The dashboard above shows a software scenario. The board profile has no flowmeter and marks flow readings unavailable.

## Run locally

Clone just the project branch and enter the AquaSec folder.

```sh
git clone --single-branch --branch aquasec --depth 1 https://github.com/ahmed35636/ahmed35636.github.io.git aquasec-review
cd aquasec-review/AquaSec
```

Use Linux, Python 3.10+ and the standard library. No device, credentials, external services or package installation are needed for the core simulation.

```sh
python3 -m unittest discover -s tests -v
python3 -m aquasec demo
python3 -m aquasec analyze fixtures/modbus.ndjson
```

To build and test the board driver on Linux with GCC, GNU make and GPIO v2 headers, run `make -C beagley-ai clean test`. The driver tests use simulated device calls. For the physical bench, follow the [BeagleY-AI setup](beagley-ai/README.md) before running any device commands.

Open **out/AquaSec.html** in a browser. Select a scenario, scrub the timeline or jump to the first trip. The HTML is self-contained. The same command produces eight scan-by-scan CSV files, a tag schedule, a scenario summary and an offline monitoring report. With Node.js installed, run `node tests/replay.js` after generation to check replay behavior.

| Review path | Entry point |
|---|---|
| Control law, mass balance and failure analysis | [Control narrative](docs/control.md) · [Python controller](aquasec/control.py) · [Plant](aquasec/plant.py) |
| Read-only integration and bench tests | [Commissioning guide](docs/bench.md) · [Structured Text](plc/AquaSec.st) · [FUXA points](scada/tags.csv) |
| Segmentation, passive detection and risk | [Security assessment](docs/security.md) · [Conduits](network/policy.json) · [Analyzer](aquasec/monitor.py) |
| Reproducible evidence | [Scenario results](examples/summary.json) · [Monitoring report](examples/monitor.json) · [Test record](examples/verification.md) |

## Scenario results

Each run starts with 300 L and executes 240 one-second scans. Values are model outputs. A passing test means observed behavior matches its expectation, including intentional failures.

| Scenario | First trip | What to check |
|---|---:|---|
| normal | — | Two pump starts, no loss of supply |
| stale | 10 s | Frozen acquisition counter, reset at 20 s, rearm at 23 s |
| source | 12 s | Reset attempt rejected with suction unavailable |
| proof | 10 s | Two failed proof comparisons |
| overfill | 102 s | 28 L spilled despite withdrawal of the request |
| surge | — | 130 L of unmet demand without a control trip |
| stop | 10 s | Releasing the stop does not automatically restart |
| invalid | 8 s | Out-of-range value inhibits filling |

## Interfaces

```sh
python3 -m aquasec serve --case overfill
```

| Local endpoint | Contract |
|---|---|
| 127.0.0.1:1502 | Modbus TCP unit 1, FC04, offsets 0–11 |
| [Current state](http://127.0.0.1:9108/state) | One JSON scan, including ground truth |
| [Metrics](http://127.0.0.1:9108/metrics) | Prometheus text exposition for process and offline log evidence |

The native service loops one scenario. An optional [Compose configuration](compose.yaml) provisions a separate simulation with Prometheus and Grafana. The analyzer reads files offline and never initiates discovery traffic. Each finding identifies an observation, its policy rule and a review priority. No causal link is assumed between the synthetic network records and the process faults.

## Engineering scope

The test record distinguishes host software checks from physical bench measurements. OpenPLC source, a FUXA point schedule, pfSense rules and Grafana provisioning are included for commissioning. The BeagleY-AI hardware profile drives a low-voltage indicator only. No live plant connection, safety function or certification is asserted.
