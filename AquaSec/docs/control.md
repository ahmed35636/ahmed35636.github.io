# Control narrative and failure analysis

## Cell boundary

TK-101 supplies an aggregate service demand. P-101 fills it from an ideal source. LT-101 is the primary level transmitter. LSHH-101 is a separate simulated float, evaluated against **model volume**, so a biased transmitter cannot suppress its indication. Both channels share a single software process and the same final element. This design provides no independent safety function or safety integrity rating.

| Design value | Basis and consequence |
|---|---|
| 1,000 L, initially 300 L | Constant cross section. One litre equals one per mille of span. |
| 10 L/s supply, 4 L/s typical load | Net rise 6 L/s. An ideal 400 L control band fills in 66.7 s and drains in 100 s. |
| Cut in at 350 L, cut out at 750 L | Deadband provides roughly 87.5 s of nominal draw at cut-in and leaves 150 L between normal cut-out and the high switch. |
| High-high at 900 L | A 100 L margin at 6 L/s lasts about 16.7 s. At zero demand the margin is only 10 s. |
| 1 s simulation step | Discrete threshold crossing can overshoot by less than one step. These values illustrate a lab exercise. Real sizing needs hydraulic, motor duty and response-time data. |

At scan *t*, sample level, acquisition sequence, float, permissives and previous proof. Evaluate the control law, apply the virtual actuator, then integrate the next second. The following quantities are volumes in litres over one interval, with Q values in L/s and Δt = 1 s.

```text
available = V[t] + Qin × Δt
delivered = min(available, Qdemand × Δt)
unserved  = Qdemand × Δt − delivered
spill     = max(0, available − delivered − 1000)
V[t+1]    = available − delivered − spill
```

The CSV records both ends of each interval. The replay shows the **start** volume, new request, sampled proof and upcoming interval flows. Cumulative losses cover completed intervals only. The model omits pressure, elevation, friction, pump curves, start transients, noise, minimum run times, water quality and pipe-network hydraulics. The model can meet some demand directly during an empty-tank interval.

## Modes and reset logic

Cold state is idle. A fresh Start edge arms automatic control if there is no fault, proof is off, Reset is released and the acquisition counter is fresh. A Start held across a cold start counts as an edge on the first scan. A deployment needing a release-before-start safeguard would need additional input qualification. Once armed, the last request is retained inside the deadband. A trip immediately removes the request and latches every observed cause.

| Mask | Signal or condition | First action for an operator in this lab |
|---:|---|---|
| 1 | LSHH-101 or valid LT ≥ 900 | Compare float and LT, check inlet flow after request drops. |
| 2 | LT outside 0–1,000 | Check range and scaling. 65535 is the invalid fixture value. |
| 4 | Sequence unchanged for three consecutive comparisons | Check acquisition cadence. Stable water level alone is valid. |
| 8 | Source permissive false | Verify the virtual source before rearming. |
| 16 | Proof differs from previous request twice consecutively | Compare request to contact and flow, flag a failed final element. |
| 32 | Local stop asserted | Confirm stop released and inspect all remaining causes. |

Masks combine by bitwise OR. Active reports current causes. Latched retains history. Reset requires a rising edge, no active cause, fresh sample, proof off and indicated level ≤ 800. Reset leaves the controller idle. A subsequent separate Start is required. Holding Reset across fault clearance has no effect. Reset and Start pulses are scripted virtual inputs for repeatability.

Sequence equality detects a stalled acquisition task. A changing counter with frozen readings can evade it. It does not detect replay with changing counters, clock skew, a dead controller or stalled host. The counter wraps from 65535 to zero normally. A two-scan mismatch filter allows a one-scan delay in proof. Feedback alone cannot establish flow.

## Trace review • overfill

| Scan | True L | LT reading | Observation |
|---:|---:|---:|---|
| 1 | 296 | 30.0% | Auto starts. LT is stuck low but the acquisition counter advances. |
| 95 | 860 | 30.0% | Simulated pump sticks on while still requested. No discrepancy is visible yet. |
| 102 | 902 | 30.0% | Float trips. Pump request drops. Contact remains on. |
| 104 | 914 | 30.0% | Two failed proof comparisons. Combined mask becomes 17. |
| 111 | 956 | 95.6% | LT recovers while the fault persists. |
| 118 | 998 | 99.8% | 4 L spilled during this interval. Four subsequent intervals spill 6 L each. |
| 123 | 1,000 | 100% | Stuck-on condition ends. Proof reflects the preceding interval. |
| 149 | 896 | 89.6% | Both active causes have cleared. Mask 17 stays latched. |

**Result** — The software successfully withdraws the request. Containment fails. From scan 102 through 122 inclusive, the tank receives 21 × 6 = 126 L net with only 98 L of headroom, hence 28 L of spill. Investigate independent inlet isolation and containment before considering any physical application. Simply lowering the software threshold cannot guarantee containment of an indefinitely stuck pump.

## Additional cases

- **Normal** starts at scan 1, stops at 77 and restarts at 178. The first cycle starts below cut-in.
- **Stale** freezes the reading and sequence on scans 8–15. Trip at 10, idle at 20 and restart at 23.
- **Proof** suppresses actuation on scans 8–17. Proof sampled at 9 and 10 indicates failure. It recovers to match the off request before reset.
- **Source** withdraws suction permission on scans 12–21. Reset at 20 is rejected. Reset at 30 and Start at 33 succeed.
- **Invalid** reports 65535 on scans 8–11. **Stop** asserts the stop input on scans 10–12.
- **Surge** demands 16 L/s on scans 20–109. The 410 L in storage at scan 20 cannot cover the 540 L net draw. A 130 L delivery deficit occurs without a controller trip. Low-service alarms are a separate operating concern.
