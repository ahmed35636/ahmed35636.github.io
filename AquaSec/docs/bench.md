# Commissioning plan • isolated, indicator-only bench

Keep all pump and valve actuation virtual. Do not connect to a utility network, pump, motor, valve or safety circuit. Use a dedicated lab machine or VM, unique credentials and no upstream route. Preserve the original configuration and record versions, the Git revision and SHA-256 hashes of evidence. Validate address mappings on the installed runtime before drawing conclusions.

For the **native BeagleY-AI SPI/GPIO profile**, follow the [embedded bench guide](../beagley-ai/README.md). It has its own wiring, service and register extensions. Section 4 below describes a separate processor comparison over SSH.

## 1 • Local reference

From the project root on Linux with Python 3.10+ run the following.

```sh
python3 -m unittest discover -s tests -v
python3 -m aquasec demo
python3 -m aquasec bench --case overfill --output out/local.ndjson
python3 -m aquasec serve --case stale
```

In a second terminal inspect the service with `curl -fsS http://127.0.0.1:9108/state` and `curl -fsS http://127.0.0.1:9108/metrics`. Stop with Ctrl+C. The service repeats a 240-s simulation. Scenario time resets on wrap. Wall time is best effort. The standalone HTML reads embedded samples and works without the service.

### Modbus TCP data contract

Unit 1, TCP 1502, FC04, unsigned 16-bit register values in network byte order, zero-based wire offsets. Human references start at 30001. Consult [the point schedule](../scada/tags.csv). Example first sample, two-register read with transaction 0x0102, shown for decoder comparison.

```text
Request   01 02 00 00 00 06 01 04 00 00 00 02
Response  01 02 00 00 00 07 01 04 04 01 2C 00 00
```

The response contains 300 per mille and command off. One request reads one consistent snapshot. Separate reads may cross a scan. Unsupported function → exception 01, invalid address → 02, malformed FC04 or invalid quantity → 03. Nonzero protocol ID, wrong unit or invalid MBAP length closes the connection. No write path. This implementation covers a narrow educational subset.

## 2 • FUXA view

