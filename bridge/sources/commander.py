import asyncio
import sys
import time
from pathlib import Path

from google.protobuf.message import DecodeError

from ..bcapi.protobuf import fields
from ..bcapi.frame import LIMIT
from ..bcapi.schema import Message
from ..telemetry.metrics import Stream

DEFAULT = Path.home() / ".rajant/bccommander_v11/profiles/default/bcCache/bc_cache.proto"
State = type(Message().state)


def decode(data):
    entries = fields(data).get(1)
    if not entries:
        raise ValueError("no cache records")
    nodes = {}
    for raw in entries:
        entry = fields(raw)
        state = State.FromString(entry[3][0])
        if not state.IsInitialized() or not state.system.HasField("encapId"):
            raise ValueError("unrecognized state")
        key = state.system.encapId
        if entry[1] != [key] or key in nodes:
            raise ValueError("unrecognized node key")
        nodes[key] = state
    return nodes


async def collect(path, emit, samples, period):
    streams = {}
    last = None
    count = failures = 0
    while not samples or count < samples:
        try:
            stat = path.stat()
            revision = stat.st_ino, stat.st_size, stat.st_mtime_ns
            if revision != last:
                with path.open("rb") as f:
                    data = f.read(LIMIT + 1)
                arrival, wall = time.monotonic_ns(), time.time_ns()
                end = path.stat()
                if len(data) > LIMIT or revision != (end.st_ino, end.st_size, end.st_mtime_ns):
                    raise ValueError("unstable cache")
                nodes = decode(data)
                for key, state in nodes.items():
                    stream = streams.setdefault(key, Stream())
                    emit(stream.sample(state, arrival, wall, len(data), "commander-cache",
                                       cache_mtime_ns=stat.st_mtime_ns,
                                       cache_age_ms=(wall-stat.st_mtime_ns)/1e6, connected=None))
                last, failures = revision, 0
                count += 1
        except (OSError, ValueError, KeyError, IndexError, TypeError, DecodeError) as error:
            failures += 1
            if failures == 1:
                print("cache unavailable or incompatible:", type(error).__name__, file=sys.stderr)
            if failures >= 5:
                raise RuntimeError("cannot read stable Commander cache") from error
        if not samples or count < samples:
            await asyncio.sleep(period)
