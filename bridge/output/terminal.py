import os
import re
import shutil
import sys
import unicodedata
import time


def clean(value):
    return "".join(c for c in str(value) if c.isprintable())


def values(node):
    for kind in ("wireless", "wired", "links"):
        for item in node[kind]:
            if kind == "links":
                name = f"R{item['radio_key']}→{item.get('encapId', item.get('mac', '?'))}"
            else:
                name = item.get("name", item.get("key", "?"))
            yield clean(name), item | item["stats"]


INTERFACES = (
    ("Interface", None, 10),
    ("CH", "channel", 5),
    ("TX", "txpower", 5),
    ("Noise", "noise", 7),
    ("RX B", "rxBytes", 12),
    ("TX B", "txBytes", 12),
    ("RX pkt", "rxPackets", 10),
    ("TX pkt", "txPackets", 10),
)
PEERS = (
    ("Peer", None, 24),
    ("Signal", "signal", 14),
    ("RSSI", "rssi", 18),
    ("Rate", "rate", 15),
)


def width(text):
    plain = re.sub(r"\x1b\[[0-9;]*m", "", text)
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1
               for c in plain if not unicodedata.combining(c))


def grid(columns, rows, limit):
    headings = [[col[0] for col in columns]]
    sizes = [max(col[2], *(width(row[i]) for row in headings + rows))
             for i, col in enumerate(columns)]
    if sum(sizes) + len(sizes) + 1 > limit and len(columns) > 2:
        mid = (len(columns) + 1) // 2
        for indices in (range(mid), [0, *range(mid, len(columns))]):
            yield from grid([columns[i] for i in indices],
                            [[row[i] for i in indices] for row in rows], limit)
        return

    def line(chars):
        return chars[0] + chars[1].join("─" * n for n in sizes) + chars[2]

    yield line("┌┬┐")
    for index, row in enumerate(headings + rows):
        if index:
            yield line("├┼┤")
        cells = []
        for i, (text, size) in enumerate(zip(row, sizes)):
            space = size - width(text)
            left = space // 2 if index == 0 else min(1, space) if i == 0 else max(0, space - 1)
            cells.append(" " * left + text + " " * (space - left))
        yield "│" + "│".join(cells) + "│"
    yield line("└┴┘")


class Terminal:
    def __init__(self):
        self.screen = sys.stdout.isatty() and os.getenv("TERM") != "dumb"
        self.color = self.screen and "NO_COLOR" not in os.environ
        self.rows = {}

    def update(self, record):
        node = record["node"]
        key = record.get("host") or node.get("encapId")
        old = self.rows.get(key, ({}, {}, {}))
        previous = old[1] if record["sample"] > 1 else {}
        current = dict(values(node))
        self.rows[key] = record, current, previous
        lines = ["Live Telemetry"]
        for sample, rows, prior in self.rows.values():
            lines.extend(self.render(sample, rows, prior))
        prefix = "\033[H\033[J" if self.screen else ""
        print(prefix + "\n".join(lines), flush=True)

    def render(self, sample, rows, prior):
        node = sample["node"]
        stamp = sample.get("cache_mtime_ns", sample["host_ns"]) / 1e9
        clock = time.strftime("%H:%M:%S", time.localtime(stamp))
        name = clean(node.get("encapId", node.get("serial", "?")))
        source = sample["source"]
        age = time.time() - stamp
        status = "  Stale" if age > (65 if source == "commander-cache" else 10) else ""
        yield f"\nNode {name}   {source}   {clock}   #{sample['sample']}{status}"
        limit = shutil.get_terminal_size().columns

        def cell(label, data, field):
            if field is None:
                return label
            value = data.get(field)
            before = prior.get(label, {}).get(field)
            if value is None:
                return "—"
            if before is None or value == before:
                return str(value)
            arrow, color = ("↑", "36") if value > before else ("↓", "33")
            text = arrow + str(value)
            return f"\033[1;{color}m{text}\033[0m" if self.color else text

        for columns, peer in ((INTERFACES, False), (PEERS, True)):
            body = [[cell(label, data, col[1]) for col in columns]
                    for label, data in rows.items() if ("radio_key" in data) == peer]
            if body:
                yield from grid(columns, body, limit)
        gps = node.get("gps", {})
        battery = node.get("battery", {}).get("capacityPercent")
        if gps or battery is not None:
            yield clean(f"GPS {gps.get('gpsLat','—')} {gps.get('gpsLong','—')}   Battery {battery if battery is not None else '—'} %")
        yield f"Peers {len(node['links'])}   Processing {sample['processing_ms']:.3f} ms   Ctrl+C Exit"