Run [FUXA](https://github.com/frangoteam/FUXA/wiki/HowTo-Devices-and-Tags) on the same host and network namespace as the native Python service. Container localhost would refer to the container. Use a supported build with the Modbus driver available. Restrict editor access and keep the project read-only for viewers.

1. Create a Modbus TCP device named SIM-101 at 127.0.0.1 port 1502, unit 1. Poll every 1,000 ms. Choose **input registers**, unsigned 16-bit. The CSV is a point schedule for manual entry. Driver-specific project imports have not been validated.
2. Start with LT101 and SIM_SEC. Match raw values against /state within one scan. Account for driver base-address conventions before adding the other ten tags. Prefer a contiguous read of all twelve registers.
3. Display LT101 × 0.1 as percent. Suppress values above 1000 and indicate bad quality. Show request, proof and high switch separately. Place AUTO beside latched and current alarm masks. Use the [cause table](control.md) for bit tests. Never bind a display to a write action.
4. Mark communications stale when SIM_SEC stops changing for more than three poll periods. SEQ can stall while SIM_SEC advances. That distinction separates a simulated acquisition failure from loss of the server.
5. During overfill the HMI sees 30% at scan 102 and the float asserted. The HTML separately shows ground truth that an operator would ordinarily lack. For the HMI test preserve a sanitized screenshot and matched register capture.

## 3 • OpenPLC logic comparison

[WaterControl](../plc/AquaSec.st) is an IEC 61131-3 function block with a virtual wrapper and configuration. Use a sandbox runtime with no physical I/O mapping. Import or recreate the POUs in the target editor. If the editor generates its own resource configuration, retain only one task instance at 1 s. Confirm UINT/WORD support and [IEC address mappings](https://edge.autonomylogic.com/docs/openplc-editor/communication/modbus/addressing/) against the target. The wrapper and the Python FC04 endpoint have separate address spaces.

| Reference CSV field | IEC variable | Virtual channel |
|---|---|---|
| level, sequence | LevelIn, SequenceIn | %IW0, %IW1 |
| feedback, high_switch | FeedbackIn, HighIn | %IX0.0, %IX0.1 |
| source_ok, stop | SourceIn, StopIn | %IX0.2, %IX0.3 |
| reset, start | ResetIn, StartIn | %IX0.4, %IX0.5 |
| command, running | PumpLamp, ArmedLamp | %QX0.0, %QX0.1 |
| latched, active | TripWord, ActiveWord | %QW0, %QW1 |

Cold initialize for each CSV. In a simulator step one scan per row, applying inputs before task execution and sampling outputs immediately after. If single stepping is unavailable, use an offline test harness with a controlled clock. Compare all four output columns. Reject skipped or repeated rows. A comparable first-trip time alone cannot prove equivalence. Record compiler/runtime versions and differences. This path requires an actual ST build and independent execution.

## 4 • BeagleY-AI processor-in-the-loop

This path runs the **Python** controller on Linux, with the host simulating the tank. It tests process separation and transport. It does not exercise analog I/O or run the ST block. Copy the same revision to ~/AquaSec on an isolated board with Python 3.10+. Use an unprivileged account. Configure an SSH alias named `aquasec-bench` with an independently verified host key and key-based access. Do not commit credentials. Use a separate maintenance link disconnected from the segmented experiment.

```sh
python3 -m aquasec bench --board --case overfill --output out/board-overfill.ndjson
```

The host sends sequence-numbered samples over standard input. The board returns its state and request. Each reply advances the tank only after matching a local reference scan. The startup allowance is 10 s, then 800 ms per exchange at a nominal 1 Hz. These are acceptance limits chosen for this exercise. The host aborts on timeout, disagreement, malformed reply or unexpected scan. A partial log is a failed run. Use a new filename for each run. Check actual cadence separately before making timing claims.

For full hardware-in-the-loop testing, define an independent I/O simulator, safe electrical isolation, independently observed actuator feedback, fault limits and a witnessed stop procedure. Review the design with a qualified engineer before wiring. No energized testing is specified here.

## 5 • Metrics and boundary checks

For the optional Docker Compose profile, review and update image pins for the isolated lab. Set a unique password without putting it into shell history.

```bash
read -rsp 'Grafana lab password: ' GRAFANA_PASSWORD
export GRAFANA_PASSWORD
docker compose config --quiet
docker compose up -d
```

Open [Grafana](http://127.0.0.1:3000/d/aquasec-station) as admin. Check exporter up = 1, three observed addresses, five policy hits and zero rejected fixture rows. Check the timeline for a split between pump command and proof. The counters are snapshots of one input file. They will remain constant across scrapes. A 1 s scrape can miss one-scan events. Use CSV for definitive scan order. To use another approved dataset with the native service pass `--zeek path/to/modbus.log`. Follow [Grafana's provisioning guide](https://grafana.com/docs/grafana/latest/administration/provisioning/) if local versions differ.

Stop with `docker compose down` then `unset GRAFANA_PASSWORD`. Treat container environment variables as visible to host administrators. The simulator's metrics bind on the Compose network only in this profile. No Modbus port is published.

For pfSense review the [network plan](security.md). Inspect logs and captures from approved bench operations for each permitted flow and a documented denied flow. Check session direction and host identities, compare the state table, confirm no unapproved route, and preserve sanitized evidence. If expected traffic cannot be distinguished, mark the test inconclusive. Restore the lab backup through the isolated console after the exercise.

## Evidence record

| Test | Baseline status | Acceptance evidence for promotion |
|---|---|---|
| Python control and TCP | Local tests | Full suite passes on reviewed revision |
| Offline monitoring | Synthetic fixtures | Independent capture replay and address reconciliation |
| FUXA | Point schedule | Tag quality, scaling, stale state, no write controls |
| OpenPLC | ST source | Successful compile and row-by-row output match |
| BeagleY-AI I/O | Native C host tests with mocked peripherals | Device trace, wiring revision and observed LED/feedback transitions |
| BeagleY-AI processor comparison | Local subprocess only | 240 complete SSH exchanges per scenario, board identity and timing log |
| Grafana | Provisioning files | Successful scrape, query results and screenshot |
| pfSense | Policy design | Approved config, pass/block logs and path review |
| Physical HIL | Planned | Approved I/O design, calibrated measurements and witnessed results |

Record test ID, UTC time, operator, revision, environment versions, input hash, expected outcome, actual observation, pass/fail/inconclusive, deviations, evidence location and reviewer. Keep raw captures and private addresses outside public source control.
