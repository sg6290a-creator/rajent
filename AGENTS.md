# IDE Agent Handoff

## Goal
Implement a low-latency read-only telemetry bridge for three Rajant BreadCrumbs (AG1/ES1 candidate), starting with terminal output. Follow README.md for confirmed facts and priorities. Do not implement the map UI or optional ROS 2 until direct reception is proven.

## Current evidence
- AG1-5250M fw 11.31.1_b9; BC|Commander 11.32.1 connected through IPv6 link-local; LAN ping low latency.
- Existing Python package rajant-api 0.1.1 (2023-08-06) is a useful reference, NOT a verified modern client. Static schema catalog and test utilities shipped here.
- General Update Interval min explicit 1 s; AG1 Antenna Tune documented 1 Hz. Faster device update/BCAPI watch support is unknown.
- No actual Python-to-device session or ROS 2 publisher has yet been tested.

## Work in order
1. Verify exact local interface, IPv4/IPv6 accessibility and TCP port 2300. Do not change the network or device config without approval.
2. Review official BCAPI Developer Guide if authorized, then reference legacy source and protocol descriptors. Use a read-only VIEW account, runtime prompt or environment variables; never commit credentials. Check TLS capability and cert validation; do not silently weaken security. Add IPv6 scope support (link-local requires interface zone) and current socket/SSL support.
3. Establish a persistent authorized BCAPI session. Implement message framing per actual spec; TCP recv is not a frame boundary. Validate length bounds, compression negotiation, partial reads, message sequence, timeout and reconnect behavior. Do not assume gRPC is the transport.
4. Inspect actual state responses. Export names/types only with provided helper or modern decoder. Compare GUI and live field values to confirm units/scaling; absent values are unknown, not zero. Consider server-side filters only after semantics are verified.
5. Test watchRequest/watchResponse subscriptions if supported; confirm interval units and actual fresh update frequency. Polling fallback must distinguish repeated/stale samples.
6. Extract only fields from README priority set. Split per-node and per-directional-link records; conservative queue policy, fast path decoupled from printing and disk I/O. Record source timestamp when valid and host monotonic arrival time.
7. Measure arrival intervals, parse/processing/terminal latency and p50/p95/p99, actual sample freshness, payload size, CPU load, packet/connection failures. Do not report wired ping RTT as BCAPI latency.
8. Run 1 → 2 → 3 nodes; peer measurements require a connected wireless peer. Verify multi-session GUI coexistence and management overhead. Test reconnect and missing values. Document observed results and blockers in README or a small results note.
9. After direct telemetry is proven, implement the standalone map UI first, without ROS 2: local WebSocket/API → HTML/JavaScript/Leaflet. Show node markers, directional links, GPS fix/quality, latest telemetry and stale data. Approximate 5 m positioning is sufficient for the intended ~50 m spacing; GPS accuracy must still be measured. Keep map provider replaceable; OpenStreetMap is the initial recommendation, not a requirement to use Google's paid API. Follow tile policies. ROS 2 and external BMS are separate optional adapters.

## Home IDE workflow
- Use README sections 8–9. Install the pinned legacy package in a separate Python environment for compatibility investigation. If the device remains on the lab LAN, use already-authorized remote access to run on the lab PC; do not expose BCAPI publicly. Work offline on schema and synthetic tests when the actual device is inaccessible.

## Engineering constraints
- First milestone terminal-only, minimal data transform and no extra compression. No artificial high-frequency replay of stale data.
- Explicit performance hypothesis: processing p95 ≤ 5 ms; source measurement update may be much slower. Do not promise 1 kHz or 10 Hz without fresh-measurement evidence.
- Don't modify/switch mesh settings, country code, security, firmware, reset or power settings without user approval. Work on authorized equipment only.
- Keep initial file layout small. Add tests for framing/decoding with synthetic messages and mock server where feasible; no credentials or real device addresses in fixtures.
- Existing open-source reference has CC BY-NC 4.0 license metadata. Do not vendor third-party source into this repo without checking license/permission. Secure production deployment may require a fresh implementation based on authorized official protocol docs.
- Never fabricate field semantics, support, units or results. If unknown label UNKNOWN and add a verification experiment.
- Keep code and logs separated. Do not commit device snapshots, certificates, keys, raw operational logs or BMS identifying info.
