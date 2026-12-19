import math

def pick(obj, names):
    result = {}
    for name in names.split():
        if obj.HasField(name):
            value = getattr(obj, name)
            if isinstance(value, bytes):
                value = value.hex(":")
            if isinstance(value, float) and not math.isfinite(value):
                continue
            result[name] = value
    return result


COUNTERS = ("rxBytes txBytes rxPackets txPackets rxDroppedPackets txDroppedPackets "
            "rxDroppedPackets_64 txDroppedPackets_64 rxErrors txErrors rxErrors_64 "
            "txErrors_64 rxCrcErrors_64 rxPhyErrors_64 statsTimestampMillis")


def counters(obj, previous):
    data = pick(obj, COUNTERS)
    stamp = data.get("statsTimestampMillis")
    if stamp is not None and previous.get("statsTimestampMillis") is not None:
        dt = stamp - previous["statsTimestampMillis"]
        data["interval_ms"] = dt
        if dt > 0:
            for direction in ("rx", "tx"):
                key = direction + "Bytes"
                if key in data and key in previous and data[key] >= previous[key]:
                    data[direction + "_counter_bps"] = (data[key] - previous[key]) * 8000 / dt
    return data


def normalize(state, previous, serial=None):
    system = state.system
    node = pick(system, "encapId version uptime clockTime cpuTimestampMillis bootCounter")
    node.update(pick(state.hardware, "serial profile"))
    if serial and "serial" not in node:
        node["serial"] = serial
    for ip in ("ipv4", "ipv6"):
        address = getattr(system, ip)
        if address.HasField("address"):
            node[ip] = address.address
    if state.HasField("battery"):
        node["battery"] = pick(state.battery, "capacityPercent milliamps charging statsTimestampMillis")
    if state.HasField("gps"):
        gps = state.gps
        node["gps"] = {**pick(gps.gpsSwitch, "enabled"),
                       **pick(gps.gpsPos, "gpsLat gpsLong gpsAlt gpsQuality gpsTime gpsPrecisionH gpsSatsInView"),
                       **pick(gps.gpsRMC, "gpsStatus gpsDateTime")}
    if system.sensors.voltage:
        node["voltage"] = [{**pick(v, "key name"), **pick(v.value, "current statsTimestampMillis")}
                           for v in system.sensors.voltage]
    node["mesh"] = pick(state.instamesh, "packetsReceived_64 packetsSent_64 packetsDropped_64 statsTimestampMillis")
    if (node.get("bootCounter") != previous.get("bootCounter")
            or node.get("uptime", 0) < previous.get("uptime", 0)
            or node.get("serial") != previous.get("serial")):
        previous = {}
    node["links"] = []
    for kind in ("wired", "wireless"):
        node[kind] = []
        old = {i["key"]: i for i in previous.get(kind, []) if "key" in i}
        for interface in getattr(state, kind):
            row = pick(interface, "key name mac")
            before = old.get(row.get("key"), {})
            row["stats"] = counters(interface.stats, before.get("stats", {}))
            node[kind].append(row)
            if kind == "wired":
                row.update(pick(interface, "linkup rate"))
                continue
            row.update(pick(interface, "noise channel displayChannel txpower statsTimestampMillis"))
            if interface.survey:
                row["survey"] = [
                    {**pick(s, "frequency channel noise"),
                     "stations": [pick(m, "mac snr") for mesh in s.meshList for m in mesh.macList]}
                    for s in interface.survey]
            for peer in interface.peer:
                link = pick(peer, "mac encapId enabled age cost signal rssi rate txpower ipv4Address linkLocalAddress")
                link["radio_key"] = row.get("key")
                prior = next((p["stats"] for p in previous.get("links", [])
                              if link["radio_key"] is not None and p["radio_key"] == link["radio_key"]
                              and "mac" in link and p.get("mac") == link["mac"]), {})
                link["stats"] = counters(peer.stats, prior)
                node["links"].append(link)
    return node
