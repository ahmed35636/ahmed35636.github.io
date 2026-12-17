# OT architecture and evidence plan

## System under consideration

The running lab is single-host software. The optional Compose stack uses a private metrics network. The following Purdue-style topology is the **target isolated bench**. Level numbers describe function. Security boundaries depend on actual interfaces, routing, host policy and access control.

```mermaid
flowchart TB
    IT["L4 Enterprise • disconnected"]
    DMZ["L3.5 DMZ • reserved"]
    MON["L3 MON-301 • metrics"]
    S["L3 SENSOR-301 • management"]
    HMI["L2 HMI-201 • FUXA"]
    FW["pfSense • default deny"]
    SIM["L1 SIM-101 • controller and model"]
    TAP["Receive-only capture NIC"]
    FIELD["L0 Virtual tank and contacts"]
    IT -.- DMZ
    MON -->|C02| FW
    HMI -->|C01| FW
    FW -->|Approved flows| SIM
    SIM --- FIELD
    SIM -. Mirror .-> TAP
    TAP --- S
```

The dotted IT/DMZ relation is conceptual. Neither has an allowed path. Mirror the cell switch port to a dedicated receive-only capture interface with no address, forwarding or bridge. The sensor management interface is separate. Prefer a physical TAP with an isolated monitor output when loss or mirror direction matters. Verify both traffic directions, capture drops and clock offsets.

## Proposed pfSense policy

Use [policy.json](../network/policy.json) for aliases and the analyzer baseline. Cell, supervisory and monitoring subnets are 10.62.10.0/24, 10.62.20.0/24 and 10.62.30.0/24. One routed VLAN per subnet. No WAN uplink. Use an isolated management console and preserve a known-good firewall backup. Do not import this JSON into pfSense.

| Order on ingress interface | Source | Destination | Service | Decision |
|---|---|---|---|---|
| SUPERVISORY 10 / C01 | HMI-201 | SIM-101 | TCP 1502 | Pass statefully, log initial match |
| MONITORING 10 / C02 | MON-301 | SIM-101 | TCP 9108 | Pass statefully, log initial match |
| Each lab interface 90 | Any | Any | All other traffic | Block and log |

Apply rules on the originating interface. Use exact host aliases, any client source port and the specified destination port. No NAT between lab VLANs. Review floating rules, broad default LAN permits, anti-lockout exceptions, IPv6 policy, local services and pre-existing states before acceptance. Do not strand the management console. Block unneeded IPv6 transit if untested. Return traffic follows state. A same-VLAN peer can bypass the router. Limit hosts per segment and validate host controls separately.

C01 is **port filtering**. A conventional L3/L4 pass cannot enforce Modbus functions. The Python server implements only FC04, unit 1. It has no authentication or encryption. The default loopback bind prevents remote bench polling. A segmented bench needs a separately reviewed, interface-restricted telemetry gateway or equivalent binding with host ACLs. Never expose the runtime management interface. A different OpenPLC server may allow writes and cannot inherit this endpoint's guarantees. C02 also exposes /state on the same socket. The bench SSH test is a separate isolated maintenance setup outside these two permits.

## Passive analysis workflow

1. Compare the two hand-authored fixtures. They describe the same four observations. Only the Zeek example includes an exception. Neither file is captured traffic.
2. With an approved **offline** lab capture, export one representation per analysis. The commands assume an absolute path in `CAPTURE` and run from the project root.

```sh
mkdir -p out/zeek
sh network/export.sh "$CAPTURE" > out/requests.csv
python3 -m aquasec analyze out/requests.csv --format tshark > out/tshark-report.json
ROOT="$PWD"
(cd out/zeek && zeek -r "$CAPTURE" "$ROOT/network/lab.zeek")
python3 -m aquasec analyze out/zeek/modbus.log > out/zeek-report.json
```

