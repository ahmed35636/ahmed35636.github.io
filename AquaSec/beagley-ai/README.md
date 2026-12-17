# BeagleY-AI • Reservoir indicator bench

This profile runs the AquaSec controller on embedded Linux. Two low-voltage potentiometers stand in for the tank and source transmitters. Four contacts provide high level, stop, reset and start. A GPIO drives one indicator LED. Another GPIO senses the output voltage through a separate wire.

The board is the acquisition and decision point. No computer sends pump commands. The read-only server exposes the controller image to a local observer. The [software tank](../aquasec/plant.py) and [remote processor comparison](../aquasec/bench.py) are separate modes.

```mermaid
flowchart TB
    A["Level and source dials"] --> ADC["MCP3208 • CH0 and CH1"]
    ADC -->|SPI| HAL["C hardware layer"]
    B["Four contacts"] -->|GPIO| HAL
    HAL -->|Samples| C["1 Hz controller"]
    C -->|Lamp request| L["GPIO17 • LED"]
    L -->|Sense wire| F["GPIO27 • feedback"]
    F --> HAL
    C --> R["FC04 • localhost"]
    C --> V["NDJSON scan record"]
    R --> P["OpenPLC shadow logic"]
```

| Implementation | Responsibility |
|---|---|
| [station.c](hal/station.c) · [station.h](hal/station.h) | Linux SPI transfer, GPIO v2 line ownership, input sampling and LED shutdown |
| [beagley.py](../aquasec/beagley.py) | C interface, scaling, sequence, 1 s scan, signals and local Modbus |
| [control.py](../aquasec/control.py) | Cut-in/out, independent high switch, interlocks, acknowledgement and restart |
| [OpenPLC_Mirror.st](OpenPLC_Mirror.st) | Independent implementation of the decision logic using the shared ST block |
| [record.py](record.py) | Bounded capture, environment, source hashes, scan continuity and timing |
| [Deployment](deploy/) · [tests](tests/) | User service, device-failure tests, SPI/GPIO doubles and network checks |

## Wiring schedule

Use a powered-down, isolated breadboard with 3.3 V logic only. Check package orientation, HAT pin 1 and overlay routing before applying power. Use an MCP3208 **16-pin PDIP**. This is an indicator circuit. Never connect field wiring, external 5 V signals, pump drives, relays or safety devices. A pin can change state during startup, process crashes or line release.

| Physical HAT pin | Signal | MCP3208 pin or bench connection |
|---:|---|---|
| 1 | 3.3 V | VDD 16 and VREF 15. Local 100 nF bypass to ground close to VDD. |
| 6 | GND | AGND 14, DGND 9 and common breadboard return |
| 19 | SPI0 MOSI | DIN 11 |
| 21 | SPI0 MISO | DOUT 12 |
| 23 | SPI0 clock | CLK 13 |
| 24 | SPI0 CE0 | CS/SHDN 10 on the HAT CE0 mapping |
| 11 | GPIO17 output | 2.2 kΩ series resistor and low-current red LED to ground |
| 13 | GPIO27 input | GPIO17 through 1 kΩ, 4.7 kΩ pull-down at the input |
| 15 | GPIO22 input | Start contact to GND |
| 16 | GPIO23 input | Reset contact to GND |
| 18 | GPIO24 input | Stop contact to GND |
| 22 | GPIO25 input | High-high contact to GND |

Wire one 5 kΩ linear potentiometer between 3.3 V and GND per analog channel. Connect the level wiper to CH0 (pin 1) and source wiper to CH1 (pin 2). Tie unused ADC inputs to analog ground. Use a 10 kΩ pull-up to 3.3 V for each of the four normally open contacts. A closed contact reads logical 1 through GPIO active-low polarity. Keep contact leads short. Hold each test state for two scans. This one-sample-per-second acquisition can miss short pulses. The stop contact is a test input with no emergency-stop function.

