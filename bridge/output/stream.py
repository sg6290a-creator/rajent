import asyncio
import json
import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from queue import Queue, Empty

from .server import MapServer


@asynccontextmanager
async def output_stream(port, terminal=False, ros2=False):
    queue = Queue(maxsize=64)
    dropped = 0
    if ros2:
        if os.environ.get("ROS_DISTRO") == "humble":
            from .ros2_humble import RosPublisher
        else:
            from .ros2_jazzy import RosPublisher
        publisher = RosPublisher()
    if terminal:
        from .terminal import Terminal
        display = Terminal()
    web = MapServer(port) if port else None

    def emit(record):
        nonlocal dropped
        if worker.done():
            worker.result()
        if queue.full():
            try:
                queue.get_nowait()
                dropped += 1
            except Empty:
                pass
        queue.put_nowait(dict(record, output_drops=dropped))

    def write(record):
        if ros2:
            publisher.publish(record)
            if not terminal and not web:
                return
        if terminal:
            return display.update(record)
        data = json.dumps(record, separators=(",", ":"), allow_nan=False)
        if web:
            web.publish(record, data)
        print(data, flush=True)

    def output():
        while (record := queue.get()) is not None:
            write(record)

    pool = ThreadPoolExecutor(max_workers=1)
    worker = pool.submit(output)
    try:
        yield emit
    finally:
        while not worker.done() and queue.full():
            await asyncio.sleep(.01)
        if not worker.done():
            queue.put_nowait(None)
        pool.shutdown()
        if ros2:
            publisher.close()
        worker.result()
        if web:
            web.http.shutdown()
            web.http.server_close()