In Wireshark select Decode As → Modbus/TCP for TCP 1502. Filter `tcp.port == 1502 && modbus`. Inspect function, unit, transaction identifier and direction. Compare request and response on the same TCP stream. For exceptions inspect `modbus.exception_code`. Check reassembly and capture truncation before interpreting missing responses.

The analyzer expects IPv4 request rows from TShark or one JSON object per Zeek record. Validate field names against the installed decoder. Multiple PDUs per packet may yield compound CSV fields that are rejected. Unknown symbolic functions are flagged. Empty or partially rejected inputs return exit code 2. Output contains source and policy SHA-256 digests, observed addresses, roles, first/last timestamps and finding references. Keep raw inputs stable during parsing. Limit analysis to manageable files since findings are collected in memory.

**Interpretation** — The fixture yields 3 addresses, 4 observations and 5 rule hits in 2 records. The unexpected client, write request and exception share record 3. Record 4 has a different unit and function. No successful change is established. The request-only CSV yields 4 hits. Do not add the two reports. The log fixture represents a hypothetical observation independent of the tank replay and its loopback server.

IP addresses indicate observed endpoints, not unique devices or authenticated identities. An unobserved asset can be offline or outside the mirror. Retransmissions and retries may inflate counts. The analyzer does no transaction pairing, response validation or payload inspection. A zero finding count does not demonstrate coverage.

## Qualitative risk register

Priorities reflect consequence and the lab's exposure assumptions. Validate likelihood and tolerable risk with the system owner before use outside this exercise.

| Scenario | Consequence | Priority | Evidence and remaining exposure |
|---|---|---|---|
| Fresh but incorrect LT | Fill continues | High | Independent float trips in overfill. A common software fault can affect both. |
| Final element fails on | Loss of containment | High | 28 L simulated spill. Independent shutoff remains an open design item. |
| Unapproved client or write | Loss of command integrity on a write-capable server | High | Fixture flags both. FC04 endpoint rejects writes. Firewall and separate runtime require verification. |
| Lost monitoring or mirror drops | Operator loses visibility | Medium | Scrape health and rejected rows expose some gaps. No independent packet-loss alarm. |
| Unauthenticated telemetry | Misleading HMI or disclosure | Medium | Local scope limits access. Identity, transport protection and access logging need bench review. |
| Demand exceeds inlet capacity | Interrupted service | High | Surge quantifies unserved volume. No automatic alternate supply. |

## Traceability and acceptance

| Reference topic | Evidence now | Additional bench evidence |
|---|---|---|
| IEC 62443-3-2 zones, conduits and risk | System boundary, C01/C02, consequence register | Validated network drawing, asset owner review, complete risk assessment and target levels |
| NIST SP 800-82r3 asset visibility | Fixture-derived endpoint inventory | Reconcile with an approved inventory, document blind spots |
| NIST SP 800-82r3 segmentation | Proposed interface rules and read-only protocol tests | Sanitized rules, state and firewall logs for permitted and blocked flows |
| NIST SP 800-82r3 monitoring | Dashboard queries and offline detection tests | Decoder versions, timestamp checks, capture loss and triage records |
| NIST SP 800-82r3 recovery | Reset interlocks and local comparison | Cold restart, restore exercise and witnessed recovery record |

These are selected engineering topics. No security level, certification or percentage of compliance is assigned.

### Primary references

- [NIST SP 800-82 Rev. 3, Guide to Operational Technology Security](https://csrc.nist.gov/pubs/sp/800/82/r3/final)
- [IEC 62443-3-2:2020 scope](https://webstore.iec.ch/en/publication/30727)
- [Netgate firewall fundamentals](https://docs.netgate.com/pfsense/en/latest/firewall/fundamentals.html)
- [Modbus Application Protocol V1.1b3, §§6.4 and 7](https://www.modbus.org/docs/Modbus_Application_Protocol_V1_1b3.pdf)
- [Zeek Modbus log fields](https://docs.zeek.org/en/current/scripts/base/protocols/modbus/main.zeek.html) and [Wireshark Modbus filters](https://www.wireshark.org/docs/dfref/m/modbus.html)
