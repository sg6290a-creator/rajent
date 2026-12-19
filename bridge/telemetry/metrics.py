import math
import time
from collections import deque

from .fields import normalize

class Stream:
    def __init__(self):
        self.previous = {}
        self.arrival = None
        self.durations = deque(maxlen=1000)
        self.count = 0

    def sample(self, state, arrival, wall, size, source, serial=None, **extra):
        node = normalize(state, self.previous, serial)
        result = dict(source=source, host_ns=wall, monotonic_ns=arrival, bytes=size,
                      node=node, sample=self.count + 1, **extra)
        if self.arrival is not None:
            result["arrival_ms"] = (arrival - self.arrival) / 1e6
        old, new = self.previous.get("cpuTimestampMillis"), node.get("cpuTimestampMillis")
        if old is not None and new is not None:
            result["cpu_stamp_delta_ms"] = new - old
        self.previous, self.arrival = node, arrival
        self.count += 1
        result["processing_ms"] = (time.monotonic_ns() - arrival) / 1e6
        self.durations.append(result["processing_ms"])
        ordered = sorted(self.durations)
        result["processing_percentiles_ms"] = {
            str(p): ordered[math.ceil(len(ordered)*p/100)-1] for p in (50, 95, 99)}
        return result
