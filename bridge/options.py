import argparse
import ipaddress
import math
from pathlib import Path

from .sources.commander import DEFAULT

def parse():
    p = argparse.ArgumentParser(description="Rajant telemetry JSON Lines on stdout")
    sub = p.add_subparsers(dest="source", required=True)
    c = sub.add_parser("commander")
    c.add_argument("--path", type=Path, default=DEFAULT)
    d = sub.add_parser("direct")
    d.add_argument("hosts", nargs="+", help="IPv4 or IPv6 with %%interface for link-local")
    trust = d.add_mutually_exclusive_group()
    trust.add_argument("--pin", action="append", help="trusted SHA256 DER fingerprint per host")
    trust.add_argument("--ca", help="CA bundle for IP SAN verification")
    d.add_argument("--password-file", type=Path, help="single-device lab only, owner-only plaintext")
    d.add_argument("--probe", action="store_true", help="receive greeting only")
    d.add_argument("--port", type=int, default=2300)
    d.add_argument("--timeout", type=float, default=8)
    d.add_argument("--retries", type=int)
    mode = d.add_mutually_exclusive_group()
    mode.add_argument("--watch", type=int, default=1, help="raw subscription interval (default 1)")
    mode.add_argument("--poll", action="store_true", help="use full state requests")
    d.add_argument("--compression", action="store_true", help="allow legacy zlib negotiation")
    for command in (d, c):
        command.add_argument("--ros2", action="store_true", help="publish raw fields as ROS 2 topics")
        command.add_argument("--terminal", action="store_true", help="display changing values in a terminal table")
        command.add_argument("--web", type=int, metavar="PORT", help="localhost map and /api/nodes")
        command.add_argument("--samples", type=int, default=0, help="0 runs continuously")
        command.add_argument("--interval", type=float, default=1 if command is d else .2)
    a = p.parse_args()
    if a.ros2 and getattr(a, "probe", False):
        p.error("--ros2 requires telemetry")
    if a.terminal and (a.web is not None or getattr(a, "probe", False)):
        p.error("terminal mode requires telemetry without --web or --probe")
    if a.web is not None and (not 1 <= a.web <= 65535 or getattr(a, "probe", False)):
        p.error("invalid map port or probe mode")
    if a.samples < 0 or not math.isfinite(a.interval) or a.interval <= 0:
        p.error("invalid sample count or interval")
    if a.source == "direct":
        if (len(set(a.hosts)) != len(a.hosts) or len(a.hosts)>3 or not 1 <= a.port <= 65535
                or not math.isfinite(a.timeout) or a.timeout <= 0
                or a.retries is not None and a.retries < 0
                or a.watch is not None and not 0 < a.watch < 2**32):
            p.error("check hosts (1–3 distinct IPs), port, timeout, retries and watch")
        try:
            for host in a.hosts:
                ip = ipaddress.ip_address(host)
                if ip.version == 6 and ip.is_link_local and not ip.scope_id:
                    p.error("link-local IPv6 requires %interface")
            if a.pin:
                a.pin = [bytes.fromhex(x.replace(":", "")) for x in a.pin]
                if len(a.pin) != len(a.hosts) or any(len(x)!=32 for x in a.pin):
                    p.error("one SHA256 pin per host required")
        except ValueError as exc:
            p.error(str(exc))
    if a.source == "direct" and a.poll:
        a.watch = None
    return a
