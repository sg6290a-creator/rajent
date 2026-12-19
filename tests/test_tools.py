import subprocess
import sys
import unittest

from bridge.sources.commander import State
from tools.bcapi_live_fields import collect_present


class Diagnostics(unittest.TestCase):
    def test_runtime_without_tools(self):
        subprocess.run([sys.executable, "-c",
                        "import sys; sys.modules['tools'] = None; import bridge.__main__"],
                       check=True)

    def test_fields_exclude_values_and_merge_samples(self):
        state = State()
        state.hardware.serial = "fixture-serial"
        state.wireless.add(key=0).peer.add(signal=0)
        fields = collect_present(state)
        state.Clear()
        state.wireless.add(key=1).peer.add(rssi=12)
        collect_present(state, output=fields)
        self.assertNotIn("fixture-serial", str(fields))
        self.assertEqual(fields["state.hardware.serial"], ("string", "singular"))
        self.assertIn("state.wireless[].peer[].signal", fields)
        self.assertIn("state.wireless[].peer[].rssi", fields)
        self.assertNotIn("state.gps", fields)