The proof circuit senses the electrical command node ahead of the LED resistor. It cannot detect a failed LED, mechanical motion or actual water flow. For a missing-proof test, power down, remove the sense jumper while leaving the pull-down on GPIO27 and then power up again. Verify that the input reads low. Power down before restoring it.

## Build and preflight

Run from the AquaSec root. The build uses a C11 compiler, GNU make, GNU ld, Linux userspace headers with GPIO v2 and Python 3.10+. Host tests use fake system calls for the hardware path and a real localhost socket for the register read.

```sh
make -C beagley-ai clean test
python3 -m unittest discover -s tests -v
```

On the target, use a separate bench account with permission to access the selected SPI node and enumerate GPIO chips. Check the exact OS image and board routing.

```sh
tr -d '\000' < /proc/device-tree/model
uname -rm
ls -l /dev/spidev* /dev/gpiochip*
gpioinfo
```

The SFU ENSC 351 SPI example uses /dev/spidev0.0. Confirm the HAT SPI0 CE0 overlay for your image. Device numbering and alternate pin functions vary. The program requires exact kernel line names GPIO17, GPIO27, GPIO22, GPIO23, GPIO24 and GPIO25. A name is **not** a chip offset. The driver rejects duplicate or missing names and occupied lines. Check for competing overlays or applications before use. Do not solve access problems with world-writable device nodes.

Run the board process in the foreground first. Stop the native simulator beforehand because both profiles use localhost port 1502.

```sh
python3 -m aquasec.beagley --spi /dev/spidev0.0 --scans 60
```

The board model check and device opens must succeed. There is no fallback to simulated readings. SPI uses mode 0, 8-bit words and a requested 500 kHz clock. Each single-ended conversion uses one 3-byte transaction. Software publishes only a complete sample. Channels and contacts are acquired sequentially, so there is small inter-channel skew. On an I/O exception or a missed pre-output deadline the loop exits, requests LED off and releases its descriptors. This best-effort cleanup cannot cover a wedged kernel, power loss or forced kill.

### Scaling and timing

| Raw count | Meaning |
|---|---|
| 410 to 3,685 | Map linearly to 0–1,000 per mille, rounded to nearest integer |
| 369–409 and 3,686–3,726 | Clamp to the nearest endpoint |
| Below 369 or above 3,726 | Invalid. LT returns 65535 and trips. Invalid source removes its permissive. |

The 10–90% span is a design assumption for the dials. The guard band catches some rail faults. A floating input can remain in range. The source enables at 25% and drops out at 20%. Start must be observed released before arming. The controller uses [the same masks and hysteresis](../docs/control.md) as the simulation. The sequence advances each successful scan and wraps at 65536. An unchanged dial reading with a fresh sequence is valid. The local loop does not independently detect host lockup. Consumers should monitor counter progress and transport health.

## OpenPLC observer

Keep the Python board service as the only device owner. Run the observer in the same network namespace, with no field outputs. Configure an OpenPLC Modbus client to read **unit 1, function 04, wire offset 12, quantity 8** from 127.0.0.1 port 1502. Assign the contiguous results to %IW0 through %IW7. These are unsigned words, including digital values encoded as 0 or 1.

| Wire offset | Destination | Signal |
|---:|---|---|
| 12 | %IW0 | Scaled LT-101 or 65535 |
| 13 | %IW1 | Acquisition sequence |
| 14 | %IW2 | Indicator proof |
| 15 | %IW3 | High-high switch |
| 16 | %IW4 | Source permissive |
| 17 | %IW5 | Local stop |
| 18 | %IW6 | Reset |
| 19 | %IW7 | Qualified start |

Use only the WaterControl function block from [AquaSec.st](../plc/AquaSec.st) with the BenchMirror program. Do not load the original VirtualIO wrapper or assign outputs. Configure a 1 s task. Compare ShadowLamp, ShadowArmed, ShadowTrip and ShadowActive to board offsets 1, 5, 3 and 4 for the same sequence. Both controllers must start idle before the first button event. Polling and task clocks are independent. Record duplicated, missed and out-of-phase scans before interpreting differences. For strict logic equivalence use one offline step per captured image.

