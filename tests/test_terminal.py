import io
import time
import unittest
from contextlib import redirect_stdout

from bridge.output.terminal import Terminal


class TerminalTest(unittest.TestCase):
    def test_changes_and_reconnect(self):
        display = Terminal()
        display.color = False

        def show(sample, noise):
            radio = dict(name="wlan0", stats={}, noise=noise)
            node = dict(encapId=1, wired=[], wireless=[radio], links=[])
            with redirect_stdout(io.StringIO()) as output:
                display.update(dict(node=node, sample=sample, host_ns=time.time_ns(),
                                    processing_ms=0, source="watch"))
            return next(line for line in output.getvalue().splitlines() if "wlan0" in line)

        self.assertNotIn("↑", show(1, -92))
        self.assertIn("↑-90", show(2, -90))
        self.assertNotIn("↑", show(3, -90))
        self.assertIn("↓-94", show(4, -94))
        self.assertNotIn("↑", show(1, -88))
