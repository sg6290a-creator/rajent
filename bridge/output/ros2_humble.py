import json
import os
import select
import subprocess
import sys


class RosPublisher:
    def __init__(self):
        self.worker = subprocess.Popen(
            ["/usr/bin/python3", "-m", "bridge.output.ros2_humble"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
            start_new_session=True,
        )
        ready, _, _ = select.select([self.worker.stdout], [], [], 15)
        if not ready or self.worker.stdout.readline() != "ready\n":
            self.close()
            raise RuntimeError("Humble publisher failed to start")

    def publish(self, record):
        print(json.dumps(record, separators=(",", ":"), allow_nan=False),
              file=self.worker.stdin, flush=True)

    def close(self):
        try:
            self.worker.stdin.close()
        finally:
            self.worker.stdout.close()
            try:
                status = self.worker.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.worker.kill()
                self.worker.wait()
                raise
        if status:
            raise RuntimeError(f"Humble publisher exited with status {status}")


def main():
    os.environ.setdefault("ROS_LOCALHOST_ONLY", "1")
    from .ros2 import RosPublisher as Publisher

    publisher = Publisher()
    try:
        print("ready", flush=True)
        for line in sys.stdin:
            publisher.publish(json.loads(line))
    finally:
        publisher.close()


if __name__ == "__main__":
    main()
