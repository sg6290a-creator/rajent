import os
import re
import sys

sys.path.append("/usr/lib/python3/dist-packages")
os.environ.setdefault("ROS_AUTOMATIC_DISCOVERY_RANGE", "LOCALHOST")

import rclpy
from rclpy.signals import SignalHandlerOptions
from std_msgs.msg import Bool, Float64, Int32, String, UInt32, UInt64


TYPES = {
    String: "serial ipv4 ipv6 version mac gpsLat gpsLong gpsDateTime",
    Bool: "connected linkup enabled gpsStatus charging",
    UInt32: "encapId channel age capacityPercent milliamps gpsSatsInView clockTime",
    Int32: "txpower noise signal rssi rate cost",
    Float64: "uptime gpsAlt gpsQuality gpsPrecisionH gpsTime",
    UInt64: "host_ns statsTimestampMillis cpuTimestampMillis rxBytes txBytes rxPackets txPackets "
            "rxDroppedPackets txDroppedPackets rxDroppedPackets_64 txDroppedPackets_64 "
            "rxErrors txErrors rxErrors_64 txErrors_64 rxCrcErrors_64 rxPhyErrors_64 "
            "packetsSent_64 packetsReceived_64 packetsDropped_64",
}
FIELDS = {key: msg for msg, keys in TYPES.items() for key in keys.split()}
NAMES = {"txpower": "tx_power", "gpsLat": "latitude", "gpsLong": "longitude",
         "gpsAlt": "altitude", "capacityPercent": "capacity_percent"}


def token(value):
    return re.sub("[^a-zA-Z0-9_]", "_", str(value))


class RosPublisher:
    def __init__(self):
        rclpy.init(args=[], signal_handler_options=SignalHandlerOptions.NO)
        self.node = rclpy.create_node("rajant_telemetry")
        self.publishers = {}

    def send(self, prefix, data):
        for key, value in data.items():
            msg = FIELDS.get(key)
            if msg is None or value is None:
                continue
            name = NAMES.get(key) or re.sub(r"(?<!^)(?=[A-Z])", "_", key).lower()
            topic = f"{prefix}/{name}"
            if topic not in self.publishers:
                self.publishers[topic] = self.node.create_publisher(msg, topic, 10)
            self.publishers[topic].publish(msg(data=value))

    def publish(self, record):
        node = record["node"]
        identity = node.get("encapId", node.get("serial", record.get("host")))
        root = f"/rajant/node_{token(identity)}"
        self.send(root, record)
        self.send(root, node)
        for group in ("gps", "battery", "mesh"):
            self.send(f"{root}/{group}", node.get(group, {}))
        for group, default in (("wireless", "wlan"), ("wired", "eth")):
            for item in node[group]:
                name = token(item.get("name") or f"{default}{item.get('key', '')}")
                if name[0].isdigit():
                    name = default + name
                self.send(f"{root}/{name}", item)
                self.send(f"{root}/{name}/stats", item["stats"])
        for item in node["links"]:
            peer = item.get("mac") or item.get("encapId")
            if peer is not None and item["radio_key"] is not None:
                prefix = f"{root}/radio_{item['radio_key']}/peer_{token(peer)}"
                self.send(prefix, item)
                self.send(prefix + "/stats", item["stats"])

    def close(self):
        self.node.destroy_node()
        rclpy.try_shutdown()