Offsets 0–8 follow the [base point list](../scada/tags.csv). Offset 9 is the zero-based bench scan index modulo 65536. Flow offsets 10 and 11 are always **65535 / unavailable** because no flow sensor is present. Suppress these tags on a bench display. Offsets 20 and 21 are raw CH0 and CH1. All 22 words can be read in one request. The board profile provides no HTTP endpoint. TCP 1502 accepts reads only.

## Record a physical bench run

Run this separately from the service, from the project root. Use a new directory for every run. The recorder checks the device-tree model and saves a trace, standard error and a summary with source and trace SHA-256 hashes. It excludes credentials and serial numbers. Review the raw files privately. A missing summary indicates an incomplete run.

```sh
python3 beagley-ai/record.py --spi /dev/spidev0.0 --scans 120 --out out/bench-01
```

| Test | Stimulus | Expected evidence |
|---|---|---|
| Cold start | Source above 25%, level near 30%, release Start, then press | Idle first, request on, feedback on by next scan |
| Hysteresis | Raise level to 50%, then 76%, then 50% | Remains on, switches off, remains off |
| Independent high | Request on, hold high switch closed | Request off, mask 1, release alone does not rearm |
| Source loss | Lower source below 20% | Mask 8, Reset rejected until source healthy |
| Proof mismatch | Sense jumper absent before startup, command on | Mask 16 after two consecutive failed proof comparisons |
| Stop and recover | Close Stop, release, press Reset at healthy level ≤ 80%, release, press Start | Mask 32, idle after reset, separate restart required |
| Invalid LT | Move level dial to ground rail | 65535 and mask 2 |
| Timing | Compare monotonic intervals over the capture | Inspect peak absolute jitter and discontinuities against an agreed budget |

Check one fault at a time. The summary checks continuity and command invariants only. It cannot verify wiring or adjudicate the operator's actions. Pair it with observations, a wiring revision and the build revision. LED loopback with manual dials is an I/O exercise. Closed-loop physical HIL would require an independent plant simulator driving input signals in response to the hardware output.

## Optional user service

The installer expects this project's root at ~/AquaSec. With the README clone layout, create a symlink on the board using `ln -s "$HOME/aquasec-review/AquaSec" "$HOME/AquaSec"` if the destination does not already exist. Build directly on the board. It checks the account and device, runs the tests and installs a stopped user unit. No automatic startup or privilege changes.

```sh
cd ~/AquaSec
sh beagley-ai/deploy/install-user.sh /dev/spidev0.0
systemctl --user start aquasec-board.service
journalctl --user -u aquasec-board.service -f
# In a second terminal
systemctl --user stop aquasec-board.service
```

The service runs under the current user manager. Keep the session open. To uninstall, stop it and remove only the installed user unit and ~/.config/aquasec/board.env, then run `systemctl --user daemon-reload`. Preserve run logs separately.

## Engineering references

- [BeagleBoard HAT SPI pinout](https://pinout.beagley.ai/pinout/spi) and [GPIO naming and voltage limits](https://docs.beagleboard.org/boards/beagley/ai/demos/using-gpio.html)
- [SFU ENSC 351 SPI ADC guide](https://opencoursehub.cs.sfu.ca/mba200/grav-cms/ensc351/guides/files/SPI_ADC_Guide_2.pdf)
- [Microchip MCP3204/8 datasheet, section 6](https://ww1.microchip.com/downloads/en/devicedoc/21298e.pdf)
- [Linux GPIO character device API](https://docs.kernel.org/userspace-api/gpio/chardev.html) and [spidev API](https://docs.kernel.org/spi/spidev.html)
- [OpenPLC Modbus client](https://edge.autonomylogic.com/docs/openplc-editor/communication/modbus/client/)
